"""Named scenarios for perf_run.py.

Each scenario: widgets to add (`widgetctl add`), setup steps, and optional per-phase JS:
  widgets   ["clock", ("desksprite", {settings})]  added in order (positions: the shell's free-spot search)
  needs     ["desksprite", "cybertasks"]          widget repos passed as --desksprite / --cybertasks
  setup     [("send", target, data) | ("js", body) | ("wait", body, timeout) | ("sleep", s)]
  keep      JS run before every phase (keeps a state going, e.g. a fight that would otherwise end)
  check     JS run after every phase; its result is stored with the phase (verifies the state held)
  pin_hour  Date#getHours() is pinned (default 14:00) so creatures behave the same at any time of day
JS bodies run with helpers: WS (= __wsState), inst(widgetId), insts(widgetId), ds() (DeskSprite's game).
"""

# DeskSprite states. Its away/active repaint rate depends on `lastMove` (real mouse movement), so the
# scenarios pin it: the pointer listener keeps running (as in real use), but cannot change the state.
DS_AWAKE = """const g = ds(); if (!g) return 'no game';
g.brain.actSleep = g.brain.actIdle;            // stay awake for the whole run (no dozing)
Object.defineProperty(g, 'lastMove', { configurable: true, get: () => performance.now(), set: () => {} });
return { mode: g.mode, dormant: !!g.dormant };"""
DS_AWAY = """const g = ds(); if (!g) return 'no game';
g.brain.actSleep = g.brain.actIdle;
Object.defineProperty(g, 'lastMove', { configurable: true, get: () => performance.now() - 60000, set: () => {} });
return { mode: g.mode, dormant: !!g.dormant };"""
DS_SLEEP = """const g = ds(); if (!g || g.mode !== 'chill' || !g.stick.onGround) return false;
g.brain.needs.energy = 5;
g.brain.act?.end?.(); g.brain.act = null; g.stick.cancelAction();
g.brain.actSleep();
const a = g.brain.act; a.max = 1e9; a.update = () => g.stick.action?.name !== 'sleep';   // sleep until disturbed
return true;"""
DS_CHECK = """const g = ds(); if (!g) return null;
return { mode: g.mode, dormant: !!g.dormant, act: g.brain.act?.name || null, apps: g.apps.length,
  away: performance.now() - (g.lastMove || 0) > 30000 };"""
DS_FIGHT_KEEP = """const g = ds(); if (!g) return null;
if (g.mode === 'chill') g.startFight({ autopilot: true, level: 3 });
g.deskHp = 100; g.stick.hp = g.stick.maxHp; if (g.fightT > 60) g.fightT = 30;   // a fight that never ends
return g.mode;"""

MOCHI_CHECK = """const i = inst('pet'); const el = i && i.overlayHosts.back && i.overlayHosts.back.root.querySelector('.pet');
return el ? { sleeping: el.classList.contains('sleep') } : null;"""
MOCHI_TIRED = """const i = inst('pet'); const st = i.ctx.storage.get('stats');
i.ctx.storage.set('stats', { ...st, energy: 5, t: Date.now() / 1000 });   // falls asleep at the next life tick
i.remount(); return true;"""

FSCK_RUN = """const i = inst('fsck'); const item = i && i.menuItems.find((m) => m.label === 'Run fsck now');
if (item) item.action();                 // no-op while a session is already running
const a = i && [...i.actors][0]; return a ? a.actor.state : null;"""
FSCK_CHECK = """const i = inst('fsck'); const a = i && [...i.actors][0]; return a ? { state: a.actor.state, layer: a.dataset.layer } : null;"""

CT_DEMO = [("send", "cybertasks", {"add": t}) for t in
           ("Demo: water the plants", "Demo: reply to emails", "Demo: 30 min walk", "Demo: review pull request",
            "Demo: buy groceries", "Demo: call the dentist")]

DS = ("desksprite", {"surpriseFights": False})

