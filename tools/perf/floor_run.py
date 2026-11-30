#!/usr/bin/env python3
"""Floor experiments with the standalone probe window (tools/perf/floor/probe.py).

  floor_run.py [VARIANT...] [--cycles 12] [--phase 5] [--out perf/results/floor]
  floor_run.py --list

Every variant shows the same tiny change (a 20x20 box flipping colour, 60/s unless stated) in a window
set up like the desktop host, and differs in one host-level property: window size, WebKit's
hardware-acceleration policy, or the GDK backend. Phase A = changing, phase B = still, interleaved
(ABBA); the A-B difference of Xwayland + gnome-shell + GPU is the cost of those changes. Run the
in-host floor scenarios (perf_run.py run floor-...) for area and rate scaling inside the real shell.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_run as PR  # noqa: E402

VARIANTS = {   # every variant: a 20x20 box flipping colour 60 times a second unless stated
    "x11-full": dict(desc="XWayland, full-screen window (as the host), accel ALWAYS", args=["--size", "full"]),
    "x11-full-never": dict(desc="XWayland, full-screen, accel NEVER", args=["--size", "full", "--accel", "never"]),
    "x11-full-ondemand": dict(desc="XWayland, full-screen, accel ON_DEMAND", args=["--size", "full", "--accel", "ondemand"]),
    "x11-half": dict(desc="XWayland, 960x540 window (a smaller window)", args=["--size", "960x540"]),
    "x11-small": dict(desc="XWayland, 200x200 window (a separate small creature window)", args=["--size", "200x200"]),
    "x11-small-move": dict(desc="XWayland, 200x200 window that moves 2 px per change (creature window following its creature)",
                           args=["--size", "200x200", "--move-window"]),
    "wayland-full": dict(desc="native Wayland, full-screen window (layering does not work)", args=["--size", "full"],
                         env={"GDK_BACKEND": "wayland"}),
    "wayland-small": dict(desc="native Wayland, 200x200 window", args=["--size", "200x200"], env={"GDK_BACKEND": "wayland"}),
    "x11-full-nodmabuf": dict(desc="XWayland, full-screen, WEBKIT_DISABLE_DMABUF_RENDERER=1", args=["--size", "full"],
                              env={"WEBKIT_DISABLE_DMABUF_RENDERER": "1"}),
    "x11-full-nocomp": dict(desc="XWayland, full-screen, WEBKIT_DISABLE_COMPOSITING_MODE=1", args=["--size", "full"],
                            env={"WEBKIT_DISABLE_COMPOSITING_MODE": "1"}),
    "x11-full-box800": dict(desc="XWayland, full-screen, 800x800 box (area scaling)", args=["--size", "full", "--px", "800"]),
    "x11-full-canvas": dict(desc="XWayland, full-screen, full-window canvas cleared + 20x20 drawn (DeskSprite's way)",
                            args=["--size", "full", "--mode", "fullcanvas"]),
}


class Probe:
    def __init__(self, extra_args, env=None):
        e = dict(os.environ)
        self.frames = Path(tempfile.mkdtemp(prefix="ws-probe-")) / "frames.json"
        e["WIDGETSYSTEM_PERF_FRAMES"] = str(self.frames)
        if env:
            e.update(env)
        if e.get("GDK_BACKEND") == "wayland" and not e.get("WAYLAND_DISPLAY", "/").startswith("/"):
            e["WAYLAND_DISPLAY"] = f"{os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')}/{e['WAYLAND_DISPLAY']}"
        self.proc = subprocess.Popen([sys.executable, str(HERE / "floor" / "probe.py"), *extra_args], env=e, text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        self.ready = self.proc.stdout.readline().strip()
        if not self.ready.startswith("ready"):
            raise RuntimeError(f"probe did not start: {self.ready!r}")

    def cmd(self, c):
        self.proc.stdin.write(c + "\n")
        self.proc.stdin.flush()
        return self.proc.stdout.readline().strip()

    def set_phase(self, kind):
        self.cmd("on" if kind == "A" else "off")

    def counters(self):
        try:
            host = json.loads(self.frames.read_text())
        except (OSError, ValueError):
            return None
        now = time.monotonic()
        return {"t": now * 1000, "page": {}, "owners": {}, "host": host, "host_t": now}

    def pids(self, table):
        out = {"python": [self.proc.pid]}
        for pid in PR.descendants(table, self.proc.pid):
            comm = table[pid][0]
            out.setdefault({"WebKitWebProces": "web", "WebKitNetworkPr": "net", "WebKitGPUProces": "gpu"}.get(comm, "other"), []).append(pid)
        return out

    def stop(self):
        try:
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            os.killpg(self.proc.pid, signal.SIGKILL)


def run(name, args):
    v = VARIANTS[name]
    pargs = list(v["args"])
    probe = Probe(pargs + ([] if "--px" in pargs else ["--px", "20"]) + ([] if "--fps" in pargs else ["--fps", "60"]), v.get("env"))
    gpu = PR.GpuSampler()
    try:
        print(f"== {name}: {v['desc']} ({probe.ready})", flush=True)
        time.sleep(4)
        phases, others = PR.measure(probe, cycles=args.cycles, phase=args.phase, settle=args.settle, gpu=gpu)
    finally:
        gpu.close()
        probe.stop()
    summ = PR.summarize(phases, {})
    res = {"schema": 1, "kind": "floor-probe", "variant": name, "description": v["desc"], "probe": probe.ready,
           "date": time.strftime("%Y-%m-%dT%H:%M:%S"), "commits": {"WidgetSystem": PR.git_info(PR.REPO)},
           "config": {"cycles": args.cycles, "phase": args.phase, "settle": args.settle, "args": pargs, "env": v.get("env")},
           "machine": PR.machine_info(), "other_instances": [{"pid": o["pid"], "port": o["port"]} for o in others],
           "phases": phases, "summary": summ, "headline": PR.headline(summ)}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{res['date'][:10]}-probe-{name}.json"
    i = 2
    while path.exists():
        path = out / f"{res['date'][:10]}-probe-{name}-{i}.json"
        i += 1
    path.write_text(json.dumps(res, indent=1))
    s = summ["cpu"]
    print(f"   -> {path.name}: paints/s {PR.fmt(summ['page']['host_draw']['A'])}  probe {PR.fmt(s['inst_total']['delta'])}  Xwayland {PR.fmt(s['xwayland']['delta'])}  "
          f"gnome-shell {PR.fmt(s['gnome_shell']['delta'])}  iGPU {PR.fmt(summ['gpu']['intel_busy']['delta'])}  "
          f"bg {PR.fmt(summ['background']['cores'], 2)} cores", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variants", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--cycles", type=int, default=12)
    ap.add_argument("--phase", type=float, default=5)
    ap.add_argument("--settle", type=float, default=1.5)
    ap.add_argument("--out", default=str(PR.RESULTS / "floor"))
    args = ap.parse_args()
    if args.list:
        for k, v in VARIANTS.items():
            print(f"  {k:<20} {v['desc']}")
        return
    for name in args.variants or list(VARIANTS):
        try:
            run(name, args)
        except Exception as e:  # noqa: BLE001
            print(f"!! {name} failed: {e}", flush=True)


if __name__ == "__main__":
    main()
