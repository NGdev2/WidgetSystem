#!/usr/bin/env python3
"""WidgetSystem performance harness (Python 3 stdlib only). Method and numbers: docs/PERFORMANCE.md.

  perf_run.py list                                   scenarios
  perf_run.py run SCENARIO... --worktree DIR         measure (use `all` for every scenario)
        [--cybertasks DIR] [--desksprite DIR]        widget repos (worktrees) the scenarios need
        [--cycles 18] [--phase 5] [--settle 1.5] [--warmup S] [--port 47891] [--repeat N] [--tag TEXT]
  perf_run.py compare RESULT.json... [--baseline perf/baseline.json]
  perf_run.py baseline RESULT.json... [--out perf/baseline.json]

A run starts an isolated instance (own XDG_CONFIG_HOME / XDG_DATA_HOME / XDG_RUNTIME_DIR, its own port)
from --worktree, loads the shell with ?perf (shell/lib/perf.js counters), applies the scenario, warms
up, then alternates phase A (scenario shown) and phase B (all widgets hidden, `widgetctl toggle`) in an
ABBA order. Shared costs (Xwayland, gnome-shell, GPUs) are reported as the paired A-B difference with a
95% confidence interval; the instance's own processes and the in-page counters are reported for phase A.
Results go to perf/results/<date>-<sha>-<scenario>.json plus a .md summary.
"""
import argparse
import json
import math
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import scenarios as SC  # noqa: E402

CLK = os.sysconf("SC_CLK_TCK")
NCPU = os.cpu_count() or 1
DEFAULT_PORT = 47891
RESULTS = REPO / "perf" / "results"
BASELINE = REPO / "perf" / "baseline.json"
INTEL_GT = Path("/sys/class/drm/card2")       # Alder Lake Iris Xe: Mutter's primary GPU on this laptop
# A run is flagged "busy desktop" when the background (everything except this instance, the compositor
# and the harness) uses more than this many cores on average, or its phases swing by more than BUSY_SWING.
BUSY_CORES = 2.0
BUSY_SWING = 2.0


# ---------------------------------------------------------------- /proc helpers
def short(path):
    """A path for logs and results without home or temp prefixes (they end up in the repo)."""
    s = str(path)
    try:
        return str(Path(s).resolve().relative_to(REPO))
    except ValueError:
        pass
    if "/scratchpad/" in s:
        return "scratchpad/" + s.split("/scratchpad/", 1)[1]
    home = str(Path.home())
    return "~" + s[len(home):] if s.startswith(home) else (Path(s).name if s.startswith("/tmp/") else s)


def proc_table():
    """pid -> (comm, ppid, cpu ticks, starttime) for every process we can read."""
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat", "rb") as f:
                raw = f.read().decode("utf-8", "replace")
        except OSError:
            continue
        lp, rp = raw.find("("), raw.rfind(")")
        comm = raw[lp + 1:rp]
        f = raw[rp + 2:].split()
        out[int(d)] = (comm, int(f[1]), int(f[11]) + int(f[12]), int(f[19]))
    return out


def cmdline(pid):
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
    except OSError:
        return ""


def descendants(table, root):
    kids, todo = [], [root]
    while todo:
        p = todo.pop()
        for pid, row in table.items():
            if row[1] == p:
                kids.append(pid)
                todo.append(pid)
    return kids


def cpu_totals():
    with open("/proc/stat") as f:
        v = [int(x) for x in f.readline().split()[1:]]
    total = sum(v[:8])                  # user nice system idle iowait irq softirq steal (guest is inside user)
    return total, v[3] + v[4]


def read_int(path, default=None):
    try:
        return int(Path(path).read_text().strip())
    except (OSError, ValueError):
        return default


