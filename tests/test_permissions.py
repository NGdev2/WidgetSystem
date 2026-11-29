#!/usr/bin/env python3
"""WS-1 regression test: privileged API calls are bound to the calling instance's own manifest.

Starts the HTTP core (no GTK host) on a free port with throw-away XDG dirs, registers two dev widgets,
`hello` (no permissions) and `qa-shell` (`"permissions": ["shell"]`), and checks that `hello` can't run
commands or fetch, whatever `widget` id it puts in the request.

    python3 tests/test_permissions.py        (or: python3 -m unittest discover tests)
"""
import json
import os
import socket
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory(prefix="ws-test-perm-")
for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME"):
    os.environ[var] = str(Path(TMP.name) / var.lower())
    Path(os.environ[var]).mkdir()
os.environ["WIDGETSYSTEM_INSTANCE"] = "ws-test-perm"
sys.path.insert(0, str(REPO))

from widgetsystem import config  # noqa: E402  (reads the XDG dirs above)
from widgetsystem.server import App, serve  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PermissionBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        wdir = Path(TMP.name) / "widgets"
        for wid, perms in (("hello", []), ("qa-shell", ["shell"]), ("qa-net", ["network"])):
            (wdir / wid).mkdir(parents=True)
            (wdir / wid / "widget.json").write_text(json.dumps({"id": wid, "name": wid, "permissions": perms}))
            (wdir / wid / "main.js").write_text("export function mount() {}\n")
        config.ensure_dirs()
        (config.CONFIG_DIR / "config.json").write_text(json.dumps({"widgetPaths": [str(wdir)]}))
        cls.app = App(port=free_port())
        cls.httpd = serve(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        TMP.cleanup()

    def api(self, method, params):
        req = urllib.request.Request(f"http://127.0.0.1:{self.app.port}/api/{method}", data=json.dumps(params).encode(),
                                     headers={"X-WS-Token": self.app.token, "Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=10).read())

    def grant(self, instance, widget):
        r = self.api("instance.grant", {"instance": instance, "widget": widget})
        self.assertTrue(r["ok"], r)
        return r["result"]

    def assertDenied(self, r, perm):
        self.assertFalse(r["ok"], f"expected a PermissionError, got {r}")
        self.assertIn(f"PermissionError: widget needs '{perm}' permission", r["error"])

    def test_widget_without_shell_cannot_run(self):
        cap = self.grant("hello-1", "hello")
        self.assertDenied(self.api("run", {"cmd": "echo own-id", "widget": "hello", "cap": cap}), "shell")

    def test_spoofed_widget_id_is_ignored(self):
        # The WS-1 repro: ctx.host.run(cmd, {widget: 'qa-shell'}) from hello.
        cap = self.grant("hello-2", "hello")
        self.assertDenied(self.api("run", {"cmd": "echo spoofed-ok", "widget": "qa-shell", "cap": cap}), "shell")
        self.assertDenied(self.api("fetch", {"url": "http://127.0.0.1:9/", "widget": "qa-net", "cap": cap}), "network")

    def test_no_capability_no_privileged_call(self):
        # A bare widget id (the old protocol) no longer counts.
        self.assertDenied(self.api("run", {"cmd": "echo bare-id", "widget": "qa-shell"}), "shell")
        self.assertDenied(self.api("run", {"cmd": "echo forged", "widget": "qa-shell", "cap": "forged"}), "shell")

    def test_widget_with_shell_can_run(self):
        cap = self.grant("qa-shell-1", "qa-shell")
        r = self.api("run", {"cmd": "echo own-ok", "cap": cap})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["result"]["stdout"], "own-ok\n")
        # ...but not fetch, which needs "network"
        self.assertDenied(self.api("fetch", {"url": "http://127.0.0.1:9/", "cap": cap}), "network")

    def test_revoked_and_replaced_keys_stop_working(self):
        cap = self.grant("qa-shell-2", "qa-shell")
        self.assertTrue(self.api("instance.revoke", {"cap": cap})["ok"])
        self.assertDenied(self.api("run", {"cmd": "echo revoked", "cap": cap}), "shell")
        old = self.grant("qa-shell-3", "qa-shell")
        new = self.grant("qa-shell-3", "qa-shell")   # a remount re-grants: the old key is retired
        self.assertDenied(self.api("run", {"cmd": "echo stale", "cap": old}), "shell")
        self.assertTrue(self.api("run", {"cmd": "true", "cap": new})["ok"])

    def test_late_grant_from_an_earlier_mount_is_refused(self):
        # Requests can be handled out of order: mount 2's grant lands before mount 1's.
        new = self.api("instance.grant", {"instance": "qa-shell-4", "widget": "qa-shell", "mount": 2})["result"]
        late = self.api("instance.grant", {"instance": "qa-shell-4", "widget": "qa-shell", "mount": 1})
        self.assertFalse(late["ok"])
        self.assertIn("stale grant", late["error"])
        self.assertTrue(self.api("run", {"cmd": "true", "cap": new})["ok"])   # the newer key still works
        newer = self.api("instance.grant", {"instance": "qa-shell-4", "widget": "qa-shell", "mount": 3})["result"]
        self.assertDenied(self.api("run", {"cmd": "echo old", "cap": new}), "shell")
        self.assertTrue(self.api("run", {"cmd": "true", "cap": newer})["ok"])

    def open_calls(self, url):
        """Call `open` with xdg-open patched out: returns (api result, the argument xdg-open would get or None)."""
        import widgetsystem.server as srv
        seen, real = [], srv.subprocess.Popen
        srv.subprocess.Popen = lambda argv, **kw: seen.append(argv)
        try:
            r = self.api("open", {"url": url})
        finally:
            srv.subprocess.Popen = real
        return r, (seen[0][1] if seen else None)

    def test_open_refuses_files(self):
        # WS-21: xdg-open on a .desktop file, a script or an executable may launch it. Only links and folders.
        base = Path(TMP.name) / "open"
        base.mkdir(exist_ok=True)
        desktop = base / "evil.desktop"
        desktop.write_text("[Desktop Entry]\nType=Application\nExec=true\n")
        (base / "d").write_text("a file named d")            # next to a folder named "d#"
        (base / "d#").mkdir(exist_ok=True)
        (base / "q").write_text("a file named q")            # next to a folder named "q?x"
        (base / "q?x").mkdir(exist_ok=True)
        (base / "link-to-file").symlink_to(desktop)
        refused = [str(desktop), f"file://{desktop}", "/bin/true", "javascript:alert(1)", "-x", "relative/dir",
                   "smb://host/share", "http:/no-host", f"file://{base}/link-to-file",
                   # gio reads '#' and '?' in a file: URI as fragment and query: these name the files d and q
                   f"file://{base}/d#", f"file://{base}/q?x", f"file://{base}/d%23#", f"file://host{base}",
                   "file:///tmp/%00", "mailto:a@example.org?attach=/etc/passwd",
                   "mailto:a@example.org?subject=hi&Attachment=~/.ssh/id_rsa",
                   # review round 4: urlparse strips/drops these, but xdg-open would get the raw string (a local path)
                   f" http://x/../..{desktop}", f"\thttp://x/../..{desktop}", f"ht\ttp://x/../..{desktop}",
                   f"h\nttp://x/../..{desktop}", f"\x0chttp://x{desktop}", "https://example.org/a\x7f",
                   "mailto:a@example.org?subject=hi&body=line1\nattach=/etc/passwd",
                   # a fragment can hide parameters from the filter
                   "mailto:a@example.org?subject=hi#&attach=/etc/passwd", "mailto:a@example.org#?attach=/etc/passwd",
                   # relative file: paths
                   "file:sub", "file:",
                   # review/QA round 5: a decoded newline in a folder path, CR/LF in mailto fields, ';' separators,
                   # a malformed host, and spaces in links (folders may have them, links may not)
                   f"file://{base}/nl%0Ax", f"file://{base}/nl%0ax", "mailto:a@example.org?subject=hi%0d%0aBcc:e@x",
                   "mailto:a@example.org%0Abcc:e@x", "mailto:a@example.org?subject=hi;attach=/etc/passwd",
                   "http://[", "https://[::1", "http://x/a b", "mailto:a@example.org?subject=a b",
                   f"file: http://x/../..{desktop}"]
        (base / "nl\nx").mkdir(exist_ok=True)   # so the %0A cases are refused for the newline, not a missing folder
        for url in refused:
            r, arg = self.open_calls(url)
            self.assertFalse(r["ok"], url)
            self.assertIn("PermissionError: open:", r["error"])
            self.assertIsNone(arg, url)

    def test_open_passes_exactly_the_checked_target(self):
        base = Path(TMP.name) / "open2"
        (base / "d#").mkdir(parents=True, exist_ok=True)
        (base / "d").write_text("a file named d")
        (base / "real").mkdir(exist_ok=True)
        (base / "link-to-dir").symlink_to(base / "real")
        real = lambda p: os.path.realpath(p)   # noqa: E731
        cases = {
            str(base / "d#"): real(base / "d#"),                         # a plain path: '#' is just a character
            f"file://{base}/d%23": real(base / "d#"),                    # percent-encoded '#': the folder, as a path
            f"file://localhost{base}/real": real(base / "real"),
            f"file://LOCALHOST{base}/real": real(base / "real"),
            f"file://{base}/link-to-dir": real(base / "real"),           # symlinks resolve to the folder
            "https://example.org/a?b#c": "https://example.org/a?b#c",    # web links unchanged
            "mailto:a@example.org?subject=hi&body=x": "mailto:a@example.org?subject=hi&body=x",
            # QA round 5: the Navigator sends a dev folder's raw path, and folders often have spaces ("My Widgets")
            str(base / "My Widgets"): real(base / "My Widgets"),
            f"file://{base}/My%20Widgets": real(base / "My Widgets"),
            f"file://{base}/My Widgets": real(base / "My Widgets"),
        }
        (base / "My Widgets").mkdir(exist_ok=True)
        for url, want in cases.items():
            r, arg = self.open_calls(url)
            self.assertTrue(r["ok"], (url, r))
            self.assertEqual(arg, want, url)

    def test_grant_for_unknown_widget_fails(self):
        self.assertFalse(self.api("instance.grant", {"instance": "x-1", "widget": "nope"})["ok"])

    def test_bad_token_rejected(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.app.port}/api/instance.grant",
                                     data=b'{"instance":"h","widget":"qa-shell"}', headers={"X-WS-Token": "wrong"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
