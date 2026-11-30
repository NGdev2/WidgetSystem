#!/usr/bin/env python3
"""Where DeskSprite's CPU goes: simulation vs rendering, in chill and in a fight.

  ds_split.py --worktree WS_DIR --desksprite DS_DIR [--secs 12] [--rounds 3] [--out perf/results/ds-split]

Real-time ablation in an isolated instance (own-process CPU, which is robust while the desktop is busy):
  normal      the game as it runs
  no-render   simulation runs, Game.render() is a no-op (no canvas drawing, no host paints)
  paused      Game.paused: neither simulation nor rendering (timers, hitboxes and the nest card remain)
so  rendering = normal - no-render  and  simulation = no-render - paused. The conditions alternate for
--rounds rounds. In-page timings (ms per simulated second, ms per render() call) come from the debug
handle (window.__desksprite[id]); rendering's cost after render() returns (raster, compositing, the
host's paint) shows up only in the real-time split.
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_run as PR  # noqa: E402

SETUP = """const g = ds(); if (!g) return 'no game';
g.brain.actSleep = g.brain.actIdle;
Object.defineProperty(g, 'lastMove', { configurable: true, get: () => performance.now(), set: () => {} });
g.__render = g.__render || g.render.bind(g); return g.mode;"""
COND = {
    "normal": "const g = ds(); g.render = g.__render; g.paused = false; return g.mode;",
    "no-render": "const g = ds(); g.render = () => {}; g.paused = false; return g.mode;",
    "paused": "const g = ds(); g.render = g.__render; g.paused = true; return g.mode;",
}
FIGHT_KEEP = """const g = ds(); if (g.mode === 'chill') g.startFight({ autopilot: true, level: 3 });
g.deskHp = 100; g.stick.hp = g.stick.maxHp; if (g.fightT > 60) g.fightT = 30; return g.mode;"""
# In-page timings, synchronous. Simulation: 10 s of game time through frame() with ff (no painting).
TIMING = """const g = ds(); g.render = g.__render; g.paused = false;
const t0 = performance.now(); g.ff = true; for (let i = 0; i < 600; i++) g.frame(1 / 60); g.ff = false;
const sim = (performance.now() - t0) / 10;
const t1 = performance.now(); for (let i = 0; i < 60; i++) g.render(); const ren = (performance.now() - t1) / 60;
const t2 = performance.now(); for (let i = 0; i < 60; i++) g.hit.sync(); const hit = (performance.now() - t2) / 60;
const sig = (() => { const t = performance.now(); for (let i = 0; i < 60; i++) g.signature(); return (performance.now() - t) / 60; })();
return { mode: g.mode, simMsPerSimSecond: sim, renderMs: ren, hitSyncMs: hit, signatureMs: sig,
  canvas: [g.canvas.width, g.canvas.height], apps: g.apps.length, objects: g.objects.length };"""


def measure(inst, secs):
    t = PR.proc_table()
    c0 = inst.counters()
    a = (time.monotonic(), t)
    time.sleep(secs)
    t2 = PR.proc_table()
    c1 = inst.counters()
    dt = time.monotonic() - a[0]
    pids = inst.pids(t2)
    def pct(key):
        tot = 0
        for p in pids.get(key, []):
            if p in a[1] and p in t2 and a[1][p][3] == t2[p][3]:
                tot += t2[p][2] - a[1][p][2]
        return 100.0 * tot / PR.CLK / dt
    cdt = (c1["t"] - c0["t"]) / 1000
    paints = sum(v["paints"] - c0["owners"].get(k, {}).get("paints", 0) for k, v in c1["owners"].items()) / cdt
    hp = ((c1.get("host") or {}).get("draw", 0) - (c0.get("host") or {}).get("draw", 0)) / max(1e-6, c1.get("host_t", 1) - c0.get("host_t", 0))
    return {"web": pct("web"), "host": pct("python"), "canvas_paints": paints, "host_paints": hp,
            "frames": (c1["page"]["frames"] - c0["page"]["frames"]) / cdt}


def run_mode(inst, mode, args, log):
    rows = {k: [] for k in COND}
    for r in range(args.rounds):
        for cond, js in COND.items():
            if mode == "fight":
                inst.js(FIGHT_KEEP)
            inst.js(js)
            time.sleep(2)
            m = measure(inst, args.secs)
            m["check"] = inst.js("const g = ds(); return { mode: g.mode, dormant: !!g.dormant };")
            rows[cond].append(m)
            log(f"  {mode} {cond:<9} round {r + 1}: web {m['web']:5.1f}%  host {m['host']:4.1f}%  canvas {m['canvas_paints']:5.1f}/s  "
                f"host paints {m['host_paints']:5.1f}/s  rAF {m['frames']:5.1f}/s  {m['check']}")
    inst.js(COND["normal"])
    if mode == "fight":
        inst.js(FIGHT_KEEP)
    timing = [inst.js(TIMING) for _ in range(3)]
    summ = {c: {k: PR.stats([x[k] for x in v]) for k in ("web", "host", "canvas_paints", "host_paints", "frames")} for c, v in rows.items()}
    med = lambda k: statistics.median(t[k] for t in timing)  # noqa: E731
    return {"rows": rows, "summary": summ, "timing": timing,
            "split": {
                "render_web": summ["normal"]["web"]["mean"] - summ["no-render"]["web"]["mean"],
                "render_host": summ["normal"]["host"]["mean"] - summ["no-render"]["host"]["mean"],
                "sim_web": summ["no-render"]["web"]["mean"] - summ["paused"]["web"]["mean"],
                "rest_web": summ["paused"]["web"]["mean"],
                "sim_ms_per_sim_s": med("simMsPerSimSecond"), "render_ms": med("renderMs"),
                "hit_sync_ms": med("hitSyncMs"), "signature_ms": med("signatureMs")}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--desksprite", required=True)
    ap.add_argument("--secs", type=float, default=12)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--port", type=int, default=PR.DEFAULT_PORT)
    ap.add_argument("--scratch")
    ap.add_argument("--out", default=str(PR.RESULTS / "ds-split"))
    args = ap.parse_args()
    log = lambda *a: print(*a, flush=True)  # noqa: E731
    inst = PR.Instance(args.worktree, args.port, "night-cron", [Path(args.desksprite).resolve()], args.scratch)
    res = {"schema": 1, "kind": "ds-split", "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "commits": {"WidgetSystem": PR.git_info(args.worktree), "DeskSprite": PR.git_info(args.desksprite)},
           "config": {"secs": args.secs, "rounds": args.rounds}, "machine": PR.machine_info()}
    try:
        inst.start()
        inst.eval("(() => { Date.prototype.getHours = function () { return 14; }; return true; })()")
        inst.widgetctl("add", "desksprite", json.dumps({"surpriseFights": False}))
        inst.wait_for("__wsState.instances.size === 1 && [...__wsState.instances.values()].every((i) => i.ctx)", 40)
        time.sleep(4)
        log("setup:", inst.js(SETUP))
        time.sleep(15)
        res["other_instances"] = [{"port": o["port"]} for o in PR.other_instances(inst.proc.pid)]
        res["chill"] = run_mode(inst, "chill", args, log)
        inst.widgetctl("send", "desksprite", json.dumps({"cmd": "fight", "autopilot": True, "level": 3}))
        time.sleep(8)
        res["fight"] = run_mode(inst, "fight", args, log)
    finally:
        inst.stop()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{res['date'][:10]}-ds-split.json"
    path.write_text(json.dumps(res, indent=1))
    for mode in ("chill", "fight"):
        s, sp = res[mode]["summary"], res[mode]["split"]
        log(f"\n{mode}: normal web {PR.fmt(s['normal']['web'])}  no-render {PR.fmt(s['no-render']['web'])}  paused {PR.fmt(s['paused']['web'])}")
        log(f"  rendering ≈ {sp['render_web']:.1f} web + {sp['render_host']:.1f} host;  simulation ≈ {sp['sim_web']:.1f} web;  rest {sp['rest_web']:.1f}")
        log(f"  in-page: sim {sp['sim_ms_per_sim_s']:.2f} ms per simulated s, render() {sp['render_ms']:.2f} ms, hit.sync {sp['hit_sync_ms']:.3f} ms, "
            f"signature {sp['signature_ms']:.3f} ms")
    log(f"-> {PR.short(path)}")


if __name__ == "__main__":
    main()
