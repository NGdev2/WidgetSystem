# Performance

How WidgetSystem's CPU and GPU cost is measured, how far the numbers can be trusted while
someone works on the same machine, what the baselines are, and what a widget may cost.

The harness lives in `tools/perf/`, results in `perf/results/`, the reference numbers in
`perf/baseline.json`.

## Status and next steps (2026-11-26, round 1 stopped early)

Round 1 was cut short by the session's usage limit. **Done:** the harness, the opt-in counters, the
null test (noise), and smoke runs. **Not done yet:** the baselines for all scenarios, the floor
experiments, the host variants, and the noise test under synthetic load. `perf/baseline.json`
holds only the empty host. No new tickets were filed: the costs found so far (hidden loops spin
at 144 Hz, `ctx.raf` wakes at every vsync, bubble typing) are WS-4 and WS-19, and a developer is
already changing that code (`animLoop` in `shell/runtime.js`).

### Noise measured so far (the empty-host null test)

Six runs of the empty host, 2026-11-25 23:47 to 2026-11-26 00:13. The desktop was busy, as it is
when you work:
- the Hidamari video wallpaper was playing;
- the user's instance (port 47800) used 17–22 % of a core, the DeskSprite QA instance (47861) 17–20 %,
  and the QA instance (47881) 3–6 %;
- Chrome used 16–29 %;
- the background averaged 1.0–1.5 cores.

With nothing of ours on screen, Xwayland used 12–30 %, gnome-shell 11–25 % and the iGPU was 33–86 %
busy.

| metric | 6 cycles × 15 s (3 runs) | 18 cycles × 5 s (3 runs) |
|---|---|---|
| web process % | 0.33, 0.39, 0.30 (sd 0.04) | 0.39, 0.33, 0.34 (sd 0.03) |
| host python % | 0.34, 0.39, 0.47 (sd 0.06) | 0.56, 0.40, 0.42 (sd 0.09) |
| Xwayland+gnome-shell A−B | +3.6, −2.8, +8.1 (95 % CI ±1.7…±12) | +1.7, +1.7, +2.2 (CI ±3.8…±7.3) |
| iGPU busy A−B (points) | +3.4, −5.3, +7.5 (CI ±3.4…±16) | +0.3, +0.1, +0.1 (CI ±4.9…±8.0) |
| NVIDIA util A−B | −1.0, −4.0, +1.6 | +0.6, +0.9, +0.2 |

- **Robust while you work:** the instance's own CPU (web, host), with a spread of a few hundredths of
  a point, and the in-page counters and host paints, which count events rather than time.
- **Noisy:** the shared costs. One 6 × 15 s run once reported +8.1 points of compositor and +7.5
  points of iGPU for a scenario that changes nothing, and its own CI (±1.7 in another run) did not
  cover the error. Per run, compositor/GPU differences under ~9–10 points are not evidence on this
  desktop. Short alternating phases (18 × 5 s) were clearly steadier, so they are now the default.
  `compare` uses these extremes as its floors (`MIN_ABS` in `perf_run.py`).
- Answer so far to "can I work while it measures?": yes for own-process CPU and the counters; no for
  small compositor/GPU differences. The harness records the background, the other instances and a
  busy-desktop flag with every run. Not yet measured: how much a synthetic build load
  (`--load cpu:6`) or a video-like compositor load (`--load gfx`) moves each metric.

### Floor: what one paint costs (2026-11-26, worktree of 1d12783, 12 ABBA cycles × 5 s)

Ticket: WS-23. Files: `perf/results/floor/2026-11-26-*.json`. The test widget flips one box's colour at a
fixed rate. Each value is the A−B difference in % of one core (iGPU: points of busy), with a 95 % CI where
the metric is shared.

| change | host paints/s | web | host | Xwayland | gnome-shell | iGPU |
|---|---|---|---|---|---|---|
| static (reference) | 0.0 | −0.1 | −0.1 | +4.3 ±6.3 | +1.5 ±3.6 | +9.3 ±9.3 |
| 20×20 box, 10/s | 9.6 | +2.2 | +3.3 | −0.3 ±5.6 | +1.8 ±2.5 | −0.3 ±9.5 |
| 20×20 box, 30/s | 27.8 | +6.0 | +8.2 | +11.4 ±6.2 | +2.9 ±2.3 | +15.3 ±8.0 |
| 20×20 box, 60/s | 50.0 | +10.1 | +13.4 | +21.1 ±3.6 | +0.7 ±1.3 | +26.9 ±6.2 |
| 200×200 box, 30/s | 27.8 | +7.3 | +8.5 | +12.9 ±3.8 | +1.4 ±3.4 | +21.5 ±7.4 |

