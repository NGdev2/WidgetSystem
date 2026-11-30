#!/usr/bin/env python3
"""WS-32: a clean quit (`ctl.quit`, SIGTERM) removes `$XDG_RUNTIME_DIR/<instance>.json`, but only while it still names
this process, so another instance's file is never deleted. Runs headless with a throw-away HOME and XDG dirs.

    python3 tests/test_runtime_file.py
"""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class RuntimeFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ws-test-runtime-")
        self.tmp = Path(self._tmp.name)
        for d in ("home", "config", "data", "cache"):
            (self.tmp / d).mkdir()
        (self.tmp / "run").mkdir(mode=0o700)
        self.runtime = self.tmp / "run" / "widgetsystem.json"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "WIDGETSYSTEM_"))}
        self.env.update(HOME=str(self.tmp / "home"), XDG_RUNTIME_DIR=str(self.tmp / "run"),
                        XDG_CONFIG_HOME=str(self.tmp / "config"), XDG_DATA_HOME=str(self.tmp / "data"),
                        XDG_CACHE_HOME=str(self.tmp / "cache"))

    def tearDown(self):
        self._tmp.cleanup()

    def start(self):
        proc = subprocess.Popen([sys.executable, "-m", "widgetsystem", "--headless", "--port", str(free_port())],
                                cwd=REPO, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.wait(5)))
        for _ in range(50):
            if self.runtime.exists() or proc.poll() is not None:
                break
            time.sleep(0.1)
        self.assertIsNone(proc.poll(), "exited early")
        self.assertEqual(json.loads(self.runtime.read_text())["pid"], proc.pid)
        return proc

    def quit(self, proc):
        info = json.loads(self.runtime.read_text())
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ctl.quit", data=b"{}",
                                     headers={"X-WS-Token": info["token"]})
        urllib.request.urlopen(req, timeout=5)
        proc.wait(5)

    def test_quit_removes_it(self):
        self.quit(self.start())
        self.assertFalse(self.runtime.exists())

    def test_sigterm_removes_it(self):
        proc = self.start()
        proc.send_signal(signal.SIGTERM)
        proc.wait(5)
        self.assertFalse(self.runtime.exists())

    def test_another_instances_file_is_kept(self):
        proc = self.start()
        other = json.dumps({"port": 1, "token": "x", "pid": proc.pid + 100000})   # a newer instance took the name
        info = json.loads(self.runtime.read_text())
        self.runtime.write_text(other)
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ctl.quit", data=b"{}",
                                     headers={"X-WS-Token": info["token"]})
        urllib.request.urlopen(req, timeout=5)
        proc.wait(5)
        self.assertEqual(self.runtime.read_text(), other)


if __name__ == "__main__":
    unittest.main(verbosity=2)
