"""HTTP core: serves the shell + widget files, a JSON API and a server-sent event stream.

Everything the web runtime needs goes through here, so the same shell runs inside the
desktop host window (GTK/WebKit) or in any normal browser for development.
"""
import atexit
import hashlib
import json
import mimetypes
import os
import queue
import secrets
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import config, desktop, navigator
from .registry import Registry
from .sysinfo import SysInfo

MIME = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json",
        ".svg": "image/svg+xml", ".wasm": "application/wasm", ".html": "text/html", ".webp": "image/webp"}


def _gsettings(schema, key):
    try:
        out = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=2)
        return out.stdout.strip().strip("'") if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


MAILTO_PARAMS = {"to", "cc", "bcc", "subject", "body"}


def _open_target(url):
    """What `open` may hand to xdg-open: web links, plain mail links, or a folder (the Navigator's "Open folder").
    Never a file: xdg-open on a .desktop file, a script or an executable may launch it, which would be `run` without
    the permission (WS-21). A folder is passed as its resolved plain path, exactly what was checked: gio reads `#`
    and `?` in a file: URI as fragment and query, so a checked `file:///x/d#` could open the file `/x/d`."""
    # urlparse strips leading spaces/control characters and drops tabs and newlines, but xdg-open would get the raw
    # string: " http://x/../../f" is a relative *path* to gio. Control characters are refused everywhere; a space
    # only in a folder (an absolute path or a file: URL, "My Widgets"), which goes to xdg-open as one argument
    # starting with '/'. A link encodes spaces as %20.
    if any(c < " " or c == "\x7f" for c in url):
        raise PermissionError("open: no control characters")
    folder_form = url.startswith("/") or url[:5].lower() == "file:"
    if " " in url and not folder_form:
        raise PermissionError("open: no spaces in links (encode them as %20)")
    try:
        u = urlparse(url)
    except ValueError:   # e.g. "http://[": a malformed IPv6 host
        raise PermissionError("open: not a valid link") from None
    scheme = u.scheme.lower()
    if scheme in ("http", "https") and u.netloc:
        return url
    if scheme == "mailto":
        # Only addresses, subject and body: some mail clients attach local files for ?attach=… (exfiltration). No
        # fragment either: a client that splits the raw string on ? and & would see parameters hidden after '#'.
        if u.fragment or "#" in url:
            raise PermissionError("open: mailto: links can't have a fragment")
        # ';' is a parameter separator to some clients (parse_qs splits only on '&'), so it could hide an attach.
        if ";" in u.query:
            raise PermissionError("open: mailto: parameters are separated by '&' only")
        params = parse_qs(u.query, keep_blank_values=True)
        if any(k.lower() not in MAILTO_PARAMS for k in params):
            raise PermissionError("open: mailto: links may only carry to, cc, bcc, subject and body")
        # A decoded CR/LF (or other control character) in an address or value could inject a mail header.
        if any(c < " " or c == "\x7f" for v in [unquote(u.path), *(x for vs in params.values() for x in vs)] for c in v):
            raise PermissionError("open: mailto: fields can't contain line breaks or control characters")
        return url
    if scheme == "file":
        if u.netloc.lower() not in ("", "localhost") or u.query or u.fragment or "?" in url or "#" in url:
            raise PermissionError("open: a file:// folder URL can't have a host, query or fragment")
        path = unquote(u.path)
        if any(c < " " or c == "\x7f" for c in path):   # %0A etc.: the same rule as a bare path
            raise PermissionError("open: no control characters")
        if not path.startswith("/"):   # file:sub would be relative to the host's working directory
            raise PermissionError("open: only http(s) and mailto: links, or a folder")
    elif not scheme and url.startswith("/"):
        path = url
    else:
        raise PermissionError("open: only http(s) and mailto: links, or a folder")
    try:
        real = os.path.realpath(path)
        ok = os.path.isdir(real)
    except (OSError, ValueError):   # e.g. an embedded NUL
        ok = False
    if not ok:
        raise PermissionError("open: only http(s) and mailto: links, or a folder")
    return real


def themes_list():
    """Every folder in themes/ with a theme.json."""
    out = []
    for d in sorted(config.THEMES_DIR.iterdir()) if config.THEMES_DIR.is_dir() else []:
        try:
            meta = json.loads((d / "theme.json").read_text())
        except (OSError, ValueError):
            continue
        out.append({**meta, "id": d.name})
    return out


