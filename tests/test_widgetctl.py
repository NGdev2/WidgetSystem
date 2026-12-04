#!/usr/bin/env python3
"""WS-33/35: `widgetctl start/stop` and the exported `run.sh` report what happened: "started <id> on port N",
"already running on port N", "failed to start, see <log>" (exit 1), "<id> is not running" (exit 0).
WS-37: `widgetctl new` writes a starter widget that the runtime's manifest loader accepts.
Runs headless with a throw-away HOME and XDG dirs, on free ports, then stops everything.

    python3 tests/test_widgetctl.py
"""
import importlib.machinery
import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CTL = REPO / "bin" / "widgetctl"
sys.path.insert(0, str(REPO))
from widgetsystem.registry import load_manifest  # noqa: E402  (the loader the runtime and the Navigator use)

STARTER_FILES = {"widget.json", "main.js", "style.css", "README.md", "LICENSE", ".gitignore"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Widgetctl(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ws-test-ctl-")
        self.addCleanup(self._tmp.cleanup)      # registered first, so it runs after the tests' "stop" cleanups
        self.tmp = Path(self._tmp.name)
        for d in ("home", "config", "data", "cache"):
            (self.tmp / d).mkdir()
        (self.tmp / "run").mkdir(mode=0o700)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "WIDGETSYSTEM_", "WIDGETCTL_"))}
        self.env.update(HOME=str(self.tmp / "home"), XDG_RUNTIME_DIR=str(self.tmp / "run"),
                        XDG_CONFIG_HOME=str(self.tmp / "config"), XDG_DATA_HOME=str(self.tmp / "data"),
                        XDG_CACHE_HOME=str(self.tmp / "cache"))

    def run_cmd(self, *argv, cwd=None):
        r = subprocess.run(list(argv), cwd=cwd, env=self.env, capture_output=True, text=True, timeout=30)
        return r.returncode, (r.stdout + r.stderr).strip()

    def ctl(self, *args):
        return self.run_cmd(sys.executable, str(CTL), *args)

    def test_start_stop_messages(self):
        port = free_port()
        self.addCleanup(self.ctl, "stop")
        code, out = self.ctl("start", "--headless", "--port", str(port))
        self.assertEqual((code, out), (0, f"started WidgetSystem on port {port} (widgetctl stop to stop it)"))
        code, out = self.ctl("start", "--headless", "--port", str(free_port()))
        self.assertEqual((code, out), (0, f"WidgetSystem is already running on port {port} (widgetctl stop to stop it)"))
        self.assertEqual(self.ctl("stop"), (0, "stopped WidgetSystem"))
        self.assertFalse((self.tmp / "run/widgetsystem.json").exists())
        self.assertEqual(self.ctl("stop"), (0, "WidgetSystem is not running"))
        self.assertEqual(self.ctl("quit"), (0, "WidgetSystem is not running"))

    def test_start_failure_shows_log(self):
        with socket.socket() as busy:                   # a foreign program holds the port
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            port = busy.getsockname()[1]
            code, out = self.ctl("start", "--headless", "--port", str(port))
        log = self.tmp / "data/widgetsystem/widgetsystem.log"
        self.assertEqual(code, 1)
        self.assertIn(f"WidgetSystem failed to start, see {log}", out)
        self.assertIn(f"cannot listen on port {port}", out)     # the log's last lines are shown
        self.assertIn(f"cannot listen on port {port}", log.read_text())

    def test_call_after_crash_says_not_running(self):
        port = free_port()
        self.addCleanup(self.ctl, "stop")
        self.assertEqual(self.ctl("start", "--headless", "--port", str(port))[0], 0)
        os.kill(json.loads((self.tmp / "run/widgetsystem.json").read_text())["pid"], signal.SIGKILL)
        time.sleep(0.3)
        self.assertEqual(self.ctl("list"), (1, "WidgetSystem is not running (widgetctl start)"))    # stale file, WS-35
        self.assertEqual(self.ctl("stop"), (0, "WidgetSystem is not running"))

    def test_unwritable_runtime_file_is_not_a_busy_port(self):
        rt = self.tmp / "run/widgetsystem.json"
        rt.write_text("{}")
        rt.chmod(0o400)
        code, out = self.ctl("start", "--headless", "--port", str(free_port()))
        self.assertEqual(code, 1)
        self.assertIn(f"WidgetSystem cannot write {rt}", out)
        self.assertNotIn("cannot listen", out)

    def test_parallel_starts_run_one_instance(self):
        self.addCleanup(self.ctl, "stop")
        ports = [free_port(), free_port()]
        procs = [subprocess.Popen([sys.executable, str(CTL), "start", "--headless", "--port", str(p)], env=self.env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for p in ports]
        outs = sorted(p.communicate(timeout=30)[0].strip() for p in procs)
        self.assertEqual([p.returncode for p in procs], [0, 0], outs)
        self.assertEqual(sum("already running" in o for o in outs), 1, outs)
        self.assertEqual(sum(o.startswith("started") for o in outs), 1, outs)
        self.assertEqual(self.ctl("stop"), (0, "stopped WidgetSystem"))
        self.assertEqual(self.ctl("stop"), (0, "WidgetSystem is not running"))     # no orphan left to answer

    def test_help_and_quoted_hints(self):
        code, out = self.ctl("start", "--help")
        self.assertEqual(code, 0)
        self.assertIn("usage: widgetsystem", out)
        self.assertNotIn("failed to start", out)
        wdir = self.tmp / "dir with space"
        wdir.mkdir()
        (wdir / "widget.json").write_text(json.dumps({"id": "qa-sp"}))
        self.assertEqual(self.ctl("export-solo", str(wdir))[0], 0)
        run = lambda *a: self.run_cmd("sh", str(wdir / "run.sh"), *a)  # noqa: E731
        self.assertEqual(run("list"), (1, f"qa-sp is not running ('{wdir}/run.sh' start)"))

    def test_helpers(self):
        loader = importlib.machinery.SourceFileLoader("widgetctl", str(CTL))
        ctl = importlib.util.module_from_spec(importlib.util.spec_from_loader("widgetctl", loader))
        loader.exec_module(ctl)
        for bad in (0, -1, None):
            self.assertFalse(ctl.pid_alive(bad))                # 0 would be our own process group
        self.assertTrue(ctl.pid_alive(os.getpid()))
        log = self.tmp / "t.log"
        log.write_text("--- marker\nWidgetSystem serving on http://127.0.0.1:1/?token=s3cr3t_-x\nplain\n")
        out = ctl.tail(log, 0)
        self.assertNotIn("s3cr3t", out)
        self.assertIn("http://127.0.0.1:1/?token=***", out)
        self.assertIn("plain", out)

    def test_exported_run_sh(self):
        wdir = self.tmp / "qa-ctl"
        wdir.mkdir()
        (wdir / "widget.json").write_text(json.dumps({"id": "qa-ctl", "name": "QA ctl"}))
        (wdir / "main.js").write_text("export function mount() {}\n")
        code, out = self.ctl("export-solo", str(wdir))
        self.assertEqual(code, 0, out)
        run = lambda *a: self.run_cmd("sh", "./run.sh", *a, cwd=wdir)  # noqa: E731
        port = free_port()
        self.addCleanup(run, "stop")
        self.assertEqual(run("--port", str(port), "--headless"), (0, f"started qa-ctl on port {port} (./run.sh stop to stop it)"))
        self.assertEqual(run("start", "--headless"), (0, f"qa-ctl is already running on port {port} (./run.sh stop to stop it)"))
        self.assertEqual(json.loads((self.tmp / "run/solo-qa-ctl.json").read_text())["port"], port)
        self.assertEqual(run("stop"), (0, "stopped qa-ctl"))
        self.assertEqual(run("stop"), (0, "qa-ctl is not running"))
        log = self.tmp / "home/.local/share/widgetsystem-solo/qa-ctl/widgetsystem/widgetsystem.log"
        self.assertIn(f"serving on http://127.0.0.1:{port}/", log.read_text())

    def test_new_creates_a_starter_the_loader_accepts(self):
        wdir = self.tmp / "w" / "my-thing"
        code, out = self.ctl("new", "my-thing", str(wdir), "--name", 'My "Thing"')
        self.assertEqual(code, 0, out)
        self.assertEqual({p.name for p in wdir.iterdir()}, STARTER_FILES)
        for step in (f"path add {wdir}", "add my-thing", f"export-solo {wdir}"):
            self.assertIn(step, out)
        m = load_manifest(wdir / "widget.json")
        self.assertEqual((m["id"], m["name"], m["styles"]), ("my-thing", 'My "Thing"', ["style.css"]))
        self.assertTrue((wdir / m["entry"]).is_file())
        for f in STARTER_FILES:
            self.assertNotIn("{{", (wdir / f).read_text(), f)       # every placeholder filled in
        self.assertIn("Your Name", (wdir / "LICENSE").read_text())
        js = (wdir / "main.js").read_text()
        self.assertIn("export function mount(ctx)", js)
        for loop in ("ctx.raf(", "ctx.every(", "requestAnimationFrame", "setInterval"):
            self.assertNotIn(loop, js)                              # paints only on events

    def test_new_default_dir_and_name(self):
        code, out = self.run_cmd(sys.executable, str(CTL), "new", "hello-2", cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertEqual(load_manifest(self.tmp / "hello-2" / "widget.json")["name"], "Hello 2")

    def test_new_rejects_bad_ids_and_non_empty_dirs(self):
        for bad in ("Hello", "-x", "a_b", "a b", "a.b", ""):
            code, out = self.run_cmd(sys.executable, str(CTL), "new", bad, cwd=self.tmp)
            self.assertEqual(code, 1, bad)
            self.assertRegex(out, "invalid widget id|usage")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["cache", "config", "data", "home", "run"])
        full = self.tmp / "full"
        full.mkdir()
        (full / "keep.txt").write_text("mine")
        code, out = self.ctl("new", "ok-id", str(full))
        self.assertEqual(code, 1)
        self.assertIn("not empty", out)
        self.assertEqual([p.name for p in full.iterdir()], ["keep.txt"])
        (self.tmp / "file").write_text("")
        self.assertEqual(self.ctl("new", "ok-id", str(self.tmp / "file"))[0], 1)    # a file, not a folder
        (self.tmp / "empty").mkdir()
        self.assertEqual(self.ctl("new", "ok-id", str(self.tmp / "empty"))[0], 0)   # an empty folder is fine
        self.assertEqual(self.ctl("new", "ok-id", str(self.tmp / "x"), "--name", "two\nlines")[0], 1)
        self.assertFalse((self.tmp / "x").exists())

    def test_new_refuses_unicode_line_breaks_in_the_name(self):
        for sep in ("\u2028", "\u2029", "\x85", "\x0b", "\x7f"):
            code, out = self.ctl("new", "ok-id", str(self.tmp / "x"), "--name", f"a{sep}b")
            self.assertEqual(code, 1, repr(sep))
            self.assertIn("one line", out)
        self.assertFalse((self.tmp / "x").exists())
        self.assertEqual(self.ctl("new", "ok-id", str(self.tmp / "y"), "--name", "Café \u00e9 \u4e2d")[0], 0)

    def test_new_refuses_builtin_ids_and_trailing_newline(self):
        for wid in ("clock", "sysmon", "pet", "fsck"):
            code, out = self.ctl("new", wid, str(self.tmp / "x"))
            self.assertEqual(code, 1, wid)
            self.assertIn("built-in", out)
        self.assertFalse((self.tmp / "x").exists())
        code, out = self.ctl("new", "ok-id\n", str(self.tmp / "x"))
        self.assertEqual(code, 1)
        self.assertIn("invalid widget id", out)
        self.assertFalse((self.tmp / "x").exists())

    def test_path_add_relative_to_the_callers_folder(self):
        self.assertEqual(self.ctl("new", "rel-w", str(self.tmp / "proj" / "rel-w"))[0], 0)
        self.addCleanup(self.ctl, "stop")
        self.assertEqual(self.ctl("start", "--headless", "--port", str(free_port()))[0], 0)
        code, out = self.run_cmd(sys.executable, str(CTL), "path", "add", "rel-w", cwd=self.tmp / "proj")
        self.assertEqual(code, 0, out)
        r = json.loads(out)
        self.assertIn(str((self.tmp / "proj" / "rel-w").resolve()), r["widgetPaths"])
        self.assertIn("rel-w", r["found"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