- **The cost is per paint, not per pixel.** Each paint costs about:
  - Xwayland: 0.42 % of a core;
  - the host python process: 0.27 %;
  - the web process: 0.20 %;
  - the iGPU: 0.54 points of busy.

  That is ≈0.9 % of a core per paint per second in total (the guides round it to 1 %). These per-paint figures hold at both 30/s and 60/s.
- **A 100× larger changed area** (20×20 → 200×200 at the same rate) added only ≈1.4 web points. Xwayland and
  the iGPU stayed within their CIs.
- **gnome-shell does not rise.** The video wallpaper keeps it compositing anyway, so Xwayland and our host
  carry the per-paint cost. NVIDIA moved by less than ±1 point.
- **Rate limit:** `ctx.every(1000/60)` gave only 50 paints/s.
- **What this means for a creature:**
  - repainting at 10 fps: ≈9 % of a core and ≈5 iGPU points, before its own JS;
  - a 60 fps fight: ≈45 % and ≈27 iGPU points.

  That is consistent with DeskSprite's QA numbers (12.7 % in chill, ≈58 % in a fight).
- **The desktop while measuring:**
  - background 1.3–2.3 cores;
  - other instances on ports 47851, 47852, 47861 (≈100 % of a core in one run) and 47871;
  - the video wallpaper.

  The 10/s row's shared numbers are inside the noise; the 30/s and 60/s rows are well clear of it.

### Smoke results so far (2 cycles × 5 s, except floor-static: 12 cycles)

Files in `perf/results/smoke/`, `perf/results/floor/` and `perf/results/noise/`.

| run | web % | host % | host paints/s | rAF frames/s | note |
|---|---|---|---|---|---|
| empty | 0.4 | 0.3 | – | 0 | |
| floor-static | 0.3 | 0.6 | 0.0 | 0 | compositor A−B +5.8, which is noise |
| floor-box20-10 (20×20 box, 10 changes/s) | 2.7 (2 runs: 2.2, 3.2) | 3.9 (3.4, 4.4) | 9.7 | 0 | |
| floor-raf-empty (`ctx.raf` that changes nothing) | 5.8 | 2.6 | **0.0** | **144** | |
| mochi-awake (2 runs) | 2.8 | 2.5 | – | 0–38 | hidden without the freeze: 144 rAF frames/s, web 6 % vs 2 % shown (WS-4) |

Observations from these runs (single runs, to confirm in the floor batch):
- **Every visible change is a host paint.** A 20×20 box changing 10×/s gave 9.7 host paints/s and cost
  about 2.4 points of web CPU plus 3.5 points of host CPU above the empty host. That is about 0.6 % of
  a core per paint across the two processes, before Xwayland and gnome-shell. It matches DS-11's
  "0.6 % per change, whatever its size".
- **An idle animation-frame loop paints nothing, but still costs.** At 144 Hz it produced 0 host
  paints, so no compositor work, yet the web process used 5.8 % of a core and the host 2.6 %. WS-19's
  timer-paced loop addresses this.
- **GPU topology:** both of our processes render on the Intel GPU. NVIDIA utilisation stayed within
  ±4 points in every A/B, so NVIDIA is not a cost driver for the widget layer.

### Resume with (exact steps)

1. Recreate the worktrees (`How to run it`). HEAD will have moved: the WS-1/4/10/19 work and the
   bubble-typing change are being edited now. Measure the commit where those land, and say which in
   the baseline.
2. Host variants for the worktree only: apply the `WS_PERF_ACCEL` / `WS_PERF_WINDOW` hunks of
   `tools/perf/floor/host-variants.patch`. It was made against 1d12783. Its frame-counter hunk is
   already in the repo, so skip it.
3. Floor batch, about 1 h:
   `perf_run.py run floor-static floor-box20-10 floor-box20-30 floor-box20-60 floor-box200-10 floor-box800-10 floor-canvas200-10 floor-canvas200-30 floor-fullcanvas-10 floor-fullcanvas-dirty-10 floor-move20-30 floor-raf-empty --cycles 12 --out perf/results/floor`,
   then `floor_run.py --cycles 12` (11 probe variants: x11-full, accel never/ondemand, 200×200 and
   960×540 windows, native Wayland full and small, no-DMA-BUF, no-compositing, full canvas, 10/s).
   Report the per-paint cost as Δ(Xwayland + gnome-shell + iGPU) ÷ Δ(host paints/s). Check whether it
   scales with the area (box 20 → 200 → 800, canvas 200 vs full-screen canvas) and with the window size.
