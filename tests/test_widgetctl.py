#!/usr/bin/env python3
"""WS-33: `widgetctl start/stop` and the exported `run.sh` report what happened: "started <id> on port N",
"already running on port N", "failed to start, see <log>" (exit 1), "<id> is not running" (exit 0).
Runs headless with a throw-away HOME and XDG dirs, on free ports, then stops everything.

    python3 tests/test_widgetctl.py
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CTL = REPO / "bin" / "widgetctl"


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