class Bus:
    def __init__(self):
        self.clients = set()
        self.lock = threading.Lock()

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            self.clients.add(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.clients.discard(q)

    def emit(self, type_, data=None):
        with self.lock:
            for q in self.clients:
                q.put({"type": type_, "data": data})


class App:
    def __init__(self, port=None, debug=False):
        self.store = config.Store()
        self.port = port or self.store.config.get("port", config.DEFAULT_PORT)
        self.token = secrets.token_urlsafe(16)
        self.debug = debug
        self.bus = Bus()
        self.host = None            # set by the GTK host when present
        # Widget capabilities (WS-1): the shell asks for one key per widget instance; privileged calls
        # carry it and are checked against the manifest of the widget the key was issued to.
        self.caps = {}              # cap key -> {"widget": id, "instance": id}
        self.caps_lock = threading.Lock()
        self.sys = SysInfo()
        self.log_lock = threading.Lock()
        self.registry = Registry(self.store, self.log)
        self.registry.scan()
        self.theme = self._read_theme()
        self.layout_cache = self.store.load_layout()

    # logging
    def log(self, msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        with self.log_lock:
            try:
                with open(config.LOG_FILE, "a") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    # theme / wallpaper
    def _read_theme(self):
        scheme = _gsettings("org.gnome.desktop.interface", "color-scheme") or "default"
        dark = scheme == "prefer-dark"
        uri = _gsettings("org.gnome.desktop.background", "picture-uri-dark" if dark else "picture-uri")
        uri = uri or _gsettings("org.gnome.desktop.background", "picture-uri")
        path = None
        if uri and uri.startswith("file://"):
            p = unquote(uri[7:])
            if os.path.isfile(p) and not p.endswith(".xml"):
                path = p
        version = None
        if path:
            st = os.stat(path)
            version = hashlib.sha1(f"{path}{st.st_mtime}".encode()).hexdigest()[:10]
        return {"dark": dark, "wallpaper": path, "wallpaperVersion": version}

    def public_theme(self):
        t = self.theme
        return {"dark": t["dark"], "wallpaper": f"/wallpaper?v={t['wallpaperVersion']}" if t["wallpaper"] else None}

    def set_theme(self, theme_id):
        known = {t["id"] for t in themes_list()}
        if theme_id not in known:
            raise KeyError(f"no theme {theme_id!r}; available: {', '.join(sorted(known))}")
        self.store.config["theme"] = theme_id
        self.store.save_config()
        self.bus.emit("theme-pack", {"id": theme_id})
        return theme_id

    def watch_loop(self):
        """Poll for widget file changes (hot reload) and theme/wallpaper changes."""
        tick = 0
        while True:
            time.sleep(1)
            tick += 1
            try:
                changed, list_changed = self.registry.scan()
                for wid in changed:
                    self.log(f"[reload] {wid}")
                    self.bus.emit("widget-changed", self.registry.get(wid))
                if list_changed:
                    self.bus.emit("widgets", self.registry.public())
                if tick % 3 == 0:
                    theme = self._read_theme()
                    if theme != self.theme:
                        self.theme = theme
                        self.bus.emit("theme", self.public_theme())
            except Exception as e:  # noqa: BLE001 - keep the watcher alive
                self.log(f"[watch] {e}")

    # API
    def _grant(self, instance, widget, mount=0):
        """Issue the capability key for one mount of a widget instance. `mount` increases with every mount:
        the key retires the instance's keys from earlier mounts, and a late grant from an earlier mount is
        refused instead of retiring the newer key (requests can be handled out of order)."""
        if not self.registry.get(widget):
            raise KeyError(f"no widget with id {widget!r}")
        instance, mount = str(instance), float(mount or 0)
        key = secrets.token_urlsafe(18)
        with self.caps_lock:
            mine = [(k, c) for k, c in self.caps.items() if c["instance"] == instance]
            if any(c["mount"] > mount for _, c in mine):
                raise PermissionError("stale grant: the widget was remounted")
            for k, _ in mine:
                del self.caps[k]
            self.caps[key] = {"widget": widget, "instance": instance, "mount": mount}
        return key

    def _require_perm(self, params, perm):
        """Permission check for privileged calls. The widget is the one the capability key was issued
        to; a client-supplied "widget" id is never trusted (WS-1)."""
        cap = self.caps.get(params.get("cap") or "")
        m = self.registry.get(cap["widget"]) if cap else None
        if not m or perm not in m.get("permissions", []):
            raise PermissionError(f"widget needs '{perm}' permission in widget.json")
        return m

    def api(self, method, p):
        if method == "state":
            return {"widgets": self.registry.public(), "layout": self.store.load_layout(),
                    "theme": self.public_theme(), "config": self.store.config,
                    "themes": themes_list(), "host": self.host.info() if self.host else None}
        if method == "theme.set":
            return self.set_theme(p["id"])
        if method == "config.set":
            if p["key"] not in ("tears", "launcherCorner"):
                raise KeyError(f"config key {p['key']!r} is not settable from the shell")
            self.store.config[p["key"]] = p["value"]
            self.store.save_config()
            return True
        if method == "layout.save":
            self.layout_cache = p["layout"]
            self.store.save_layout(p["layout"])
            return True
        if method == "instance.grant":   # shell only: one capability key per mounted widget instance
            return self._grant(p["instance"], p["widget"], p.get("mount", 0))
        if method == "instance.revoke":
            with self.caps_lock:
                self.caps.pop(p.get("cap") or "", None)
            return True
        if method == "storage.get":
            return self.store.storage_get(p["scope"])
        if method == "storage.set":
            self.store.storage_set(p["scope"], p["data"])
            return True
        if method == "storage.delete":
            self.store.storage_delete(p["scope"])
            return True
        if method == "log":
            self.log(f"[{p.get('source', 'shell')}] {p.get('level', 'info')}: {p.get('message', '')}")
            return True
        if method == "notify":
            subprocess.Popen(["notify-send", "-a", "WidgetSystem", "--", str(p.get("title", "")), str(p.get("body", ""))])
            return True
        if method == "stats":
            return self.sys.stats()
        if method == "apps":
            return desktop.apps()
        if method == "desktopItems":
            return desktop.desktop_items()
        if method == "host.pointer":
            if self.host:
                self.host.set_pointer_tracking(bool(p.get("on")))
            return bool(self.host)
        if method == "host.focus":
            if self.host:
                self.host.focus()
            return bool(self.host)
        if method == "open":
            subprocess.Popen(["xdg-open", _open_target(str(p["url"]))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if method == "run":
            self._require_perm(p, "shell")
            r = subprocess.run(p["cmd"], shell=True, capture_output=True, text=True, timeout=p.get("timeout", 15))
            return {"code": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
        if method == "fetch":
            self._require_perm(p, "network")
            body = p.get("body")
            req = urllib.request.Request(p["url"], method=p.get("method", "GET"), headers=p.get("headers") or {},
                                         data=body.encode() if isinstance(body, str) else None)
            req.add_header("User-Agent", req.get_header("User-agent") or "WidgetSystem/1")
            try:
                with urllib.request.urlopen(req, timeout=p.get("timeout", 20)) as r:
                    return {"status": r.status, "headers": dict(r.headers), "text": r.read().decode("utf-8", "replace")}
            except urllib.error.HTTPError as e:
                return {"status": e.code, "headers": dict(e.headers), "text": e.read().decode("utf-8", "replace")}
        if method == "host.inputRegion":
            if self.host:
                self.host.set_input_region(p.get("rects", []), p.get("full", False))
            return True
        if method == "host.devtools":
            if self.host:
                self.host.show_devtools()
            return bool(self.host)
        if method.startswith("nav."):  # Navigator: widget index, install/update/remove (navigator.py)
            return navigator.handle(self, method[4:], p)
        if method.startswith("ctl."):
            return self.ctl(method[4:], p)
        raise KeyError(f"unknown method {method}")

    def ctl(self, cmd, p):
        """Commands from widgetctl (or any script): forwarded to the shell as 'command' events."""
        if cmd == "list":
            return {"widgets": [{k: m[k] for k in ("id", "name", "description", "_dir")} for m in self.registry.public()],
                    "instances": (self.layout_cache or {}).get("instances", []),
                    "errors": self.registry.errors}
        if cmd == "path.add":
            path = str(Path(p["path"]).expanduser().resolve())
            paths = self.store.config.setdefault("widgetPaths", [])
            if path not in paths:
                paths.append(path)
                self.store.save_config()
            self.registry.scan()
            self.bus.emit("widgets", self.registry.public())
            return {"widgetPaths": paths, "found": [m["id"] for m in self.registry.public()]}
        if cmd == "path.remove":
            path = str(Path(p["path"]).expanduser().resolve())
            paths = self.store.config.setdefault("widgetPaths", [])
            if path in paths:
                paths.remove(path)
                self.store.save_config()
            return {"widgetPaths": paths}
        if cmd == "theme":
            return self.set_theme(p["id"])
        if cmd == "snapshot":
            if not self.host:
                raise RuntimeError("snapshot needs the desktop host (not --headless)")
            return self.host.snapshot(str(Path(p.get("path") or "/tmp/widgetsystem-snapshot.png").expanduser().resolve()))
        if cmd == "eval":
            if not self.host:
                raise RuntimeError("eval needs the desktop host (not --headless)")
            return self.host.eval_js(p["js"])
        if cmd == "devtools":
            return self.api("host.devtools", p)
        if cmd == "quit":
            if self.host:
                self.host.quit()
            else:
                threading.Timer(0.2, lambda: (remove_runtime_file(), os._exit(0))).start()   # os._exit skips atexit
            return True
        if cmd.startswith("nav."):  # widgetctl browse/install/update/uninstall (navigator.py)
            return navigator.handle(self, cmd[4:], p)
        # "navigator" (open the panel) falls through to the shell like the other UI commands.
        if cmd == "add" and not self.registry.get(p.get("widget", "").split(":")[0]):
            raise KeyError(f"no widget with id {p.get('widget')!r}; see `widgetctl list`")
        if not self.bus.clients:
            raise RuntimeError("no shell connected")
        self.bus.emit("command", {"cmd": cmd, **p})
        return True


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "WidgetSystem/1"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            if app.debug:
                app.log("[http] " + fmt % args)

        def _send(self, code, body: bytes, ctype="application/json", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _file(self, base: Path, rel: str):
            base = base.resolve()
            target = (base / rel).resolve()
            if not target.is_relative_to(base) or not target.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = MIME.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/json", "image/svg+xml"):
                ctype += "; charset=utf-8"
            self._send(200, target.read_bytes(), ctype)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            url = urlparse(self.path)
            path = unquote(url.path)
            if path in ("/", "/index.html"):
                return self._file(config.SHELL_DIR, "index.html")
            if path.startswith("/shell/"):
                return self._file(config.SHELL_DIR, path[len("/shell/"):])
            if path.startswith("/themes/"):
                return self._file(config.THEMES_DIR, path[len("/themes/"):])
            if path.startswith("/w/"):
                # /w/<widget-id>/<version>/<file>; the version segment busts caches on hot reload
                parts = path.split("/", 4)
                m = app.registry.get(parts[2]) if len(parts) == 5 else None
                if not m:
                    return self._send(404, b"no such widget", "text/plain")
                return self._file(Path(m["_dir"]), parts[4])
            if path == "/icon":
                q = parse_qs(url.query)
                f = desktop.ICONS.lookup(q.get("name", [""])[0], int(q.get("size", ["64"])[0]))
                if not f:
                    return self._send(404, b"no icon", "text/plain")
                return self._file(Path(f).parent, Path(f).name)
            if path == "/wallpaper":
                wp = app.theme.get("wallpaper")
                if not wp:
                    return self._send(404, b"no wallpaper", "text/plain")
                return self._file(Path(wp).parent, Path(wp).name)
            if path == "/events":
                if parse_qs(url.query).get("token", [""])[0] != app.token:
                    return self._send(403, b"bad token", "text/plain")
                return self._events()
            self._send(404, b"not found", "text/plain")

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            q = app.bus.subscribe()
            try:
                self.wfile.write(b"retry: 1000\n\n")
                self.wfile.flush()
                while True:
                    try:
                        ev = q.get(timeout=15)
                        self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                app.bus.unsubscribe(q)

        def do_POST(self):
            path = urlparse(self.path).path
            if not path.startswith("/api/"):
                return self._send(404, b"{}")
            if self.headers.get("X-WS-Token") != app.token:
                return self._send(403, json.dumps({"ok": False, "error": "bad token"}).encode())
            length = int(self.headers.get("Content-Length") or 0)
            try:
                params = json.loads(self.rfile.read(length) or b"{}")
                result = app.api(path[5:], params)
                body = {"ok": True, "result": result}
            except Exception as e:  # noqa: BLE001 - errors are returned to the caller
                body = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                if not path.startswith("/api/log"):
                    app.log(f"[api] {path[5:]} failed: {body['error']}")
            self._send(200, json.dumps(body, ensure_ascii=False).encode())

    return Handler


def remove_runtime_file():
    """On a clean quit: remove the runtime file, but only if it still names this process, so a second instance's
    file is never deleted (WS-32). A crash may leave it; widgetctl and run.sh check that the instance answers."""
    try:
        if json.loads(config.RUNTIME_FILE.read_text()).get("pid") == os.getpid():
            config.RUNTIME_FILE.unlink()
    except (OSError, ValueError, AttributeError):
        pass


def serve(app: App):
    httpd = ThreadingHTTPServer(("127.0.0.1", app.port), make_handler(app))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    threading.Thread(target=app.watch_loop, daemon=True, name="watch").start()
    config.RUNTIME_FILE.write_text(json.dumps({"port": app.port, "token": app.token, "pid": os.getpid(), "log": str(config.LOG_FILE)}))
    os.chmod(config.RUNTIME_FILE, 0o600)
    atexit.register(remove_runtime_file)
    app.log(f"WidgetSystem serving on http://127.0.0.1:{app.port}/?token={app.token}")
    return httpd