4. Baselines, about 2.7 h: `perf_run.py run all --repeat 2 --worktree … --cybertasks … --desksprite …`,
   then `perf_run.py baseline perf/results/<those runs>`.
5. Noise under load: `perf_run.py run empty ds-awake --load cpu:6 --tag load-cpu-6` and the same with
   `--load gfx`. Then recalibrate `BUSY_CORES` / `BUSY_SWING` (2.0 / 2.0 now; the 6 null runs had a
   1.0–1.5 core background).
6. Host variants on the real host: `ds-fight ds-awake --env WEBKIT_DISPLAY_REFRESH_THROTTLE_FPS=48`
   (may be moot after WS-19), `--env WS_PERF_ACCEL=never`, `--env WS_PERF_WINDOW=960x540`, and
   `mochi-awake --no-freeze` (a WS-4 re-test).
7. DeskSprite: split the fight cost into simulation (`fastForward`, no painting) and `render()` time
   with the debug handle. Then file DS tickets with numbers. Candidates: the full-screen canvas is
   cleared and redrawn on every repaint (2 Mpx per paint, about 20 Mpx/s in chill); `shadowBlur`/`filter`
   on possessed and downed apps in fights.
8. WS ticket candidates, to measure first: the glass theme's speech bubbles use
   `backdrop-filter: blur(16px)` (`shell/shell.css` `.ws-bubble`; night-cron turns it off). Compare
   mochi-awake against mochi-awake-glass. The host per-paint floor depends on step 3.
9. Then write the budgets section from the baselines. Proposed starting points: an idle widget ≤ 0.5 %
   web and ≤ 1 host paint/s; an ambient creature ≤ 2 % and ≤ 5 paints/s on average, with no rAF while
   settled; an awake DeskSprite ≤ 5 % web and ≤ 10 paints/s; hidden = 0 paints and 0 rAF.

## Where the cost goes

A widget's cost shows up in five places. Only the first two belong to our instance alone.

| process | what it does for us | measured as |
|---|---|---|
| `WebKitWebProcess` | widget JS, style/layout, painting, canvas, and the page's compositing | its own CPU (`/proc/<pid>/stat`) |
| host `python3` | the GTK window: takes each finished frame from the web process and draws it into the X11 window; the 30 Hz pointer poll; the HTTP API | its own CPU |
| `Xwayland` | receives the window's new buffer for every frame and passes it to the compositor | **shared**: A/B difference |
| `gnome-shell` | Mutter recomposites the screen around our window | **shared**: A/B difference |
| GPU | all of the above render on the Intel Iris Xe (`card2`, Mutter's primary GPU, "selected primary from builtin panel presence"); the NVIDIA RTX 4050 only drives the HDMI monitor and gets a copy of that output | Intel: RC6 residency → busy %; NVIDIA: `nvidia-smi` utilisation and power, both A/B |

The web and host processes both open only `/dev/dri/renderD129` (the Intel GPU). The widget
window sits on the primary panel (eDP-2, **144 Hz**), so `requestAnimationFrame` runs at 144 Hz,
not 60.

A **host paint** is one frame the window hands to the X server (the WebKit view's GTK `draw`,
counted by the opt-in host hook). Every host paint makes Xwayland and gnome-shell do work for the
whole 1854×1048 window. A `requestAnimationFrame` callback that changes nothing does *not* cause a
host paint.

## Method

`tools/perf/perf_run.py run <scenario> --worktree <WidgetSystem checkout>`:

1. **Isolated instance.** A temporary `XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_RUNTIME_DIR`
   (runtime file `perf.json`), port 47891, started from the given worktree (`python3 -m widgetsystem
   --port 47891`). The user's instance (port 47800, `~/.config/widgetsystem`,
   `~/.local/share/widgetsystem`) is never touched. Widget repos are passed as worktrees
   (`--cybertasks`, `--desksprite`). Only demo data is used.
2. **Counters on.** The shell is reloaded with `?perf` (loads `shell/lib/perf.js`), and the host
   writes its paint count to `$XDG_RUNTIME_DIR/frames.json` (`WIDGETSYSTEM_PERF_FRAMES`).
3. **Scenario.** Widgets are added with `widgetctl add`, actions run with `widgetctl send` and
   `widgetctl eval` (`tools/perf/scenarios.py`). The clock hour is pinned to 14:00 (`Date#getHours`)
   so creatures behave the same at any time of day (Mochi and DeskSprite sleep more at night).
   DeskSprite's "user active/away" state is pinned too: the real mouse would otherwise switch it.
   Then a warm-up (20–25 s).
