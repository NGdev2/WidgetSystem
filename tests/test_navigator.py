#!/usr/bin/env python3
"""WS-36: pinned, reviewed Navigator installs.

- the index: `sha` must be a full 40-character commit, otherwise the entry is listed as unpinned and can't be
  installed; `version` is carried along;
- the git commands an install runs (one commit, detached, hooks off, no submodules);
- "update available" = the index pins another commit than the installed one (no network);
- update refuses a checkout the user changed (edited files, local commits) and leaves it as it was;
- offline end to end: install and update against a local upstream repository that stands in for GitHub
  (git's url.<base>.insteadOf), so update is seen to move to the pinned commit, not to the branch head.

Throw-away XDG dirs and git config; no network, no GTK.

    python3 tests/test_navigator.py        (or: python3 -m unittest discover -s tests)
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory(prefix="ws-test-nav-")
for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME"):
    os.environ[var] = str(Path(TMP.name) / var.lower())
    Path(os.environ[var]).mkdir()
for var in ("WIDGETSYSTEM_CONFIG_DIR", "WIDGETSYSTEM_DATA_DIR", "WIDGETSYSTEM_CACHE_DIR", "WIDGETSYSTEM_INDEX_URL"):
    os.environ.pop(var, None)
os.environ["WIDGETSYSTEM_INSTANCE"] = "ws-test-nav"
# git: no user or system config, a fixed identity, and https://github.com/qa/* served from local folders
GITCONFIG = Path(TMP.name) / "gitconfig"
GITCONFIG.write_text("")
os.environ.update(GIT_CONFIG_GLOBAL=str(GITCONFIG), GIT_CONFIG_NOSYSTEM="1",
                  GIT_AUTHOR_NAME="QA", GIT_AUTHOR_EMAIL="qa@example.invalid",
                  GIT_COMMITTER_NAME="QA", GIT_COMMITTER_EMAIL="qa@example.invalid")
sys.path.insert(0, str(REPO))

from widgetsystem import config, navigator as nav  # noqa: E402  (reads the dirs above)
from widgetsystem.server import App  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40


def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


def entry(**kw):
    e = {"id": "qa-widget", "name": "QA", "repo": "https://github.com/qa/qa-widget", "sha": SHA_A, "version": "1.0.0"}
    e.update(kw)
    return e


class IndexParsing(unittest.TestCase):
    def test_sha_must_be_a_full_lowercase_commit(self):
        good = nav._parse_index({"widgets": [entry()]})[0]
        self.assertEqual((good["sha"], good["indexVersion"]), (SHA_A, "1.0.0"))
        for bad in (None, "", "abc1234", SHA_A[:39], SHA_A + "a", "A" * 40, "g" * 40, 123, ["x"]):
            e = nav._parse_index({"widgets": [entry(sha=bad)]})
            self.assertEqual(len(e), 1, bad)                # still listed...
            self.assertIsNone(e[0]["sha"], bad)             # ...but unpinned

    def test_local_index_is_pinned(self):
        entries = nav._parse_index(json.loads((REPO / "registry/index.json").read_text()))
        self.assertTrue(entries)
        for e in entries:
            self.assertTrue(e["private"] or (e["sha"] and e["indexVersion"]), e["id"])

    def test_offline_fallback_is_the_pinned_local_index(self):
        with mock.patch.multiple(nav, INDEX_URL="http://127.0.0.1:9/index.json", INDEX_OVERRIDE=None,
                                 CACHE_FILE=Path(TMP.name) / "no-cache.json", _last_fail=0.0):
            entries, meta = nav.load_index(refresh=True)
        self.assertEqual(meta["source"], "local")
        self.assertTrue(all(e["sha"] for e in entries if not e["private"]))

    def test_trailing_newline_is_not_a_valid_id_sha_or_repo(self):
        self.assertEqual(nav._parse_index({"widgets": [entry(id="qa-widget\n")]}), [])
        self.assertIsNone(nav._parse_index({"widgets": [entry(sha=SHA_A + "\n")]})[0]["sha"])
        self.assertIsNone(nav._parse_index({"widgets": [entry(repo="https://github.com/qa/qa-widget\n")]})[0]["sha"])
        self.assertFalse(nav.REPO_RE.fullmatch("https://github.com/qa/qa-widget\n"))
        self.assertFalse(nav.ID_RE.fullmatch("a\n"))

    def test_malformed_repo_is_unpinned_not_reviewed(self):
        for repo in ("", "http://github.com/a/b", "https://evil.example/a/b", "git@github.com:a/b"):
            self.assertIsNone(nav._parse_index({"widgets": [entry(repo=repo)]})[0]["sha"], repo)

    def test_index_url_scheme_is_https_or_file(self):
        for ok in ("https://example.com/i.json", "file:///x/i.json", "HTTPS://example.com/i.json"):
            nav._check_scheme(ok)
        for bad in ("http://example.com/i.json", "ftp://example.com/i.json", "data:text/plain,{}", "/tmp/i.json", ""):
            with self.assertRaises(ValueError, msg=bad):
                nav._check_scheme(bad)
        with mock.patch.multiple(nav, INDEX_OVERRIDE="http://127.0.0.1:9/i.json"):
            entries, meta = nav.load_index()
        self.assertEqual((entries, meta["source"]), ([], "none"))
        self.assertIn("https:// and file://", meta["error"])

    def test_git_runs_without_user_or_system_config(self):
        cfg = Path(TMP.name) / "global-with-filter"
        cfg.write_text("[ws]\n\tprobe = user-config\n")
        with mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(cfg)):
            self.assertEqual(subprocess.run(["git", "config", "--get", "ws.probe"], capture_output=True, text=True).stdout.strip(), "user-config")
            self.assertEqual(nav._git(["config", "--get", "ws.probe"], 5).stdout.strip(), "")     # isolated
        with mock.patch.object(nav.subprocess, "run") as run:
            nav._git(["status"], 5)
        env = run.call_args.kwargs["env"]
        self.assertEqual((env["GIT_CONFIG_GLOBAL"], env["GIT_CONFIG_NOSYSTEM"]), (os.devnull, "1"))

    def test_stale_cache_without_pins_loses_to_the_pinned_local_index(self):
        raw = json.loads((REPO / "registry/index.json").read_text())
        stale = {"widgets": [{k: v for k, v in w.items() if k not in ("sha", "version")} for w in raw["widgets"]]}
        cache = Path(TMP.name) / "stale-cache.json"
        cache.write_text(json.dumps({"fetchedAt": 1.0, "index": stale}))
        def load(index):
            cache.write_text(json.dumps({"fetchedAt": 1.0, "index": index}))
            with mock.patch.multiple(nav, INDEX_URL="http://127.0.0.1:9/index.json", INDEX_OVERRIDE=None,
                                     CACHE_FILE=cache, _last_fail=0.0):
                return nav.load_index(refresh=True)
        entries, meta = load(stale)
        self.assertEqual(meta["source"], "local")
        self.assertTrue(all(e["sha"] for e in entries if not e["private"]))
        entries, meta = load(raw)                     # a pinned cache is as good as the local copy: the cache stays
        self.assertEqual(meta["source"], "cache")

    def test_install_commands(self):
        cmds = nav.install_commands("https://github.com/qa/qa-widget", SHA_A, "/x/.installing")
        self.assertEqual(cmds, [
            ["init", "-q", "/x/.installing"],
            ["-C", "/x/.installing", "remote", "add", "origin", "https://github.com/qa/qa-widget"],
            ["-C", "/x/.installing", "fetch", "--depth", "1", "--no-tags", "origin", SHA_A],
            ["-c", "core.hooksPath=/dev/null", "-c", "advice.detachedHead=false", "-C", "/x/.installing",
             "checkout", "-q", "--detach", SHA_A],
        ])
        flat = " ".join(" ".join(c) for c in cmds)
        self.assertNotIn("submodule", flat)
        self.assertNotIn("clone", flat)


class WithApp(unittest.TestCase):
    """A real App (no HTTP, no GTK) on the throw-away dirs; the index is whatever the test puts in self.index."""

    @classmethod
    def setUpClass(cls):
        config.ensure_dirs()
        cls.app = App(port=1)
        cls.app.log = lambda msg: None

    def setUp(self):
        self.index = [entry()]
        p = mock.patch.object(nav, "load_index", lambda refresh=False: (nav._parse_index({"widgets": self.index}), {"source": "local"}))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.cleanup_installs)

    def cleanup_installs(self):
        import shutil
        for d in Path(config.USER_WIDGETS).iterdir():
            shutil.rmtree(d, ignore_errors=True)
        self.app.registry.scan()

    def fake_install(self, sha_on_disk, pin_sha=None):
        """A git checkout in the user widgets folder, as an install would leave it."""
        top = Path(config.USER_WIDGETS) / "qa-widget"
        top.mkdir(parents=True)
        (top / "widget.json").write_text(json.dumps({"id": "qa-widget", "name": "QA"}))
        (top / "main.js").write_text("export function mount() {}\n")
        git("init", "-q", str(top))
        git("-C", str(top), "add", ".")
        git("-C", str(top), "commit", "-qm", "c1")
        git("-C", str(top), "remote", "add", "origin", "https://github.com/qa/qa-widget")
        head = git("-C", str(top), "rev-parse", "HEAD")
        nav._write_pin(top, "https://github.com/qa/qa-widget", pin_sha or (head if sha_on_disk == "head" else sha_on_disk), "1.0.0")
        self.app.registry.scan()
        return top, head

    def item(self):
        return next(i for i in nav.op_index(self.app, {"checkUpdates": True})["widgets"] if i["id"] == "qa-widget")


class Updates(WithApp):
    def test_update_available_is_a_sha_comparison(self):
        top, head = self.fake_install("head")
        self.index = [entry(sha=head)]
        i = self.item()
        self.assertEqual((i["installedSha"], i["pinned"], i["updateAvailable"]), (head, True, False))
        self.index = [entry(sha=SHA_B, version="1.1.0")]
        i = self.item()
        self.assertTrue(i["updateAvailable"])
        self.assertEqual((i["sha"], i["indexVersion"]), (SHA_B, "1.1.0"))

    def test_unpinned_entry_is_not_installable_or_updatable(self):
        self.index = [entry(sha=None)]
        with self.assertRaisesRegex(nav.NavError, "no reviewed commit"):
            nav.op_install(self.app, {"id": "qa-widget"})
        self.fake_install("head")
        with self.assertRaisesRegex(nav.NavError, "no reviewed commit"):
            nav.op_update(self.app, {"id": "qa-widget"})

    def test_reviewed_label_needs_head_on_the_pin(self):
        top, head = self.fake_install("head")
        self.index = [entry(sha=head)]
        it = self.item()
        self.assertTrue(it["pinned"] and not it["changedSincePin"])
        git("-C", str(top), "commit", "--allow-empty", "-qm", "local")
        it = self.item()
        self.assertFalse(it["pinned"])
        self.assertTrue(it["changedSincePin"])

    def test_update_refuses_edited_files(self):
        top, head = self.fake_install("head")
        (top / "main.js").write_text("// my edit\n")
        (top / "notes.txt").write_text("mine")
        self.index = [entry(sha=SHA_B)]
        with mock.patch.object(nav, "_git", wraps=nav._git) as g:
            with self.assertRaisesRegex(nav.NavError, r"you changed files .*main\.js.*Not updated"):
                nav.op_update(self.app, {"id": "qa-widget"})
            self.assertFalse([c for c in g.call_args_list if "fetch" in c.args[0] or "checkout" in c.args[0]])
        self.assertEqual((top / "main.js").read_text(), "// my edit\n")
        self.assertEqual(git("-C", str(top), "rev-parse", "HEAD"), head)

    def test_update_refuses_local_commits(self):
        top, head = self.fake_install("head")
        (top / "main.js").write_text("// committed edit\n")
        git("-C", str(top), "commit", "-qam", "mine")
        self.index = [entry(sha=SHA_B)]
        with self.assertRaisesRegex(nav.NavError, "local commits"):
            nav.op_update(self.app, {"id": "qa-widget"})
        self.assertEqual((top / "main.js").read_text(), "// committed edit\n")

    def test_update_refuses_another_repository(self):
        self.fake_install("head")
        self.index = [entry(sha=SHA_B, repo="https://github.com/someone/else")]
        with self.assertRaisesRegex(nav.NavError, "now points to"):
            nav.op_update(self.app, {"id": "qa-widget"})


class OfflineEndToEnd(WithApp):
    """install + update through real git, with https://github.com/qa/qa-widget served from a local repository."""

    def setUp(self):
        super().setUp()
        self.up = Path(tempfile.mkdtemp(prefix="up-", dir=TMP.name))
        git("init", "-q", "-b", "main", str(self.up))
        self.shas = []
        for n in (1, 2, 3):
            (self.up / "widget.json").write_text(json.dumps({"id": "qa-widget", "name": "QA", "version": f"1.{n}.0"}))
            (self.up / "main.js").write_text(f"export function mount() {{}} // v{n}\n")
            git("-C", str(self.up), "add", ".")
            git("-C", str(self.up), "commit", "-qm", f"v{n}")
            self.shas.append(git("-C", str(self.up), "rev-parse", "HEAD"))
        GITCONFIG.write_text(f'[url "file://{self.up}"]\n\tinsteadOf = https://github.com/qa/qa-widget\n'
                             '[protocol "file"]\n\tallow = always\n'
                             '[uploadpack]\n\tallowAnySHA1InWant = true\n')
        self.addCleanup(GITCONFIG.write_text, "")
        p = mock.patch.dict(nav.GIT_ENV, GIT_CONFIG_GLOBAL=str(GITCONFIG))    # the test's url rewrite stands in for GitHub
        p.start()
        self.addCleanup(p.stop)

    def test_install_then_update_to_the_pinned_commit_not_head(self):
        c1, c2, c3 = self.shas
        self.index = [entry(sha=c1, version="1.1.0")]
        r = nav.op_install(self.app, {"id": "qa-widget"})
        top = Path(config.USER_WIDGETS) / "qa-widget"
        self.assertEqual(git("-C", str(top), "rev-parse", "HEAD"), c1)
        self.assertEqual((r["installedSha"], r["installedVersion"], r["pinned"]), (c1, "1.1.0", True))
        self.assertEqual(nav.read_pin(top)["sha"], c1)
        self.assertFalse(list(Path(config.USER_WIDGETS).glob(".installing-*")))
        self.assertEqual(git("-C", str(top), "status", "--porcelain"), "")      # the pin is not in the tree

        self.index = [entry(sha=c2, version="1.2.0")]                         # a newer index; upstream head is c3
        self.assertTrue(self.item()["updateAvailable"])
        r = nav.op_update(self.app, {"id": "qa-widget"})
        self.assertEqual((r["updated"], r["to"], r["version"]), (True, c2[:7], "1.2.0"))
        self.assertEqual(git("-C", str(top), "rev-parse", "HEAD"), c2)
        self.assertNotEqual(c2, c3)
        self.assertIn("// v2", (top / "main.js").read_text())
        self.assertFalse(self.item()["updateAvailable"])
        self.assertFalse(nav.op_update(self.app, {"id": "qa-widget"})["updated"])   # already there

    def test_install_from_before_pinning_updates_to_the_pin(self):
        c1, c2, c3 = self.shas
        top = Path(config.USER_WIDGETS) / "qa-widget"
        git("clone", "-q", "--depth", "1", "https://github.com/qa/qa-widget", str(top))     # the old way: branch head
        git("-C", str(top), "remote", "set-url", "origin", "https://github.com/qa/qa-widget")
        self.app.registry.scan()
        self.index = [entry(sha=c2, version="1.2.0")]
        i = self.item()
        self.assertEqual((i["installedSha"], i["pinned"], i["updateAvailable"]), (c3, False, True))
        self.assertTrue(nav.op_update(self.app, {"id": "qa-widget"})["updated"])
        self.assertEqual(git("-C", str(top), "rev-parse", "HEAD"), c2)
        self.assertEqual(nav.read_pin(top)["sha"], c2)
        self.assertTrue(self.item()["pinned"])

    def test_install_refuses_a_sha_that_isnt_there(self):
        self.index = [entry(sha="c" * 40)]
        with self.assertRaisesRegex(nav.NavError, "fetching the reviewed commit failed"):
            nav.op_install(self.app, {"id": "qa-widget"})
        self.assertFalse(list(Path(config.USER_WIDGETS).iterdir()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
