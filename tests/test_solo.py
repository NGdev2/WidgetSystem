#!/usr/bin/env python3
"""WS-30 regression test: `python3 -m widgetsystem --solo DIR --port N` starts (setup_solo used to be skipped when
a port was given). Runs headless with a throw-away HOME and XDG dirs, on a free port, then stops it.

    python3 tests/test_solo.py
"""
import json
import os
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


class SoloWithPort(unittest.TestCase):
    def test_solo_with_explicit_port(self):
        with tempfile.TemporaryDirectory(prefix="ws-test-solo-") as tmp:
            tmp = Path(tmp)
            wdir = tmp / "qa-solo"
            wdir.mkdir()
            (wdir / "widget.json").write_text(json.dumps({"id": "qa-solo", "name": "QA solo"}))
            (wdir / "main.js").write_text("export function mount() {}\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "WIDGETSYSTEM_"))}
            env.update(HOME=str(tmp / "home"), XDG_RUNTIME_DIR=str(tmp / "run"))
            (tmp / "home").mkdir()
            (tmp / "run").mkdir(mode=0o700)
            port = free_port()
            proc = subprocess.Popen([sys.executable, "-m", "widgetsystem", "--solo", str(wdir), "--port", str(port), "--headless"],
                                    cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                runtime = tmp / "run" / "solo-qa-solo.json"
                for _ in range(50):
                    if runtime.exists() or proc.poll() is not None:
                        break
                    time.sleep(0.1)
                self.assertIsNone(proc.poll(), f"exited early: {proc.stdout.read() if proc.poll() is not None else ''}")
                info = json.loads(runtime.read_text())
                self.assertEqual(info["port"], port)                       # the explicit port wins
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/ctl.list", data=b"{}", headers={"X-WS-Token": info["token"]})
                r = json.loads(urllib.request.urlopen(req, timeout=5).read())
                self.assertEqual([w["id"] for w in r["result"]["widgets"]], ["qa-solo"])   # solo: only its widget
                cfg = json.loads((tmp / "home/.config/widgetsystem-solo/qa-solo/widgetsystem/config.json").read_text())
                self.assertTrue(cfg["solo"])
                self.assertEqual(cfg["port"], port)
            finally:
                proc.terminate()
                proc.wait(5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