SCENARIOS = {
    "empty": dict(description="Host only: no widgets (the launcher button). Also the A/B null test: every delta should be ~0."),
    "clock-sysmon": dict(description="Clock (digital, 1 Hz timer) + System monitor (2 s stats poll).",
                         widgets=["clock", "sysmon"]),
    "clock-sysmon-glass": dict(description="Clock + System monitor, glass theme.", widgets=["clock", "sysmon"], theme="glass"),
    "mochi-awake": dict(description="Mochi awake (daytime, rested): walks/jumps every 4-13 s, 250 ms decision timer.",
                        widgets=["pet"], check=MOCHI_CHECK),
    "mochi-awake-glass": dict(description="Mochi awake, glass theme.", widgets=["pet"], check=MOCHI_CHECK, theme="glass"),
    "mochi-asleep": dict(description="Mochi asleep (energy 5): no movement, timers only.",
                         widgets=["pet"], setup=[("sleep", 3), ("js", MOCHI_TIRED), ("sleep", 8)], check=MOCHI_CHECK),
    "fsck-idle": dict(description="fsck sleeping on its dock (+ clock and sysmon as patrol targets).",
                      widgets=["clock", "sysmon", "fsck"], check=FSCK_CHECK),
    "fsck-patrol": dict(description="fsck patrolling: a run is started before every phase (+ clock, sysmon).",
                        widgets=["clock", "sysmon", "fsck"], setup=[("js", FSCK_RUN)], keep=FSCK_RUN, check=FSCK_CHECK),
    "cybertasks-day": dict(description="CyberTasks Daily Jobs with 6 demo tasks.", widgets=["cybertasks:day"],
                           needs=["cybertasks"], setup=CT_DEMO),
    "cybertasks-week": dict(description="CyberTasks Week Plan with 6 demo tasks.", widgets=["cybertasks:week"],
                            needs=["cybertasks"], setup=CT_DEMO),
    "cybertasks-week-expanded": dict(description="CyberTasks Week Plan expanded to the full 7-day schedule (full screen).",
                                     widgets=["cybertasks:week"], needs=["cybertasks"],
                                     setup=CT_DEMO + [("sleep", 1), ("js", "inst('cybertasks').setExpanded(true); return true;")]),
    "clock-expanded": dict(description="Clock expanded to full screen (focus clock with seconds: a full-screen change every second).",
                           widgets=["clock"], setup=[("js", "inst('clock').setExpanded(true); return true;")]),
    "ds-awake": dict(description="DeskSprite awake chill, user active (10 fps repaints), no dozing.",
                     widgets=[DS], needs=["desksprite"], setup=[("sleep", 4), ("js", DS_AWAKE)], check=DS_CHECK, warmup=25),
    "ds-awake-glass": dict(description="DeskSprite awake chill, user active, glass theme.", theme="glass",
                           widgets=[DS], needs=["desksprite"], setup=[("sleep", 4), ("js", DS_AWAKE)], check=DS_CHECK, warmup=25),
    "ds-away": dict(description="DeskSprite awake chill, user away (no pointer for 30 s: 5 fps repaints).",
                    widgets=[DS], needs=["desksprite"], setup=[("sleep", 4), ("js", DS_AWAY)], check=DS_CHECK, warmup=25),
    "ds-asleep": dict(description="DeskSprite asleep (dormant once nothing moves; apps may still stroll).",
                      widgets=[DS], needs=["desksprite"], setup=[("sleep", 4), ("wait", DS_SLEEP, 40)], check=DS_CHECK, warmup=25),
    "ds-fight": dict(description="DeskSprite autopilot fight, level 3 (60 Hz loop), hp pinned so it never ends.",
                     widgets=[DS], needs=["desksprite"],
                     setup=[("sleep", 4), ("send", "desksprite", {"cmd": "fight", "autopilot": True, "level": 3})],
                     keep=DS_FIGHT_KEEP, check=DS_CHECK, warmup=15),
    "desktop": dict(description="A typical desktop: clock, sysmon, Mochi, fsck, CyberTasks day, DeskSprite awake (active).",
                    widgets=["clock", "sysmon", "pet", "fsck", "cybertasks:day", DS], needs=["cybertasks", "desksprite"],
                    setup=CT_DEMO + [("sleep", 4), ("js", DS_AWAKE)], check=DS_CHECK, warmup=25),
}


# ---------------------------------------------------------------- floor experiments (tools/perf/floor/perf-floor)
# Not part of `all`: run them by name or with floor_run.py. Each changes one element of a known size at a
# known rate; phase B holds it still, so A-B is the cost of exactly those changes.
def _floor(mode, size=20, fps=10, **kw):
    return dict(description=f"Floor probe: {mode} {size}px at {fps}/s.", group="floor", needs=["floor"], pin_hour=None,
                widgets=[("perf-floor", {"mode": mode, "size": size, "fps": fps, **kw})], warmup=8)


SCENARIOS.update({
    "floor-static": dict(_floor("static"), description="Floor probe: a static widget, nothing changes (reference)."),
    "floor-box20-10": _floor("box", 20, 10),
    "floor-box20-30": _floor("box", 20, 30),
    "floor-box20-60": _floor("box", 20, 60),
    "floor-box200-10": _floor("box", 200, 10),
    "floor-box800-10": _floor("box", 800, 10, x=500, y=150),
    "floor-box200-30": _floor("box", 200, 30),
    "floor-box800-30": _floor("box", 800, 30, x=500, y=150),
    "floor-canvas200-10": _floor("canvas", 200, 10),
    "floor-canvas200-30": _floor("canvas", 200, 30),
    "floor-fullcanvas-10": dict(_floor("fullcanvas", 20, 10), description="Floor probe: full-screen canvas, clearRect(all) + 20x20 fill, 10/s (DeskSprite's way)."),
    "floor-fullcanvas-dirty-10": dict(_floor("fullcanvas-dirty", 20, 10), description="Floor probe: full-screen canvas, only the 20x20 area cleared and redrawn, 10/s."),
    "floor-move20-30": _floor("move", 20, 30),
    "floor-raf-empty": dict(_floor("raf-empty"), description="Floor probe: an empty ctx.raf loop (60 fps cap, display at 144 Hz), no DOM change."),
})