def listening_ports():
    """pid -> port for processes listening on 478xx (other WidgetSystem instances)."""
    out = {}
    try:
        r = subprocess.run(["ss", "-ltnpH"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return out
    for line in r.splitlines():
        m = re.search(r"127\.0\.0\.1:(47\d\d\d)\b.*pid=(\d+)", line)
        if m:
            out[int(m.group(2))] = int(m.group(1))
    return out


def other_instances(mine):
    """Other running WidgetSystem hosts: pid, port, and their child pids."""
    table = proc_table()
    ports = listening_ports()
    out = []
    for pid, row in table.items():
        if pid == mine or row[0] not in ("python3", "python"):
            continue
        cl = cmdline(pid)
        if "-m widgetsystem" not in cl:
            continue
        out.append({"pid": pid, "port": ports.get(pid), "cmd": cl[:120], "children": descendants(table, pid)})
    return out


# ---------------------------------------------------------------- statistics
T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def stats(xs):
    xs = [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not xs:
        return None
    n = len(xs)
    mean = sum(xs) / n
    sd = statistics.stdev(xs) if n > 1 else 0.0
    t = T975[min(n - 2, len(T975) - 1)] if n > 1 else 0.0
    r = lambda v: round(v, 3)  # noqa: E731
    return {"n": n, "mean": r(mean), "sd": r(sd), "ci95": r(t * sd / math.sqrt(n)) if n > 1 else None,
            "median": r(statistics.median(xs)), "min": r(min(xs)), "max": r(max(xs))}


# ---------------------------------------------------------------- GPU sampling
class GpuSampler:
    """Intel: RC6 residency (read at phase edges) + actual frequency sampled every 200 ms.
    NVIDIA: nvidia-smi utilisation and power every 250 ms (its own CPU is accounted separately)."""

    def __init__(self):
        self.freq, self.nv, self.stop = [], [], False
        self.intel = (INTEL_GT / "power/rc6_residency_ms").exists()
        self.nvproc = None
        if shutil.which("nvidia-smi"):
            self.nvproc = subprocess.Popen(
                ["nvidia-smi", "--query-gpu=utilization.gpu,power.draw", "--format=csv,noheader,nounits", "-lms", "250"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            threading.Thread(target=self._nv, daemon=True).start()
        threading.Thread(target=self._intel, daemon=True).start()

    def _nv(self):
        for line in self.nvproc.stdout:
            try:
                u, p = (float(x) for x in line.split(","))
            except ValueError:
                continue
            self.nv.append((time.monotonic(), u, p))
            if self.stop:
                break

    def _intel(self):
        while not self.stop:
            f = read_int(INTEL_GT / "gt_act_freq_mhz")
            if f is not None:
                self.freq.append((time.monotonic(), f))
            time.sleep(0.2)

    def rc6(self):
        return read_int(INTEL_GT / "power/rc6_residency_ms")

    def window(self, t0, t1):
        f = [v for t, v in self.freq if t0 <= t <= t1]
        nv = [(u, p) for t, u, p in self.nv if t0 <= t <= t1]
        return {"intel_freq": sum(f) / len(f) if f else None,
                "nv_util": sum(u for u, _ in nv) / len(nv) if nv else None,
                "nv_power": sum(p for _, p in nv) / len(nv) if nv else None}

    def close(self):
        self.stop = True
        if self.nvproc:
            self.nvproc.terminate()
            try:
                self.nvproc.wait(3)
            except subprocess.TimeoutExpired:
                self.nvproc.kill()


# ---------------------------------------------------------------- the instance under test
PRELUDE = """const WS = window.__wsState;
const inst = (w) => [...WS.instances.values()].find((i) => i.manifest.id === w);
const insts = (w) => [...WS.instances.values()].filter((i) => i.manifest.id === w);
const ds = () => { const i = inst('desksprite'); return i && window.__desksprite && window.__desksprite[i.id]; };
"""


class Instance:
    """An isolated WidgetSystem: own config/data/runtime dirs and port, started from a worktree."""

    def __init__(self, worktree, port, theme, widget_paths, scratch, env_extra=None, keep_dirs=False):
        self.worktree = Path(worktree).resolve()
        self.port = port
        self.base = Path(tempfile.mkdtemp(prefix=f"ws-perf-{port}-", dir=scratch))
        self.keep_dirs = keep_dirs
        cfg = self.base / "config" / "widgetsystem"
        cfg.mkdir(parents=True)
        (self.base / "data").mkdir()
        run = self.base / "run"
        run.mkdir(mode=0o700)
        (cfg / "config.json").write_text(json.dumps({"port": port, "widgetPaths": [str(p) for p in widget_paths],
                                                     "theme": theme, "launcher": True}))
        (cfg / "layout.json").write_text(json.dumps({"version": 1, "instances": []}))
        self.env = dict(os.environ, XDG_CONFIG_HOME=str(self.base / "config"), XDG_DATA_HOME=str(self.base / "data"),
                        XDG_RUNTIME_DIR=str(run), WIDGETSYSTEM_INSTANCE="perf")
        # our XDG_RUNTIME_DIR is private, so a native-Wayland run needs the session socket's absolute path
        sess_rt = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        if os.environ.get("WAYLAND_DISPLAY") and not os.environ["WAYLAND_DISPLAY"].startswith("/"):
            self.env["WAYLAND_DISPLAY"] = f"{sess_rt}/{os.environ['WAYLAND_DISPLAY']}"
        # hosts that support it count their GTK paints into this file (opt-in; ignored by hosts that don't)
        self.frames_file = run / "frames.json"
        self.env["WIDGETSYSTEM_PERF_FRAMES"] = str(self.frames_file)
        self.env.update(env_extra or {})
        self.runtime = run / "perf.json"
        self.proc = None
        self.token = None
        self.log = open(self.base / "host.log", "w")
        self.freeze_b = True

    # -- lifecycle
    def start(self, timeout=40):
        if any(p == self.port for p in listening_ports().values()):
            raise RuntimeError(f"port {self.port} is already in use")
        self.proc = subprocess.Popen([sys.executable, "-m", "widgetsystem", "--port", str(self.port)], cwd=self.worktree,
                                     env=self.env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError(f"instance exited ({self.proc.returncode}); see {short(self.base / 'host.log')}")
            try:
                self.token = json.loads(self.runtime.read_text())["token"]
                if self.eval("!!(window.__wsState && __wsState.widgets.size)") is True:
                    break
            except (OSError, ValueError, RuntimeError):
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("instance did not come up")
        # no first-run tip, then reload with the perf counters on
        self.eval("localStorage.setItem('ws-tip-launcher', '1'); location.replace(location.href.replace(/&perf=1/, '') + '&perf=1'); true")
        self.wait_for("!!(window.__wsPerf && __wsState.widgets.size && document.querySelector('.ws-launcher'))", 30)
        time.sleep(1.5)                     # SSE reconnect

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.api("ctl.quit", timeout=3)
            except Exception:  # noqa: BLE001
                pass
            try:
                self.proc.wait(8)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGTERM)
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    os.killpg(self.proc.pid, signal.SIGKILL)
        self.log.close()
        if not self.keep_dirs:
            shutil.rmtree(self.base, ignore_errors=True)

    # -- control
    def api(self, method, params=None, timeout=15):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/{method}", data=json.dumps(params or {}).encode(),
                                     headers={"X-WS-Token": self.token or "", "Content-Type": "application/json"})
        try:
            res = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
        except OSError as e:
            raise RuntimeError(f"{method}: {e}") from e
        if not res["ok"]:
            raise RuntimeError(f"{method}: {res['error']}")
        return res["result"]

    def eval(self, js):
        out = self.api("ctl.eval", {"js": js})
        return json.loads(out) if isinstance(out, str) else out

    def js(self, body):
        """Run scenario JS with the PRELUDE helpers; `return` a JSON-able value."""
        return self.eval(f"(() => {{ {PRELUDE}\n{body}\n}})()")

    def wait_for(self, expr, timeout=20):
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if self.eval(expr) is True:
                    return True
            except RuntimeError:
                pass
            time.sleep(0.4)
        raise RuntimeError(f"timeout waiting for {expr}")

    def widgetctl(self, *args):
        r = subprocess.run([sys.executable, str(self.worktree / "bin" / "widgetctl"), *args], env=self.env,
                           capture_output=True, text=True, timeout=30)
        if r.returncode:
            raise RuntimeError(f"widgetctl {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
        return r.stdout.strip()

    def pids(self, table):
        if not self.proc:
            return {}
        out = {"python": [self.proc.pid]}
        for pid in descendants(table, self.proc.pid):
            comm = table[pid][0]
            key = {"WebKitWebProces": "web", "WebKitNetworkPr": "net", "WebKitGPUProces": "gpu"}.get(comm, "other")
            out.setdefault(key, []).append(pid)
        return out

    # -- A/B
    def set_phase(self, kind):
        """A: widgets shown. B: widgets hidden (`widgetctl toggle`) and animation frames held, so B is the
        same instance doing nothing visible (a hidden ctx.raf loop would otherwise keep spinning)."""
        want_hidden = kind == "B"
        if not want_hidden:
            self.eval("window.__wsPerf ? __wsPerf.freeze(false) : false")
        if self.eval("__wsState.hidden") != want_hidden:
            self.api("ctl.toggle")
            self.wait_for(f"__wsState.hidden === {str(want_hidden).lower()}", 5)
        if want_hidden and self.freeze_b:
            time.sleep(0.4)               # let the 0.25 s fade-out finish before frames stop
            self.eval("window.__wsPerf ? __wsPerf.freeze(true) : false")

    def counters(self):
        c = self.eval("window.__wsPerf ? __wsPerf.read() : null")
        if c is not None:
            try:
                c["host"] = json.loads(self.frames_file.read_text())
                c["host_t"] = time.monotonic()
            except (OSError, ValueError):
                pass
        return c

    def instances(self):
        return self.js("return [...WS.instances.values()].map((i) => ({ id: i.id, widget: i.manifest.id, variant: i.cfg.variant || null, rect: i.rect() }));")

    def commit(self):
        return git_info(self.worktree)


def git_info(path):
    path = Path(path)
    try:
        sha = subprocess.run(["git", "-C", str(path), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(path), "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True).stdout.strip()
        files = [line[3:] for line in dirty.splitlines()]
        return {"sha": sha or None, "dirty": files}
    except OSError:
        return {"sha": None, "dirty": []}


# ---------------------------------------------------------------- one measurement run
class Snapshot:
    def __init__(self, target, gpu, harness_pid, with_counters=True):
        self.t = time.monotonic()
        self.table = proc_table()
        self.total, self.idle = cpu_totals()
        self.rc6 = gpu.rc6() if gpu else None
        self.counters = target.counters() if with_counters else None


def phase_metrics(a, b, target, gpu, others, harness_pid, nv_pid):
    """CPU (% of one core), GPU and counter rates between snapshots a and b."""
    dt = b.t - a.t
    def ticks(pid):
        ra, rb = a.table.get(pid), b.table.get(pid)
        if not rb:
            return 0
        if not ra or ra[3] != rb[3]:     # new process (or pid reuse): count from its start
            return rb[2]
        return rb[2] - ra[2]
    pct = lambda pids: 100.0 * sum(ticks(p) for p in pids) / CLK / dt  # noqa: E731
    mine = target.pids(b.table)
    cpu = {k: pct(v) for k, v in mine.items()}
    for k in ("python", "web", "net"):
        cpu.setdefault(k, 0.0)
    cpu["inst_total"] = sum(pct(v) for v in mine.values())
    comm_pids = lambda name: [p for p, r in b.table.items() if r[0] == name]  # noqa: E731
    cpu["xwayland"] = pct(comm_pids("Xwayland"))
    cpu["gnome_shell"] = pct(comm_pids("gnome-shell"))
    cpu["compositor"] = cpu["xwayland"] + cpu["gnome_shell"]
    cpu["harness"] = pct([harness_pid])
    cpu["nvidia_smi"] = pct([nv_pid]) if nv_pid else 0.0
    oth = {}
    for o in others:
        oth[str(o["port"] or o["pid"])] = pct([o["pid"], *o["children"]])
    cpu["other_instances"] = oth
    busy = (b.total - a.total) - (b.idle - a.idle)
    cpu["system_busy_cores"] = NCPU * busy / max(1, b.total - a.total)
    accounted = cpu["inst_total"] + cpu["compositor"] + cpu["harness"] + cpu["nvidia_smi"]
    cpu["background_cores"] = max(0.0, cpu["system_busy_cores"] - accounted / 100.0)
    # top background processes (by name)
    skip = {p for v in mine.values() for p in v} | set(comm_pids("Xwayland")) | set(comm_pids("gnome-shell")) | {harness_pid, nv_pid}
    by = {}
    for pid in b.table:
        if pid in skip:
            continue
        t = ticks(pid)
        if t > 0:
            by[b.table[pid][0]] = by.get(b.table[pid][0], 0) + t
    top = sorted(by.items(), key=lambda kv: -kv[1])[:6]
    cpu["top_background"] = [[k, round(100.0 * v / CLK / dt, 1)] for k, v in top]

    g = {}
    if gpu:
        if a.rc6 is not None and b.rc6 is not None:
            g["intel_busy"] = max(0.0, 100.0 * (1 - (b.rc6 - a.rc6) / (dt * 1000)))
        g.update(gpu.window(a.t, b.t))

    ctr = None
    if a.counters and b.counters:
        ca, cb = a.counters, b.counters
        cdt = (cb["t"] - ca["t"]) / 1000
        owners = {}
        for oid, v in cb["owners"].items():
            prev = ca["owners"].get(oid, {})
            owners[oid] = {k: (v[k] - prev.get(k, 0)) / cdt for k in v}
        ctr = {"page": {k: (cb["page"][k] - ca["page"].get(k, 0)) / cdt for k in cb["page"]}, "owners": owners}
        if "host" in ca and "host" in cb:   # GTK paints of the host window (file is refreshed every 250 ms)
            hdt = cb["host_t"] - ca["host_t"]
            ctr["host"] = {k: (cb["host"][k] - ca["host"].get(k, 0)) / hdt for k in cb["host"]}
    return {"dt": round(dt, 2), "cpu": cpu, "gpu": g, "counters": ctr}


def measure(target, *, cycles, phase, settle, gpu, keep=None, check=None, log=lambda *a: print(*a, flush=True), with_counters=True):
    """Interleaved A/B: cycles x (A, B) in ABBA order. keep(kind) runs before each phase settles."""
    harness_pid = os.getpid()
    nv_pid = gpu.nvproc.pid if gpu and gpu.nvproc else None
    mine = target.proc.pid if getattr(target, "proc", None) else None
    others = other_instances(mine)
    phases = []
    for c in range(cycles):
        order = ("A", "B") if c % 2 == 0 else ("B", "A")
        for kind in order:
            target.set_phase(kind)
            if keep:
                keep(kind)
            time.sleep(settle)
            a = Snapshot(target, gpu, harness_pid, with_counters)
            time.sleep(phase)
            b = Snapshot(target, gpu, harness_pid, with_counters)
            m = phase_metrics(a, b, target, gpu, others, harness_pid, nv_pid)
            m.update(kind=kind, cycle=c)
            if check:
                try:
                    m["check"] = check()
                except RuntimeError as e:
                    m["check"] = {"error": str(e)}
            phases.append(m)
            log(f"    cycle {c + 1}/{cycles} {kind}: web {m['cpu']['web']:5.1f}%  py {m['cpu']['python']:4.1f}%  "
                f"Xw {m['cpu']['xwayland']:5.1f}%  gs {m['cpu']['gnome_shell']:5.1f}%  "
                f"iGPU {m['gpu'].get('intel_busy', float('nan')):5.1f}%  bg {m['cpu']['background_cores']:.2f} cores")
    return phases, others


# ---------------------------------------------------------------- summaries
CPU_KEYS = ["web", "python", "net", "inst_total", "xwayland", "gnome_shell", "compositor", "system_busy_cores", "background_cores"]
GPU_KEYS = ["intel_busy", "intel_freq", "nv_util", "nv_power"]


def summarize(phases, inst_map):
    A = [p for p in phases if p["kind"] == "A"]
    B = [p for p in phases if p["kind"] == "B"]
    pairs = {}
    for p in phases:
        pairs.setdefault(p["cycle"], {})[p["kind"]] = p

    def series(sel):
        return {"A": stats([sel(p) for p in A]), "B": stats([sel(p) for p in B]),
                "delta": stats([sel(v["A"]) - sel(v["B"]) for v in pairs.values() if "A" in v and "B" in v
                                and sel(v["A"]) is not None and sel(v["B"]) is not None])}
    out = {"cpu": {k: series(lambda p, k=k: p["cpu"].get(k)) for k in CPU_KEYS},
           "gpu": {k: series(lambda p, k=k: p["gpu"].get(k)) for k in GPU_KEYS}}

    # in-page counters, grouped by widget (instance ids -> widget ids), phase A
    def by_widget(p):
        agg = {}
        for oid, v in ((p.get("counters") or {}).get("owners") or {}).items():
            key = inst_map.get(oid, oid)
            d = agg.setdefault(key, {})
            for k, x in v.items():
                d[k] = d.get(k, 0) + x
        return agg
    keys = set()
    for p in A:
        keys |= set(by_widget(p))
    ctr = {}
    for w in sorted(keys):
        fields = set()
        for p in A:
            fields |= set(by_widget(p).get(w, {}))
        ctr[w] = {f: stats([by_widget(p).get(w, {}).get(f, 0) for p in A]) for f in sorted(fields)}
    page = {}
    for f in ("frames", "rafCallbacks", "pointer"):
        page[f] = {"A": stats([((p.get("counters") or {}).get("page") or {}).get(f) for p in A]),
                   "B": stats([((p.get("counters") or {}).get("page") or {}).get(f) for p in B])}
    tot = lambda p, f: sum(v.get(f, 0) for v in ((p.get("counters") or {}).get("owners") or {}).values())  # noqa: E731
    for f in ("draw",):
        page["host_" + f] = {"A": stats([((p.get("counters") or {}).get("host") or {}).get(f) for p in A]),
                             "B": stats([((p.get("counters") or {}).get("host") or {}).get(f) for p in B])}
    page["mutations"] = {"A": stats([tot(p, "mut") for p in A])}
    page["paints"] = {"A": stats([tot(p, "paints") for p in A])}
    page["paintMpx"] = {"A": stats([tot(p, "paintPx") / 1e6 for p in A])}
    page["callbacks"] = {"A": stats([tot(p, "raf") + tot(p, "every") + tot(p, "after") for p in A])}
    out["counters"] = ctr
    out["page"] = page

    bg = [p["cpu"]["background_cores"] for p in phases]
    out["background"] = {"cores": stats(bg), "swing": round(max(bg) - min(bg), 2) if bg else None}
    tops = {}
    for p in phases:
        for name, v in p["cpu"]["top_background"]:
            tops[name] = tops.get(name, 0) + v / len(phases)
    out["background"]["top"] = [[k, round(v, 1)] for k, v in sorted(tops.items(), key=lambda kv: -kv[1])[:8]]
    oth = {}
    for p in phases:
        for k, v in p["cpu"]["other_instances"].items():
            oth.setdefault(k, []).append(v)
    out["other_instances_cpu"] = {k: stats(v) for k, v in oth.items()}
    mean_bg = out["background"]["cores"]["mean"] if out["background"]["cores"] else 0
    out["busy_desktop"] = bool(mean_bg > BUSY_CORES or (out["background"]["swing"] or 0) > BUSY_SWING)
    return out


def headline(summary):
    """The numbers a baseline tracks (see docs/PERFORMANCE.md for which are robust)."""
    s, g, pg = summary["cpu"], summary["gpu"], summary["page"]
    m = lambda d: d["mean"] if d else None  # noqa: E731
    h = {
        "web_cpu": m(s["web"]["A"]), "host_py_cpu": m(s["python"]["A"]), "inst_cpu": m(s["inst_total"]["A"]),
        "web_cpu_delta": m(s["web"]["delta"]), "inst_cpu_delta": m(s["inst_total"]["delta"]),
        "xwayland_delta": m(s["xwayland"]["delta"]), "gnome_shell_delta": m(s["gnome_shell"]["delta"]),
        "compositor_delta": m(s["compositor"]["delta"]), "compositor_delta_ci": s["compositor"]["delta"]["ci95"] if s["compositor"]["delta"] else None,
        "intel_busy_delta": m(g["intel_busy"]["delta"]), "intel_busy_delta_ci": g["intel_busy"]["delta"]["ci95"] if g["intel_busy"]["delta"] else None,
        "nv_util_delta": m(g["nv_util"]["delta"]), "nv_power_delta": m(g["nv_power"]["delta"]),
        "frames_per_s": m(pg["frames"]["A"]), "host_paints_per_s": m(pg["host_draw"]["A"]), "callbacks_per_s": m(pg["callbacks"]["A"]),
        "mutations_per_s": m(pg["mutations"]["A"]), "paints_per_s": m(pg["paints"]["A"]), "paint_mpx_per_s": m(pg["paintMpx"]["A"]),
        "background_cores": m(summary["background"]["cores"]),
    }
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in h.items()}


def fmt(d, nd=1):
    if not d:
        return "–"
    ci = f" ±{d['ci95']:.{nd}f}" if d.get("ci95") is not None else ""
    return f"{d['mean']:.{nd}f}{ci}"


def markdown(res):
    s = res["summary"]
    L = [f"# {res['scenario']} · {res['date']}", "", res["description"], "",
         f"- WidgetSystem `{res['commits']['WidgetSystem']['sha']}`" + "".join(
             f", {k} `{v['sha']}`" for k, v in res["commits"].items() if k != "WidgetSystem"),
         f"- {res['config']['cycles']} cycles × {res['config']['phase']} s per phase (ABBA), settle {res['config']['settle']} s, "
         f"warm-up {res['config']['warmup']} s, theme {res['config']['theme']}",
         f"- Background load: {fmt(s['background']['cores'], 2)} cores (swing {s['background']['swing']}); "
         f"busy desktop: **{'yes' if s['busy_desktop'] else 'no'}**",
         f"- Other WidgetSystem instances: {', '.join(f'{k} ({fmt(v)}%)' for k, v in s['other_instances_cpu'].items()) or 'none'}",
         f"- Top background: {', '.join(f'{n} {v}%' for n, v in s['background']['top'][:5])}", "",
         "| metric (% of one core) | A shown | B hidden | A−B (95% CI) |", "|---|---|---|---|"]
    for k in CPU_KEYS:
        d = s["cpu"][k]
        nd = 2 if k.endswith("cores") else 1
        L.append(f"| {k} | {fmt(d['A'], nd)} | {fmt(d['B'], nd)} | {fmt(d['delta'], nd)} |")
    for k in GPU_KEYS:
        d = s["gpu"][k]
        if d["A"]:
            L.append(f"| GPU {k} | {fmt(d['A'])} | {fmt(d['B'])} | {fmt(d['delta'])} |")
    L += ["", "| in-page, phase A (per s) | value |", "|---|---|"]
    for k, d in s["page"].items():
        L.append(f"| page {k} | {fmt(d.get('A'))} |")
    L += ["", "| owner | " + " | ".join(["raf", "every", "after", "mut", "paints", "paintPx (M)"]) + " |", "|---|---|---|---|---|---|---|"]
    for w, d in s["counters"].items():
        cell = lambda f, sc=1: (f"{d[f]['mean'] / sc:.1f}" if d.get(f) else "0")  # noqa: E731
        L.append(f"| {w} | {cell('raf')} | {cell('every')} | {cell('after')} | {cell('mut')} | {cell('paints')} | {cell('paintPx', 1e6)} |")
    chk = [p.get("check") for p in res["phases"] if p.get("check") is not None]
    if chk:
        L += ["", "State checks per phase: " + "; ".join(f"{p['kind']}{p['cycle']}={json.dumps(p.get('check'))}" for p in res["phases"])[:2000]]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- commands
def run_scenario(name, args, log=lambda *a: print(*a, flush=True)):
    sc = SC.SCENARIOS[name]
    paths = []
    for need in sc.get("needs", []):
        p = getattr(args, need, None) or (HERE / "floor" if need == "floor" else None)
        if not p:
            raise SystemExit(f"scenario {name} needs --{need} DIR")
        paths.append(Path(p).resolve())
    theme = sc.get("theme", "night-cron")
    env_extra = dict(sc.get("env", {}))
    for kv in args.env or []:
        k, _, v = kv.partition("=")
        env_extra[k] = v
    inst = Instance(args.worktree, args.port, theme, paths, args.scratch, env_extra, args.keep_dirs)
    inst.freeze_b = not args.no_freeze
    gpu = load = None
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        log(f"== {name}: starting instance on :{args.port} from {short(inst.worktree)}")
        inst.start()
        if sc.get("pin_hour", 14) is not None:
            inst.eval(f"(() => {{ const h = {sc.get('pin_hour', 14)}; Date.prototype.getHours = function () {{ return h; }}; return true; }})()")
        for w in sc.get("widgets", []):
            spec, settings = (w, None) if isinstance(w, str) else w
            inst.widgetctl("add", spec, *( [json.dumps(settings)] if settings else []))
            time.sleep(0.4)
        n = len(sc.get("widgets", []))
        inst.wait_for(f"__wsState.instances.size === {n} && [...__wsState.instances.values()].every((i) => i.ctx)", 40)
        for step in sc.get("setup", []):
            kind = step[0]
            if kind == "sleep":
                time.sleep(step[1])
            elif kind == "send":
                inst.widgetctl("send", step[1], json.dumps(step[2]))
            elif kind == "js":
                r = inst.js(step[1])
                log(f"   setup js -> {json.dumps(r)[:160]}")
            elif kind == "wait":
                t0 = time.time()
                while not inst.js(step[1]):
                    if time.time() - t0 > step[2]:
                        log(f"   ! setup wait timed out: {step[1][:80]}")
                        break
                    time.sleep(1)
        insts = inst.instances()
        inst_map = {i["id"]: i["widget"] + (":" + i["variant"] if i["variant"] else "") for i in insts}
        warm = args.warmup if args.warmup is not None else sc.get("warmup", 20)
        log(f"   {n} widgets: {', '.join(inst_map.values()) or '(none)'}; warm-up {warm} s")
        load = Load(args.load)
        gpu = GpuSampler()
        time.sleep(warm)
        keep = (lambda kind: inst.js(sc["keep"])) if sc.get("keep") else None
        check = (lambda: inst.js(sc["check"])) if sc.get("check") else None
        phases, others = measure(inst, cycles=args.cycles, phase=args.phase, settle=args.settle, gpu=gpu,
                                 keep=keep, check=check, log=log)
        commits = {"WidgetSystem": inst.commit()}
        for need, p in zip(sc.get("needs", []), paths):
            if need in ("cybertasks", "desksprite"):
                commits[{"cybertasks": "CyberTasks", "desksprite": "DeskSprite"}[need]] = git_info(p)
        res = {
            "schema": 1, "scenario": name, "description": sc["description"], "date": started, "tag": args.tag,
            "commits": commits,
            "config": {"cycles": args.cycles, "phase": args.phase, "settle": args.settle, "warmup": warm, "theme": theme,
                       "port": args.port, "env": env_extra, "freeze_b": not args.no_freeze, "load": args.load, "pin_hour": sc.get("pin_hour", 14), "nice": os.nice(0)},
            "machine": machine_info(),
            "instances": insts,
            "other_instances": [{"pid": o["pid"], "port": o["port"]} for o in others],
            "phases": phases,
        }
        res["summary"] = summarize(phases, inst_map)
        res["headline"] = headline(res["summary"])
        return res
    finally:
        if gpu:
            gpu.close()
        if load:
            load.close()
        try:
            inst.set_phase("A")
        except Exception:  # noqa: BLE001
            pass
        inst.stop()


class Load:
    """Synthetic background load for noise experiments: `cpu:N` (N busy processes, like a build) and/or
    `gfx` (a probe window animating a 400x400 box at 60/s: constant compositor work, like video or scrolling)."""

    def __init__(self, spec):
        self.procs = []
        for part in filter(None, (spec or "").split(",")):
            kind, _, n = part.partition(":")
            if kind == "cpu":
                for _ in range(int(n or 4)):
                    self.procs.append(subprocess.Popen([sys.executable, "-c", "while True: pass"], start_new_session=True))
            elif kind == "gfx":
                pr = subprocess.Popen([sys.executable, str(HERE / "floor" / "probe.py"), "--size", "960x540", "--px", "400",
                                       "--fps", "60"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                      stderr=subprocess.DEVNULL, start_new_session=True)
                pr.stdout.readline()
                time.sleep(2)
                pr.stdin.write("on\n")
                pr.stdin.flush()
                self.procs.append(pr)
            else:
                raise SystemExit(f"unknown load {part!r} (cpu:N, gfx)")

    def close(self):
        for pr in self.procs:
            try:
                os.killpg(pr.pid, signal.SIGKILL)
            except OSError:
                pass


def machine_info():
    cpu = ""
    try:
        cpu = next(line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name"))
    except (OSError, StopIteration):
        pass
    mem = {}
    try:
        for line in open("/proc/meminfo"):
            k, v = line.split(":")
            if k in ("MemTotal", "MemAvailable", "SwapFree"):
                mem[k] = int(v.split()[0]) // 1024
    except OSError:
        pass
    return {"cpu": cpu, "ncpu": NCPU, "mem_mb": mem, "kernel": os.uname().release,
            "session": os.environ.get("XDG_SESSION_TYPE"), "loadavg": open("/proc/loadavg").read().split()[:3]}


def save(res, outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    sha = res["commits"]["WidgetSystem"]["sha"] or "nogit"
    stem = f"{res['date'][:10]}-{sha}-{res['scenario']}"
    if res.get("tag"):
        stem += f"-{res['tag']}"
    path = outdir / f"{stem}.json"
    i = 2
    while path.exists():
        path = outdir / f"{stem}-{i}.json"
        i += 1
    path.write_text(json.dumps(res, indent=1))
    path.with_suffix(".md").write_text(markdown(res))
    return path


def cmd_run(args):
    names = [n for n, s in SC.SCENARIOS.items() if not s.get("group")] if args.scenarios == ["all"] else args.scenarios
    for n in names:
        if n not in SC.SCENARIOS:
            raise SystemExit(f"unknown scenario {n}; see `perf_run.py list`")
    out = []
    for rep in range(args.repeat):
        for n in names:
            try:
                res = run_scenario(n, args)
            except Exception as e:  # noqa: BLE001 - keep going with the next scenario
                print(f"!! {n} failed: {e}", flush=True)
                continue
            p = save(res, Path(args.out))
            h = res["headline"]
            print(f"   -> {short(p)}\n   web {h['web_cpu']}%  compositor Δ {h['compositor_delta']} ±{h['compositor_delta_ci']}  "
                  f"iGPU Δ {h['intel_busy_delta']}  frames/s {h['frames_per_s']}  busy={res['summary']['busy_desktop']}", flush=True)
            out.append(p)
    return out


# Absolute floors below which a change is never called a regression (noise floors measured on this
# machine, docs/PERFORMANCE.md). Units: % of a core, % GPU busy, events per second.
# The shared ones come from the empty-host null test (6 runs, 2026-11-25): |A-B| reached 8.1 points for
# Xwayland+gnome-shell, 6.8 for Xwayland alone and 7.5 for iGPU busy with nothing of ours changing.
MIN_ABS = {"web_cpu": 1.0, "host_py_cpu": 0.5, "inst_cpu": 1.5, "compositor_delta": 9.0, "xwayland_delta": 7.0,
           "gnome_shell_delta": 4.0, "intel_busy_delta": 10.0, "host_paints_per_s": 1.0, "frames_per_s": 2.0, "callbacks_per_s": 2.0,
           "mutations_per_s": 3.0, "paints_per_s": 1.0, "paint_mpx_per_s": 2.0}
LOWER_IS_BETTER = list(MIN_ABS)


def cmd_compare(args):
    base = json.loads(Path(args.baseline).read_text())
    worst = 0
    for f in args.results:
        res = json.loads(Path(f).read_text())
        b = base["scenarios"].get(res["scenario"])
        print(f"\n{res['scenario']}  ({Path(f).name}; busy desktop: {res['summary']['busy_desktop']})")
        if not b:
            print("  no baseline for this scenario")
            continue
        print(f"  {'metric':<18}{'baseline':>10}{'now':>10}{'diff':>9}{'allowed':>9}  verdict")
        for k in LOWER_IS_BETTER:
            bm = b["metrics"].get(k)
            now = res["headline"].get(k)
            if not bm or bm.get("mean") is None or now is None:
                continue
            # allowed = 3 x the baseline's run-to-run sd (or half its range), at least the metric's noise floor;
            # a busy desktop doubles it for the shared (compositor/GPU) metrics.
            spread = bm.get("sd") or 0
            allowed = max(3 * spread, MIN_ABS[k], 0.25 * abs(bm["mean"]) if k.endswith("_per_s") else 0)
            if res["summary"]["busy_desktop"] and k in ("compositor_delta", "xwayland_delta", "gnome_shell_delta", "intel_busy_delta"):
                allowed *= 2
            diff = now - bm["mean"]
            verdict = "REGRESSION" if diff > allowed else "better" if diff < -allowed else "ok"
            if verdict == "REGRESSION":
                worst = 1
            print(f"  {k:<18}{bm['mean']:>10.2f}{now:>10.2f}{diff:>+9.2f}{allowed:>9.2f}  {verdict}")
    return worst


def cmd_baseline(args):
    by = {}
    for f in args.results:
        res = json.loads(Path(f).read_text())
        by.setdefault(res["scenario"], []).append((Path(f).name, res))
    out = {"schema": 1, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "machine": None, "commits": None, "scenarios": {}}
    for name, runs in sorted(by.items()):
        metrics = {}
        for k in runs[0][1]["headline"]:
            vals = [r["headline"].get(k) for _, r in runs if r["headline"].get(k) is not None]
            if not vals:
                continue
            metrics[k] = {"mean": round(sum(vals) / len(vals), 3), "runs": vals,
                          "sd": round(statistics.stdev(vals), 3) if len(vals) > 1 else None}
        first = runs[0][1]
        out["scenarios"][name] = {"description": first["description"], "runs": [n for n, _ in runs],
                                  "commits": {k: v["sha"] for k, v in first["commits"].items()},
                                  "busy_desktop": [r["summary"]["busy_desktop"] for _, r in runs], "metrics": metrics}
        out["machine"] = out["machine"] or first["machine"]
        cm = out["commits"] or {}
        for k, v in first["commits"].items():
            cm.setdefault(k, v["sha"])
        out["commits"] = cm
    Path(args.out).write_text(json.dumps(out, indent=1))
    print(f"wrote {args.out} ({len(out['scenarios'])} scenarios)")


def cmd_spread(args):
    """Run-to-run spread of the headline metrics, per scenario (and tag)."""
    by = {}
    for f in args.results:
        res = json.loads(Path(f).read_text())
        key = res.get("scenario") or res.get("variant")
        if res.get("tag"):
            key += f" [{res['tag']}]"
        by.setdefault(key, []).append(res)
    keys = ["web_cpu", "host_py_cpu", "inst_cpu", "compositor_delta", "compositor_delta_ci", "xwayland_delta", "gnome_shell_delta",
            "intel_busy_delta", "intel_busy_delta_ci", "nv_util_delta", "frames_per_s", "callbacks_per_s", "mutations_per_s",
            "paints_per_s", "background_cores"]
    for name, runs in sorted(by.items()):
        print(f"\n{name}: {len(runs)} runs, busy desktop {[r['summary']['busy_desktop'] for r in runs]}")
        for k in keys:
            vals = [r["headline"].get(k) for r in runs if r["headline"].get(k) is not None]
            if not vals:
                continue
            s = stats(vals)
            print(f"  {k:<22} mean {s['mean']:8.2f}  sd {s['sd']:6.2f}  range {s['min']:.2f} .. {s['max']:.2f}   "
                  + " ".join(f"{v:.2f}" for v in vals))


def cmd_table(args):
    """Markdown table of results; several runs of one scenario are averaged (± = half the range)."""
    by = {}
    for f in args.results:
        res = json.loads(Path(f).read_text())
        key = res.get("scenario") or "probe:" + res.get("variant", "?")
        if res.get("tag"):
            key += f" [{res['tag']}]"
        by.setdefault(key, []).append(res)
    cols = [("web_cpu", "web %", 1), ("host_py_cpu", "host %", 1), ("compositor_delta", "Xw+gs Δ", 1),
            ("intel_busy_delta", "iGPU Δ", 1), ("nv_util_delta", "NV util Δ", 1), ("host_paints_per_s", "host paints/s", 1),
            ("frames_per_s", "rAF frames/s", 0), ("callbacks_per_s", "callbacks/s", 1), ("mutations_per_s", "DOM mut/s", 1),
            ("paints_per_s", "canvas paints/s", 1), ("paint_mpx_per_s", "canvas Mpx/s", 1)]
    print("| scenario | runs | " + " | ".join(c[1] for c in cols) + " | busy |")
    print("|---|---|" + "---|" * len(cols) + "---|")
    for name, runs in by.items():
        cells = []
        for k, _, nd in cols:
            vals = [r["headline"].get(k) for r in runs if r["headline"].get(k) is not None]
            if not vals:
                cells.append("–")
                continue
            m = sum(vals) / len(vals)
            half = (max(vals) - min(vals)) / 2
            cells.append(f"{m:.{nd}f}" + (f" ±{half:.{nd}f}" if len(vals) > 1 else ""))
        busy = "".join("B" if r["summary"]["busy_desktop"] else "·" for r in runs)
        print(f"| {name} | {len(runs)} | " + " | ".join(cells) + f" | {busy} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    r = sub.add_parser("run")
    r.add_argument("scenarios", nargs="+")
    r.add_argument("--worktree", required=True, help="WidgetSystem checkout to run (a git worktree)")
    r.add_argument("--cybertasks")
    r.add_argument("--desksprite")
    r.add_argument("--cycles", type=int, default=18)
    r.add_argument("--phase", type=float, default=5)
    r.add_argument("--settle", type=float, default=1.5)
    r.add_argument("--warmup", type=float)
    r.add_argument("--port", type=int, default=DEFAULT_PORT)
    r.add_argument("--repeat", type=int, default=1)
    r.add_argument("--tag", default="")
    r.add_argument("--env", action="append", help="extra env for the host, e.g. GDK_BACKEND=wayland")
    r.add_argument("--out", default=str(RESULTS))
    r.add_argument("--scratch", default=None, help="where the instance's private dirs go (default: system temp)")
    r.add_argument("--keep-dirs", action="store_true")
    r.add_argument("--no-freeze", action="store_true", help="phase B = hidden only (measures what hiding really costs)")
    r.add_argument("--load", help="synthetic background load during the run: cpu:N and/or gfx (noise experiments)")
    c = sub.add_parser("compare")
    c.add_argument("results", nargs="+")
    c.add_argument("--baseline", default=str(BASELINE))
    sp = sub.add_parser("spread")
    sp.add_argument("results", nargs="+")
    tb = sub.add_parser("table")
    tb.add_argument("results", nargs="+")
    b = sub.add_parser("baseline")
    b.add_argument("results", nargs="+")
    b.add_argument("--out", default=str(BASELINE))
    args = ap.parse_args()
    if args.cmd == "list":
        for n, s in SC.SCENARIOS.items():
            print(f"  {n:<26} {'[' + s['group'] + '] ' if s.get('group') else ''}{s['description']}")
    elif args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "compare":
        sys.exit(cmd_compare(args))
    elif args.cmd == "baseline":
        cmd_baseline(args)
    elif args.cmd == "spread":
        cmd_spread(args)
    elif args.cmd == "table":
        cmd_table(args)


if __name__ == "__main__":
    main()