4. **Interleaved A/B.** 18 cycles of phase A (scenario shown) and phase B (all widgets hidden with
   `widgetctl toggle`, and animation frames held by the perf hook), 5 s each after 1.5 s of
   settling, in ABBA order (AB, BA, AB, …) so slow drifts cancel. Phase B is the same instance doing
   nothing visible.
5. **Per phase:** CPU of every process from `/proc/<pid>/stat` (instance python, web, network
   process; Xwayland; gnome-shell; the other WidgetSystem instances; the harness; nvidia-smi),
   system-wide busy cores from `/proc/stat`, Intel RC6 residency and frequency, NVIDIA utilisation
   and power (sampled every 250 ms), in-page counters, host paints, and a scenario check (for
   example "is DeskSprite still awake and not dormant").
6. **Summary.** For each metric: mean of A, mean of B, and the paired difference A−B per cycle with
   a 95 % confidence interval (t distribution). Instance CPU is reported for phase A (absolute),
   shared costs as A−B.
7. **Background.** Background cores = system busy − (instance + Xwayland + gnome-shell + harness +
   nvidia-smi). The top background processes and the other WidgetSystem instances (detected by
   command line and listening port) are stored with every run. A run is flagged **busy desktop**
   when the background averages more than 2 cores, or swings by more than 2 cores between phases.

### In-page counters (`shell/lib/perf.js`)

Loaded only when the shell URL has `?perf`; a normal shell never imports it. When on:

| counter | what |
|---|---|
| `raf` / `every` / `after` | widget callbacks run through `ctx.raf` / `ctx.every` / `ctx.after`, per instance |
| `mut` | DOM mutation records (MutationObserver) in the instance's shadow roots, overlays and frame |
| `paints`, `paintPx` | canvas paints (a burst of 2D draw calls on one canvas within one task) and the canvas pixels behind them |
| page `frames` | animation frames in which any rAF callback ran (at most 144/s here) |
| page `pointer` | pointer positions the host pushed in: the real mouse moving, i.e. user activity during the run |
| host `draw` | host paints per second (from the host hook) |

`__wsPerf.freeze(true)` holds all rAF callbacks; the harness uses it in phase B.

### Floor experiments

- `perf_run.py run floor-…` runs `tools/perf/floor/perf-floor`, a test widget that changes one
  element of a known size at a known rate (box, canvas, full-screen canvas, move, empty rAF loop).
- `floor_run.py` runs `tools/perf/floor/probe.py`, a stand-in for the host window (same GTK/WebKit
  setup, click-through, never takes focus), to vary what the host can't switch at run time:
  window size, hardware-acceleration policy, GDK backend.

## How to run it

```sh
# once: worktrees, so edits in the main checkouts don't disturb a run
git -C WidgetSystem worktree add --detach /tmp/perf-wt/WidgetSystem HEAD
git -C CyberTasks   worktree add --detach /tmp/perf-wt/CyberTasks HEAD
git -C DeskSprite   worktree add --detach /tmp/perf-wt/DeskSprite HEAD

cd WidgetSystem
tools/perf/perf_run.py list
tools/perf/perf_run.py run clock-sysmon ds-awake --worktree /tmp/perf-wt/WidgetSystem \
    --desksprite /tmp/perf-wt/DeskSprite --cybertasks /tmp/perf-wt/CyberTasks
tools/perf/perf_run.py run all --repeat 2 --worktree … --desksprite … --cybertasks …   # ~2.7 h
tools/perf/perf_run.py compare perf/results/<new>.json            # against perf/baseline.json
tools/perf/perf_run.py spread perf/results/*-ds-awake*.json        # run-to-run spread
tools/perf/perf_run.py baseline perf/results/<runs>.json           # write a new baseline
tools/perf/floor_run.py                                            # probe-window variants
```

Options: `--cycles/--phase/--settle/--warmup`, `--theme` comes from the scenario, `--env K=V`
passes environment to the host (e.g. `WEBKIT_DISPLAY_REFRESH_THROTTLE_FPS=72`), `--no-freeze`
makes phase B "hidden" only (what hiding really costs), `--load cpu:N|gfx` adds a synthetic
background load (noise experiments), `--keep-dirs` keeps the instance's scratch dirs.

Each run writes `perf/results/<date>-<sha>-<scenario>.json` (every phase, every metric) and a `.md`
summary. `compare` exits 1 on a regression.

Your instance shows on the real desktop while it runs (expanded scenarios cover the screen for a
few minutes), so run the full set when the desktop is free.
