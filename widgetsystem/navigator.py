"""Navigator: browse, install, update and remove widgets (like an editor's extensions view).

The index of known widgets is registry/index.json in the WidgetSystem repo. It is fetched from
GitHub (cached for an hour) and falls back to the cached copy, then to the copy in this checkout.
Each entry pins one reviewed commit (`sha`, WS-36): install checks out exactly that commit, and update
moves only to the commit a newer index pins, never to the repository's latest push.

Security rules:
  * The client only ever sends a widget id. The git URL always comes from the index.
  * Only https://github.com/<owner>/<repo> URLs are fetched, with git run directly (no shell),
    with a timeout and without credential prompts. Only the pinned commit is fetched; hooks are off
    and submodules are never initialised.
  * An entry without a valid sha is listed as unpinned and can't be installed or updated.
  * Update refuses a checkout the user changed (edited files or local commits) instead of
    overwriting it.
  * Nothing from a cloned repo is executed here. A widget's code only runs later, inside the
    shell page, like any other widget.
  * A widget whose widget.json asks for more permissions than its index entry declares is
    refused, and "shell"/"network" must be accepted explicitly by the caller.
  * Removal only deletes folders inside USER_WIDGETS. Dev folders are only unregistered.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config
from .registry import ID_RE, load_manifest

# WIDGETSYSTEM_INDEX_URL lets you test an index change (e.g. your registry pull request) before it is merged:
# an https:// URL or a file:// path to an index.json.
# It is read fresh every time and never cached.
INDEX_OVERRIDE = os.environ.get("WIDGETSYSTEM_INDEX_URL") or None
INDEX_URL = INDEX_OVERRIDE or "https://raw.githubusercontent.com/NGdev2/WidgetSystem/main/registry/index.json"
LOCAL_INDEX = config.REPO / "registry" / "index.json"
CACHE_FILE = config.DATA_DIR / "navigator-index.json"
CACHE_TTL = 3600          # seconds a fetched index stays fresh
RETRY_AFTER = 300         # after a failed fetch, don't retry the network for this long (unless forced)
FETCH_TIMEOUT = 5
CLONE_TIMEOUT = 180
PULL_TIMEOUT = 120
REPO_RE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PIN_FILE = "widgetsystem-pin.json"     # inside the install's .git folder: never part of the working tree
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}   # no user/system git config (LFS filters, diff.external...)
SAFE_GIT = ["-c", "core.hooksPath=/dev/null", "-c", "advice.detachedHead=false"]
DANGEROUS = ("shell", "network")   # permissions the user must accept explicitly

_lock = threading.Lock()           # one install/update/remove at a time
_last_fail = 0.0
_last_error = None


class NavError(Exception):
    """A failure with a message meant for the user."""


# ---------------------------------------------------------------- index
def _clean_entry(e):
    """Keep only well-formed fields of an index entry; None if it is unusable."""
    if not isinstance(e, dict) or not ID_RE.fullmatch(str(e.get("id", ""))):
        return None
    strs = lambda v: [str(x) for x in v if isinstance(x, (str, int, float))] if isinstance(v, list) else []
    return {
        "id": str(e["id"]),
        "name": str(e.get("name") or e["id"]),
        "description": str(e.get("description") or ""),
        "repo": str(e.get("repo") or ""),
        "author": str(e.get("author") or ""),
        "icon": str(e.get("icon") or "🧩"),
        "tags": strs(e.get("tags")),
        "permissions": strs(e.get("permissions")),
        "variants": strs(e.get("variants")),
        "private": bool(e.get("private")),
        # the reviewed commit; an entry without a valid sha (or with an invalid repo) stays listed but can't be installed
        "sha": str(e["sha"]) if SHA_RE.fullmatch(str(e.get("sha", ""))) and (
            e.get("private") or REPO_RE.fullmatch(str(e.get("repo") or ""))) else None,
        "indexVersion": str(e.get("version") or "")[:40],
    }


def _check_scheme(url):
    """WIDGETSYSTEM_INDEX_URL and the index URL: https or file only (urllib would also open http, ftp...)."""
    if urllib.parse.urlsplit(str(url)).scheme.lower() not in ("https", "file"):
        raise ValueError("only https:// and file:// index URLs are allowed")


def _pinned_count(entries):
    return sum(1 for e in entries if e["sha"])


def _parse_index(data):
    if not isinstance(data, dict) or not isinstance(data.get("widgets"), list):
        raise ValueError("index has no 'widgets' list")
    entries = [c for c in (_clean_entry(e) for e in data["widgets"]) if c]
    seen, out = set(), []
    for e in entries:
        if e["id"] not in seen:
            seen.add(e["id"])
            out.append(e)
    return out


def _read_cache():
    try:
        c = json.loads(CACHE_FILE.read_text())
        return float(c["fetchedAt"]), _parse_index(c["index"])
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def load_index(refresh=False):
    """Returns (entries, meta). meta = {source: remote|cache|local, fetchedAt, error}."""
    global _last_fail, _last_error
    fetched_at, cached = _read_cache()
    now = time.time()
    if INDEX_OVERRIDE:
        try:
            _check_scheme(INDEX_OVERRIDE)
            req = urllib.request.Request(INDEX_OVERRIDE, headers={"User-Agent": "WidgetSystem/1"})
            with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as r:
                return _parse_index(json.loads(r.read().decode("utf-8"))), {"source": "override", "fetchedAt": now, "error": None}
        except (OSError, ValueError, urllib.error.URLError) as e:
            return [], {"source": "none", "fetchedAt": None, "error": f"WIDGETSYSTEM_INDEX_URL unreadable ({e})"}
    if cached is not None and not refresh and now - fetched_at < CACHE_TTL:
        return cached, {"source": "cache", "fetchedAt": fetched_at, "error": None}
    error = None
    if refresh or now - _last_fail > RETRY_AFTER:
        try:
            _check_scheme(INDEX_URL)
            req = urllib.request.Request(INDEX_URL, headers={"User-Agent": "WidgetSystem/1"})
            with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as r:
                raw = json.loads(r.read().decode("utf-8"))
            entries = _parse_index(raw)
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            tmp = CACHE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"fetchedAt": now, "index": raw}, ensure_ascii=False))
            tmp.replace(CACHE_FILE)
            return entries, {"source": "remote", "fetchedAt": now, "error": None}
        except (OSError, ValueError, urllib.error.URLError) as e:
            _last_fail, _last_error = now, f"online index unavailable ({e})"
            error = _last_error
    else:
        error = _last_error
    try:
        local = _parse_index(json.loads(LOCAL_INDEX.read_text()))
    except (OSError, ValueError) as e:
        if cached is not None:
            return cached, {"source": "cache", "fetchedAt": fetched_at, "error": error}
        return [], {"source": "none", "fetchedAt": None, "error": f"{error}; no local index either ({e})"}
    # A cache from before pinning (no shas) must not hide the pinned copy shipped with this checkout.
    if cached is not None and _pinned_count(cached) >= _pinned_count(local):
        return cached, {"source": "cache", "fetchedAt": fetched_at, "error": error}
    return local, {"source": "local", "fetchedAt": None, "error": error}


def _entry(wid):
    entries, _ = load_index()
    return next((e for e in entries if e["id"] == wid), None)


# ---------------------------------------------------------------- local state
def _user_root():
    return Path(config.USER_WIDGETS)


def _user_top(wdir: Path):
    """The folder directly inside USER_WIDGETS that holds this widget (it may be nested)."""
    rel = wdir.relative_to(_user_root())
    if not rel.parts:
        raise NavError("this widget sits directly in the widgets folder; remove it by hand")
    return _user_root() / rel.parts[0]


def _dev_path(app, wdir: Path):
    """The registered widgetPaths entry that contains this widget folder."""
    real = wdir.resolve()
    for p in app.store.config.get("widgetPaths", []):
        root = Path(p).expanduser().resolve()
        if real == root or real.is_relative_to(root):
            return p
    return None


def local_state(app, m):
    """Where an installed manifest comes from, and what the Navigator may do with it."""
    wdir = Path(m["_dir"])
    if m.get("_builtin"):
        return {"source": "builtin", "path": str(wdir), "updatable": False, "linked": False}
    if wdir.is_relative_to(_user_root()):
        top = _user_top(wdir) if wdir != _user_root() else wdir
        linked = top.is_symlink()
        return {"source": "user", "path": str(wdir), "linked": linked,
                "updatable": not linked and (top / ".git").exists()}
    return {"source": "dev", "path": str(wdir), "updatable": False, "linked": False, "devPath": _dev_path(app, wdir)}


def read_pin(top: Path):
    """What the Navigator installed into this folder: {repo, sha, version}, or None (an install from before WS-36)."""
    try:
        pin = json.loads((Path(top) / ".git" / PIN_FILE).read_text())
        return pin if isinstance(pin, dict) and SHA_RE.fullmatch(str(pin.get("sha", ""))) else None
    except (OSError, ValueError):
        return None


def _write_pin(top: Path, repo, sha, version):
    (Path(top) / ".git" / PIN_FILE).write_text(json.dumps({"repo": repo, "sha": sha, "version": version,
                                                           "installedAt": int(time.time())}))


def _installed_sha(top: Path, look=False):
    """The commit an install is on: its pin, else (look=True) its HEAD. With look=True the pin only counts
    while HEAD is still on it (the third value is False for local commits or a checkout moved by hand)."""
    pin = read_pin(top)
    if pin and not look:
        return pin["sha"], pin.get("version") or "", True
    if not look:
        return None, "", False
    try:
        head = _git(["-C", str(top), "rev-parse", "HEAD"], 5).stdout.strip()
    except NavError:
        head = ""
    head = head if SHA_RE.fullmatch(head) else None
    if pin and head == pin["sha"]:
        return head, pin.get("version") or "", True       # still exactly the reviewed commit
    return head or (pin or {}).get("sha"), "", False


def _manifest_view(m):
    icon = m.get("icon") or "🧩"
    if re.search(r"\.(png|svg|webp|jpe?g|gif)$", icon, re.I):
        icon = f"/w/{m['id']}/{m['_version']}/{icon}"
    return {
        "version": m.get("version"),
        "localIcon": icon,
        "manifestPermissions": list(m.get("permissions") or []),
        "variantInfo": [{"id": v["id"], "name": v["name"], "description": v.get("description", "")}
                        for v in m.get("variants") or []],
    }


def _merged(app, entries, look=False):
    out, seen = [], set()
    for e in entries:
        seen.add(e["id"])
        m = app.registry.get(e["id"])
        item = {**e, "inIndex": True, "installed": bool(m), "source": None, "version": None, "path": None,
                "updatable": False, "localIcon": None}
        if m:
            item.update(local_state(app, m), **_manifest_view(m))
            if item["source"] == "user" and item["updatable"]:
                item["installedSha"], item["installedVersion"], item["pinned"] = _installed_sha(
                    _user_top(Path(item["path"])), look=look)
                # Update available = the index pins another commit than the one installed (no network needed).
                item["changedSincePin"] = bool(look and not item["pinned"] and read_pin(_user_top(Path(item["path"]))))
                if item["installedSha"] and e["sha"]:
                    item["updateAvailable"] = item["installedSha"] != e["sha"]
        else:
            item["variantInfo"] = [{"id": v, "name": v.capitalize(), "description": ""} for v in e["variants"]]
        out.append(item)
    for m in app.registry.public():      # installed, but not in the index
        if m["id"] in seen:
            continue
        out.append({
            "id": m["id"], "name": m.get("name", m["id"]), "description": m.get("description", ""),
            "repo": m.get("repo") or m.get("homepage") or "", "author": m.get("author") or "",
            "icon": m.get("icon") or "🧩", "tags": [], "permissions": list(m.get("permissions") or []),
            "variants": [v["id"] for v in m.get("variants") or []], "private": False,
            "inIndex": False, "installed": True, **local_state(app, m), **_manifest_view(m),
        })
    return out


def _item(app, wid):
    entries, _ = load_index()
    return next((i for i in _merged(app, entries) if i["id"] == wid), None)


# ---------------------------------------------------------------- helpers
def _git(args, timeout, cwd=None):
    env = {**os.environ, **GIT_ENV, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true", "SSH_ASKPASS": "true"}
    try:
        r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise NavError("git is not installed (sudo apt install git)") from None
    except subprocess.TimeoutExpired:
        raise NavError(f"git {args[0]} took longer than {timeout} s and was stopped") from None
    return r


def _git_err(r):
    lines = [ln for ln in (r.stderr or r.stdout or "").strip().splitlines() if ln.strip()]
    return lines[-1] if lines else f"exit code {r.returncode}"


def _check_permissions(wid, wanted, declared, accepted):
    """wanted: from widget.json; declared: from the index; accepted: what the user confirmed."""
    extra = [p for p in wanted if p not in declared]
    if extra:
        raise NavError(f"{wid}'s widget.json asks for permissions its index entry doesn't declare "
                       f"({', '.join(extra)}). Not installed.")
    missing = [p for p in wanted if p in DANGEROUS and p not in accepted]
    if missing:
        raise NavError(f"{wid} needs the {', '.join(missing)} permission. Confirm to install it.")


def _validate_manifest(folder: Path, wid):
    mpath = folder / "widget.json"
    if not mpath.is_file():
        raise NavError("the repository has no widget.json at its root")
    try:
        m = load_manifest(mpath)          # parses JSON only; never runs widget code
    except Exception as e:  # noqa: BLE001
        raise NavError(f"widget.json is invalid: {e}") from None
    if m["id"] != wid:
        raise NavError(f"widget.json has id {m['id']!r}, but the index says {wid!r}")
    return m


def _rescan(app, before):
    app.registry.scan()
    app.bus.emit("widgets", app.registry.public())
    gone = sorted(before - {m["id"] for m in app.registry.public()})
    for wid in gone:
        # The shell closes the instances of widgets that were uninstalled on purpose. (A plain
        # "widgets" event can also mean a manifest is briefly broken while being edited.)
        app.bus.emit("widget-removed", {"id": wid})
    return gone


def install_commands(repo, sha, folder):
    """The git commands that put exactly `sha` of `repo` into `folder`: an empty repo, a shallow fetch of that one
    commit, a detached checkout. Hooks are off (core.hooksPath) and submodules are never initialised."""
    f = str(folder)
    return [
        ["init", "-q", f],
        ["-C", f, "remote", "add", "origin", repo],
        ["-C", f, "fetch", "--depth", "1", "--no-tags", "origin", sha],
        [*SAFE_GIT, "-C", f, "checkout", "-q", "--detach", sha],
    ]


def local_changes(top: Path):
    """A user-facing reason why this checkout must not be moved (edited or added files), or None."""
    r = _git(["-C", str(top), "status", "--porcelain", "--untracked-files=normal"], 10)
    if r.returncode != 0:
        return f"git status failed: {_git_err(r)}"
    files = [ln[3:] for ln in r.stdout.splitlines() if ln.strip()]
    if files:
        more = f" and {len(files) - 3} more" if len(files) > 3 else ""
        return f"you changed files in {top} ({', '.join(files[:3])}{more})"
    return None


# ---------------------------------------------------------------- operations
def op_index(app, p):
    refresh = bool(p.get("refresh"))
    entries, meta = load_index(refresh=refresh)
    items = _merged(app, entries, look=bool(p.get("checkUpdates")))
    return {"widgets": items, **meta, "userWidgets": str(_user_root())}


def op_install(app, p):
    wid = str(p.get("id", ""))
    e = _entry(wid)
    if not e:
        raise NavError(f"{wid!r} is not in the widget index")
    if e["private"]:
        raise NavError(f"{e['name']} is not public yet (coming soon)")
    if not REPO_RE.fullmatch(e["repo"]):
        raise NavError(f"{e['name']} has no valid GitHub repository in the index")
    if not e["sha"]:
        raise NavError(f"{e['name']} has no reviewed commit in the index (no valid sha and GitHub repo), so it can't be installed")
    m = app.registry.get(wid)
    if m:
        where = {"builtin": "built in", "user": "already installed", "dev": "available as a dev folder"}
        raise NavError(f"{e['name']} is {where[local_state(app, m)['source']]} ({m['_dir']})")
    accepted = [str(x) for x in p.get("acceptPermissions") or []]
    _check_permissions(wid, [q for q in e["permissions"] if q in DANGEROUS], e["permissions"], accepted)
    root = _user_root()
    target = root / wid
    if target.exists() or target.is_symlink():
        raise NavError(f"{target} already exists; remove it first")
    root.mkdir(parents=True, exist_ok=True)
    # Fetch into a hidden folder (the registry skips dot-folders), check it, then move it in place.
    tmp = root / f".installing-{wid}-{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        steps = ("git init", "git remote add", "fetching the reviewed commit", "git checkout")
        for what, cmd in zip(steps, install_commands(e["repo"], e["sha"], tmp)):
            r = _git(cmd, CLONE_TIMEOUT)
            if r.returncode != 0:
                raise NavError(f"{what} failed: {_git_err(r)}")
        head = _git(["-C", str(tmp), "rev-parse", "HEAD"], 10).stdout.strip()
        if head != e["sha"]:
            raise NavError(f"git checked out {head[:7] or 'nothing'}, not the reviewed {e['sha'][:7]}")
        m = _validate_manifest(tmp, wid)
        _check_permissions(wid, m.get("permissions") or [], e["permissions"], accepted)
        _write_pin(tmp, e["repo"], e["sha"], e["indexVersion"])
        tmp.rename(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    app.log(f"[navigator] installed {wid} {e['indexVersion']} at {e['sha'][:7]} from {e['repo']}")
    _rescan(app, set())
    return _item(app, wid)


def op_update(app, p):
    wid = str(p.get("id", ""))
    m = app.registry.get(wid)
    if not m:
        raise NavError(f"{wid!r} is not installed")
    st = local_state(app, m)
    if st["source"] == "builtin":
        raise NavError("Built-in widgets update together with WidgetSystem itself")
    if st["source"] == "dev":
        raise NavError("This widget is a dev folder you manage yourself")
    if st["linked"]:
        raise NavError("This widget is a link to a folder you manage yourself")
    if not st["updatable"]:
        raise NavError("This widget wasn't installed with git; remove it and install it again")
    top = _user_top(Path(m["_dir"]))
    e = _entry(wid)
    if not e:
        raise NavError(f"{wid!r} is no longer in the widget index; nothing to update to")
    if not e["sha"]:
        raise NavError(f"{e['name']} has no reviewed commit in the index (no valid sha); not updated")
    r = _git(["-C", str(top), "config", "--get", "remote.origin.url"], 10)    # as stored (get-url applies insteadOf)
    origin = r.stdout.strip().removesuffix(".git")
    if r.returncode != 0 or not REPO_RE.fullmatch(origin):
        raise NavError(f"its git remote ({origin or 'none'}) isn't a GitHub https URL; update it by hand")
    if origin.lower() != e["repo"].lower():
        raise NavError(f"the index now points to {e['repo']}, but this install came from {origin}; remove it and install again")
    before = _git(["-C", str(top), "rev-parse", "HEAD"], 10).stdout.strip()
    pin = read_pin(top)
    if before == e["sha"]:
        if not pin or pin["sha"] != before:
            _write_pin(top, e["repo"], e["sha"], e["indexVersion"])
        return {"updated": False, "from": before[:7], "to": before[:7], "widget": _item(app, wid)}
    # Never overwrite the user's work: edited files, or commits on top of what we installed.
    changed = local_changes(top)
    if changed:
        raise NavError(f"{changed}. Not updated, so nothing is lost: undo your changes (git checkout .) "
                       f"or remove the widget and install it again")
    if pin and pin["sha"] != before:
        raise NavError(f"{top} has local commits on top of the installed {pin['sha'][:7]}. Not updated, "
                       f"so nothing is lost: remove the widget and install it again")
    r = _git(["-C", str(top), "fetch", "--depth", "1", "--no-tags", "origin", e["sha"]], PULL_TIMEOUT)
    if r.returncode != 0:
        raise NavError(f"fetching the reviewed commit failed: {_git_err(r)}")
    # Look at the new widget.json before it lands on disk (hot reload would run it at once).
    shown = _git(["-C", str(top), "show", f"{e['sha']}:widget.json"], 10)
    try:
        new = json.loads(shown.stdout) if shown.returncode == 0 else None
    except ValueError:
        new = None
    if not isinstance(new, dict) or str(new.get("id", "")).lower() != wid:
        raise NavError("the new version has no valid widget.json for this id; not updated")
    old_perms = set(m.get("permissions") or [])
    wanted = [str(q) for q in new.get("permissions") or []]
    extra = [q for q in wanted if q not in e["permissions"]]
    if extra:
        raise NavError(f"the new version asks for permissions its index entry doesn't declare ({', '.join(extra)}); not updated")
    _check_permissions(wid, [q for q in wanted if q in DANGEROUS and q not in old_perms], e["permissions"],
                       [str(x) for x in p.get("acceptPermissions") or []])
    r = _git([*SAFE_GIT, "-C", str(top), "checkout", "-q", "--detach", e["sha"]], PULL_TIMEOUT)
    if r.returncode != 0:
        raise NavError(f"git checkout failed: {_git_err(r)}")
    after = _git(["-C", str(top), "rev-parse", "HEAD"], 10).stdout.strip()
    _write_pin(top, e["repo"], after, e["indexVersion"])
    app.registry.scan()
    nm = app.registry.get(wid)
    if after != before and nm:
        app.log(f"[navigator] updated {wid} {before[:7]} -> {after[:7]} ({e['indexVersion']})")
        app.bus.emit("widget-changed", nm)
    app.bus.emit("widgets", app.registry.public())
    return {"updated": after != before, "from": before[:7], "to": after[:7], "version": e["indexVersion"],
            "widget": _item(app, wid)}


def op_remove(app, p):
    wid = str(p.get("id", ""))
    m = app.registry.get(wid)
    if not m:
        raise NavError(f"{wid!r} is not installed")
    st = local_state(app, m)
    before = {x["id"] for x in app.registry.public()}
    if st["source"] == "builtin":
        raise NavError("Built-in widgets can't be removed")
    if st["source"] == "dev":
        path = st.get("devPath")
        paths = app.store.config.setdefault("widgetPaths", [])
        if not path or path not in paths:
            raise NavError("couldn't find the registered folder for this widget; see `widgetctl path`")
        paths.remove(path)
        app.store.save_config()
        app.log(f"[navigator] unregistered dev folder {path}")
        gone = _rescan(app, before)
        return {"removed": gone, "kind": "unregistered", "path": path}
    top = _user_top(Path(m["_dir"]))
    if top.is_symlink():
        top.unlink()                       # a link to the user's own folder: drop only the link
        kind = "unlinked"
    else:
        real, root = top.resolve(), _user_root().resolve()
        if real == root or not real.is_relative_to(root):
            raise NavError(f"refusing to delete {real}: it is outside {root}")
        shutil.rmtree(real)
        kind = "deleted"
    app.log(f"[navigator] removed {wid} ({kind} {top})")
    gone = _rescan(app, before)
    return {"removed": gone, "kind": kind, "path": str(top)}


OPS = {"index": op_index, "install": op_install, "update": op_update, "remove": op_remove}


def handle(app, op, params):
    """Entry point for POST /api/nav.<op> and widgetctl's ctl.nav.<op>."""
    fn = OPS.get(op)
    if not fn:
        raise KeyError(f"unknown navigator operation {op!r}")
    if op == "index":
        return fn(app, params or {})
    if not _lock.acquire(timeout=1):
        raise NavError("another install, update or remove is still running")
    try:
        return fn(app, params or {})
    finally:
        _lock.release()
