# WidgetSystem ticket tracker

A Jira-style workflow for the WidgetSystem dev team: **developer**, **QA tester** and **code reviewer**
agents, coordinated by the WidgetSystem session (the PM). Covers the host (`widgetsystem/`), the shell
(`shell/`), the themes, the built-in widgets (clock, sysmon, Mochi, fsck), CyberTasks and the solo runner.

**Statuses:** `Open` → `In Progress` → `In Review` (developer done) → `Ready for QA` (reviewer approved)
→ `Accepted` (QA verified) or `Reopened` (back to the developer, with the reason).

**Rules:**
- Only QA sets `Accepted`.
- Only the reviewer moves `In Review` → `Ready for QA`. Otherwise the reviewer sets `Changes requested`.
- Every change of status adds a line to the ticket's **History**: `date · role · status · note`.
- QA files new tickets as `WS-<n>` with type, severity, steps or observation, evidence and acceptance criteria.
  Other testers (e.g. the DeskSprite QA, for fsck/Mochi) also file `WS-<n>` here: re-read the file and take
  the next free number.
- Severity: **High** = broken or confusing core flow (or a safety hole) · **Medium** = visible bug or notable
  CPU/GPU cost · **Low** = polish.

**How QA tests** (so fixes can be re-tested the same way):
- An isolated instance run from a git worktree of HEAD: `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_RUNTIME_DIR`
  and `XDG_CACHE_HOME` point into a scratch dir, and the port is set with `--port 47881` (or `"port"` in that
  config.json). There is no `WIDGETSYSTEM_PORT` variable.
- Driven with `bin/widgetctl eval/snapshot/add/send` using the same env; demo data only.
- Window stacking and input region are read with `_NET_CLIENT_LIST_STACKING` and `XShapeGetRectangles`
  (ctypes on libX11/libXext). Real clicks are XTest events inside XWayland.
- Performance is measured as A/B: the scenario on vs off in the QA instance, alternated 3 times, 10 s each,
  after 3 s settling. Columns: QA web process %CPU (of one core), QA host (python) %CPU, Xwayland %CPU,
  gnome-shell %CPU, whole-system busy %, Intel iGPU busy = 1 − Δrc6/Δt (card2), NVIDIA util % / power W.
  `userWS` is the user's own instance (host + its web process), which shows whether the desktop was busy.
- Evidence files live in the QA scratchpad (`scratchpad/qa-ws/ev/…`); they are referred to by name.

**Test environment (round 1, 2026-11-21 and 2026-11-25):** GNOME Wayland, host via XWayland. On 11-21 one 1920×1080
laptop panel. On 11-25 two monitors: HDMI-1 1920×1080 at 0,0 and eDP-2 (primary) at 1920,0. The window lands at
the primary's origin + (66,32) because of the top bar and the dock, size 1854×1048. Commit 1d12783.

**Index (round 1, by severity):**
| ticket | sev | area | title |
|---|---|---|---|
| WS-1 | High | host/shell | Permission check can be spoofed with `{widget: …}` |
| WS-2 | Medium | Mochi | Head cut off when the nest is near the top edge |
| WS-3 | Medium | Mochi | Feed / Call home misses a nest high above |
| WS-4 | Medium | shell perf | Hidden widgets: rAF loop spins at 144 Hz |
| WS-5 | Medium | shell | Instances of a briefly missing widget are deleted at boot |
| WS-6 | Medium | host/shell | Off-screen widgets after a monitor/resolution change |
| WS-7 | Medium | CyberTasks/shell | 7D switch grows Week Plan off-screen |
| WS-8 | Medium | CyberTasks | 7D busy day: rows overlap |
| WS-9 | Medium | fsck | Dock status line invisible in Glass |
| WS-10 | Medium | host | First click flashes the layer above apps (~140 ms) |
| WS-11 | Medium | solo | GNOME settings read from an empty dconf |
| WS-19 | Medium | Mochi perf | Mochi ≈ 2.4 % web + 2.2 % host; 144 Hz wakeups |
| WS-12 | Low | shell | ✦ menu runs off the bottom edge |
| WS-13 | Low | clock | Analog ignores "Show seconds" (1 Hz repaints) |
| WS-14 | Low | fsck | Timeout logged as "restart declined" |
| WS-15 | Low | solo | run.sh log / start / empty-layout issues |
| WS-16 | Low | CyberTasks | Overdue badge hides the date |
| WS-17 | Low | docs | Docs vs reality |
| WS-18 | Low | polish | Small UX gaps |
| WS-28 | Low | shell | Click band of ~35 px around a moving creature (round 3) |
| WS-29 | Medium | host | Idle time, focused-window rect, above-apps creature window (for DS-24 break reminders) |
| WS-30 | Low | solo | `--solo DIR --port N` crashes (setup_solo skipped when a port is given) |
| WS-27 | Low | shell | No fade-in when showing hidden widgets (round 3) |
| WS-26 | Low | Mochi | Drops off its porch when following fsck / when the nest moves down (round 2) |
| WS-20 | Low | fsck | Docked mascot covers the neighbouring widget |
| WS-21 | Medium | host | `open` accepts any path (may launch .desktop/scripts) |
| WS-22 | Low | shell | `track()` disposer list grows forever |
| WS-23 | Medium | host perf | Every frame the layer paints costs ≈0.9 % of a core + 0.5 iGPU points, whatever changed |
| WS-24 | Medium | Navigator | Browse lists only 2 widgets; searching "clock" finds nothing (built-ins aren't there) |
| WS-25 | Medium | gallery | Widgets panel can add copies without limit but not remove them: show a count with + and × |

---

## WS-1 · Any widget can use another widget's `shell`/`network` permission by passing `{widget: …}`
- **Type:** Bug (security) · **Severity:** High · **Status:** Accepted · **Reporter:** QA
- **Observation:** `ctx.host` builds its request as `call(method, { widget: m.id, ...params })`
  (`shell/runtime.js`, `hostCall` in `makeCtx`). The caller's options are spread *after* the widget id, so
  `ctx.host.run(cmd, { widget: 'other-id' })` is checked against the other widget's permissions in
  `App._require_perm` (`widgetsystem/server.py`). A widget with no permissions can therefore run shell commands
  or fetch any URL as soon as *any* installed widget declares `shell`/`network`. This defeats the Navigator's
  install-time warning ("shell = run any command on your computer").
- **Steps:**
  1. Register two dev widgets: `hello` (no permissions) and `qa-shell` (`"permissions": ["shell"]`). Add `hello`.
  2. From `hello`'s ctx: `ctx.host.run('echo own-id')` → rejected, as expected.
  3. `ctx.host.run('echo spoofed-ok', { widget: 'qa-shell' })` → runs.
- **Evidence (2026-11-25):**
  `{"perms":[],"own":"Error: PermissionError: widget needs 'shell' permission in widget.json","spoof":{"code":0,"stdout":"spoofed-ok\n","stderr":""}}`
- **Related, for the docs at least:** all widgets share one page, so widget code can also read the API token from
  `location.search` and call `/api/run` directly. The permission check is advisory until widgets are isolated.
  `docs/WIDGET_API.md` §Host services presents it as enforced.
- **Acceptance:**
  - `hostCall` always sends the real widget id: it is spread last or set by the host, and a `widget` key in the
    options is ignored.
  - The repro above returns the PermissionError for both calls.
  - WIDGET_API.md says plainly what the permission check does and does not protect against, given the shared page
    and the token.
- **Dev notes (2026-11-25):**
  - **Root cause:** the server took the widget identity from the request body (`params["widget"]`), and
    `hostCall` spread the caller's options after `widget: m.id`, so any widget could name another one.
  - **Fix:** privileged calls are bound to a capability key, not to a widget id.
    - `server.py`: `instance.grant {instance, widget}` issues one key per widget instance (a re-grant retires the
      instance's previous key); `instance.revoke {cap}` retires one. `_require_perm` finds the widget from
      `params["cap"]` and ignores `params["widget"]`. Without a valid key, `run`/`fetch` raise the PermissionError.
    - `runtime.js` `makeCtx`: `run`/`fetch` go through `privCall`, which gets the instance's key lazily
      (`instance.grant` on the first privileged call) and sends `{...opts, widget: m.id, cap}`. `hostCall` spreads
      `widget: m.id` last too. `unmount()` revokes the key, so a remount gets a fresh one.
    - Other routes checked: `run` and `fetch` were the only permission-gated ones. `notify`, `open`, `stats`, `apps`,
      `desktopItems` and `host.*` don't read a widget id at all, so there is nothing to spoof. Small hardening while
      there: `open` refuses a value starting with `-` (xdg-open would read it as an option), and `notify-send` gets
      `--` before the title. `storage.*` takes a client-supplied scope, so one widget can read another's storage.
      That's the same shared-page limit as below; left as is and documented.
    - Docs: WIDGET_API §Host services now says what the check protects against (one widget borrowing another's
      permission through `ctx.host`) and what it doesn't (all widgets share one page, so code can reach the token;
      it's not a sandbox). This covers WS-17 item 5.
  - **Limit (decision for the PM):** `instance.grant` is shell-only by convention. Widget code in the same page can
    still reach the page token and mint a key. Real enforcement needs isolated widgets (a per-widget origin or iframe
    with its own token), which is a larger design change.
  - **Verification:**
    - Regression test `tests/test_permissions.py` (stdlib unittest; starts the core on a free port with throw-away
      XDG dirs): 7 tests pass, including "a widget without shell can't run" and the spoofed-id repro for `run` and
      `fetch`. Run: `python3 tests/test_permissions.py`.
    - Live repro in the dev instance (port 47852) through `ctx.host`: `own` → PermissionError; `spoof`
      (`{widget: 'qa-shell'}`) → PermissionError; spoofed fetch → PermissionError (network); `qa-shell`'s own `run`
      → `qa-own-ok`. After a remount, `qa-shell` runs again with a new key, and its old key is refused.
  - **Files:** `widgetsystem/server.py` (`App.__init__` caps; `_grant`/`_require_perm`; `instance.grant`/`revoke`
    routes; `open`/`notify` hardening), `shell/runtime.js` (`makeCtx` `hostCall`/`privCall`, `ctx.host.run/fetch`,
    `unmount()` revoke), `docs/WIDGET_API.md` (§Host services paragraph), `tests/test_permissions.py` (new).
- **Review (2026-11-26):**
  - **The fix itself is correct.**
    - `_require_perm` (`widgetsystem/server.py`) now resolves the widget only from `params["cap"]`, and a
      `widget` field is ignored.
    - `privCall` (`shell/runtime.js` `makeCtx`) always grants for its own `inst.id`/`m.id`, and `hostCall`
      spreads `widget: m.id` last.
    - `run` and `fetch` are the only permission-gated routes. No other route reads a client widget id: the only
      other use is the ctl `add` command, which isn't a permission check.
    - Nothing in the shell, `bin/` or the core calls `run`/`fetch` outside `ctx.host`, so nothing else needed a
      key.
    - Keys and commands are never logged: `[api] … failed` logs only the error.
    - The `open` `-` guard and `notify-send --` are right.
  - **Tests:** `python3 tests/test_permissions.py` passes 7/7. It runs on throw-away XDG dirs and a free port, and
    leaves no files in the repo (only gitignored `__pycache__`).
  - **Live, isolated instance (port 47871, own XDG dirs), test widgets `hello` (no permissions) and `qa-shell`
    (`shell`):**
    - through `ctx.host`: `hello` own run → PermissionError; spoofed `{widget:'qa-shell'}` run → PermissionError;
      spoofed fetch → PermissionError (network); `qa-shell`'s own run → `qa-own-ok`;
    - remount rotates the key: the old key is refused and the new ctx runs.
  - **Legitimate widgets:** CyberTasks and DeskSprite use neither `run` nor `fetch` and declare no permissions, so
    nothing changes for them. fsck's restart offer goes through `remount()`, which revokes and lazily re-grants.
  - **Key lifetime and races (non-blocking):**
    - *Overlapping grants.* `instance.grant` retires every key of the same instance id, and `privCall` never
      re-grants. If a mount's grant is still in flight at unmount and lands after the next mount's grant
      (`ThreadingHTTPServer` doesn't keep order), the new mount holds a dead key and all its privileged calls
      fail until the next remount. Shown deterministically against the API (a late grant for the same instance
      kills the newer key); not reproduced through the real remount path (0 failures in 25 run-then-remount
      cycles), because a remount takes far longer than a grant. Suggested: on a PermissionError from a call
      that sent a key, clear `inst.cap` and re-grant once; or have grant retire only keys from earlier mounts
      (a per-mount sequence number).
    - *Stale code after removal.* An unmounted ctx (lingering promise chain) can still call `privCall` and mint
      a key that is never revoked. Cheap guard: refuse in `privCall` when `!inst.mounted`.
    - *Page reload.* A full shell reload never runs `unmount()`, so the old page's keys stay valid in the core's
      memory. That's bounded and only usable by same-page code, so harmless in practice.
  - **The shared-page limit, verified.** From any widget's code:
    - `const { call } = await import('/shell/lib/bridge.js')` then `call('instance.grant', {instance: 'x',
      widget: 'qa-shell'})` and `call('run', {cmd, cap})` → the command ran;
    - another instance's key is readable via `window.__wsState.instances.get(id).cap`.
    Both are the limit the Dev notes describe. Moving the key into `makeCtx`'s closure (off the Instance)
    would be cosmetic hardening.
  - **Docs (WIDGET_API §Host services):** mostly honest ("It is **not a sandbox**…"), but two phrases oversell
    it:
    - "makes the Navigator's install-time warning mean something": a widget that declares no permissions can
      still get `shell` with the two lines above. The warning covers honest widgets only.
    - "could reach the page's API token": in practice no token handling is needed; importing the shell's bridge
      module is enough.
    The ticket's acceptance asks the docs to say plainly what the check doesn't protect against.
  - Out of scope, for a follow-up ticket: `open` is unpermissioned and accepts any path. `xdg-open` on a
    `.desktop` file or a script may launch it.
  - **Required change:**
    1. WIDGET_API §Host services: drop or qualify "makes the Navigator's install-time warning mean something".
       Say concretely that any widget can talk to the core directly (for example by importing the shell's
       bridge module) and so can obtain any permission. The permission list is a declaration the Navigator
       shows you, not an enforced boundary. "Asks for no permissions" does not make a widget safe.
- **Dev notes, review fixes (2026-11-26):**
  - **Docs (required change):** WIDGET_API §Host services now opens with "Permissions are a declaration, not a
    boundary". It says:
    - what the `ctx.host` check does;
    - that any widget can talk to the core directly (importing `/shell/lib/bridge.js` is enough) and so get any
      permission, and can read other widgets' state;
    - that every installed widget runs with full access to the core and the account, and "asks for no permissions"
      doesn't make it safe;
    - that real isolation would need a per-widget origin/iframe, which WidgetSystem doesn't do.
    The two overselling phrases are gone. The isolation design itself is left to the PM/user, not built.
  - **Race (a), late grant:**
    - Each mount gets `inst.mountSeq` (`Date.now()·1000 + counter`, so it grows across page reloads too), and
      `instance.grant` takes it as `mount`.
    - `_grant` retires only the instance's keys from earlier mounts, and refuses a grant older than an existing key
      ("stale grant"), so a late grant can no longer kill the newer key.
  - **Race (b), leftover code:** `privCall` throws "widget is not mounted" when the instance is unmounted or was
    remounted since that ctx was made, so leftover code can't mint a key.
  - **Verified:**
    - `tests/test_permissions.py` 8/8, including the new `test_late_grant_from_an_earlier_mount_is_refused`.
    - Live (port 47852): run → `one`; remount; the old ctx's run → "widget is not mounted"; the new ctx's run → `two`;
      spoofed `{widget:'qa-shell'}` from `hello` → PermissionError.
  - **Files (added hunks):** `widgetsystem/server.py` (`_grant` mount check, `instance.grant` passes `mount`),
    `shell/runtime.js` (`mountCounter` + `mountSeq` in `mount()`, `privCall` guard and `mount` param),
    `docs/WIDGET_API.md` (the §Host services paragraph rewritten), `tests/test_permissions.py` (new test).
  - **Follow-ups filed:** WS-21 (`open` accepts any path), WS-22 (`track()` list grows).
- **Review, round 2 (2026-11-27):**
  - **Docs are honest now.** §Host services opens with "Permissions are a declaration, not a boundary" and says
    plainly:
    - any widget can talk to the core directly (importing `/shell/lib/bridge.js`) and get any permission;
    - every installed widget has full access to the core and the account;
    - "asks for no permissions" doesn't make it safe;
    - real isolation would need a per-widget origin.
    The overselling phrases are gone.
  - **Late grant:** `_grant` (`widgetsystem/server.py`) retires only the instance's keys from earlier mounts and
    refuses a grant older than an existing key. `mountSeq` = `Date.now()·1000 + counter` stays below 2^53, so
    float comparison is exact. Concurrent `privCall`s within one mount share the one grant promise.
  - **Leftover code:** `privCall` (`shell/runtime.js`) throws when `!inst.mounted` or the instance was
    remounted since that ctx was made.
  - **Tests:** `python3 tests/test_permissions.py` passes 8/8.
  - **Live, isolated instance (port 47871, own XDG dirs), test widgets `hello` (no permissions) and `qa-shell`
    (`shell`):**
    - `qa-shell` run → `one`; remount; the old ctx's run → "qa-shell: widget is not mounted"; the new ctx's run →
      `two`;
    - spoofed `{widget:'qa-shell'}` from `hello` → PermissionError;
    - a grant replayed with the earlier mount number → "stale grant: the widget was remounted", and the current
      key still works afterwards.
  - Minor (non-blocking): `mountSeq` relies on the wall clock, and a shell page reload doesn't revoke the old
    page's keys. If the clock steps back between reloads, that instance's grants are refused as stale until the
    clock passes the old value. A server-side page epoch, or clearing keys when a shell boots, would remove the
    dependency.
  - Verdict: Ready for QA.
- **QA (2026-11-27):**
  - Tested on a frozen snapshot: a worktree of 1d12783 with the working-tree diff of 2026-11-27 13:35 applied (includes the in-progress WS-19 Mochi work) plus the untracked tests/, shell/lib/perf.js and tools/perf. Isolated instance on port 47881, all four XDG dirs in a scratch dir, demo data only, host paint counter on (`WIDGETSYSTEM_PERF_FRAMES`). Perf A/B: alternating AB/BA, 3 s settle, then the sample; values are % of one core, mean of A vs mean of B, and the paired A−B with a 95 % CI.
  - `python3 tests/test_permissions.py`: 8 tests, OK.
  - Original repro through `ctx.host`, from `hello` (no permissions): own `run` → PermissionError (shell); spoofed
    `run(…, {widget:'qa-shell'})` → PermissionError (shell); spoofed `fetch(…, {widget:'qa-shell'})` →
    PermissionError (network). `qa-shell`'s own `run` → `qa-shell-own`.
  - Documented limit confirmed: from widget code, `import('/shell/lib/bridge.js')` + `instance.grant` + `run` still runs
    a command (`via-bridge`). WIDGET_API §Host services now says exactly this ("Permissions are a declaration, not a
    boundary … Every installed widget runs with full access to the core and to your account"), and NAVIGATOR.md says
    widgets aren't sandboxed. That satisfies the docs criterion.
  - Legitimate use: a `shell` widget that crashes on mount → fsck offers Restart → clicked → the widget remounts and its
    `run` works with the new key (`after-fsck-restart`); fsck logs `error qa-shell: EXIT 0`. CyberTasks (Day + Week,
    adding a job) and DeskSprite (chill) mount and work from worktrees of their HEADs, with no errors in the log.
    (A DeskSprite fight wasn't started: it calls `ctx.host.focus`, which would take focus in the user's session.)
  - Perf: no runtime cost expected (one grant per privileged widget mount); no difference visible in the runs below.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Review · capability key per instance; server ignores client widget ids; regression test
  - 2026-11-26 · Reviewer · In Progress · code fix verified (tests 7/7, live repro refused, remount rotates keys); changes requested: docs overstate what the permission check guarantees
  - 2026-11-26 · Dev · In Review · review fixes: honest permission docs, per-mount grant sequence, no keys for unmounted code
  - 2026-11-27 · Reviewer · Ready for QA · round 2: docs honest; per-mount sequence and not-mounted refusal verified live; tests 8/8
  - 2026-11-27 · QA · Accepted · spoof refused for run and fetch, tests 8/8, docs honest about the shared page, fsck restart + CyberTasks + DeskSprite work

## WS-2 · Mochi's head is cut off when the nest sits near the top edge (and its bubble covers the nest)
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA (also seen by the user)
- **Observation:** Mochi stands with its feet on the nest's top edge (`pet.y = home.y`; the creature is 50 px tall
  with `margin-top: -50px`). With the nest at y < 50, the top of Mochi is above the window. The host lets a widget
  go up to y = 0 (`moveTo` clamps `y ≥ 0`), and `freeSpot()` starts at y = 24. The greeting bubble is clamped to
  `y ≥ height + 6`, so it lands on the nest's title row instead. fsck already handles this case: `dockSpot()`
  stands it beside the dock when the dock is near the top. Mochi has no equivalent.
- **Steps:** move the Mochi nest to (400, 24) (drag it there or `frame.moveTo`), then Reload widget.
- **Evidence:** creature rect `{"x":482,"y":-26,"w":56,"h":50,"bottom":24}`, nest `{"x":400,"y":24}`; only the
  lower half of Mochi is visible and the "hi, I'm Mochi!" bubble overlaps the nest header (`ev/03-mochi-top-crop.png`).
- **Acceptance:**
  - With the nest at y = 0…60, Mochi is fully visible: it stands beside the nest (like fsck) or the nest can't go
    that high.
  - Mochi's jumps from a high nest don't leave the window. Today a jump in place peaks at bottom = −25, so Mochi
    disappears completely.
  - The bubble never covers the nest's header.
- **Dev notes (2026-11-26):**
  - **Root cause:** home was always the nest's top (`pet.y = home.y`), the host lets the nest go up to y = 0, and
    nothing kept Mochi's 50 px body or its bubble inside the window. `say()` pushed a bubble that didn't fit above
    its speaker down over it.
  - **Fix (`widgets/pet/main.js`):**
    - Constants `TALL`/`HEAD`/`ROOM`.
    - `porch()`/`homeSpot()`: when the nest's y < 120 (no room for Mochi plus a bubble), Mochi lives on an 80 px porch
      beside the nest at its bottom edge. This is fsck's `dockSpot()` idea; the porch goes on the right if there is
      room, otherwise the left.
    - `updatePlatforms`: surfaces with y < 120 are not stood on.
    - The feet never go above `HEAD` (54): ceiling clamp in `step()`, a clamp while dragging, and the double-click
      jump is capped so its peak stays inside.
    - Mochi now tracks the platform it stands on (`pet.on`, `standing()`/`groundY()`) and follows it however far it
      moved between checks, and `updatePlatforms` wakes the loop at once when it moved. Before, any brisk drag of the
      nest dropped Mochi through it (it only followed moves under 3 px, checked every 250 ms). When the nest is
      dragged up into the top band with Mochi on it, Mochi hops to the porch (`goHome()`, with the WS-3 retry).
  - **Fix (shell):** `say()` in `shell/runtime.js` hangs a bubble below its speaker when there's no room above
    (`.ws-bubble.below` in `shell/shell.css`).
  - **Verified** (dev instance, port 47852):
    - Nest at (400, 24) + Reload widget: creature rect `{x:632, y:124, bottom:174}`, fully visible on the porch.
      The greeting bubble is at y 80–114, below the nest header (which ends at ~56), in Night Cron. In Glass a
      two-line bubble is at y 64–114: header clear, overlapping only the right end of the stat bars.
    - A double-click jump from the porch peaks at top = 12 (it used to leave the window).
    - Nest dragged from y = 400 to 24 in 40 px steps every 250, 120 and 30 ms with Mochi on it: Mochi ends on the
      porch every time (before the `pet.on` change it fell to the floor at 120 and 250 ms). Dragged down to 800,
      Mochi stays on the nest.
  - **Files:** `widgets/pet/main.js` (constants; `porch`/`homeSpot`/`updatePlatforms`; `standing`/`groundY`/`onAt`;
    start position; `step()` ceiling and ground branch; 250 ms timer check; drag clamp; double-click cap),
    `shell/runtime.js` (`say()` placement: `under`/`below`), `shell/shell.css` (`.ws-bubble.below`).
- **Review (2026-11-27):**
  - Code (`widgets/pet/main.js`):
    - `porch()`/`homeSpot()` put home beside a nest whose y < `ROOM`;
    - `updatePlatforms` drops surfaces in the top band and follows the platform Mochi stands on (`pet.on`);
    - the ceiling clamp, drag clamp and double-click cap keep the head inside.
    The `say()` change (`shell/runtime.js`) hangs a bubble below its speaker when there's no room above
    (`.ws-bubble.below`).
  - **Live, isolated instance (port 47871):**
    - Nest moved to (400, 24) and the widget reloaded: Mochi stands on the porch right of the nest at
      y 124–174 (bottom = the nest's bottom edge), fully visible. The greeting bubble is at y 80–114, clear of
      the nest's header; it overlaps only the right end of the stat bars.
    - Double-click jump from the porch: the highest point is top = 4, inside the window.
    - A bubble whose anchor is at y = 8 is placed below it (y 28–62, class `below`).
  - Notes (non-blocking):
    - Widgets in the top band (the stock clock and sysmon at y = 24) are no longer platforms. That's intended,
      but Mochi can't visit them any more.
    - If the nest is moved down out of the top band while Mochi is on the porch, the porch disappears and
      Mochi falls to the floor instead of hopping onto the nest. `goHome()` when the porch vanishes under it
      would be friendlier.
  - Verdict: Ready for QA.
- **QA (2026-11-27):**
  - Tested on a frozen snapshot: a worktree of 1d12783 with the working-tree diff of 2026-11-27 13:35 applied (includes the in-progress WS-19 Mochi work) plus the untracked tests/, shell/lib/perf.js and tools/perf. Isolated instance on port 47881, all four XDG dirs in a scratch dir, demo data only, host paint counter on (`WIDGETSYSTEM_PERF_FRAMES`). Perf A/B: alternating AB/BA, 3 s settle, then the sample; values are % of one core, mean of A vs mean of B, and the paired A−B with a 95 % CI.
  - Original repro, nest at (400, 24) + Reload widget: Mochi `{x:632, y:124, bottom:174}` on the porch right of the
    nest, fully visible; the greeting bubble at y 90–114, clear of the nest header (`ev/ws2-nest-top-crop.png`).
  - Nest at y = 0 → Mochi bottom 150; y = 60 → bottom 210; both fully visible.
  - Double-click jump from the porch: highest point top = 32.
  - Nest dragged from y = 400 to 24 in 40 px steps every 120 ms with Mochi on it: Mochi ends on the porch
    (`bottom 174`).
  - Two leftovers, filed as WS-26 rather than reopening this ticket (the acceptance is met):
    - with fsck awake, Mochi walks off the narrow porch and drops to the floor (twice in 60 s runs);
    - moving the nest back down below the top band drops Mochi from the porch to the floor (the reviewer's note).
  - Perf, Mochi shown vs empty layer, 6 × 10 s: web 1.62 vs 0.80 (+0.82 ±0.21), host 1.42 vs 1.00 (+0.42 ±0.22),
    Xwayland +0.65 ±0.14, host paints 0.95/s vs 0. In round 1 Mochi cost +2.4 web / +2.2 host, so it's clearly cheaper
    (part of that is the in-progress WS-19 work in the snapshot).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Progress · porch beside a high nest, head room clamp, bubble flips below; to verify
  - 2026-11-26 · Dev · In Review · porch beside a high nest, head room, platform following; verified
  - 2026-11-27 · Reviewer · Ready for QA · porch beside a high nest, head room and bubble-below verified live
  - 2026-11-27 · QA · Accepted · Mochi fully visible on the porch at nest y 0/24/60, bubble clear, jump stays inside; leftovers filed as WS-26

## WS-3 · Feed / "Call home" can't get Mochi back onto a nest that is high above it
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** `jumpTo()` (`widgets/pet/main.js`) picks a flight time `T` so Mochi passes through the target
  point at time `T`. For large height differences, Mochi is still *rising* at `T`. The landing test needs
  `vy > 0` (falling), so Mochi flies past the target, keeps its horizontal speed, bounces off the screen edge and
  lands on the floor somewhere else. "nom nom" and the food bonus happen anyway.
- **Steps:** nest at (400, 24); drop Mochi on the floor at x ≈ 1400; press 🍎 (or `widgetctl send pet '{"feed":true}'`).
- **Evidence (trajectory, ms / x / feet-y; nest spans x 400–620, top y = 24):**
  `[101,1428,1048] [528,1047,437] [952,674,113] [1160,492,55] [1368,309,62] [1784,68,289] [2408,327,1048]`.
  Mochi never gets above y = 55. It crosses the nest's x range below the nest top, overshoots to the left edge
  and ends on the floor at x = 327. Same result on 2026-11-21 from x = 1380 (peak 56, landed at x = 297).
- **Acceptance:**
  - Feed and Call home land Mochi on its nest from anywhere on screen, including a nest at the top: arrive while
    descending, or walk/climb when the jump is too high.
  - The food bonus applies only when Mochi actually reached the food.
- **Dev notes (2026-11-26):**
  - **Root causes, three:**
    1. `jumpTo()` fixed the flight time, so for targets more than ~227 px above, Mochi was still rising at the
       target.
    2. `step()` added gravity to the velocity before moving, losing 0.5·G·dt² (~0.47 px) per frame, ~22 px over a
       climb, so even a correct aim fell short.
    3. A jump started while walking kept the walk target, so Mochi walked on after landing (off the porch).
  - **Fix (`widgets/pet/main.js`):**
    - `jumpTo()` uses T ≥ the time at which Mochi passes the target already falling at 160 px/s
      (`T = (v + sqrt(v² − 2·G·dy)) / G`) and clears `pet.target`. Targets are clamped to `HEAD`.
    - `step()` integrates exactly: `y += vy·dt + ½·G·dt²`, then `vy += G·dt`.
    - Feed, Call home and the nest-hop use `goHome()`. If home moved during the flight, Mochi hops again on landing
      (`homing`, up to twice); dragging Mochi cancels it.
    - Food: `feed` puts food at home for 6 s (`food`, `ctx.after`). `eat()` runs on landing and only when Mochi is at
      home, so the +25 and "nom nom" need an actual arrival.
  - **Verified** (nest at (400, 24), porch top y = 174):
    - Feed with Mochi dropped on the floor at x = 1400 and x = 60: lands on the porch (`[652,174]`, `[662,174]`); the
      apex at y 166 sits just above the target. Food 79.9 → 100.
    - Feed fired 1.2 s after dropping Mochi at x = 1800 / 1100 / 300, while it was still falling or walking: lands on
      the porch all three times; food 40 → 65.
    - Feed, then carry Mochi away mid-flight to the floor: no bonus (food stays 40).
  - **Files:** `widgets/pet/main.js` (`jumpTo`; `goHome`/`homing`; `step()` integration and landing; `food`/`atHome`/
    `eat`; `actions.feed`/`call`; drag cancels homing).
- **Review (2026-11-27):**
  - Code:
    - `jumpTo` picks T ≥ (v + √(v² − 2·G·dy)) / G, which is exactly the condition for still falling at ≥ 160 px/s
      at the target. So the apex is only v²/2G ≈ 8.5 px above it.
    - `step()` integrates exactly (`y += vy·dt + ½G·dt²`, then `vy += G·dt`).
    - `homing` retries at most twice, and a drag cancels it.
    - `eat()` runs only on landing at home; the food timer comes from `ctx.after` and is cancelled when eaten.
  - **Live, isolated instance (port 47871), nest at (400, 24), so home is the porch (top y 174):**
    - Mochi carried to the floor at x ≈ 1490, then 🍎: it flew `[1463,989] → [1130,409] → [826,179] → [642,174]`
      and stayed on the porch. The lowest bottom was 166 (apex 8 px above the porch). Food 40 → 65.
    - 🍎, then Mochi carried away to the floor 0.45 s into the flight: no bonus (food stays 40).
  - With a high nest, "lands on its nest" now means its porch (WS-2). That's consistent with the acceptance's
    intent.
  - Verdict: Ready for QA.
- **QA (2026-11-27):**
  - Tested on a frozen snapshot: a worktree of 1d12783 with the working-tree diff of 2026-11-27 13:35 applied (includes the in-progress WS-19 Mochi work) plus the untracked tests/, shell/lib/perf.js and tools/perf. Isolated instance on port 47881, all four XDG dirs in a scratch dir, demo data only, host paint counter on (`WIDGETSYSTEM_PERF_FRAMES`). Perf A/B: alternating AB/BA, 3 s settle, then the sample; values are % of one core, mean of A vs mean of B, and the paired A−B with a 95 % CI.
  - Original repro, nest at (400, 24) (home = the porch, top y 174), Mochi dropped on the floor, then 🍎:
    - from x = 1400: `[1376,986] → [969,280] → [776,170] → [647,174]`, stays on the porch; lowest point 166 (8 px
      above the target); food 80 → 100;
    - from x = 1800: lands on the porch (`[653,174]`); lowest point 166;
    - from the left (x = 220): lands on the porch (`[668,174]`) and then walked off it ~2 s later with fsck awake
      (WS-26, not a WS-3 failure).
  - Food only on arrival: food set to 40, 🍎, Mochi carried away 0.45 s into the flight → food stays 40; a normal 🍎
    afterwards → lands on the porch, food 65.
  - Test note: synthetic pointer events need `pointerId: 1`. Other ids make `setPointerCapture` throw
    (`NotFoundError`, `widgets/pet/main.js` pointerdown), and the drag silently doesn't happen. Real mice are id 1.
  - Perf: see WS-2 (same Mochi A/B).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Progress · jumpTo arrives descending, food only on arrival; to verify
  - 2026-11-26 · Dev · In Review · arc arrives descending (exact integration), retry, food on arrival; verified
  - 2026-11-27 · Reviewer · Ready for QA · arc arrives descending (exact integration) and food only on arrival, verified live
  - 2026-11-27 · QA · Accepted · feed from far away lands on the porch from x 1400/1800/220, no bonus when carried away mid-flight

## WS-5 · Instances whose widget is missing at startup are deleted from the layout for good
- **Type:** Bug (data loss) · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** `boot()` (`shell/runtime.js`) skips layout entries whose widget isn't in the registry, then
  calls `saveLayout()`, which writes the layout without them. A widget that is briefly unavailable at login disappears
  from the desktop permanently: a manifest with a syntax error while you edit it, a dev folder on an unmounted
  drive, or a repo mid-checkout. Its position, size, per-instance settings and style are lost. Its per-instance storage
  (`storage/i-<id>.json`) stays behind as an orphan.
- **Steps:**
  1. Register a dev widget, add an instance, `widgetctl quit`.
  2. Break its `widget.json`, start WidgetSystem, fix `widget.json`.
- **Evidence (2026-11-25, repeated from 11-21):** before the restart `hello-1yr3l at 1450,500`. After starting with
  the broken manifest and fixing it, `widgetctl list` no longer shows the instance, `layout.json` has 0 `hello`
  entries, and `storage/i-hello-1yr3l.json` still exists.
- **Acceptance:**
  - Unknown instances are kept in the saved layout (marked missing) and come back when the widget reappears
    (`widgets` event or next start).
  - Optionally a placeholder frame says "widget X not found".
  - Storage is only deleted when the user removes the instance.
- **Dev notes (2026-11-26):**
  - **Root cause:** `boot()` skipped layout entries whose widget wasn't registered, and the next `saveLayout()` wrote the
    layout without them.
  - **Fix (`shell/runtime.js`):**
    - `missingManifest()` stub; `Instance` falls back to it, and `mount()` shows a placeholder ("“id” isn't available.
      Its place and settings are kept…") via `showMissing()`. The stub has no Duplicate entry and isn't expandable.
    - `boot()` keeps such instances (with a warning), so `saveLayout()` keeps their cfg: position, size, settings,
      style.
    - The `widgets` event remounts placeholders whose widget is back; `remount()` refreshes the edit-mode name.
      Storage is only deleted when the user removes the instance (Remove still works on the placeholder).
  - **Verified** (QA's repro, port 47852):
    - Before the restart: `hello-ab08g` at 1450,500 with settings `{note:'keep me'}` and storage `k = v`.
    - Started with a broken `widget.json`: placeholder frame at the same rect, settings kept, `layout.json` still has
      the entry, `storage/i-hello-ab08g.json` kept.
    - After fixing `widget.json`, the widget came back within ~2.5 s without a restart: the real content is mounted,
      the rect is unchanged, `storage.get('k') = 'v'`, settings kept.
  - **Files:** `shell/runtime.js` (`missingManifest`, `Instance` constructor fallback, `mount()` early return,
    `showMissing()`, `remount()` edit-name line, `widgets` event, `boot()` loop).
- **Review (2026-11-27):**
  - Code (`shell/runtime.js`):
    - `missingManifest()` stub, `boot()` keeps the instance, `mount()` returns early with `showMissing()`;
    - the `widgets` event remounts placeholders whose widget is back;
    - a placeholder never reaches `makeCtx`, so it gets no ctx and no capability key (WS-1).
  - **Live, isolated instance (port 47871), dev widget `hello` with setting `note: 'keep me'` and storage
    `k = v`:**
    - Restarted with a broken `widget.json`: the instance is kept as a placeholder at the same rect (1018,24
      260×180) with its settings. The frame says "“hello” isn't available. Its place and settings are kept…".
      `layout.json` keeps the entry, `storage/i-hello-….json` is kept, and the log warns "kept as a
      placeholder".
    - Manifest fixed: the widget came back within ~4 s without a restart: same rect, `note` kept, `storage k =
      v`.
    - Breaking the manifest while the widget runs leaves the running instance alone; it turns into a
      placeholder only on the next start.
    - Removing a placeholder (restarted with the broken manifest, then `widgetctl remove`): the layout entry and
      `storage/i-hello-….json` are both deleted.
  - Verdict: Ready for QA.
- **QA (2026-11-27):**
  - Tested on a frozen snapshot: a worktree of 1d12783 with the working-tree diff of 2026-11-27 13:35 applied (includes the in-progress WS-19 Mochi work) plus the untracked tests/, shell/lib/perf.js and tools/perf. Isolated instance on port 47881, all four XDG dirs in a scratch dir, demo data only, host paint counter on (`WIDGETSYSTEM_PERF_FRAMES`). Perf A/B: alternating AB/BA, 3 s settle, then the sample; values are % of one core, mean of A vs mean of B, and the paired A−B with a 95 % CI.
  - Original repro across a restart: `hello-xk126` at 1450,300 220×120, settings `{note:'keep me'}`, storage `k = v`;
    `widgetctl quit`; manifest broken; started. The instance is kept as a placeholder at the same rect with its
    settings; the frame says "“hello” isn't available. Its place and settings are kept. It comes back when the widget
    is found again." (`ev/ws5-placeholder-crop.png`); `layout.json` keeps the entry; `storage/i-hello-xk126.json`
    kept; log: "widget hello not found; instance hello-xk126 kept as a placeholder".
  - Manifest fixed: the real widget was back within ~1 s without a restart: same id and rect, `note` kept,
    `storage k = v`.
  - Perf: a placeholder has no ctx, timers or loops (no `makeCtx`), so it can't paint after it's drawn. No separate A/B.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Progress · placeholders for missing widgets; to verify
  - 2026-11-26 · Dev · In Review · placeholders keep missing-widget instances; revive live; verified
  - 2026-11-27 · Reviewer · Ready for QA · placeholders keep rect/settings/storage, revive live, and removal still deletes storage; verified live
  - 2026-11-27 · QA · Accepted · placeholder keeps rect/settings/storage across a restart; widget revives ~1 s after the fix

## WS-6 · Widgets saved outside the current screen stay unreachable (monitor/resolution change; primary monitor only)
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** positions are clamped only while dragging (`moveTo`/`startDrag`). Nothing clamps at boot, on the
  `host` event or on window `resize`. The host only covers the primary monitor (`_place` → `get_primary_monitor()`),
  and `monitors-changed` re-places the window. So a layout saved on a wider or second screen leaves widgets
  off-screen after unplugging a monitor, changing the resolution or changing the primary monitor. Edit mode doesn't
  show them, and their menu (Remove) can't be reached. Only `widgetctl remove` or editing layout.json helps.
- **Steps:** with WidgetSystem stopped, set the clock's `x` to 2400 in layout.json (as saved on a 2560 px-wide
  screen), start, open edit mode.
- **Evidence:** `{"iw":1854,"clock":{"x":2400,"y":300,"w":300,"h":176},"editMode":true}`: the clock is invisible
  and stays there. Layout file: `ev/layout-before-restart.json`.
- **Note:** on 2026-11-25 a second monitor (HDMI-1, left of the laptop) was attached. The host stayed on the primary
  only, and widgets can't be moved to the other monitor. That is a limitation rather than a bug. The README doesn't
  mention it, and it should.
- **Acceptance:**
  - At boot and on every `host`/resize event, frames are pulled back so at least their title area (≥ 40 px) is on
    screen. The saved position can be kept to restore when the bigger screen returns.
  - The README states the primary-monitor-only behaviour.
- **Dev notes (2026-11-27, in progress: code in place, needs a live check):**
  - **Fix (`shell/runtime.js`):** `fitAll()` runs at boot, on every `host` event and on window `resize`. It calls
    `Instance.fitOnScreen()` (shared with WS-7) in 'soft' mode: at least a 40 px strip and the title row on screen (the
    limits a drag has). The saved position stays in `cfg.home`, so the frame returns when the bigger screen does.
    `cfg.fit` remembers whether a 'full' (WS-7) fit moved it.
  - **README:** a short note under "Run": primary monitor only; off-screen widgets are pulled back and return later.
  - **Next step:** QA's repro: with WidgetSystem stopped, set the clock's `x` to 2400 in `layout.json`, start, check the
    clock is within reach and `cfg.home` = `{2400,…}`. Then simulate the screen growing back (the window `resize`
    path), and check a 7D-shifted Week Plan doesn't jump back off screen after a restart.
  - **Multi-monitor:** not built (ask first). Design proposal in the PM report.
  - **Files:** `shell/runtime.js` (`fitAll()` above `freeSpot`; `host` event; `boot()` call + `resize` listener;
    `fitOnScreen()` 'soft' mode), `README.md` (Run section note).
- **Review notes on the shared fit code (2026-11-27; ticket still In Progress, status unchanged):**
  - `fitAll()` (boot, `host` event, window `resize`) runs `fitOnScreen()` in the stored mode, or 'soft'.
  - Live (isolated instance, port 47871): Mochi's nest saved at x = 2400 on the 1854 px layer came back at
    x = 1814, with `home {2400, 798}` and `fit: 'soft'`.
    - Only a 40 px strip of the 220 px nest is on screen. That's reachable by drag, but easy to miss.
    - Mochi's home (the nest's centre, x ≈ 1924) stays off screen, and Mochi itself is clamped to the screen
      edge.
    - Consider bringing the whole frame on screen when it fits (like 'full') for the monitor-change case, while
      keeping `home` for the return.
  - Possible transient: `boot()` runs `fitAll()` before the GTK host's `host` event. If the window starts at a
    temporary size, frames are pulled in and then returned once the real size arrives (`home` is kept). Worth
    one look in QA's live check.
  - `home`/`fit` persist through `saveLayout()`, as intended.
- **Dev notes, review notes folded in (2026-11-28):**
  - **Whole frame when it can't be reached:** `fitOnScreen()`'s screen-change mode is now 'screen' (replaces 'soft').
    - A frame the user could still reach by dragging (a 40 px strip and its title row on screen) stays exactly where
      it is, even when parked half off screen on purpose.
    - A frame that can't be reached comes fully on screen (when it fits), so it and Mochi's nest are easy to find.
    - `home` is kept for when the bigger screen returns. 'full' (WS-7) is unchanged and still wins when `cfg.fit` says
      so.
  - **Mochi's home off screen:** `boot()` now runs `fitAll()` before mounting the widgets. Mochi was mounting at its
    nest's old off-screen position, got clamped to the screen edge and fell to the floor before the nest was moved.
  - **Boot transient:** `fitAll()` does nothing while the window's size differs from the size the host reports
    (`S.host.size`). The `resize` event that follows brings the real size and runs it.
  - **Live check** (dev instance, layer 1854×1048; layout edited while stopped: clock and Mochi's nest at x = 2400,
    a dev widget parked at x = −120 on purpose):
    - after starting: clock `{1554, 600, home {2400,600}, fit 'screen'}`, nest `{1634, 24, home {2400,24}}` (fully on
      screen), the parked widget untouched at −120. Mochi on its porch beside the nest `[1560,124–1616,174]`; before
      the boot-order fix it was on the floor.
    - simulated 2600 px screen (`innerWidth` + host size + `resize`): clock and nest back at x = 2400, `home` cleared.
    - after a reload at 1854: pulled in again with `home` {2400,…}.
    - Week Plan in 7D (WS-7 'full' fit at x = 914, `home` 1320) survives a restart unchanged, and PLAN still returns to
      x = 1320.
  - **Files:** `shell/runtime.js` (`fitOnScreen()` 'screen' mode; `fitAll()` size guard; `boot()` `fitAll()` before
    mounting), `README.md` (Run section note, from the first pass).
- **Review, round 4 (2026-11-28):**
  - Code (`shell/runtime.js`): 'screen' keeps a frame whose saved spot is still drag-reachable and otherwise clamps
    it fully on screen; `home`/`fit` are set only when the position differs and cleared when it's back; `moveTo()`
    and a user resize clear them; `resize()` still uses 'full' (WS-7), and `fitAll()` uses the stored `cfg.fit`, so a
    7D-fitted frame keeps 'full'. `fitAll()` runs before mounting, after mounting, on `host` and on `resize`.
  - Live (isolated instance from the snapshot, port 47873, layer 1854×1048; layout edited while stopped):
    - clock and Mochi's nest at x = 2400 → `{1554, 600, home {2400,600}, fit 'screen'}` and `{1634, 24, home
      {2400,24}}`, fully on screen; Mochi on its porch beside the nest; sysmon parked at x = −120 untouched; a frame at
      y = −50 → y = 0 with `home`; a 600 px frame with a WS-7 'full' home (x 1254, home 1320) unchanged.
    - `layout.json` right after boot has the same `home`/`fit` values, so they persist.
    - simulated 2600 px screen (`innerWidth` + `S.host.size` + `resize`): clock and nest back at 2400, the 'full'
      frame back at 1320, `home`/`fit` cleared. After a reload at 1854 they're pulled in again with `home` {2400,…}.
    - `S.host.size` equals the viewport from the first `state` call here, so the guard never blocked.
  - Notes (non-blocking):
    - **'full' is lost after a screen round trip.** Once the bigger screen restores a 'full'-fitted frame, `fit` is
      cleared. Back on the small screen, 'screen' finds it reachable and leaves it: the 600 px frame stayed at
      x = 1320, 66 px past the right edge. For a Week Plan in 7D that's WS-7's PLAN-off-the-edge case again, after
      unplugging a monitor twice. It stays reachable by drag, so not blocking. Keeping `fit: 'full'` until the user
      moves or resizes the frame would fix it.
    - **When could `fitAll()` never run?** Only if `S.host.size` stays different from the viewport. Today that needs
      either a WebView zoom (none is set) or a `host`/`resize` event that fires during `boot()`'s awaits:
      `listen(onEvent)` and the `resize` listener are attached at the end of `boot()`, so such an event is lost,
      `S.host` stays the stale `state` value, and every later `fitAll()` returns early until the next monitor
      change. The early return also skips `applyRect()` (the `host` event used to always re-apply rects and glass
      offsets). Attaching the `resize` listener before the awaits, or re-reading `state` once when the guard skips,
      would close it.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot, isolated instance on port 47874, layer 1854×1048. Layout edited while stopped,
    as if saved on a bigger screen: clock at (2400, 600), Mochi's nest at (2400, 24), sysmon parked half off screen on
    purpose at (−120, 400), a probe at (500, −50), and a Week Plan in 7D with WS-7's 'full' fit (x 914, home 1320).
  - **After starting:**
    - clock `{1554, 600}`, `home {2400,600}`, `fit 'screen'`: fully on screen;
    - nest `{1634, 24}` (right edge 1854), `home {2400,24}`; Mochi on its porch beside it `[1567,124 – 1623,174]`, not
      on the floor;
    - sysmon untouched at −120 (still reachable by drag, as designed);
    - probe `{500, 0}`, `home {500,−50}`;
    - Week Plan unchanged `{914, 250}`, `fit 'full'`.
    `layout.json` right after boot holds the same `home`/`fit` values (`ev/ws6-layout-before.json` is the edited
    input).
  - **Screen grows back** (simulated: `innerWidth` + `S.host.size` = 2600, `resize`): clock and nest back at x = 2400
    with `home`/`fit` cleared; the Week Plan back at 1320. **Back to 1854** (same simulation, no reload): clock and
    nest pulled in again (`{1554,600}`, `{1634,24}`) with `home {2400,…}`. A reload at 1854 gives the same.
  - README §Run says the layer covers the primary monitor only and off-screen widgets are pulled back.
  - **Not blocking, filed as WS-31:** the reviewer's "'full' is lost after a screen round trip", confirmed with the
    real Week Plan. After 2600 → 1854 (or 2600 → reload at 1854) it stays at `{1320, 250}` 940 wide: right edge 2260,
    PLAN button at x 2085, off screen. That's WS-7's original bug, now after a monitor round trip. It's still
    draggable by its visible part, so WS-6's own criterion (a reachable strip and the title on screen) holds.
  - Real monitor plug/unplug wasn't done (it would change the user's display); the same `host`/`resize` code paths
    were driven instead.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Progress · pull-back at boot/host/resize in place; live check next
  - 2026-11-27 · Reviewer · In Progress · review notes on the shared fit code (status unchanged): soft fit leaves a 40 px strip; Mochi's home can stay off screen
  - 2026-11-28 · Dev · In Review · unreachable frames come fully on screen (home kept); fit before mount; boot size guard; live check done
  - 2026-11-28 · Reviewer · Ready for QA · round 4: pull-in, home persistence, return on a bigger screen and 'full' frames verified live; notes: 'full' lost after a screen round trip, boot-race edge of the size guard
  - 2026-11-29 · QA · Accepted · off-screen frames pulled fully on screen at boot (home kept, persisted), return when the screen grows, pulled in again when it shrinks; parked frames untouched; 'full' round-trip issue split out as WS-31

## WS-7 · Week Plan's 7D switch grows the widget off the right edge (PLAN button out of reach)
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** 7D resizes the instance from 330 to 940 px at the same `x` (CyberTasks `src/week.js`,
  `ctx.frame.resize`). The host's `Instance.resize` clamps the size but never shifts the frame back on screen. A
  Week Plan in the right half of the screen (where `freeSpot()` puts new widgets) ends up with Fri–Sun, the header
  buttons and the PLAN button (the way back) off-screen.
- **Steps:** Week Plan at x = 1320 on the 1854 px-wide layer → click 7D.
- **Evidence:** `{"rect":{"x":1320,"y":250,"w":940,"h":360},"iw":1854,"planBtnLeft":2085}`
  (`ev/10-ct-week7d-crop.png`).
- **Acceptance:**
  - After any resize (`ctx.frame.resize`, 7D/PLAN, user resize), the frame is moved left/up as needed to stay
    fully on screen when it fits. This is best fixed in the host's `resize()` so every widget benefits.
  - Switching back to PLAN restores a sensible position.
- **Dev notes (2026-11-27):**
  - **Root cause:** `Instance.resize()` clamped the size but never moved the frame, so a widget that grows from the right
    half of the screen ends up partly off it.
  - **Fix (host, `shell/runtime.js`, so every widget benefits):** `resize()` calls `fitOnScreen('full')`. The whole
    frame moves left/up as needed when it fits, and a `move` event goes out if it moved. `cfg.home` keeps where the user
    put it, so a later smaller size goes back there (7D → PLAN). `moveTo()` and the end of a user drag/resize clear
    `home`/`fit` ("this is home now"). `fitOnScreen()` is shared with WS-6, which adds the 'soft' mode. Nothing changed
    in CyberTasks for this ticket.
  - **Verified** (dev instance, port 47852, demo data):
    - Week Plan moved to (1320, 250) on the 1854 px layer, then 7D: rect `{x:914, y:250, w:940, h:360}`, `home`
      `{1320,250}`, PLAN button right edge at 1721 (on screen; it was at 2085).
    - PLAN: back to `{x:1320, y:250, w:330, h:380}`, `home` cleared.
  - **Files:** `shell/runtime.js`: `Instance.resize()` (calls `fitOnScreen('full')`), `Instance.fitOnScreen()` (shared
    with WS-6), `moveTo()` (clears `home`/`fit`), `startDrag()` `up` (clears `home`/`fit`).
- **Review (2026-11-27):**
  - Code (`shell/runtime.js`):
    - `Instance.resize()` → `fitOnScreen('full')`: the whole frame on screen when it fits, measured from
      `cfg.home`, which is the user's position.
    - If the frame had to move, `home` and `fit` are stored and a `move` event goes out. When the frame fits at
      `home` again, both are deleted and it returns home.
    - `moveTo()` and the end of a user drag or resize clear `home`/`fit`.
    - A user's drag-resize doesn't call `resize()`, but its handle follows the pointer, so the right edge can't
      pass the screen edge anyway.
  - **Live (isolated instance, port 47871, a probe widget on the 1854 px layer):**
    - `moveTo(1500, 250)` then `resize(700, 300)` → `{x: 1154, y: 250, w: 700}`, `home {1500, 250}`,
      `fit: 'full'`, `move` events sent.
    - `resize(260, 180)` → back at `{x: 1500, y: 250}`, `home`/`fit` cleared.
    - Grown again and restarted: `layout.json` holds `home`/`fit`, and after the restart the frame is still at
      x 1154 with `fit: 'full'`. A 7D-shifted Week Plan won't jump back off screen.
  - Verdict: Ready for QA (CyberTasks itself unchanged; QA's Week Plan repro is the real check).
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot of both working trees (WidgetSystem f12fe55 + diff, CyberTasks 6824218 + diff, taken 22:58).
    Isolated instance on port 47881, CyberTasks registered from its snapshot worktree, crowded demo data.
  - **Original repro on the 1854 px layer:** Week Plan at (1320, 250) 330×380, then 7D:
    - rect `{x: 914, y: 250, w: 940, h: 360}`, DOM right edge 1854 (flush with the screen edge, not past it);
    - `home {1320, 250}`, `fit: 'full'`;
    - PLAN button right edge at 1721 (it was at 2085, off screen);
    - one `move` event `{914, 250}`;
    - all seven day columns and the header buttons visible (`ev/ws7-7d-crop.png`).
  - **PLAN:** back to `{x: 1320, y: 250, w: 330, h: 380}`, `home`/`fit` cleared, a second `move` event `{1320, 250}`.
  - Perf: no ongoing cost (a one-off move when the size changes).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · Ready for QA · resize() fits the frame on screen and returns home when smaller; home/fit persist across restart; verified live
  - 2026-11-27 · QA · Accepted · 7D from x 1320 → frame shifted to x 914 (right edge 1854), PLAN button on screen; PLAN returns to 1320 and clears home

## WS-8 · CyberTasks 7D: on a busy day the rows squash and their titles overlap
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** in the Weekly Schedule, a day column with more entries than fit shrinks each row to 26 px.
  Titles that wrap to two lines need 34 px, so they spill over the next row. The column list does scroll
  (`.ct-col-list`, scrollHeight 304 > clientHeight 195), but the rows shrink instead of keeping their height, and
  there's no hint that more entries are below. The compact overdue tag renders as "!.." (an ellipsis on a single
  character). Seen in both themes.
- **Steps:** demo data plus 4 one-off jobs for today (11 entries today) → Week Plan → 7D at the default 940×360.
- **Evidence:** today's column rows `[title, top, height, needed]`:
  `["Call the dentist",711,26,34] ["Gym",738,26,17] ["Water the plants",765,26,34] … ["Review 3 pull re",981,26,34]`
  (`ev/12-week-crowded-crop.png`; Glass on 11-21 looked the same).
- **Acceptance:**
  - Rows keep their natural height (no flex shrink), so titles never overlap.
  - The column scrolls, with a visible cue such as a fade or "+N more".
  - The compact overdue tag shows a readable "!".
- **Dev notes (2026-11-27):**
  - **Root cause:** the day column's rows are flex items in a fixed-height flex column, so they shrank (`min-height:
    26px`) instead of the list scrolling. The compact tags (`!`, `↻`) inherited `overflow: hidden; text-overflow:
    ellipsis`.
  - **Fix (CyberTasks):**
    - `style.css`: `.ct-col .ct-row { flex: none }` (rows keep their natural height; the list scrolls) and
      `.ct-col .ct-tag { flex: none; overflow: visible }`. New `.ct-col-list.ct-fade` (bottom fade mask) and
      `.ct-col-more` (a small "+N MORE" pill above the column's add button).
    - `src/week.js`: per column, `update()` counts rows below the fold, sets the pill text and the fade, and runs on
      render, on list scroll, on `resize` and on `visibility` (rows can't be measured while hidden, WS-4). Clicking the
      pill scrolls down. `moreFns` holds one updater per column.
  - **Verified** (QA's scenario: 11 demo jobs today, Week Plan → 7D at 940×360):
    - Today's rows have their natural heights `[74, 26, 57, 40, 74, 57, …]` and `scrollHeight ≥ offsetHeight` for
      every title: no overlap. The list scrolls (569 > 195 px), and "+7 MORE" with the fade shows.
    - Compact overdue tag: "!" at scrollWidth 16 = clientWidth 16 (no ellipsis).
  - **Files:** CyberTasks `style.css` (the `.ct-col .ct-row`, `.ct-col .ct-tag`, `.ct-col-list.ct-fade`, `.ct-col-more`
    rules), `src/week.js` (`moreFns` + `resize`/`visibility` handlers before `setMode`; in `render()` the `more`
    button, `update()` and the call loop).
- **Review (2026-11-27, CyberTasks working tree vs its HEAD):**
  - `style.css`:
    - `.ct-col .ct-row { flex: none }`, so rows keep their natural height and the list (already `overflow-y:
      auto`) scrolls;
    - `.ct-col .ct-tag { flex: none; overflow: visible }`, so the compact "!"/"↻" can't ellipsize;
    - the fade is a static `mask-image` on `.ct-col-list.ct-fade`;
    - the `.ct-col-more` pill is absolutely placed inside `.ct-col` (which is `position: relative`), above
      "+ ADD".
  - `src/week.js`:
    - `update()` counts rows whose midpoint is below the fold (`offsetTop` relative to the same offsetParent as
      the list), writes the pill text only on change, and toggles the fade;
    - it runs after render, on list scroll (passive), on `resize`, and on `visibility` (rows are 0×0 while
      asleep, WS-4);
    - `moreFns` is rebuilt every render, and the `ctx.on` listeners are cleaned on unmount;
    - the pill scrolls the list by a page.
    - In PLAN mode the columns aren't rendered (0 sizes), so the count is 0; switching to 7D resizes and
      recounts.
  - Not live-tested by me: seeding a crowded day needs CyberTasks' store, which isn't exposed through the
    widget API. The Dev notes' measurements (natural heights, "+7 MORE", "!" 16 = 16) and QA's repro cover it.
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot of both working trees (CyberTasks 6824218 + diff). Crowded demo data in the instance's isolated
    storage: the promo demo DB plus 6 long one-off jobs today and one more overdue job, so today (Fri 27) has 16
    entries. Week Plan → 7D at the default 940×360.
  - **Today's column, Night Cron:**
    - row heights `[40,40,40,74,26,40,40,26,57,57,40,40,57,57,40,40]` (natural, two- and three-line titles grow);
    - 0 overlapping rows, 0 clipped titles (`scrollHeight ≤ clientHeight` for every title and row);
    - the list scrolls (737 of 195 px);
    - fade on, "+12 MORE" pill shown;
    - compact overdue tags "!" at scrollWidth 16 = clientWidth 16, none cut off.
  - **Glass:** the same result (natural heights up to 74 px, 0 overlaps, 0 clipped, 805 of 195 px, "+12 MORE", "!"
    16 = 16). Side by side: `ev/ws8-both.png`.
  - Scrolled to the end: the pill hides and the fade goes off. Each click on the pill scrolls the list by a page
    (two clicks: scrollTop 0 → 175 → 350; the pill then reads "+4 MORE").
  - Cosmetic, not blocking: the pill sits over the faded bottom part of the last visible row (by design of the fade),
    so a few words of that row are under the pill.
  - Perf: no ongoing cost; the count updates on render, scroll, resize and visibility only.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · Ready for QA · rows keep their height, the column scrolls with a +N MORE pill and fade, compact tags unclipped; code review (no live data seeding)
  - 2026-11-27 · QA · Accepted · busy day (16 entries) in 7D: natural row heights, 0 overlaps, 0 clipped, list scrolls with +N MORE pill and fade, compact ! whole; both themes

## WS-9 · fsck dock: the status line is invisible in Glass and cut off in Night Cron
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** the dock is fixed at 220×150 (not resizable). In Glass, the bigger title bar, padding and the
  two-line footer squeeze the `.row.status` flex item, which has `overflow: hidden`, down to 1 px. The first and
  most important line ("fsck.service · active (running/sleeping)", plus its LED) disappears. In Night Cron it is
  11 px tall but cut horizontally without an ellipsis ("active (sleepi"). "stopped (SIGSTOP)" is cut the same way.
- **Evidence:** Night Cron `{"statusH":11,"statusScrollW":223,"statusClientW":200}`; Glass
  `{"statusH":1,"statusScrollW":230,"statusClientW":200}` (`ev/13-fsck-glass-crop.png`, `ev/13-fsck-night-crop.png`).
- **Acceptance:**
  - In both themes the status line (LED + state) is fully readable at the dock's fixed size: shorter wording such as
    "● sleeping · next 23:38", `flex: none`, an ellipsis, or a slightly bigger dock.
  - The footer fits on one line.
- **Dev notes (2026-11-27):**
  - **Root cause:** the dock is a fixed 220×150 flex column. The status row could shrink (`overflow: hidden`) and was the
    longest line ("fsck.service · active (sleeping)", already in the frame title). The footer wrapped to two lines.
  - **Fix (`widgets/fsck`):**
    - `main.js` `renderDock()`: the status reads just "active (sleeping)" / "active (running)" / "stopped (SIGSTOP)";
      the LED class is written only when it changes.
    - `style.css`: `.row { flex: none }` (rows never shrink), an ellipsis on `.st` as a safety net, and the footer is
      one line (`nowrap` + ellipsis) and gives way first (`flex: 0 1 auto; min-height: 0`).
    - Footer text shortened to "cosmetic · touches no files".
  - **Verified** (dev instance): Night Cron `{statusH:13, text:"active (sleeping)", scrollW 110 = clientW 110, footer one
    line 200/200}`; Glass `{statusH:12, scrollW 114 = clientW 114, footer 200/200}`. Snapshot checked in both themes:
    LED and state fully readable, footer on one line.
  - **Files:** `widgets/fsck/main.js` (dock `foot` text; `renderDock()` status and LED), `widgets/fsck/style.css`
    (`.row`, `.row.status`, `.row.status .st`, `.foot`).
- **Review (2026-11-27):**
  - Code:
    - the status is just the state (the frame title already says fsck.service), and the LED class is written
      only on change;
    - `.row { flex: none }`, an ellipsis on `.st`, and the footer `nowrap` + ellipsis + `flex: 0 1 auto` so it
      gives way first;
    - footer text shortened.
  - **Live (isolated instance, port 47871):**
    - Night Cron and Glass: `.st` "active (sleeping)" fits (`scrollWidth ≤ clientWidth`), and the footer
      "cosmetic · touches no files" fits on one line.
    - Snapshot in both themes: LED, state and footer readable.
    - The footer box is 8–9 px for a 10 px line, but with caps text (no descenders) nothing visible is cut.
  - Note: the fsck diff also has a WS-14 hunk (`choice === 'timeout'`, `noAnswer` lines). It's not part of
    this review.
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot, isolated instance, fsck dock at its fixed 220×150.

    | theme | state | status row | `.st` scrollWidth / clientWidth | footer |
    |---|---|---|---|---|
    | Night Cron | "active (sleeping)", LED blue | 13 px | 110 / 110 | "COSMETIC · TOUCHES NO FILES", 200 / 200, one line |
    | Glass | "active (sleeping)", LED blue | 12 px | 114 / 114 | same, 200 / 200, one line |
    | Night Cron | "stopped (SIGSTOP)", LED off | 13 px | 110 / 110 | one line |
    | Glass | "stopped (SIGSTOP)", LED off | 12 px | 114 / 114 | one line |

    All six rows keep their height (13 / 12 px each). Snapshot of both themes: `ev/ws9-both.png` (LED, state, the
    rows and the footer readable).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · Ready for QA · status reads 'active (sleeping)' and fits, footer on one line, in both themes (live + snapshot)
  - 2026-11-27 · QA · Accepted · status line readable (LED + state, fits) and footer on one line in both themes, also when stopped

## WS-10 · The first click on a widget flashes the whole layer above the app windows (~140 ms)
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** on Wayland, `_on_press` calls `present_with_time()` whenever the layer isn't the active window,
  and only lowers it again 150 ms later (`_send_to_back_soon`). For that time the full-screen layer sits above every
  app. Any widget partly covered by an app window (e.g. a CyberTasks panel behind a browser) flashes on top of the
  app on every first click after working in another app. Later clicks while the layer keeps focus don't flash.
- **Steps:** an X11 test window (`xmessage`) half-covering the clock; a real click (XTest) on the clock's visible part.
- **Evidence:** `_NET_CLIENT_LIST_STACKING` polled every 10 ms (2026-11-25):
  `1060 ms […, 'Wid455418', 'Wid454044', 'TEST', 'QA']` → `1201 ms ['hid0', …, 'QA', …, 'TEST']`, so 141 ms on top.
  On 11-21: 148 ms and 156 ms. A second and third click didn't raise it (already active). After the click,
  `_NET_ACTIVE_WINDOW` is the layer, so keyboard focus for typing works. (`ev/stack-click1.txt`)
- **Acceptance:**
  - Clicking a widget never draws the layer above app windows: focus without raising, or lower in the same main-loop
    turn before the next frame.
  - DING still stays below the layer.
  - Typing into a widget after the click still works.
- **Dev notes (2026-11-26):**
  - **Root cause:** `_on_press` activated the window (`present_with_time`), and activation raises it. It lowered
    itself only 150 ms later (`_send_to_back_soon`). GNOME also raises a window that is clicked for real.
  - **Fix (`widgetsystem/host_gtk.py`):**
    - On Wayland, `_take_focus()` gives keyboard focus with a plain `XSetInputFocus` on the host's own small ctypes Xlib
      connection, instead of `present()`. Mutter follows it (`_NET_ACTIVE_WINDOW` = layer) without raising. If libX11
      can't be loaded it falls back to `present()`. X11 sessions keep `present()` (keep-below windows aren't raised).
      `focus()` (`ctx.host.focus`) uses the same path.
    - `_on_press` then lowers the window in the same main-loop turn (`_send_to_back()` + display flush) instead of
      150 ms later. This covers GNOME's own raise on a real click. The DING poke (1×1 popup) is unchanged.
  - **Measured** (dev instance, test xmessage over part of a widget, `_NET_CLIENT_LIST_STACKING` polled every 2 ms
    around an XTest click):
    - before: layer above the test window for **140–145 ms** (3 clicks)
    - lower-only step: ≤ 2.3 ms (5 clicks)
    - final: **0 ms, never above the test window** (5 of 5 clicks); `_NET_ACTIVE_WINDOW` = layer 8–28 ms after the click
    - typing: XTest keys after each click reached the widget's `<input>` (5 of 5)
    - after mapping/unmapping 3 other windows, 3 of 3 clicks still reached the widget; DING is enabled
  - **Not covered by XTest:** XTest clicks go straight into Xwayland, so GNOME never sees them. A real-mouse check is
    needed for GNOME's raise-on-click, Wayland keyboard focus and DING (steps in the PM report).
  - **Files:** `widgetsystem/host_gtk.py`: `ctypes`/`GdkX11` imports, `self._xlib`, `_on_press`, new `_take_focus`,
    `focus()`, `_send_to_back_soon` (timer lambda), `_send_to_back` (cancels a pending timer, flushes).
- **Review (2026-11-27):**
  - Code (`widgetsystem/host_gtk.py`):
    - **Wayland:** `_take_focus()` calls `XSetInputFocus` on the host's own libX11 connection (opened once, kept
      for the process). GDK's X error handler ignores errors on displays it didn't open, so a BadMatch can't
      abort the host. If anything fails it falls back to `present()` and logs once.
    - **The lower:** `_on_press` lowers in the same main-loop turn (`_send_to_back()` + display flush), and the
      DING poke is unchanged. `_send_to_back_soon`'s timer clears `_back_timer` before calling `_send_to_back`,
      so it never removes a source that is firing.
    - **X11 sessions are unaffected:** `_take_focus` keeps `present_with_time`, `_on_press` still doesn't lower
      on X11, and `focus()` behaves as before (present, no lower).
    - The perf-frame hook in the same file is the perf agent's opt-in work and not part of this ticket.
  - **Live (isolated instance, port 47871):** passive checks only. The layer maps (`STICKY`, `SKIP_*`) and
    stays under the other WidgetSystem layers in `_NET_CLIENT_LIST_STACKING`. Native Wayland apps and DING don't
    appear in the X stacking list, so a passive check can't show "below the apps".
  - Not tested by me, on purpose: synthetic XTest clicks or focus grabs. They would go into the user's live
    session. The Dev notes' XTest measurements (0 ms above the test window, typing reaches the input) stand.
    The real-mouse check (GNOME's raise on click, Wayland keyboard focus, DING) is pending with the user, as
    the ticket says.
  - Observation, out of scope: right after start the layer is marked `FOCUSED` (Mutter focuses new windows on
    map). Nothing in this ticket calls focus at start.
  - Verdict: Ready for QA (the real-mouse check is part of acceptance).
- **QA (2026-11-27):**
  - **The user's real-mouse check (2026-11-27, reported by the PM):** a browser half-covering the clock and the
    Daily Jobs widget; clicking the browser, then the widgets. The widget layer did not go above or flash over the
    browser, and typing into the Navigator search worked.
  - **QA code-path verification** (frozen snapshot, `widgetsystem/host_gtk.py`):
    - Wayland: `_on_press` → `_take_focus` (`XSetInputFocus` on the host's own libX11 connection, RevertToParent, the
      event time) only when the layer isn't active, then `_send_to_back()` in the same main-loop turn with a display
      flush. The DING poke is unchanged. `focus()` (`ctx.host.focus`) uses the same path. If libX11 or the display
      can't be opened it logs once and falls back to `present_with_time`.
    - X11 sessions are unchanged: `_take_focus` keeps `present_with_time`, `_on_press` doesn't lower,
      `focus()` presents and grabs focus.
    - `_send_to_back_soon` (still used on map) clears `_back_timer` before calling `_send_to_back`, and
      `_send_to_back` removes a pending timer, so there's no double source removal.
  - Passive check: after start my layer sits directly above the wallpaper in `_NET_CLIENT_LIST_STACKING`, under the
    other WidgetSystem layers, and isn't the active window. I injected no clicks and grabbed no focus.
  - Perf: no measurable runtime cost; one 1×1 popup map per click, as before.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Progress · sync lower measured (145 → ≤2 ms); XSetInputFocus focus to verify
  - 2026-11-26 · Dev · In Review · focus via XSetInputFocus, sync lower; 145 ms → 0 ms raise, typing works
  - 2026-11-27 · Reviewer · Ready for QA · XSetInputFocus + sync lower reviewed, X11 path unchanged; passive live checks; real-mouse check pending with the user
  - 2026-11-27 · QA · Accepted · user's real-mouse check passed (no flash over a browser, Navigator typing works); code paths and X11 path verified

## WS-11 · Solo mode reads GNOME settings from an empty dconf, so Glass shows the stock wallpaper and dark mode is ignored
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** `setup_solo()` (`widgetsystem/__main__.py`) points `XDG_CONFIG_HOME` at
  `~/.config/widgetsystem-solo/<id>` for the whole process. `_gsettings()` then runs `gsettings` with that
  environment. dconf reads its user database from `$XDG_CONFIG_HOME/dconf/user`, which doesn't exist there, so every
  GNOME setting comes back as the default. In standalone mode (`./run.sh` of CyberTasks/DeskSprite), the Glass blur
  uses the stock Ubuntu wallpaper instead of the user's, `color-scheme` is always `default` (light), and
  `desktop.py`'s icon-theme lookup falls back to Yaru. The same happens to any instance started with a custom
  `XDG_CONFIG_HOME`.
- **Evidence:**
  - `dconf dump /` → 248 keys normally, 0 keys with the overridden `XDG_CONFIG_HOME`.
  - On 2026-11-21, while the user had a custom wallpaper: real `picture-uri` = the Hidamari static PNG; with the
    override = `warty-final-ubuntu.png`; the instance's `/wallpaper` returned the stock file (sha1 f3e7381c…).
  - On 11-25 the user's background keys were back at their defaults, so the two happened to match that day.
- **Acceptance:**
  - `gsettings` (and anything else that reads GNOME settings) runs with the user's original `XDG_CONFIG_HOME`.
    For example: keep the original value before `setup_solo` overrides it, or pass the solo dirs to `config.py`
    without changing the process environment.
  - A solo widget in Glass shows the user's wallpaper blur and follows prefer-dark.
- **Dev notes (2026-11-28):**
  - **Root cause:** `setup_solo()` overrode `XDG_CONFIG_HOME` (and `XDG_DATA_HOME`) for the whole process. dconf reads
    `$XDG_CONFIG_HOME/dconf/user`, and `desktop.py` reads `.desktop` files and icon themes from `XDG_DATA_HOME`.
  - **Fix:** the process keeps the user's XDG dirs, and only WidgetSystem's own folders move.
    - `__main__.py` `setup_solo()` sets `WIDGETSYSTEM_CONFIG_DIR`, `WIDGETSYSTEM_DATA_DIR` and `WIDGETSYSTEM_CACHE_DIR`.
      They are the same folders as before, so existing solo data stays.
    - `config.py` reads them first; new `CACHE_DIR`.
    - WebKit's own storage was only kept apart by the old `XDG_DATA_HOME` override, so `host_gtk.py` now gives WebKit
      an explicit `WebsiteDataManager`: `DATA_DIR/webkit` and `CACHE_DIR/webkit`, for both normal and solo mode. That
      also fixes WS-18 item 7: the `__main__.py` folder shared with any `python -m` WebKit app. Side effect: the
      first-run tip shows once more after updating, because localStorage moved.
  - **Verified:**
    - dconf keys visible: user env 248; the old solo env 0; the new solo process 248.
    - A real solo run (`widgetctl export-solo` into a scratch copy of the clock, throw-away `HOME`, real
      `XDG_CONFIG_HOME`): `/wallpaper` served 644,795 bytes, the user's wallpaper file (the stock warty file is
      5,871,771); `glassUrl` set.
    - The server's `picture-uri` matched `gsettings` exactly. `color-scheme` is `default` on this desktop today, so
      dark mode reads the same in both cases; with prefer-dark it would now be honoured.
    - Normal mode: WebKit writes `localstorage/` under `widgetsystem/webkit/`.
    - Nothing written to `~/.config` during the solo run.
  - **Note for the PM:** CyberTasks and DeskSprite run a bundled `solo/` copy, so they get this after their `solo/`
    is re-exported.
  - **Files:** `widgetsystem/__main__.py` (`setup_solo()`), `widgetsystem/config.py` (`CONFIG_DIR`/`DATA_DIR`/
    `CACHE_DIR`), `widgetsystem/host_gtk.py` (`WebsiteDataManager` + `WebView(web_context=…)`).
- **Review (in progress, paused 2026-11-28):**
  - Checked on the snapshot (code reading only, no instance run yet):
    - **Normal mode paths unchanged:** `config.py` uses `WIDGETSYSTEM_CONFIG_DIR`/`DATA_DIR`/`CACHE_DIR` only
      when they're set (an empty value falls back), otherwise exactly the old
      `$XDG_CONFIG_HOME|~/.config/widgetsystem` and `$XDG_DATA_HOME|~/.local/share/widgetsystem`. So existing
      layout, config and storage are found after the update, with no migration. `CACHE_DIR` is new
      (`~/.cache/widgetsystem`).
    - **Solo:** `setup_solo()` points the new variables at the same folders the old XDG override produced
      (`…/widgetsystem-solo/<id>/widgetsystem`), so existing solo data stays.
    - `RUNTIME_FILE` still uses `XDG_RUNTIME_DIR` + `WIDGETSYSTEM_INSTANCE` (`solo-<id>` in solo).
    - No other module in `widgetsystem/` reads `XDG_*` for its own files. `install.sh` writes the autostart
      entry, but solo doesn't run it.
    - Testers: an `XDG_CONFIG_HOME`/`XDG_DATA_HOME` override still isolates normal mode, unless
      `WIDGETSYSTEM_*_DIR` is set in the environment. Then it wins.
    - **What moving WebKit storage loses:** in `shell/` and `widgets/` the only `localStorage` user is the
      first-run tip flag (`ws-tip-launcher`), so the tip shows once more.
  - **Left to do:**
    - check CyberTasks and DeskSprite (and any installed widget) for `localStorage`/IndexedDB use, which the
      move would also reset;
    - review the other `host_gtk.py` hunks (only the `WebsiteDataManager` part has been read so far);
    - a live check that normal mode finds an existing layout and storage, and that WebKit writes only under
      `DATA_DIR/webkit` and `CACHE_DIR/webkit`;
    - a solo run with a throw-away `HOME`, confirming nothing lands in the normal WidgetSystem dirs;
    - confirming that GTK/GLib user-level writes (now in the user's real XDG dirs during solo) are only the
      usual app ones.
  - Suspected issues so far: none. The one user-visible effect is the reset localStorage (the tip, plus any
    widget that used localStorage).
- **Review (2026-11-29, frozen snapshot; completes the paused note above):**
  - Code: unchanged from what the paused note describes.
    - `config.py` uses `WIDGETSYSTEM_*_DIR` only when set; otherwise exactly the old XDG-based paths.
    - `__main__.py` imports `config` only after `setup_solo()`.
    - The only `host_gtk.py` hunk for this ticket is the `WebsiteDataManager` (`DATA_DIR/webkit`,
      `CACHE_DIR/webkit`); the other hunks are perf hooks.
    - No `localStorage`/IndexedDB use in CyberTasks or DeskSprite either, so the move only resets the shell's
      first-run tip flag.
  - **Live, normal mode** (copy of the snapshot, port 47880, throw-away `HOME` + all four XDG dirs, no
    `WIDGETSYSTEM_*` set):
    - A layout and storage seeded the way the previous version stores them (`layout.json`
      `{"version":1,"instances":[clock-seed1 at 300,300 …]}`, `storage/i-clock-seed1.json`) were found: same
      rect, same settings, `storage.get('k')` = the seeded value.
    - Everything written was under the XDG dirs: config/layout, storage and the log under `widgetsystem/`,
      WebKit under `…/widgetsystem/webkit` (data) and `…/widgetsystem/webkit` (cache), mesa's shader cache under
      `XDG_CACHE_HOME`. The throw-away `HOME` stayed empty.
    - A `localStorage` key survived a restart (stored in `DATA_DIR/webkit/localstorage`).
  - **Live, solo** (throw-away `HOME`, the user's XDG variables unset so they default into that `HOME`, port
    47882 from the id hash):
    - Writes went only to `~/.config/widgetsystem-solo/<id>/widgetsystem`,
      `~/.local/share/widgetsystem-solo/<id>/widgetsystem` (with `webkit/`) and `~/.cache/widgetsystem-solo/<id>/webkit`,
      plus generic `mesa_shader_cache` and `ibus` files.
    - `~/.config/widgetsystem`, `~/.local/share/widgetsystem` and `~/.cache/widgetsystem` were not created,
      so solo can't touch the normal dirs.
    - The runtime file's `log` points at the solo log (WS-15).
  - Notes (non-blocking, pre-existing, not from this ticket):
    - `python3 -m widgetsystem --solo DIR --port N` crashes (`args.solo_manifest` missing): `main()` runs
      `setup_solo()` only when no `--port` is given. It crashes before writing anything, but if that crash were
      "fixed" by just guarding `write_solo_config`, solo with `--port` would use the normal dirs. Better: always
      call `setup_solo()`, and take its port only when `--port` isn't given.
    - A malformed `layout.json` (e.g. a bare array) is replaced by the default layout at boot (HEAD does the
      same). Consider keeping a `.bak` before overwriting.
    - `localStorage` is per origin, and the origin includes the port, so changing the port also resets it.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot. `widgetctl export-solo` into a scratch copy of the clock renamed
    `qa-solo-clock2` (Glass theme; its solo port is 47878). Throw-away `HOME`. `XDG_CONFIG_HOME` pointed at a scratch
    folder holding a *copy* of the user's dconf database (248 keys), so GNOME settings were real and none of the
    user's files were touched.
  - **dconf is read:** the solo process kept `XDG_CONFIG_HOME` (checked in `/proc/<pid>/environ`); only
    `WIDGETSYSTEM_*` dirs move.
  - **The user's wallpaper:** the solo instance served `/wallpaper` as 644 795 bytes, the same sha1 as the user's
    current wallpaper (a Hidamari still), not the stock `warty-final-ubuntu.png` (5 871 771 bytes). `glassUrl` set,
    the Glass card shows the blur (`ev/ws11-both.png`, left).
  - **Prefer-dark is followed:** with an offline-compiled copy of the database set to `color-scheme='prefer-dark'`
    (the user's own setting stayed `default`), a fresh solo start reports `theme.dark = true`, `<html
    data-theme="dark">`, dark glass (`ev/ws11-both.png`, right).
  - **Where solo writes:** WidgetSystem wrote only under `~/.config/widgetsystem-solo/qa-solo-clock2/`,
    `~/.local/share/widgetsystem-solo/qa-solo-clock2/` and `~/.cache/widgetsystem-solo/qa-solo-clock2/` (config,
    layout, log, storage, WebKit data and cache), all inside the throw-away HOME. Nothing landed in the
    `XDG_CONFIG_HOME` copy or in the user's real `~/.config/widgetsystem*` / `~/.local/share/widgetsystem*`. Mesa also
    wrote its usual shader cache to `~/.cache/mesa_shader_cache`; that's the GPU driver, as for any GL app.
  - **Normal mode keeps the existing format:** a second instance in normal mode (port 47875, only `XDG_*` set, no
    `WIDGETSYSTEM_*`) on folders seeded the old way (`XDG_CONFIG_HOME/widgetsystem/layout.json`,
    `XDG_DATA_HOME/widgetsystem/storage/i-pet-old01.json`):
    - both old instances came up with their ids, rects and settings (clock analog, pet named "Oldie");
    - the pet's stats were read from the old storage file (decayed from the stored values);
    - `layout.json` keeps the same keys and instance fields, in the same folders.
    - WebKit data now goes under the data/cache dirs' `widgetsystem/webkit` (the first-run tip shows once more, as the
      Dev notes say).
  - Not part of this: `--solo DIR --port N` crashes (known, WS-30). The solo runs used the id-derived port.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-28 · Dev · In Review · solo keeps the user's XDG dirs (own dirs via WIDGETSYSTEM_*_DIR); WebKit storage in WidgetSystem's folders
  - 2026-11-28 · Reviewer · In Review (unchanged) · review paused: normal-mode and solo paths checked by code reading (unchanged); localStorage reset limited to the tip in shell/widgets; live/solo checks left
  - 2026-11-29 · Reviewer · Ready for QA · live: normal mode finds an existing layout/storage at unchanged paths; solo writes only to widgetsystem-solo/<id>; WebKit storage under WidgetSystem's dirs; localStorage reset = first-run tip only
  - 2026-11-29 · QA · Accepted · solo keeps XDG_CONFIG_HOME: user's wallpaper served (not stock), prefer-dark followed (offline dconf copy); solo writes only to widgetsystem-solo/<id>; normal mode reads the old layout/storage unchanged

## WS-12 · The ✦ menu runs off the bottom edge and covers the ✦ button
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:** `launcherMenu()` opens at `r.top - 170`, and `ui.menu()` clamps it using a size measured before
  the menu has its final width. The long "Characters may tear full-screen widgets" item wraps to two lines after
  positioning. The menu ends 13–23 px below the window, so "Reload all" is cut, and the menu sits on top of the ✦
  button.
- **Evidence:** `{"menuBottom":1061.4,"ih":1048}` on 11-25 (1071 on 11-21; `ev/02-launcher-menu-crop.png`).
- **Acceptance:**
  - The menu opens fully inside the window, above the ✦ button and not covering it, in both themes.
  - The clamp is computed after layout, or the menu is anchored with `bottom`.
- **Dev notes (2026-11-27):**
  - **Root cause:** `.ws-menu` had no intrinsic width, so its shrink-to-fit width depended on where it was placed. It was
    measured at a temporary spot, then moved, and re-wrapped (the long tears item) to a taller size than the clamp had
    used. `launcherMenu()` also guessed its position (`r.top - 170`).
  - **Fix:**
    - `shell/shell.css` `.ws-menu`: `width: max-content; max-width: min(340px, 100vw - 12px)`, so the measured size is
      final.
    - `shell/lib/ui.js` `menu()`: new `opts.anchor` (a rect): opens above it, or below when there's no room, aligned to
      the anchor's side of the screen, never over it. It measures `offsetWidth`/`offsetHeight` (the pop-in animation
      scales the box).
    - `shell/runtime.js` `launcherMenu()`: passes `{ anchor: el.getBoundingClientRect() }`.
  - **Verified** (dev instance, layer 1854×1048, ✦ button at 1749–1844 × 1008–1038): Night Cron menu
    `[1499,704 – 1837,990]`, Glass `[1558,741 – 1838,991]`. Fully inside, 17–18 px above the button, not covering it.
  - **Files:** `shell/shell.css` (`.ws-menu` width rules), `shell/lib/ui.js` (`menu()` anchor block, `offsetWidth`),
    `shell/runtime.js` (`launcherMenu()` call).
- **Review (2026-11-27):**
  - Code:
    - `.ws-menu` gets `width: max-content; max-width: min(340px, 100vw - 12px)`, so the size measured before
      placing is the final one.
    - `ui.menu()` uses `offsetWidth`/`offsetHeight` (layout size, unaffected by the pop-in scale). With
      `opts.anchor` it opens above the anchor, or below if there's no room, aligned to the anchor's side of the
      screen, then clamps inside the window.
    - `launcherMenu()` passes the ✦ button's rect.
    - Other menus (frame menus) get the same width rule, and long items wrap at 340 px.
  - **Live (isolated instance, port 47871, layer 1854×1048):** ✦ button `[1749,1008 – 1844,1038]`.
    - Night Cron menu: `[1499,704 – 1837,990]`.
    - Glass: `[1558,741 – 1838,991]`.
    - Both fully inside, above the button, not covering it.
  - Note (non-blocking): if a window were too short for the menu above or below, the final clamp would put it
    over the button. Not reachable at normal sizes.
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot, isolated instance, layer 1854×1048, ✦ button at `[1749,1008 – 1844,1038]`.

    | theme | menu rect | inside the window | covers ✦ | last item |
    |---|---|---|---|---|
    | Night Cron | `[1492,702 – 1844,1000]` | yes | no (8 px above) | "↻ Reload all", whole |
    | Glass | `[1552,740 – 1844,1000]` | yes | no (8 px above) | "↻ Reload all", whole |

    Snapshot of both: `ev/ws12-both.png`.
  - Side note, not this ticket: opening the menu doesn't dismiss the first-run tip, which sits right above the ✦
    button. The menu covers the tip; in Glass a little of the tip's text shows through the translucent menu.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · Ready for QA · menu measured at its final width, anchored above the ✦ button; inside and not covering it in both themes (live)
  - 2026-11-27 · QA · Accepted · menu fully inside and 8 px above the ✦ button, not covering it, Reload all whole, in both themes

## WS-14 · fsck logs "restart declined" when nobody answered
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:** when a widget crashes, fsck offers Restart / Leave it for 18 s. If the user doesn't answer
  (`askRestart` → `'timeout'`), `doctor()` handles it like "Leave it": it says "Restart declined. Logged." / "Fine. It
  stays broken.", sets LAST EXIT 1 and logs `EXIT 1 (restart declined)`.
- **Evidence:** a dev widget throwing in `mount` → fsck: "hello: QA boom" → (no click) → "Restart declined. Logged.";
  dock LAST EXIT 1; log `error hello: QA boom: EXIT 1 (restart declined)` (11-21 and 11-25).
- **Acceptance:**
  - A timeout is reported as such (e.g. "No answer. Leaving it for now.") and isn't logged as a decline.
  - Ideally the error ticket stays open so the next run asks again.
- **Dev notes (2026-11-27, in progress: code in place, needs a live check):**
  - **Fix (`widgets/fsck`):** `doctor()` handles `askRestart()` → `'timeout'` separately. It says "No answer. Leaving
    it for now; I'll ask again next run." (new `noAnswer` lines in `src/lines.js`), logs `error <label>: no answer,
    left open`, doesn't resolve the ticket and doesn't touch LAST EXIT. The claim lapses after 20 s (`claimTimeout`),
    so the next run asks again while the ticket lives.
  - **Next step:** QA's repro (a dev widget that throws in `mount`, no click for 18 s): check the lines, LAST EXIT stays
    0, the log line, and that the ticket is still open (`ctx.desktop.tickets.list()`).
  - **Files:** `widgets/fsck/main.js` (`doctor()` timeout branch), `widgets/fsck/src/lines.js` (`noAnswer`).
- **Live check (2026-11-28):** QA's repro in the dev instance: a dev widget `boom` that throws in `mount`, fsck on
  the desktop, no click on Restart / Leave it.
  - fsck said "A widget crashed. I have a wrench and opinions.", then after 18 s "No answer. Leaving it for now; I'll
    ask again next run."
  - LAST EXIT stays **0**, and the log has `error boom: QA boom: no answer, left open` (no "restart declined").
  - The error ticket is still open (`kind: error`, TTL ~9 min left).
  - **For the reviewer:** fsck's claim on the ticket doesn't lapse after 20 s as I assumed: the shell's
    `claimTimeout` release only runs in the tear-mending tick. That's harmless for asking again: `tickets.claim()`
    lets the claimer re-claim, so fsck's next run picks the ticket up again. Another repair widget couldn't take it
    over in the meantime. A `tickets.release()` would be the clean way if that ever matters.
  - **Files:** unchanged from the first pass: `widgets/fsck/main.js` (`doctor()` timeout branch),
    `widgets/fsck/src/lines.js` (`noAnswer`).
- **Review, round 4 (2026-11-28):**
  - What's right: the timeout branch says `noAnswer`, logs `error <label>: no answer, left open`, leaves LAST EXIT
    alone and doesn't resolve the ticket; "Leave it" still resolves with EXIT 1.
  - **The claim question:** the claim does lapse. `sheet.js`'s housekeeping (every 500 ms whenever any ticket
    exists, not only tears) drops `claimedBy` 20 s after the last `claim`/`progress`. But that doesn't matter,
    because of the next point.
  - **Must-fix: fsck asks again at once, in the same session, over and over.** `startSession()` loops up to 12 rounds
    and calls `pickTicket()` after every job. `doctor()` returns `false` on a timeout with the ticket still open,
    and `handles()` accepts a ticket fsck itself claimed, so the very next round picks the same ticket, re-claims
    it and shows Restart / Leave it again.
    - Live (isolated instance from the snapshot, port 47873; dev widget `boom` throws in `mount`, fsck on the desktop,
      nobody clicks): Restart / Leave it appeared at 6, 26, 45, 65, 84, 104 and 123 s, each about 2 s after "No
      answer. Leaving it for now; I'll ask again next run." fsck's log has six `no answer, left open` lines and
      `stats.errors` is 6 for one crash.
    - So the user is nagged every ~20 s for up to 12 rounds (about 4 min), then again at the next cron run while the
      ticket lives (~10 min TTL). "I'll ask again next run" isn't what happens, and the overnight error count inflates.
  - **Required change:**
    1. After a timeout, skip that ticket for the rest of the session (e.g. a `skipped` set of ticket ids cleared when
       the session starts, checked in `pickTicket()`/`handles()`), so the next cron or `ticket` run asks again,
       once. Count `stats.errors` once per ticket, not once per ask.
  - Note: a `tickets.release()` isn't needed for this; the 20 s lapse already lets another repair widget take it.
- **Dev notes, review round 4 fix (2026-11-29):**
  - **Must-fix:** after a timeout, `doctor()` adds the ticket to a `skipped` set. `pickTicket()` ignores skipped
    tickets, and `startSession()` clears the set. So the same session moves on, and the next session (cron, a new
    ticket, or "Run fsck now") asks again, once. `stats.errors` counts each ticket once (`counted` set), however often
    fsck asks about it.
  - **Verified** (isolated instance, port 47862, all XDG + `WIDGETSYSTEM_*_DIR` dirs in the scratchpad; dev widget
    `boom` throws in `mount`, fsck on the desktop, nobody clicks):
    - over 130 s, Restart / Leave it appeared **once** (at 5 s; the reviewer saw 7 times in 2 min);
    - `stats.errors` 1, one `no answer, left open` log line, LAST EXIT 0, the ticket still open;
    - "Run fsck now" (a new session): asked once more (at 140 s), `stats.errors` still 1, 2 log lines, the ticket
      still open.
  - **Files:** `widgets/fsck/main.js` (`skipped`/`counted` sets above `pickTicket()`, the `pickTicket()` filter,
    `skipped.clear()` in `startSession()`, the `stats.errors` line and `skipped.add()` in `doctor()`).
- **Review, round 5 (2026-11-29):** code review passes (Ready for QA).
  - `startSession()` clears a `skipped` set; `doctor()` adds the ticket to it on `'timeout'`; `pickTicket()` filters
    `skipped`, so the round loop moves on to other tickets, to `pendingAlign` or to the patrol, and the session
    ends. The next session (cron, or a `ticket` event after a new ticket opens) clears the set and asks once again.
  - `stats.errors` is guarded by a `counted` set keyed by ticket id: once per crash however often fsck asks. The set
    is never cleared (a few ids per page lifetime, negligible).
  - "Leave it" (resolve, EXIT 1, "restart declined") and "Restart" are unchanged. The `noAnswer` lines exist.
- **QA, round 5 (2026-11-29): Accepted.** Isolated instance (port 47871, real window), fsck on the desktop, two dev
  widgets that throw in `mount`; nobody clicks. The ask buttons are polled every second in the overlay shadow roots.
  - Crash `boom`: Restart / Leave it appears at +8 s, times out at +26 s, with the "No answer" line. **No second ask
    for the next 234 s** (before: every ~20 s). fsck's stats: one log line `error boom: … no answer, left open`,
    `errors` 1, LAST EXIT 0.
  - New crash `boom2` (opens a ticket, starts a new session): asks about `boom` once (+6 s) and `boom2` once (+30 s),
    each about 18 s, then nothing for the remaining 100 s. `errors` 2, still LAST EXIT 0, log has one
    `no answer` line per widget per session.
  - A third crash with a click on "Leave it": resolves with `EXIT 1 (restart declined)`, LAST EXIT 1, `errors`
    not recounted for the widget asked again.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Progress · timeout no longer logged as declined; live check next
  - 2026-11-28 · Dev · In Review · live check: timeout reported as no answer, LAST EXIT 0, ticket left open
  - 2026-11-28 · Reviewer · In Progress · round 4: after a timeout the same session re-picks the open ticket and asks again every ~20 s (7 asks in 2 min live); skip it until the next run
  - 2026-11-29 · Dev · In Review · round 4 fix: a timed-out ticket is skipped for the rest of the session; the error counts once
  - 2026-11-29 · Reviewer · Ready for QA · round 5 code review passes: skipped set per session, errors counted once per ticket
  - 2026-11-29 · QA · Accepted · live: one ask per crash per session (no repeat for 234 s), next session asks once again, errors counted once, Leave it still logs EXIT 1

## WS-15 · `run.sh` (solo runner): `log` shows the wrong file, `start` claims success when already running, an empty solo layout can't be recovered
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation** (the generated `run.sh` is identical in CyberTasks and DeskSprite; tested with a throw-away
  `HOME` so nothing touched the user's solo dirs):
  1. `./run.sh log` → `widgetctl log` reads `$XDG_DATA_HOME/widgetsystem/widgetsystem.log`, the full system's log.
     The solo log is at `~/.local/share/widgetsystem-solo/<id>/widgetsystem/widgetsystem.log`. Result: "tail: cannot
     open …/.local/share/widgetsystem/widgetsystem.log". A user who also runs the full system silently gets the wrong
     log.
  2. `./run.sh` while the solo runner is running prints "started cybertasks" again. The second process exits with
     "already running", but its output goes to /dev/null.
  3. In solo mode the frame menu has no Remove/Add, but edit mode's × still removes instances. After removing all
     of them, `layout.json` is `{"instances": []}`. On the next start `boot()` treats `[]` as a saved layout, so the
     solo window stays empty forever with no launcher to add the widget back. Verified across a restart.
- **Acceptance:**
  - `run.sh log` shows the solo instance's log.
  - `run.sh` reports "already running" when it is.
  - Solo mode re-creates the default instances when its layout is empty, or doesn't allow removing the last one.
- **Dev notes (2026-11-28):**
  - **Fix:**
    1. **log:** the runtime file now records the instance's log (`"log"`, `server.py` `serve()`). `widgetctl log`
       uses it (`log_file()`). When the instance isn't running, it falls back to `WIDGETSYSTEM_DATA_DIR`, then the solo
       folder for `WIDGETSYSTEM_INSTANCE=solo-<id>`, then `XDG_DATA_HOME`.
    2. **start:** the `run.sh` template checks first: if the instance answers (`widgetctl list`), it prints
       "<id> is already running" and exits. After starting it waits up to 5 s for the instance to answer, then prints
       "started …" or "<id> didn't start; see ./run.sh log" (exit 1). The usage comment mentions `log`.
    3. **empty layout:** `boot()` in `shell/runtime.js` treats an empty layout like no layout in solo mode, so the
       default instances come back (solo has no launcher to add them).
  - **Verified** (`widgetctl export-solo` into a scratch copy of the clock renamed `qa-solo-clock`, throw-away `HOME`,
    my scratch runtime dir; never the CyberTasks/DeskSprite repos):
    - `./run.sh` → "started qa-solo-clock"; again → "qa-solo-clock is already running";
    - `./run.sh log -n 3` → the solo log (its "serving on 127.0.0.1:47988" line);
    - all instances closed → `layout.json` `{"instances": []}` → stop/start → `["qa-solo-clock"]` is back.
  - **Note for the PM:** CyberTasks/DeskSprite need a fresh `widgetctl export-solo` for the new `run.sh` and runner.
  - **Files:** `bin/widgetctl` (`INSTANCE` + `log_file()` replacing `LOG`; the `log` command; `RUN_SH` start branch
    and usage line), `widgetsystem/server.py` (`serve()` runtime file `log`), `shell/runtime.js` (`boot()` solo
    empty-layout condition).
- **Review (in progress, paused 2026-11-28):** not started. To do: `run.sh` (`log`, `start` when already running), the
  `widgetctl log` path and the runtime file's log field; re-creating defaults for an empty solo layout, making sure it
  can't wipe or override a non-empty layout.
- **Review (2026-11-29, frozen snapshot):**
  - Code:
    - `serve()` writes `log` into the runtime file. `widgetctl`'s `log_file()` prefers it, then
      `WIDGETSYSTEM_DATA_DIR`, then the solo folder for `solo-<id>`, then `XDG_DATA_HOME`.
    - The `run.sh` template checks `widgetctl list` before starting, and waits up to 5 s for the instance to
      answer.
    - `boot()` recreates defaults only when `S.config.solo && !cfgs.length`. A non-empty layout, or any normal
      (non-solo) layout, takes the unchanged `else` branch, so nothing can be wiped or overridden.
  - **Live** (copy of the snapshot, `widgetctl export-solo` into a scratch copy of the clock renamed `rvck3`,
    throw-away `HOME`, own runtime dir, port 47882):
    - `./run.sh` → "started rvck3"; again → "rvck3 is already running", with one process;
    - `./run.sh log -n 2` → the solo log's "serving on 127.0.0.1:47882" line (path from the runtime file);
    - instance moved to (500, 400), stop/start → still at (500, 400): a non-empty layout is kept;
    - instance removed (`layout.json` `instances: []`), stop/start → a fresh `rvck3` instance at its default
      spot.
  - Notes (non-blocking):
    - `export-solo` prints "exported runner  to …" with a double space (an empty field in the message).
    - The pre-existing `--solo` + `--port` crash is noted under WS-11.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - The same exported solo runner (`qa-solo-clock2`, throw-away `HOME`, scratch runtime dir; never the
    CyberTasks/DeskSprite repos).
  - `./run.sh` → "started qa-solo-clock2 (./run.sh stop to stop it)"; `./run.sh` again → "qa-solo-clock2 is already
    running (./run.sh stop to stop it)" (exit 0), and only one process.
  - `./run.sh log -n 3` while running → the solo instance's own log ("serving on http://127.0.0.1:47878/…"). After
    `./run.sh stop`, `./run.sh log -n 2` still shows the solo log (both "serving on …47878" lines), via the
    fallback to the solo folder.
  - Empty layout: all instances closed → `layout.json` `"instances": []` → stop/start → `qa-solo-clock2-dzbc0` is
    back at the default spot (1530, 24).
  - Not part of this: `--solo DIR --port N` crashes (known, WS-30).
  - Note for the PM: CyberTasks' and DeskSprite's bundled `run.sh`/`solo/` get this only after a fresh
    `widgetctl export-solo`.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-28 · Dev · In Review · run.sh log/start fixed; empty solo layout recreates defaults
  - 2026-11-28 · Reviewer · In Review (unchanged) · review paused before starting
  - 2026-11-29 · Reviewer · Ready for QA · live: run.sh start/again/log/stop correct; empty solo layout recreates the widget, a non-empty one is kept as is
  - 2026-11-29 · QA · Accepted · run.sh: 'already running' on a second start, log shows the solo log (also when stopped), emptied solo layout gets its default instance back

## WS-16 · CyberTasks: the overdue badge cuts off the date
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:** in Daily Jobs at the default 320 px width, "OVERDUE 24.11" renders as "OVERDUE 24…"
  (scrollWidth 88 > clientWidth 82). At the minimum width (260) it becomes "OVERD…" with no date at all. The date is
  the useful part. (On 11-21: "OVERDUE 20…", "OVERDUE 18…", "OVERDUE 19…".)
- **Evidence:** `[["OVERDUE 24.11",88,82]]`, `ev/08-ct-night-crop.png`.
- **Acceptance:**
  - The full date is visible at the default size: a shorter label like "⚠ 24.11" or "LATE 24.11", with the title
    truncating first.
  - At the minimum width at least the date stays.
- **Dev notes (2026-11-27):**
  - **Fix (CyberTasks):**
    - `src/rows.js`: the overdue tag is "LATE 24.11" (`<span class="ct-lbl">LATE </span>` + the date), class `ct-late`.
    - `style.css`: `.ct-tag.ct-late { flex: none; overflow: visible }` (never ellipsized; the title wraps instead), and
      `@container (max-width: 300px) { .ct-tag .ct-lbl { display: none } }`, so a narrow widget shows just the date.
  - **Verified** (Daily Jobs, a demo job moved to 24.11):
    - at 320 px: "LATE 24.11", scrollWidth 70 = clientWidth 70;
    - at 260 px: "24.11", 40 = 40.
    Snapshot at 320 px: the tag is whole, and long titles wrap.
  - **Files:** CyberTasks `src/rows.js` (overdue tag), `style.css` (`.ct-tag.ct-late` and the `max-width: 300px` container
    query).
- **Review (2026-11-27, CyberTasks working tree vs its HEAD):**
  - `src/rows.js`: the overdue tag is `ct-late` with `<span class="ct-lbl">LATE </span>` + the date; the
    compact form keeps "!". The `title` still carries the full date.
  - `style.css`: `.ct-tag.ct-late { flex: none; overflow: visible }`, so the tag keeps its width and the title
    wraps instead. `@container (max-width: 300px)` hides `.ct-lbl`, leaving just the date at the 260 px
    minimum. The widget root is `container-type: size`, so the query applies to the widget's width.
  - Not live-tested by me (an overdue job needs CyberTasks' store). The Dev notes' 320 px "LATE 24.11" 70 = 70
    and 260 px "24.11" 40 = 40 match the CSS.
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot of CyberTasks (6824218 + diff). Crowded demo data with four overdue jobs (25.11 and 26.11), one
    with a long title ("Send the quarterly report to finance"). Daily Jobs measured in both themes.

    | width | Night Cron | Glass |
    |---|---|---|
    | 320 px (default) | "LATE 26.11", scrollWidth 70 = clientWidth 70 | "LATE 26.11", 72 = 72 |
    | 260 px (minimum) | "26.11", 40 = 40 | "26.11", 41 = 41 |

    No titles ellipsized; the tooltip keeps the full date ("Unfinished from 2026-11-26"). Snapshots:
    `ev/ws16-*-crop.png`.
  - Cosmetic, not blocking: at 260 px the long title wraps to two lines (title 436–476 px) while its row stays 32 px
    (440–472), so the text pokes 4 px out of the row at top and bottom. It doesn't touch the next row (its title
    starts at 480).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · Ready for QA · LATE + date never ellipsized, label hidden under 300 px container width; code review (no live data seeding)
  - 2026-11-27 · QA · Accepted · LATE + full date at 320 px, date alone at 260 px, never cut off, both themes

## WS-17 · Docs vs reality (README, WIDGET_API, CyberTasks README, widget index)
- **Type:** Docs · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Findings:**
  1. **README §Run** says "You need Linux with X11". GNOME Wayland is supported through XWayland since c10fc4f/1d12783.
     **§How it works** says the host window is "below all windows" (on Wayland it's the bottom of the normal layer,
     above DING). It also says "Porting to Wayland compositors … means writing a new host window", which reads as
     "Wayland isn't supported".
  2. **README / Help dialog:** the README mentions only "Ctrl+drag moves any widget". Since c10fc4f you can drag from
     any empty spot (the Help dialog says so). README and WIDGET_API §Dragging don't.
  3. **WIDGET_API §Manifest `frame`** doesn't list `dragAnywhere` (CyberTasks relies on `false`) or `tearable`
     (read by `shell/lib/sheet.js`).
  4. **WIDGET_API §Animation:** "`ctx.raf` … pauses automatically while widgets are hidden". Only the callback pauses.
     The requestAnimationFrame loop keeps running at the display rate (see WS-4).
  5. **WIDGET_API §Host services** presents the `shell`/`network` permissions as enforced. See WS-1.
  6. **CyberTasks README:** "Data lives in WidgetSystem's storage (`~/.local/share/widgetsystem/storage/w-cybertasks.json`)".
     When run with `./run.sh` it is `~/.local/share/widgetsystem-solo/cybertasks/widgetsystem/storage/w-cybertasks.json`,
     a separate database. Tasks entered in standalone mode don't appear in the full system and vice versa. Users
     should be told before they switch.
  7. **Widget index** (`registry/index.json`): DeskSprite is marked `"private": true`, so the Navigator says "COMING
     SOON". The README links to github.com/NGdev2/DeskSprite, which is public (`git ls-remote` answers) and ships
     `run.sh`. Either the index or the README should change (if "coming soon" is deliberate, the README link should
     say so).
  8. **Not in docs:** the host covers only the primary monitor (see WS-6).
- **Acceptance:** each item corrected in the respective file, or answered here as intentional.
- **Dev notes (2026-11-28):** each finding, against the code as of today:
  1. **README Run / How it works:** now "an X11 desktop (GNOME, Xfce, …) or GNOME on Wayland (through XWayland)".
     The host is "at the bottom of the window stack (on Wayland: above the desktop icons, below your apps)". The
     porting sentence now reads "a native Wayland (layer-shell), macOS or Windows host would be a new host window…"
     instead of implying Wayland isn't supported.
  2. **Dragging:** README says "Drag any empty spot of a widget (or Ctrl+drag anywhere on it)". WIDGET_API
     §Frame/Dragging describes drag-from-anywhere (starts after a few px; controls don't start it), title bar,
     Ctrl+drag, `data-ws-drag`, edit mode, and `frame.dragAnywhere: false`.
  3. **Manifest `frame`:** `dragAnywhere` and `tearable` added to the WIDGET_API example, with what they do.
  4. **`ctx.raf` while hidden:** fixed in WS-4 round 1 (the loop is parked). The `visibility` event row now also says
     what hidden means since WS-4's remainder: layers out of rendering, writes cost nothing, layout reads return
     zeros, no `resize` events, `actors()` reports the last rects, timers keep running.
  5. **Permissions:** rewritten in WS-1 ("a declaration, not a boundary"). The `open` row matches WS-21: http(s),
     mailto with to/cc/bcc/subject/body only, folders; files refused.
  6. **CyberTasks README:** says standalone and WidgetSystem keep separate task lists, and gives both data paths.
     WIDGET_API §6 says the same for any solo widget, plus that GNOME settings are shared (WS-11) and `./run.sh log`
     exists (WS-15).
  7. **Widget index vs README (DeskSprite):** I kept the index as is (`"private": true`, "Coming soon" in the
     Navigator) and made the README say "(coming soon to the Navigator; runs standalone with `./run.sh`)".
     **Decision for the PM:** if DeskSprite is ready to install, flip `private` to `false` in `registry/index.json`
     and drop the README note.
  8. **Primary monitor only:** a README note under Run, added with WS-6.
  - **Today's changes also documented:**
    - README: the ✦ menu bullet mentions the Widgets panel's copy counter (WS-25), Browse listing built-ins (WS-24)
      and hiding; the intro says hidden widgets cost next to nothing.
    - WIDGET_API: `ctx.frame.resize` keeps the frame on screen (WS-7); frames come back after a monitor change (WS-6).
    - NAVIGATOR.md: Browse lists built-in and installed widgets too.
  - **Files:** `README.md`, `docs/WIDGET_API.md` (manifest frame keys, Frame table `resize` row, Dragging paragraph,
    `visibility` row, §6 solo paragraph), `docs/NAVIGATOR.md` (Browse bullet), CyberTasks `README.md` (separate lists
    + data paths).
- **Review (in progress, paused 2026-11-28):** not started. To do: check each doc change (README, WIDGET_API, CyberTasks
  README, widget index) against the code on the snapshot.
- **Review (2026-11-29, frozen snapshot; docs checked against the code there):**
  1. **README Run / How it works:** "an X11 desktop … or GNOME on Wayland (through XWayland)"; the host is "at
     the bottom of the window stack" with the Wayland nuance; the porting sentence names a native Wayland
     (layer-shell) host. Matches `host_gtk.py`.
  2. **Dragging:** the README and WIDGET_API describe drag-from-any-empty-spot (after a few px), the title bar,
     Ctrl+drag, `data-ws-drag` and `frame.dragAnywhere: false`. Matches `startDrag`'s caller in `runtime.js`,
     which reads `data-ws-drag` and `style.dragAnywhere`. `style` merges `manifest.frame`, so the manifest key
     works.
  3. **Manifest `frame`:** `dragAnywhere` and `tearable` are listed. `tearable` is read by
     `shell/lib/sheet.js` (`manifest.frame?.tearable !== false`).
  4. **Hidden behaviour:** the `ctx.raf` line and the `visibility` row (layers out of rendering, zero layout
     reads, no `resize`, `actors()` last rects, timers keep running) match WS-4 as verified in its review.
  5. **Permissions/`open`:** "a declaration, not a boundary" (WS-1). The `open` row matches `_open_target()`:
     http(s) with a host, `mailto:` with only to/cc/bcc/subject/body, folders by resolved path, files refused.
  6. **CyberTasks README:** separate task lists, and both data paths. The solo path
     (`…/widgetsystem-solo/cybertasks/widgetsystem/storage/w-cybertasks.json`) matches the WS-11 layout I saw in
     a live solo run. WIDGET_API §6 says the same for any solo widget, plus shared GNOME settings and `./run.sh
     log`.
  7. **DeskSprite:** `registry/index.json` keeps `"private": true`, and the README now says "(coming soon to the
     Navigator; runs standalone with `./run.sh`)". Consistent. Flipping it is the PM's call, as the Dev notes say.
  8. **Primary monitor only:** a README note under Run.
  - The extra notes (copy counter, Browse listing built-ins, `resize` keeping the frame on screen) match WS-25,
    WS-24 and WS-7.
  - Verdict: Ready for QA.
- **QA (2026-11-29):** docs in the PM's frozen snapshot, checked against the snapshot's code.
  1. README §Run: "an X11 desktop (GNOME, Xfce, …) or GNOME on Wayland (through XWayland…)". §How it works: "at the
     bottom of the window stack (on Wayland: above the desktop icons, below your apps)". The porting sentence now
     talks about a native Wayland (layer-shell), macOS or Windows host. ✓
  2. Dragging: README "Drag any empty spot of a widget (or Ctrl+drag…)"; WIDGET_API §Dragging describes drag from
     any empty spot, the few-px threshold, Ctrl+drag, `data-ws-drag`, edit mode and `frame.dragAnywhere: false`. ✓
  3. The WIDGET_API manifest example lists `"dragAnywhere"` and `"tearable"` with what they do. ✓
  4. `ctx.raf`: timer-paced, paused while hidden; the `visibility` row says layers leave rendering, writes cost
     nothing, layout reads return zeros, timers keep running. This matches WS-4 as accepted. ✓
  5. Host services: "Permissions are a declaration, not a boundary". The `open(url)` row (http(s), `mailto:` with
     only to/cc/bcc/subject/body, folders; files refused) matches `_open_target()` in the snapshot's `server.py`. ✓
  6. CyberTasks README: standalone and WidgetSystem keep "separate task lists", with both storage paths. WIDGET_API
     §6 says the same for any solo widget, that GNOME settings are shared (WS-11) and that `./run.sh log` exists
     (WS-15). Both match what I saw in the WS-11/WS-15 solo runs. ✓
  7. DeskSprite: the README says "coming soon to the Navigator; runs standalone with `./run.sh`", consistent with
     `"private": true` in `registry/index.json` and the Navigator's "Coming soon" (seen in the WS-24 test).
     Publishing it remains the PM's call. ✓
  8. README §Run: "The widget layer covers your primary monitor only…", with the pull-back note (WS-6). ✓
  - The extra notes match today's behaviour: NAVIGATOR.md says Browse lists built-in and installed widgets too
    (WS-24), WIDGET_API says `ctx.frame.resize` keeps the frame on screen (WS-7).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-28 · Dev · In Review · README, WIDGET_API, NAVIGATOR and CyberTasks README match the code; DeskSprite index left as 'coming soon' (PM decision)
  - 2026-11-28 · Reviewer · In Review (unchanged) · review paused before starting
  - 2026-11-29 · Reviewer · Ready for QA · README, WIDGET_API, NAVIGATOR and CyberTasks README checked against the snapshot code: all 8 findings corrected or answered; item 7 left as a PM decision
  - 2026-11-29 · QA · Accepted · all 8 findings corrected or answered in README, WIDGET_API, NAVIGATOR and the CyberTasks README; checked against the snapshot code (open(), solo data, drag, raf/visibility)

## WS-18 · Polish: small UX gaps found while testing the shell and built-ins
- **Type:** Improvement · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Items** (each small; split them out if you prefer):
  1. **Look Glass = Solid in Night Cron.** The frame menu offers Glass / Tint / Solid / Clear. In Night Cron, Glass
     and Solid render pixel-identically (PIL diff of the clock: no difference; Tint differs). A first-time user
     clicking Solid sees nothing happen. Hide or relabel the options the theme doesn't support.
  2. **Gallery and single-instance widgets.** fsck is `multiInstance: false`. When it's already on the desktop, the
     gallery still shows "ADD", and clicking it only pulses the existing dock. Show "On desktop" instead.
  3. **Gallery sort.** "fsck" sorts after "System" (Clock, Hello, Mochi, System, fsck). Use case-insensitive sorting.
  4. **Mochi following fsck depends on "Talks sometimes".** The follow timer returns early when `talk` is off, so
     muting Mochi also stops it following fsck.
  5. **Settings dialog sliders show no value.** Mochi's "Energy level" (0.5–2) is a bare range slider.
  6. **Tears toggle feedback.** "Characters may tear full-screen widgets" closes the menu on click, so the ☑/☐
     change is never seen.
  7. **WebKit data dir name.** The page's localStorage (e.g. the first-run tip flag) goes to
     `$XDG_DATA_HOME/__main__.py/` and the HTTP cache to `$XDG_CACHE_HOME/__main__.py/`. The program name is
     `__main__.py` because of `python3 -m`, so it's shared with any other `python -m` WebKit app. Call
     `GLib.set_prgname("widgetsystem")` early (or give WebKit a data manager with explicit dirs). The cache dir is
     also not covered by solo mode's separate dirs.
- **Acceptance:** each item fixed or consciously rejected in this ticket.
- **Dev notes (2026-11-28):** item by item.
  1. **Glass = Solid in Night Cron:** they do differ, but barely: at one pixel glass is (43,15,27) and solid
     (28,12,15). Night Cron's glass is already an 80 %-opaque dark tint. Rather than change Night Cron's default
     look, a theme can now list the looks that differ in it: `themes/night-cron/theme.json` `"looks": ["glass",
     "tint", "clear"]`. The frame menu shows only those, but always keeps an instance's current look visible.
     Verified: the Night Cron menu shows "Glass Tint Clear"; Glass shows all four.
  2. **Gallery and single-instance widgets:** done by WS-25 (fsck shows "On desktop ×" instead of Add).
  3. **Gallery sort (fsck after System): held.** The fix is one comparator, but it sits inside `ui.gallery()`
     (rewritten for WS-25) and the Navigator's `filteredOn()` (WS-24); both are under review on the frozen snapshot.
     After those are committed, replace in both places:
     `a.name.localeCompare(b.name)` → `a.name.toLowerCase().localeCompare(b.name.toLowerCase())`.
     WebKit here sorts by code point, which is why `localeCompare` alone put lowercase names last.
  4. **Following fsck vs "Talks sometimes":** the follow timer no longer returns when `talk` is off; only its chatter
     line checks `talk`. Verified with talk off: Mochi followed an awake fsck (x 311 → 823) and never fell.
     **Hunk note:** this is two lines in the same timer as WS-26's target clamp, so the diff hunks touch.
  5. **Sliders show their value:** a range field in `ui.settingsDialog()` shows an `<output>` next to the slider,
     updated on input. Verified: Mochi's Energy level showed 1 → 1.6 while dragging (snapshot checked).
  6. **Tears toggle feedback:** menu items can be `keepOpen`: the item stays, and its action returns the new
     `{icon, label}`. The tears item uses it. Verified: ☑ → ☐ with the menu still open, and config.json
     `"tears": false`.
  7. **WebKit data dir name:** done by WS-11. WebKit now gets an explicit `WebsiteDataManager` in WidgetSystem's
     data and cache folders (also in solo mode), so `__main__.py` isn't used anymore and `set_prgname` isn't needed.
  - **Performance:** none of these run while idle (menus, dialogs, one Mochi timer condition).
  - **Files:**
    - `themes/night-cron/theme.json` (`looks`);
    - `shell/runtime.js` (`frameMenu()` looks filter; `launcherMenu()` tears item `keepOpen`);
    - `shell/lib/ui.js` (`menu()` keepOpen item; `settingsDialog()` range field);
    - `shell/shell.css` (`.ws-field-range`, `.ws-field-val`, after `.ws-menu-label`);
    - `widgets/pet/main.js` (fsck-follow timer guard and chatter condition).
- **Review (in progress, paused 2026-11-28):** not started. To do: the theme looks list, slider values, the tears
  toggle in place, and Mochi following fsck with talk off.
- **Review (2026-11-29, frozen snapshot):**
  - **Item 1, looks per theme:**
    - `themes/night-cron/theme.json` has `"looks": ["glass", "tint", "clear"]`, and `frameMenu()` filters
      the options but always keeps the instance's current look.
    - Live (copy of the snapshot, port 47880): the clock's frame menu shows Glass/Tint/Clear in Night Cron and
      all four in Glass.
  - **Item 4, follow with talk off:**
    - The fsck-follow timer no longer returns when `talk` is off; only the chatter line checks it.
    - Live: with talk off, Mochi awake, and fsck kept working nearby by crack tickets, Mochi followed it along
      the clock's top (x 447–577 over 45 s) and stayed on that surface. That's WS-26's clamp.
    - Note: at night Mochi tends to fall asleep (the 10 % chance per 5 s), and a sleeping Mochi doesn't follow.
      That's intended, but it makes this look broken if you test after 23:00.
  - **Item 5, slider values:** a range field now has an `<output>` updated on `input`. Live: Mochi's Energy level
    showed 1 → 1.6 (0.5–2, step 0.1).
  - **Item 6, tears toggle:** `keepOpen` menu items run their action and update icon/label in place. Live: ☑ → ☐
    with the menu still open, and back to ☑. `config.tears` follows.
  - **Items 2 and 7:** handled by WS-25 and WS-11 respectively. WS-11's WebKit data manager is verified in its own
    review.
  - **Item 3, gallery sort, is held by the developer** until WS-24/25 are committed. The acceptance says "each
    item fixed or consciously rejected", so the ticket isn't done.
  - **Required change:**
    1. Item 3: after WS-24/25 land, use the case-insensitive comparator in `ui.gallery()` and the Navigator's
       `filteredOn()` (as the Dev notes describe), or reject the item explicitly in this ticket. Everything else
       here is reviewed and fine; only that item needs another look.
- **Dev notes, item 3 (2026-11-29, after WS-24/25 were committed):**
  - **Fix:** both lists compare lowercased names: `ui.gallery()` (`shell/lib/ui.js`, the `entries` sort) and the
    Navigator's `filteredOn()` (`shell/lib/navigator.js`; "coming soon" private entries still sort last).
  - **Verified** (isolated instance, port 47860, built-ins + CyberTasks + a demo dev widget "Space test"):
    - Widgets panel: `Clock | Daily Jobs | fsck | Mochi | Space test | System | Week Plan` (fsck was after System);
    - Navigator, Installed: Clock, CyberTasks, fsck, Mochi, Space test, System; Browse: the same, then DeskSprite
      (coming soon).
  - The other items were verified by the reviewer on 2026-11-29 (1, 4, 5, 6; 2 by WS-25, 7 by WS-11).
  - **Files:** `shell/lib/ui.js` (`gallery()` sort), `shell/lib/navigator.js` (`filteredOn()` sort).
- **Review, round 3 (2026-11-29):** item 3 checked in code: `ui.gallery()` and the Navigator's `filteredOn()` compare
  `name.toLowerCase()` (one line each); "coming soon" private entries still sort last. Ready for QA.
- **QA, final pass over all seven items (2026-11-29): Accepted.** Isolated instance from the newer snapshot (port
  47880, real window), built-ins with fsck, demo data.
  1. **Looks per theme: passes.** The clock's frame menu in Night Cron offers `Glass Tint Clear`; with the instance's
     look set to Solid it offers `Glass Tint Solid* Clear` (the current look stays visible); in the Glass theme all
     four (`Glass* Tint Solid Clear`).
  2. **Single-instance widgets in the gallery: passes.** With fsck on the desktop its card shows `On desktop ×`
     (every other card `× n +`); after removing it the card shows `Add`, and Add puts it back and flips the card to
     `On desktop ×`.
  3. **Case-insensitive sort: passes.**
     - Widgets panel: `Clock, fsck, Mochi, System`.
     - Navigator, Installed: `Clock, fsck, Mochi, System`; Browse: `Clock, CyberTasks, fsck, Mochi, System`, then
       DeskSprite (coming soon) last.
  4. **Following fsck with "Talks sometimes" off: passes.** The setting is false; Mochi dropped on the floor 210 px
     from an awake fsck walked from x 700 to exactly fsck's x − 40 (450), then hopped onto its nest and stayed
     there; fsck awake and within 300 px in 71 of 80 samples. No fall.
  5. **Slider value: passes.** Mochi's settings dialog: `Energy level` has `<output>` `1`, which follows the slider
     on `input` (1 → 1.6 → 0.5; range 0.5–2).
  6. **Tears toggle: passes.** In the ✦ menu: `☑` → `☐` with the menu still open, `config.tears` false, and back to
     `☑`/true on the second click; config.json ends true.
  7. **WebKit data dir: passes.** The instance's data and cache folders hold `widgetsystem/webkit` (no `__main__.py`
     folder was created in them), and the legacy `~/.cache/__main__.py` and `~/.local/share/__main__.py` were
     untouched (their dates are October and 20 November).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-28 · Dev · In Review · items 1,4,5,6 fixed; 2 by WS-25, 7 by WS-11; item 3 held until WS-24/25 are committed (one comparator)
  - 2026-11-28 · Reviewer · In Review (unchanged) · review paused before starting
  - 2026-11-29 · Reviewer · In Progress · items 1, 4, 5, 6 verified live (2 by WS-25, 7 by WS-11); must-fix: item 3 (gallery/Navigator case-insensitive sort) is still held, so the acceptance isn't met yet
  - 2026-11-29 · Dev · In Review · item 3 done: case-insensitive sort in the Widgets panel and the Navigator (fsck between Clock and Mochi)
  - 2026-11-29 · Reviewer · Ready for QA · item 3 checked in code (lowercase comparator in the gallery and the Navigator)
  - 2026-11-29 · QA · Accepted · final pass, all 7 items live: Night Cron looks filtered, On desktop/Add, sort, follow fsck with talk off, slider value, tears toggle in place, WebKit dirs

## WS-4 · "Hide widgets" makes a moving creature's animation loop spin at the display rate forever (hidden costs more CPU than visible)
- **Type:** Bug (performance) · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** `ctx.raf()` (`shell/runtime.js`) keeps calling `requestAnimationFrame` while `S.hidden` and only
  skips the callback. Mochi (and fsck) stop their loop *from inside the callback* once settled (`settled()` →
  `stopLoop()`), which never runs while hidden. Mochi's 250 ms decision timer keeps waking the loop (`decide()` →
  `wakeLoop()`), so within seconds of hiding a rAF loop runs at the panel's 144 Hz until the widgets are shown again.
- **Evidence:**
  - rAF calls per second with only Mochi on the layer:
    - visible: `[0,0,0,0,0,0,0,0,20,21,20,22,21,…]` (idle, then one short walk)
    - hidden: `[125,144,144,144,144,144,144,145,144,…]` (sustained for the whole 20 s)
  - A/B, 3 × 15 s, hidden vs visible, Mochi only (2026-11-25): QA web process **5.53 % vs 3.09 %**, QA host
    3.27 % vs 2.71 %; NVIDIA util 5.0 % vs 0.2 %. Xwayland +5.8 and iGPU +8.9 points are within this desktop's noise
    (empty-vs-empty run: ±1.5 / ±12).
  - On 11-21: hidden 5.1 % web + 2.4 % host, while an empty layer is 0.2 % + 0.3 %.
- **Acceptance:**
  - While hidden, `ctx.raf` loops make no requestAnimationFrame calls: suspend and resume on visibility, and the
    widget's timers don't restart them.
  - Hidden-with-Mochi CPU is at the empty-layer level (≈0.3 % web).
  - WIDGET_API's "pauses automatically" matches reality (WS-17 item 4).
- **Dev notes (2026-11-26):**
  - **Root cause:** `ctx.raf` kept calling `requestAnimationFrame` while `S.hidden` and only skipped the callback.
    Mochi stops its loop from inside that callback, so once hidden the loop could never stop.
  - **Fix (`shell/runtime.js`):** new module-level `animLoop()` + `loops` set (section "animation loops", above
    `makeCtx`); `ctx.raf` now returns `track(animLoop(...))`. `toggleHidden()` parks every loop (no timer, no rAF)
    and resumes them on show. A loop created while hidden starts parked. Shared with WS-19 (timer pacing). Also
    `say()` bubbles no longer run a per-vsync rAF loop (they follow the speaker from `animLoop` plus a 33/100 ms
    timer, typing is time-based at ~40 chars/s), and `shell/lib/particles.js` skips bursts while hidden.
  - **Docs:** WIDGET_API §Timers `ctx.raf` now describes the pacing and parking (WS-17 item 4).
  - **Measured** (dev instance, 5 × 15 s A/B, settle 5 s, hour pinned to 14:00; web / host % of one core):
    - before: hidden Mochi **4.53 / 2.24** vs empty 0.33 / 0.35, rAF 144.6/s
    - after: hidden Mochi **0.41 / 0.43** vs empty 0.27 / 0.39, rAF 0/s (also 0 rAF in 8 s of jump + feed + say while hidden)
  - **Files:** `shell/runtime.js` (`animLoop`/`loops`, `ctx.raf`, `toggleHidden`, `say()` placement + `liveBubbles`),
    `shell/lib/particles.js` (hidden check + 40 fps pacing), `docs/WIDGET_API.md` (§Timers line).
- **Review (2026-11-26):**
  - **`animLoop` (`shell/runtime.js`, section "animation loops") is correct.**
    - `toggleHidden` parks every loop (clears both the timer and the rAF) and resumes on show with `last = due =
      now`, so there is no dt spike.
    - A loop created while hidden starts parked.
    - `stop()` inside the callback is safe (`schedule()` checks `loops.has`).
    - `ctx.raf` returns `track(stop)`, so unmount removes the loop.
    - Errors stop the loop and report, as before.
    - `particles.js` skips bursts while hidden and paces at ~40 fps.
    - Bubbles no longer have a per-vsync loop: `place()` returns early while hidden.
  - **Live, isolated instance (port 47871), counting `requestAnimationFrame` calls:**
    - Mochi + a test widget, hidden: 0 rAF in 10 s, so Mochi's timers can't restart a loop;
    - a `ctx.raf({fps: 30})` loop created while hidden: 0 while hidden, 31/s once shown, 0 after `stop()`;
    - removing that widget: its loop's rAF went from 31/s to 0;
    - 10 rapid hide/show toggles during a DeskSprite fight: one loop afterwards (61 rAF/s at its 60 fps), no
      duplicates.
  - **DeskSprite:**
    - fight (rAF): hidden → 0 rAF/s and its fight clock frozen; shown → resumes (clock advanced again);
    - chill (`ctx.every(33)`, not rAF): its game time stops while hidden because it checks `visibility`. Its
      30 Hz timer keeps firing, which is DeskSprite's own business, not this ticket.
  - **CPU A/B (web / host % of one core, `top` 10 s, 3 s settle, alternated 3×):**
    - stock layout (clock, sysmon, Mochi): visible 2.4/2.5, 1.4/0.9, 3.2/3.2; hidden 1.7/1.8, 0.7/0.7, 1.0/0.9;
    - Mochi only, hidden vs empty layer: 0.9/1.1 vs 0.2/0.4; 0.6/0.8 vs 0.2/0.1; 0.6/0.7 vs 0.1/0.3.
    Hidden Mochi is down from ~4.5–5.5 % (QA's numbers) to about 0.5 points above empty. The Dev notes measured
    0.41/0.43 vs 0.27/0.39. QA should check the "≈ empty level" acceptance with its own 15 s A/B.
  - **Notes (non-blocking):**
    - A bubble's `pump` timer keeps running at 10 Hz while hidden, for the bubble's lifetime. A `duration: 0`
      bubble keeps it running until closed.
    - Every running loop calls `place()` on every live bubble, so each bubble is placed once per loop per
      frame. The writes are change-guarded, but each `place()` does a `getBoundingClientRect`.
    - Pre-existing (HEAD did the same): `track()` adds one disposer per `ctx.raf`/`every`/`after` call and never
      removes it on `stop()`. Mochi starts and stops loops often, so the array grows over a long session.
  - Verdict: Ready for QA.
- **QA (2026-11-27):**
  - Tested on a frozen snapshot: a worktree of 1d12783 with the working-tree diff of 2026-11-27 13:35 applied (includes the in-progress WS-19 Mochi work) plus the untracked tests/, shell/lib/perf.js and tools/perf. Isolated instance on port 47881, all four XDG dirs in a scratch dir, demo data only, host paint counter on (`WIDGETSYSTEM_PERF_FRAMES`). Perf A/B: alternating AB/BA, 3 s settle, then the sample; values are % of one core, mean of A vs mean of B, and the paired A−B with a 95 % CI.
  - **The rAF spin is fixed.** Page `requestAnimationFrame` calls per second with only Mochi:
    - visible: `[0,0,0,0,0,5,0,…,6,30,11,0,0]`;
    - hidden: `[0 × 20]`;
    - hidden while sending `say` and `feed`: `[0 × 8]`;
    - shown again: `[17,0,0,0,0,22]`.
  - **But hidden Mochi is not at the empty-layer level yet.** A/B, 8 × 15 s, A = Mochi added, then hidden; B = empty
    layer:

    | metric | hidden Mochi | empty | A−B (95 % CI) |
    |---|---|---|---|
    | web % | 1.28 | 0.57 | +0.71 ±0.26 |
    | host % | 1.28 | 0.83 | +0.45 ±0.21 |
    | Xwayland % | 1.25 | 0.68 | +0.57 ±0.21 |
    | gnome-shell % | 17.3 | 17.5 | −0.3 ±1.0 |
    | iGPU busy | 62.8 | 61.2 | +1.7 ±5.6 |
    | **host paints/s** | **0.90** | **0** | +0.90 ±0.19 |

    All 16 samples had rAF available (the layer wasn't covered). NVIDIA: no effect (see the round-2 perf notes).
  - **Cause: the hidden layer still paints.** While hidden, Mochi's 250 ms timer keeps blinking (toggling `.pet.blink`)
    and Mochi keeps talking (`ctx.say` creates and fades a bubble). Each DOM change under the hidden containers costs
    host paints, although `opacity: 0; visibility: hidden` shows nothing. MutationObserver + paint counter, three 40 s
    windows hidden:
    - 0 paints (no mutations);
    - 2 paints (one blink on, one off);
    - 14 paints (3 blinks plus a speech bubble created and faded out).
    Each paint is ≈0.9 % of a core across web/host/Xwayland (WS-23), which matches the delta above. The stock layout
    shows the same effect: hidden clock + sysmon + Mochi still painted 0.77/s (sysmon's 2 s refresh), vs 1.23/s shown.
  - **Reopened for this remainder only.** The animLoop part is good and can stay as is.
  - **To accept:**
    - While widgets are hidden there are 0 host paints with Mochi, and with the stock layout. For example: take the
      hidden containers out of rendering (`display: none` / `content-visibility: hidden` after the fade-out), or have
      `say()` and widgets skip DOM writes while hidden (Mochi's blink and talk; sysmon could skip its refresh on
      `visibility`).
    - The same A/B shows hidden Mochi within the noise of the empty layer (web delta CI includes 0).
- **Dev notes, remainder (2026-11-27):**
  - **Root cause:** `body.ws-hidden` only made the layers `opacity: 0; visibility: hidden`. They were still rendered, so
    any DOM write under them (Mochi's blink and squash, a `say()` bubble, sysmon's 2 s refresh) cost a full-layer host
    paint (WS-23).
  - **Fix:**
    - `shell/runtime.js` `toggleHidden()`: 300 ms after hiding (after the fade) it caches the actors' rects and adds
      `body.ws-asleep`. Showing removes it first.
    - `shell/shell.css`: `body.ws-asleep` sets `display: none` on `#ws-desk`, the overlays, the bubble layers and the
      rims. `content-visibility: hidden` was tried first: it cut most paints, but a sysmon refresh, a new bubble or
      Mochi's squash still painted (3–6 per 30 s).
    - `Instance.mount()` ResizeObserver: ignores the 0×0 while asleep and a repeat of the last size, so widgets get no
      `resize` events from hiding or showing.
    - `actorsList()`: while asleep, returns each actor's last measured rect (`el.wsRect`), so `ctx.desktop.actors()`
      stays right for other widgets.
    - CyberTasks `week.js` (WS-8 hunk) recounts its "+N MORE" on `visibility`.
  - **Measured** (dev instance, port 47852, host paint counter):
    - Host paints over 60 s hidden, with a `say`, a `feed` and a `jump` sent while hidden:
      - Mochi only: 29 before → content-visibility 1–2 → **0**.
      - Stock layout (clock + sysmon + Mochi): 43 → content-visibility 22 → **0**.
    - A/B, 8 × 15 s, ABBA, A = Mochi added then hidden, B = empty layer, paired A−B with 95 % CI:

      | | web % | host % | paints/s | rAF available |
      |---|---|---|---|---|
      | before (QA round 2) | +0.71 ±0.26 | +0.45 ±0.21 | +0.90 | 16/16 |
      | after | **+0.10 ±0.10** | **+0.02 ±0.13** | **0.00** | 16/16 |

      Means: hidden Mochi web 0.47 / host 0.77 vs empty 0.37 / 0.74. System busy ≈1.28 cores (video wallpaper and the
      user's own instance) in both phases.
  - **Show restores everything:** the frames' rects are identical before and after, Mochi stands where it was (a jump
    sent while hidden plays out after showing), and a bubble said while hidden appears centred above Mochi on show.
  - **Files (remainder hunks):** `shell/runtime.js` (`toggleHidden()` + `asleepTimer`; `Instance.mount()` ResizeObserver
    guard; `actorsList()` cached rects), `shell/shell.css` (`body.ws-asleep` rule under the `ws-hidden` rule),
    CyberTasks `src/week.js` (`visibility` handler, listed under WS-8).
- **Review, remainder (2026-11-27):**
  - Code:
    - `toggleHidden()` (`shell/runtime.js`) adds `body.ws-asleep` 300 ms after hiding, cancelled by
      `clearTimeout` on every toggle, and removes it before broadcasting `visibility` on show.
    - `shell.css` sets `display: none` on desk, overlays, bubble layers and rims. `#ws-ui` (✦ menu, modals,
      gallery, Navigator) and `#ws-particles` aren't in the list, so menus keep working while asleep, and
      particles already skip bursts while hidden.
    - The ResizeObserver guard (`Instance.mount()`) drops callbacks while asleep and a repeat of the last size.
      A real resize made while asleep is still delivered at wake, because its size differs from the last one
      seen. A widget mounted while asleep gets its first `resize` at wake (`seen` starts empty).
    - `actorsList()` caches `el.wsRect` while awake and reports it while asleep.
    - Frame rects (`getRect`, `desktop.widgets()`) come from cfg, so they're unaffected.
  - **Live, isolated instance (port 47871), host paint counter on, stock layout + a probe widget:**
    - Hidden for 30 s, with a `feed` sent to Mochi and a `say` from the probe while hidden: **0 host paints**.
    - Plain hide/show: no `resize` event.
    - `ctx.frame.resize(300, 200)` while asleep: no event while asleep, then exactly one at wake (272×172
      content box).
    - `ctx.desktop.actors()` while asleep returned Mochi's last rect (159, 748, 56×50), not 0×0.
    - Fast hide/show/hide (three toggles within 300 ms) → hidden and asleep; show/hide/show → shown, not
      asleep. No stray class either way.
  - Notes (non-blocking):
    - An actor created while asleep has no cached rect yet and reports 0×0 until shown.
    - A widget mounted while asleep measures 0×0 inside `mount()` and only gets its real size from the wake
      `resize`. That's fine for widgets that listen to `resize`.
    - Possibly cosmetic: on show, the layers come back from `display: none` and lose their opacity transition
      the same instant, so the fade-in may not play. I didn't check this visually.
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot: a worktree of f12fe55 plus the working-tree diff taken at 22:58, plus the untracked perf files.
    Isolated instance on port 47881 with all four XDG dirs in a scratch dir, demo data only, host paint counter on,
    hour pinned to 14:00. The snapshot has the WS-19 Mochi work in it.
  - **0 host paints while hidden:**
    - stock layout (clock, sysmon, Mochi), 60 s hidden with `say`, `feed` and `jump` sent to Mochi: **0 paints**;
    - Mochi alone, 60 s hidden with `say`, `feed` and `jump`: **0 paints**;
    - `body` is `ws-hidden ws-asleep` while hidden.
  - **Show restores everything:**
    - stock layout: frame rects (cfg and DOM) identical before and after; Mochi back at the same spot
      (`translate(231.4px, 798px)`);
    - a `feed` queued while hidden plays out after showing: Mochi was mid-flight 0.6 s after show and stood on its
      nest 3 s later;
    - a bubble said just before showing appears centred above Mochi (bubble x 202–377, Mochi centre 289; bubble
      bottom 807, above Mochi's top 817).
  - **A/B, 8 × 15 s, AB/BA, A = Mochi added and then hidden, B = empty layer.** The hide was confirmed in every A
    phase (`hidden = true` 8/8). Paired A−B with 95 % CI:

    | | hidden Mochi | empty | A−B |
    |---|---|---|---|
    | web % | 0.95 | 0.84 | +0.11 ±0.07 |
    | host % | 0.93 | 0.94 | −0.01 ±0.08 |
    | Xwayland % | 0.24 | 0.08 | +0.16 ±0.41 |
    | host paints/s | 0 | 0 | 0 |
    | page rAF calls/s | 0 | 0 | 0 |

    rAF was available in all 16 samples (the layer wasn't covered). The web delta's CI just misses 0, but at +0.1
    point it is the hidden widget's JS timers (Mochi's 250 ms tick). Nothing paints, and host CPU is at the empty
    level. I accept this as "at the empty-layer level" (round 1: +2.4 web; the original bug: hidden 5.5 % vs
    visible 3.1 %).
  - **Correction to my round-2 numbers.** The round-2 A/B table above ("hidden Mochi 1.28 / empty 0.57 … 0.90
    paints/s") did **not** measure a hidden Mochi. That script's hide call failed (shell quoting: a syntax error in
    the eval), so its A phases were Mochi *shown*. The same mistake hit my first run today (A = shown: web +0.81
    ±0.14, paints 0.58/s). The round-2 reopen still stood on the correctly hidden checks: 2 and 14 paints in 40 s
    from blinks and bubbles, and the Dev measured 29 paints in 60 s before this fix. The scripts now use the hide
    from a file and log `hidden` after every hide.
  - **Fade-in on show (the reviewer's question): it no longer plays.** `#ws-desk` opacity sampled every 20 ms,
    starting in the same eval as the show: `1.00` at 3 ms and after, with no CSS transition running. The fade-out
    on hide still plays (1.00 → 0.76 → 0.41 → 0.20 → 0.07 → 0.01 → 0 over ~250 ms, then `display: none`). This is
    cosmetic: widgets pop in instead of fading. Filed as WS-27, not a blocker here.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Review · ctx.raf loops parked while hidden; hidden Mochi at empty level
  - 2026-11-26 · Reviewer · Ready for QA · loops park/resume correctly, nothing leaks on unmount, 0 rAF while hidden; hidden Mochi ≈ +0.5 pt over empty in my A/B
  - 2026-11-27 · QA · Reopened · 0 rAF while hidden (fixed), but the hidden layer still paints 0.9/s (blinks, bubbles): hidden Mochi +0.71 web / +0.45 host / +0.57 Xwayland over empty
  - 2026-11-27 · Dev · In Review · hidden layers leave rendering after the fade: 0 paints while hidden; web CI includes 0
  - 2026-11-27 · Reviewer · Ready for QA · remainder: ws-asleep gives 0 host paints hidden (stock layout + feed + say); resize guard, actor cache and toggle race verified live
  - 2026-11-27 · QA · Accepted · 0 host paints and 0 rAF over 60 s hidden (stock and Mochi-only, with say/feed/jump); A/B hidden Mochi vs empty web +0.11 ±0.07, host −0.01, paints 0; show restores; round-2 A/B numbers corrected; no fade-in on show → WS-27

## WS-13 · Analog clock ignores "Show seconds" and repaints every second
- **Type:** Bug (performance) · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:** in analog mode the seconds hand is always drawn and rotated every second
  (`widgets/clock/main.js`, `.hand.s`), even with `seconds: false` (the default). Digital mode respects the setting
  and touches the DOM once a minute. Each tick recomposites the full-screen layer.
- **Evidence:** A/B, 3 × 10 s, analog vs digital (2026-11-25): QA web process 0.93 % vs 0.43 %, host 0.8 % vs 0.4 %
  (Xwayland +4.8 points, inside the noise band). On 11-21: analog 1.7 % + 1.1 % vs digital 0.35 % + 0.35 %.
- **Acceptance:**
  - Analog mode hides the seconds hand when "Show seconds" is off and then updates once a minute.
  - With seconds on, the cost stays as it is now.
- **Dev notes (2026-11-27, in progress: fix verified, measurement to redo):**
  - **Fix (`widgets/clock/main.js` `render()`):** in analog mode with "Show seconds" off, the seconds hand is hidden
    (`display: none`) and the hands are computed from whole minutes, so they move once a minute. Every write is guarded
    (hand transforms, weekday text), so the 1 s timer writes nothing in between. With seconds on, it behaves as before.
  - **Verified:** `{mode: analog, seconds: false, secHandDisplay: none}`.
  - **Measurement to redo:** an A/B of the new analog clock vs HEAD's (as a dev widget `clockorig`) gave web 0.58 vs
    0.75 and host 0.78 vs 0.87, but only 0.02 vs 0.03 paints/s for both. HEAD should paint about 1/s, so the layer was
    probably covered (WebKit suspends rendering). Redo with the rAF-available probe.
  - **Files:** `widgets/clock/main.js` (`render()` analog branch).
- **Measurement redone (2026-11-28):** A/B, 6 × 15 s, ABBA, dev instance, rAF verified firing in every sample (1.0),
  system ≈1.3 cores busy (QA measuring at the same time, so rely on the paint counts). A = the new analog clock, B =
  HEAD's (as dev widget `clockorig`), both with "Show seconds" off:

  | | web % | host % | host paints/s |
  |---|---|---|---|
  | new | 0.54 | 0.96 | **0.17** |
  | HEAD | 1.37 | 1.47 | 1.00 |
  | A−B (95 % CI) | **−0.82 ±0.23** | **−0.51 ±0.17** | −0.83 ±0.43 |

  - The remaining 0.17/s is about 2.5 paints per 15 s phase: the clock is re-added each phase, so late first-render
    paints fall inside the sample. At steady state the hands move once a minute.
  - The earlier 0.02/0.03 run was taken while the layer was covered.
- **Review, round 4 (2026-11-28):**
  - Code (`widgets/clock/main.js` `render()`): with "Show seconds" off the hands use whole minutes, the seconds hand
    is `display: none`, and every write (hand transforms, the seconds hand's display, the weekday) is compared
    first. The 1 s timer stays, but it only reads. With seconds on it behaves as before.
  - Live (isolated instance from the snapshot, port 47873; clock set to analog, a MutationObserver on its shadow root):
    - seconds off, 65 s: **2 mutations** (the hour and minute hands at the minute), seconds hand `display: none`;
    - seconds on, 5 s: 23 mutations (hands every second, as before), seconds hand shown.
  - The A/B in the dev notes (rAF verified firing, 1.0 → 0.17 paints/s) matches.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot, isolated instance on port 47874, host paint counter on. The clock alone,
    analog.
  - **Seconds off:** the seconds hand is `display: none`; the hour and minute hands show the time (snapshot
    `ev/ws13-analog-crop.png`). MutationObserver on the clock's shadow root for 65 s: **2 mutations** (the two hands at
    the minute) and **1 host paint**.
  - **Seconds on:** the hand is shown (`display: inline`); 33 mutations and 10 paints in 10 s (one per second, as
    before).
  - **Cost, 30 s per state, alternated twice** (own-process CPU; background 1.7–3.8 cores, so only these numbers
    count):

    | state | web % | host % | paints/s |
    |---|---|---|---|
    | analog, seconds off | 0.43, 0.47 | 0.70, 0.67 | 0.033 |
    | analog, seconds on | 1.60, 1.30 | 1.43, 1.33 | 1.00 |
    | empty layer | 0.33 | 0.67 | 0 |

    With seconds off, analog costs about what an empty layer does (+0.1 web, ≈ 0 host). With seconds on, the cost is
    the old one: one paint per second.
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-27 · Dev · In Progress · analog hides seconds hand when off; re-measure
  - 2026-11-28 · Dev · In Review · A/B redone with rAF firing: 1.0 → 0.17 paints/s, web −0.82, host −0.51
  - 2026-11-28 · Reviewer · Ready for QA · round 4: analog with seconds off writes the DOM once a minute (2 mutations in 65 s, live)
  - 2026-11-29 · QA · Accepted · analog with seconds off: seconds hand hidden, 2 mutations / 1 paint in 65 s, web 0.45 vs empty 0.33; seconds on unchanged at 1 paint/s

## WS-19 · Mochi is the main idle CPU cost: ~2.4 % web + ~2.2 % host on average, and its loop wakes at 144 Hz to draw 40 fps
- **Type:** Performance · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA
- **Observation:** of the default layout (clock + sysmon + Mochi), Mochi accounts for almost all of the idle cost.
  It walks or jumps for a few seconds every 4–13 s. While moving:
  - `ctx.raf` re-requests a frame on every vsync and only skips the callback below the fps cap, so the page wakes
    144×/s for a 40 fps animation.
  - The interactive overlay moves, so the shell sends a new input region about every 1.5 s on average (19
    `host.inputRegion` calls in 30 s). Each is an XShape update in the host and Xwayland.
  - The classic skin's moving `.shadow` has `filter: blur(2px)`.
- **Evidence (A/B, 3 × 10 s each, 2026-11-25):**
  | scenario | QA web % | QA host % | Xwayland % | gnome-shell % | iGPU busy % | NVIDIA util % / W |
  |---|---|---|---|---|---|---|
  | default layout vs empty | 3.20 vs 0.30 | 2.80 vs 0.47 | 20.4 vs 17.1 | 16.2 vs 20.9 | 54 vs 66 | 0.7 vs 0.0 / 2.29 vs 2.26 |
  | Mochi only vs empty | 2.73 vs 0.33 | 2.63 vs 0.47 | 24.4 vs 18.8 | 20.6 vs 15.6 | 65 vs 49 | 0.5 vs 0.2 / 2.35 vs 2.30 |
  | sysmon vs empty | 0.70 vs 0.37 | 0.87 vs 0.47 | ≈ | ≈ | ≈ | ≈ |

  Xwayland, gnome-shell and the GPU numbers move as much between two empty runs (±1.5, ±3, ±12 points), so only the
  web/host deltas are solid. The Mochi rows lean the same way (Xwayland +5.6, gnome-shell +5.0).
- **Acceptance:**
  - Mochi-only average web + host CPU drops clearly, e.g. below 2 % combined in the same A/B.
  - Suggested: `ctx.raf` with an fps cap schedules with a timer (or skips requestAnimationFrame) between frames;
    the input region for moving creatures updates at most a few times per second, or uses a larger padded rect; no
    blur filter on moving parts.
  - Re-measure with the perf harness when it lands.
- **Dev notes (2026-11-27, round 3; replaces the earlier in-progress notes):**
  - **What drives the cost:** host paints. Each one costs ≈0.9 % of a core, whatever its size (WS-23). Input-region
    updates turned out minor:
    - 4 updates/s added web +0.60 / host +1.00 on an empty layer (~0.4 % per update/s);
    - Mochi now makes ~0.1 updates/s;
    - the 120 ms region poll itself, with an interactive overlay present, is web +0.13 ±0.17 (noise).
  - **Mochi's paints by source** (300 s shown, MutationObserver + paint counter): the round-2 version spent ~half its
    paints on blinks (3–8 s apart, 2 paints each), then the walk, then bubble CSS steps.
  - **Fix (all in place, Mochi looks the same):**
    - `shell/runtime.js` (from rounds 1–2): `animLoop` paces frames with a timer (one rAF per frame); bubbles follow their
      own speaker; the bubble timer slows to 2 Hz while hidden; the region rects are grid-snapped; the region poll is
      gated, plus `ui.onModalChange`. `shell/lib/particles.js`: ~40 fps, nothing while hidden.
    - `widgets/pet/main.js`:
      - the loop runs at 30 fps; walking draws a stepped waddle at 12 fps; air and drag draw at 30 fps; the final pose is
        always drawn;
      - blinks every 6–14 s (was 3–8);
      - rest between trips 6–16 s (was 4–13);
      - write-guarded `renderNest()`; stats saved on the first life tick, then once a minute.
      - **Sleeping-Mochi bug (older than round 1):** while asleep, `decide()` returns early without setting `pet.next`,
        so the 250 ms timer called `decide()` + `wakeLoop()` on every tick and restarted the loop ~2–4×/s all night.
        Asleep now skips decisions, and the "z" is stepped by that same timer every 2 s (`data-z`) instead of a CSS
        animation, whose `steps(3)` applied per keyframe segment: 6 changes per cycle.
    - `widgets/pet/style.css`: no blur filter on `.shadow`; the squash and the blink are instant (no transition frames);
      `.zzz[data-z]` states.
    - `shell/shell.css`: the bubble pop-in is `steps(2)` and the fade-out a single step.
  - **Measured** (dev instance, port 47852, host paint counter; rAF was available in every sample, never covered;
    system ≈1.3 cores busy (video wallpaper, the user's own instance), except ≈0.87 in the last asleep run):
    - **Steady state, 300 s shown, Mochi alone, hour pinned to 14:00** (the target metric):

      | | paints/s | blink frames | move frames | bubble frames |
      |---|---|---|---|---|
      | round 2 (QA's version, as dev widget `petr2`) | 0.63 | 100 | 75 | 6 |
      | now | **0.47** | 56 | 67 | 9 |

    - **A/B, 10 × 15 s, ABBA, Mochi re-added every A phase vs empty, paired A−B ±95 % CI.** Each phase includes the
      greeting bubble and the first trip, so paints/s read higher than steady state:
      - round 2: web +0.79 ±0.18, host +0.49 ±0.19, paints +0.99, rAF 1.17/s. This reproduces QA's
        +0.82 / +0.42 / 0.95.
      - with blink/rest cut: web +0.79 ±0.12, host +0.47 ±0.15, paints +0.79, rAF 0.91/s.
      - Web/host CPU didn't move measurably here: at <1 paint/s the paint share sits inside this design's noise.
    - **Asleep Mochi vs empty, 6 × 15 s ABBA:**

      | | web | host | paints/s | rAF/s |
      |---|---|---|---|---|
      | before | +1.40 ±0.12 | +1.44 ±0.30 | 1.40 | 3.33 |
      | after | **+0.73 ±0.12** | **+0.32 ±0.09** | **0.53** | **0** |

    - Earlier in this ticket (round 1, 2026-11-25/26): Mochi vs empty 3.55 / 2.87 → 1.04 / 0.98 (web / host %); HEAD's
      Mochi on the same shell 6.6 paints/s → 1.07.
  - **For the reviewer:** "idle" here means shown with no interaction, trips included. A Mochi standing still paints
    only for blinks: ~0.2/s.
  - **WS-26** (Mochi drops off its porch when following fsck) is untouched.
  - **Files (WS-19 hunks):**
    - `widgets/pet/main.js`: `renderNest` guards; `decide()` `pet.next`; `stopLoop`/`wakeLoop` fps; `step()` drawing
      block; the 250 ms timer (sleep branch, `zzz`, blink interval); life tick `lifeTicks`/`st.t`.
    - `widgets/pet/style.css`: `.body` transition removed; `.eye` transition removed; `.shadow` gradient; `.zzz` states;
      neon `.shadow` filter.
    - `shell/shell.css`: `.ws-bubble` animation/transition steps.
    - `shell/lib/particles.js`: `STEP` pacing, hidden check.
    - `shell/lib/ui.js`: `onModalChange` + calls in `openModal`/`closeModal`.
    - `shell/runtime.js`: `animLoop`/`loops` section; `ctx.raf`; `say()` (`liveBubbles`, pump, typing); `updateRegion`
      snapping; the region poll interval + `ui.onModalChange(scheduleRegion)`.
- **Review (2026-11-27):**
  - **Shell:**
    - `animLoop` (timer, then one rAF per frame; parked while hidden) was reviewed under WS-4 and is unchanged.
    - `say()`: typing is time-based (~40 chars/s), and `place()` returns early while hidden. The pump runs at
      33 ms while typing, 100 ms otherwise and 500 ms while hidden, and `close()` clears it. Bubbles follow
      their speaker through `liveBubbles`.
    - Region: interactive overlays are padded and snapped outward to a 32 px grid. The 120 ms poll only runs
      while an instance has interactive overlays (and not while hidden), with a once-a-second safety tick and
      nothing in browser mode. `ui.onModalChange(scheduleRegion)` covers modals opening and closing.
    - `particles.js` paces at 25 ms and skips bursts while hidden.
    - Bubble CSS: pop-in `steps(2)`, fade-out `steps(1)`.
  - **Mochi (`widgets/pet/main.js`, `style.css`):**
    - **Stepped walk:** physics runs every frame at 30 fps, drawing happens at 12 fps while walking, and the final
      pose is always drawn (`settled()` makes it due), so Mochi never stops between poses.
    - **Intervals:** blinks every 6–14 s, rests between trips 6–16 s.
    - **Sleep:** the sleep branch skips `decide()`, so the old loop restart (2–4 per second all night) is gone.
      The "z" steps from the 250 ms timer every 2 s through `data-z` 0/1/2.
    - **Styles:** no blur filter on `.shadow` (gradient instead), and no transitions on the squash or the blink.
  - **Can stats be lost on quit?** Practically no.
    - Feed and play `save()` immediately.
    - The life tick saves once a minute and keeps `st.t` current in memory. A remount in the same page reads
      the cached object, so it decays from there.
    - After a quit, load-time `decay()` recomputes from the saved `st.t`.
    - The only loss: up to 60 s of the sleep-vs-awake energy difference (+30 vs −6 per hour), about
      0.6 points at most.
  - **Spot check (isolated instance, port 47871, host paint counter, Mochi alone, shown, hour not pinned):**
    120 s → 0.72 paints/s, 1.6 rAF/s. The Dev notes' steady state is 0.47 over 300 s with the hour pinned; a 120 s
    window with random trips is noisy. QA's A/B decides the acceptance.
  - Notes (non-blocking):
    - The 32 px region snap plus 10 px padding blocks clicks up to ~42 px around a creature (was 10 px). A
      click that misses Mochi in that band doesn't reach the desktop or app below. A 16 px grid would halve
      that, at a few more region updates.
    - Mochi's 0.72 vs 0.47 paints/s above may also partly come from the hour (14:00 pinned vs live).
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27 night and 2026-11-28):**
  - Two frozen snapshots of the working tree (2026-11-27 22:58, and the PM's 2026-11-28 snapshot, copied before
    use). Isolated instance on port 47881 with all four XDG dirs in a scratch dir, host paint counter on, hour pinned
    to 14:00, Mochi alone. rAF was available in every sample (144–145/s, one 137), so the layer was never covered.
    Desktop: 1.3–1.9 cores busy in the background (other agents' instances on 47852 and the user's own instance were
    running), so Xwayland/gnome-shell deltas are noise here (Xwayland 6–17 % with nothing of ours changing). The
    numbers below are the instance's own CPU and paint counts.
  - **Steady state, shown Mochi, 300 s per run, after 25 s of settling:**

    | snapshot | nest | paints/s | web % | host % | page rAF calls/s | disposers at end |
    |---|---|---|---|---|---|---|
    | 11-28 | stock spot (60, 798) | **0.79** | 1.40 | 1.53 | 1.82 | 4 |
    | 11-28 | mid-screen (700, 600) | **0.97** | 1.60 | 1.67 | 2.23 | 4 |
    | 11-28 | stock spot, with source breakdown | **0.76** | – | – | – | – |
    | 11-27 | mid-screen (700, 600), run 1 | **0.95** | 1.76 | 1.97 | 1.77 | 4 |
    | 11-27 | mid-screen (700, 600), run 2 | **1.19** | 1.83 | 1.99 | 2.58 | 4 |

    The target of about 0.5 paints/s is **not met** in any of five 300 s runs (0.76–1.19, mean ≈ 0.93). The Dev's
    0.47 and the reviewer's 0.72 are at the low end of this spread.
  - **Where the paints come from** (MutationObserver over 300 s, distinct frames with a change; 228 paints):
    - walking/jumping (`.pet` transform): 172 frames, about 75 %;
    - blinks (`.pet` class on/off): 56 frames (28 blinks), about 25 %;
    - no bubble, squash or nest-text changes in that window.
    The Dev's 300 s had 67 move frames. The rate is set mostly by how far Mochi happens to walk: a long trip at the
    12 fps waddle is 20–45 paints.
  - **Asleep Mochi** (energy 5, `.sleep` on): **0 rAF calls/s** over 120 s, as required. But it still paints
    **0.49/s**: the "z" steps every 2 s, all night. Asleep vs empty A/B: web +0.68 ±0.27, host +0.27 ±0.22,
    paints 0.62/s, so a sleeping Mochi costs almost as much as an awake one.
  - **A/B, shown Mochi vs empty layer, 8 × 15 s** (Mochi re-added each A phase): web 1.55 vs 0.74 (**+0.81 ±0.27**),
    host 1.33 vs 0.91 (**+0.42 ±0.14**), Xwayland −0.3 ±4.1 (noise), paints +0.56/s. Web + host = 1.23 points, so
    the ticket's written criterion ("below 2 % combined") **is met**; round 1 was +2.4 / +2.2. The 11-27 snapshot
    gave the same: +0.81 ±0.14 / +0.47 ±0.11.
  - **Region snap and click-through** (read from the window's X input shape; no input injected):
    - Mochi on the floor at x 898–954, y 995–1045 → input rect 864–992 × 960–1056 (128×96). That's 34 px left,
      38 px right and 35 px above Mochi where a click lands on the widget layer instead of the desktop: 12 288 px²
      for a 2 800 px² creature.
    - On its nest the band is 19–21 px at the sides, 12 px above.
    - Only the bare desktop is affected: app windows sit above the layer, so clicks on apps always reach them. A
      desktop icon (DING) whose edge is within ~35 px of a walking Mochi misses the click while Mochi is there.
    - My judgement: acceptable for now, since Mochi moves on and the user can click again. But a 16 px grid would
      halve the band for ~0.1 more region updates/s, which is negligible (≈0.4 % per update/s). Filed as WS-28 (Low).
  - **Reopened, for the steady-state paint rate only.** The CPU criterion and asleep 0 rAF pass, and the code
    changes are fine.
  - **To accept:**
    - Shown Mochi under ~0.5 paints/s over 300 s, in at least two runs.
    - Asleep Mochi near 0 paints/s, e.g. a static "z" or one step every 6–10 s.
    - Options for the awake rate: draw the waddle at ~8 fps, shorter or fewer walks, blinks every 10–20 s.
- **Dev notes, round 4 (2026-11-28, in progress; paused):**
  - **Done (code in place, syntax-checked, not yet measured):** in `widgets/pet/main.js`, in WS-19's own lines, apart
    from WS-26's hunks (`updatePlatforms`, `support()`, airborne landing, fsck-follow timer):
    - `decide()`: rest between trips 8–20 s (was 6–16); walks at most ±160 px (was ±260).
    - `step()` drawing block: the waddle is drawn at 8 fps (was 12); air and drag stay at 30 fps.
    - The 250 ms timer: blinks every 12–24 s (was 6–14). Asleep, the "z" sits still in its middle position
      (`data-z="1"`, set once): no stepping, so a sleeping Mochi paints nothing. `zT`/`zStep` removed.
  - **Expected, from QA's breakdown** (172 move + 56 blink frames per 300 s at the stock spot):
    - moves ×8/12 for the frame rate, ×~0.8 for the longer rests, plus shorter walks: ≈ 80–90 frames;
    - blinks ≈ 33 frames;
    - total ≈ 0.4 paints/s shown, ≈ 0 asleep.
  - **Next step:** isolated instance on port 47852 with all four XDG dirs and `WIDGETSYSTEM_CONFIG_DIR`/`_DATA_DIR`/
    `_CACHE_DIR` set, host paint counter on, hour pinned to 14:00. Then:
    - at least three 300 s steady-state runs with Mochi alone, nest at QA's spots (60, 798) and (700, 600), after
      25 s of settling;
    - report paints/s per run and the mean, the source breakdown (MutationObserver probe), and rAF availability;
    - a 120 s asleep count (energy 5);
    - check Mochi still looks alive (waddle at 8 fps).
    If the mean isn't under ~0.5, next lever: rarer walks, or a 6 fps hop.
  - **Still uncommitted under WS-19:** the earlier Mochi tuning (12 fps waddle → now 8, blink/rest intervals,
    write-guarded nest, save once a minute, instant squash/blink, `.zzz` states, no blur), the region snap and poll,
    `ui.onModalChange`, the bubble `steps()` CSS.
- **Dev notes, round 4 measurements (2026-11-29, in progress):**
  - **Version A** (8 fps waddle, walks ±160 px, rest 8–20 s, blinks 12–24 s, still "z"). Isolated instance on port
    47862, Mochi alone, hour pinned, 25 s settle, 300 s per run, rAF available:
    - nest (60, 798): **0.61** paints/s (move 135, blink 30, bubble 9 frames), web 1.19 %, host 1.39 %, load 4.0–5.7;
    - nest (700, 600): **0.45** (move 93, blink 30, bubble 6), web 1.02 %, host 1.21 %, load 4.9 → 1.6.
    - Mean 0.53, still mostly walk frames, so stopped after two runs.
  - **Version B, now in the code:** rest 10–24 s, walks ±120 px, the rest as A. A 5-run series is running.
- **Dev notes, round 4 results (2026-11-29, version B; replaces "in progress" above):**
  - **Code measured:** version B as described above (8 fps waddle, walks ±120 px, rest 10–24 s, blinks 12–24 s,
    still "z"), plus WS-26's round-2 change (a full rest after a hop home; it doesn't apply in these runs) and the
    WS-28 region grid in the tree (16 px, 5 px pad). No further tuning was needed.
  - **Setup:** isolated instance, port 47861, Mochi alone, host paint counter, real clock 14:00–14:40 (daytime, no
    sleep chance), 25 s settle, then 300 s; paint sources from a MutationObserver on `.pet` (distinct frames);
    rAF available in every run (143–144/s). Load average 1.1–1.8; the QA's instances on 47877/47878 were running.
  - **Shown, 300 s each:**

    | run | nest | paints/s | move frames | blink frames | bubbles | web % | host % | iGPU busy % |
    |---|---|---|---|---|---|---|---|---|
    | 1 | (60, 798) | **0.33** | 59 | 30 | 0 | 0.89 | 0.95 | 24 |
    | 2 | (700, 600) | **0.47** | 88 | 32 | 0 | 1.02 | 1.12 | 23 |
    | 3 | (60, 798) | **0.41** | 79 | 32 | 0 | 0.99 | 1.07 | 31 |
    | 4 | (700, 600) | **0.41** | 73 | 32 | 0 | 1.02 | 1.10 | 43 |

    Mean **0.41 paints/s**; all four runs under 0.5 (QA's round 3: 0.76–1.19). iGPU busy is the whole GPU and moves
    with the desktop (the empty layer read 41 % in the same hour), so it's not evidence either way.
  - **Asleep** (put to sleep by faking the hour, then the real clock restored; still asleep at the end), 120 s:
    **0 paints**, 0 rAF loop. Web 0.65 %, host 0.75 %, against an empty layer right after: web 0.38 %, host 0.72 %,
    0 paints. Single samples, so roughly +0.3 web and ~0 host (QA's round 3: +0.68 / +0.27, 0.49 paints/s).
  - The 8 fps waddle wasn't judged by eye here (no screen recording); the move frames above are the waddle steps.
  - **Files:** as in round 4 above (`widgets/pet/main.js` `decide()`, the `step()` drawing block, the 250 ms timer).
- **Review + QA (2026-11-29, in progress; paused for the usage limit; snapshot snap11, uncommitted tree):**
  - **Verified in code (review):** `setText` writes only on change; asleep skips `decide()` and sets `data-z="1"` once; the
    8 fps stepped waddle always draws the final pose (`settled()` makes it due) and the loop stops when settled; stats are
    saved on the first life tick and then every 12th (`st.t` kept in memory, so decay stays consistent after a remount or quit);
    `ui.onModalChange` fires after `modal` is set/cleared, so the `{full: true}` region goes out within 16 ms of open/close;
    region poll is gated on interactive overlays (+ a once-a-second tick), `HOST === 'browser'` returns early, hidden skips
    creature rects, a removed creature's rows are in a WeakMap (no leak). No new timers beyond the permanent 120 ms interval.
  - **Measured live (isolated instance, Mochi alone, hour real = 15:xx daytime, 25 s settle, 300 s each, host paint counter
    + X shape polled at 20 Hz, web+host CPU from /proc):**

    | run | nest | paints/s | web % | host % | region calls/s | load avg (start-end) |
    |---|---|---|---|---|---|---|
    | 1 | (60, 798) | 0.41 | 0.99 | 1.10 | 0.173 | 1.20 - 1.39 |
    | 2 | (700, 600) | 0.457 | 0.94 | 1.10 | 0.143 | 1.44 - 0.95 |
    | 3 | (60, 798) | 0.487 | 0.95 | 1.10 | 0.150 | 1.02 - 1.22 |

    Mean 0.45 paints/s (< 0.5), whole system 1.2 cores busy. Run 4 was cut short. X shape changes equal region calls
    (0.14-0.17/s), so every call changes the shape and none are redundant.
  - **Not done yet:** asleep run (0 paints, web/host CPU), 4th shown run, modal-open latency in the X shape (menu, context
    menu, help, gallery, Navigator), synthetic drag of Mochi (region covers it), feed / wake / porch / fsck-follow
    regression pass, a bob-in-place sweep, `tests/` run.
  - **Code concern (see WS-28):** the stale-rows slack can keep a larger region than intended after a vertical move.
- **Review + QA (2026-11-30, in progress; paused at the user's request; snapshot snap13 for WS-19 items, snap15 for the shown runs; no verdict yet):**
  - **Verified:**
    - **Asleep** (energy 5, 120 s, load 2.4-3.2): **0 paints**, no X-shape changes; web 0.64 %, host 0.69 % against an empty layer
      right after (2 x 60 s): web 0.28-0.32 %, host 0.68-0.72 %, so about +0.34 web and ~0 host.
    - **Modal open/close in the X input shape** (page-side triggers, 5 trials each, call to full-window shape, eval round trip is
      about 5 ms): launcher menu 30-42 ms, context menu 28-39, help dialog 29-36, gallery 14-48, Navigator 56-171 (first
      trial of each kind 90-600). Close (Esc) back to rects 16-56 ms. No case waited for the 120 ms poll.
    - **Synthetic drag** (page-side pointer events, 330 moves over a path across the screen): the pointer point is inside the
      region 100 % of samples at 100 px/s and 97 % at 300 px/s (HEAD: 100 % / 99.4 %). The whole Mochi rect is inside 73 % / 38 %
      of samples (HEAD, 10 px pad: 87 % / 41 %), a lag of up to 127 ms / 317 ms behind the 120 ms poll; after the release it settles
      inside the region. Not a regression in kind (HEAD polled at the same 120 ms); the smaller pad (WS-28) costs a little
      coverage in a fast drag.
    - **Regression pass:** feed from the floor (Mochi hops home in 1.3 s, "nom nom" bubble shown), wake by click (class `sleep`
      removed at once; feed wakes too), porch (nest moved to y = 20: Mochi on the porch in 1.2 s; moved back to y = 700: on the
      nest in 0.8 s), fsck-follow (nest beside fsck's dock: Mochi walks to the nest edge and stays on its surface, never falls).
      No errors in the log.
    - **Tests:** `unittest discover tests`: 14 OK.
  - **Shown Mochi, Mochi alone, hour pinned to 14:00, stock nest (60, 798), 300 s each (snap13):** 0.71, 0.33 and **1.83** paints/s
    (web 0.99 / 0.74 / 1.65 %, host 1.10 / 0.87 / 1.67 %, load 0.8-1.2). The 1.83 run (548 paints) is unexplained: the three
    runs ran back to back and nothing else was driven on the instance. A 430 s run with a MutationObserver probe on snap13 gave
    **0.48** paints/s (every 10 s window with paints matched pet style/class mutations, bubbles, no other source), and a 600 s probe
    run on snap15 gave **0.48** (60 windows, max 1.6/s in one window). The dev's four runs were 0.33-0.47.
  - **Open question for the dev:** is there any path that gives a long burst (Mochi hopping in loops, `homing`)? Worth a probe
    run that logs paints per 10 s window to catch a burst. The mean over my runs is above the dev's, so the ~0.5 target holds
    in the probe runs but not in every 300 s run.
  - **Not done yet:** decide the verdict (a repeat of the 300 s run, ideally two more, to see whether bursts like 1.83 recur).
- **Dev notes (2026-11-30, burst hunt, part 1; superseded by the result below):**
  - **Probe:** isolated instance, Mochi alone at the stock nest (60, 798), hour pinned to 14, host paint counter
    (`WIDGETSYSTEM_PERF_FRAMES`) read every second. In the page, per second: MutationObserver counts split by source
    (Mochi transform, Mochi class, body squash, "z", bubbles, nest, frame, other), pointer events, region calls,
    the hovered element.
  - **Three 300 s runs:** 0.45, 0.49, 0.38 paints/s. No burst. Every paint lines up with a Mochi walk step,
    a blink, a squash or a bubble, within the 1 s sampling skew. One unexplained pair of seconds in 900 s
    (7 draws, no DOM change, no pointer).
  - **Mochi alone can't make 1.83/s:** a trip is ≤ 120 px at 70 px/s (≤ ~15 frames at 8 fps), decisions every
    10–24 s, and from the nest Mochi has nowhere to jump. Even back-to-back maximum trips stay well under 548
    paints in 300 s. So the burst most likely came from outside Mochi's logic.
  - **Costs measured for other sources** (Mochi asleep, so the counter is 0 at rest):
    - hover in + out over a frame (the controls' and resize handle's 0.15 s fades): **14 paints**; each nest
      button hovered adds its own 0.15 s fade in and out;
    - a typing bubble ("hello there"): **13 paints**;
    - 50 `widgetctl eval` calls: 0 paints.
  - **Leading suspect:** the real pointer crossing the nest (it sits next to the dock's corner). The QA run had no
    pointer probe, and nothing in Mochi's code explains it. Next: a long run with the pointer counter while the
    user works normally, and a check of the Hidamari wallpaper updates (a new `picture-uri` sends a `theme` event
    and re-applies the glass on every frame).
- **Dev notes (2026-11-30, burst hunt result): In Review.**
  - **30 min probe run** (same probe, after the reboot; also logs the wallpaper URI every 10 s): **0.41 paints/s**.
    The six 300 s windows: 0.40, 0.31, 0.44, 0.45, 0.43, 0.43. No burst, no pointer over the layer, no wallpaper
    change. The page's 1 s timer drifts ~0.4 % against the host counter, so rows were matched with a per-block lag
    (1–7 s). After that, 22 of 735 draws have no page change next to them.
  - **Where the paints go** (same run, per hour): ~175 walk steps × ~6 frames = 0.29/s, ~93 blinks × 2 = 0.10/s,
    bubbles ~0.02/s. No squash (from the nest Mochi only walks; it never jumps).
  - **Mochi's own ceiling** (Monte Carlo of `decide()`: walks ≤ 120 px at 70 px/s drawn at 8 fps, rests 10–24 s,
    blinks every 12–24 s, a bubble on 10 % of decisions; 200 000 windows of 300 s): mean **0.46**, p99 0.60,
    p99.99 0.69, max **0.74** paints/s. The measured means (0.38–0.49) match. QA's 0.71 and 1.83 runs are above
    this, so the extra paints came from outside Mochi's logic.
  - **Ruled out** (Mochi asleep, so the counter reads 0 at rest): 50 `widgetctl eval` calls, 0 paints; a second
    instance starting, idling, expanding a widget to full screen and quitting, 0 paints in this window.
  - **The remaining outside source that fits:** the real pointer over the nest frame. One hover in and out costs
    **14 paints** (the 0.15 s fades of the frame controls and resize handle), and each nest button crossed adds its
    own 0.15 s background fade in and out. The stock nest (60, 798) sits next to the dock's lower corner, so
    reaching the dock can cross it. About 410 extra paints, as in the 1.83 run, means 20–30 passes in 5 min. QA's
    run had no pointer counter, so this can't be confirmed for that run. A typing bubble costs 13 paints; Mochi
    only types at mount and for `say` messages.
  - **No defect found in Mochi or the host. No code change.**
  - **Proposed acceptance:**
    - Shown Mochi alone, with no pointer over the layer: mean ≤ 0.5 paints/s over at least three 300 s runs, and
      no 300 s window above **0.75** (the model's maximum). A run with pointer activity over the layer (the probe's
      `pointermove` count > 0) is reported separately, not counted.
    - Asleep: 0 paints (met before).
  - **Possible follow-up (not WS-19, needs a ticket):** step the hover fades (`.ws-controls`, `.ws-resize`,
    `.ws-btn` background) like the bubbles (`steps(2)`), so a hover pass costs ~4 paints instead of ~14. That
    changes how every frame feels on hover, so it needs a decision.
  - **Probe** (for QA, in the page, nothing in the repo): a MutationObserver on the document, the frame's shadow
    root and the overlay roots, grouped by source, plus `pointermove`/`pointerover`, `resize`, region calls; a
    host-side reader of `WIDGETSYSTEM_PERF_FRAMES` every second.
- **QA final (2026-11-30, snapshot snap18, accepted under the proposed acceptance):** isolated instance per run, Mochi alone at the stock nest, 25 s settle, then 300 s; host paints per second (`WIDGETSYSTEM_PERF_FRAMES`) next to an in-page pointer counter (`pointermove`/`pointerover`/`pointerenter` on the window, the document and the nest frame, per second).

    | Run | Paints/s | Pointer events | Paints/s, pointer-free seconds | Web / host CPU | Load |
    |---|---|---|---|---|---|
    | 1 | 0.557 | 0 | 0.557 (299 of 299 s) | 1.03 / 1.10 % | 0.5-1.9 |
    | 2 | 0.447 | 0 | 0.447 | 1.04 / 1.09 % | 0.4-2.4 |
    | 3 | 0.457 | 0 | 0.457 | 1.10 / 1.15 % | 0.9-1.8 |
    | Mean | **0.487** | 0 | 0.487 | | |

    - Mean 0.487 <= 0.5 over three runs, highest 300 s window 0.557 <= 0.75, no pointer activity in any run. Asleep: 0 paints (earlier QA, unchanged code).
    - Note: run 1 has one 2 s burst (24 + 22 paints in two consecutive seconds, 35 s after the start, no pointer, no page change counted by the probe); without it the run is 0.40. Not reproduced in runs 2-3; the largest 10 s window elsewhere is 17 paints. The 1.83 run could not be reproduced and no pointer-free run came near it.
    - Verdict: Accepted (WS-19 and WS-28 share `shell/runtime.js` `updateRegion`; committed together).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Progress · paced ctx.raf, grid-snapped region, Mochi write guards; 5.7 → 3.25 points, region left
  - 2026-11-26 · Dev · In Progress · bubble follow-up from WS-1 review done; region-cost measurement to redo
  - 2026-11-27 · Dev · In Review · steady-state Mochi 0.63 → 0.47 paints/s; asleep loop-restart bug fixed (web +1.40 → +0.73, host +1.44 → +0.32)
  - 2026-11-27 · Reviewer · Ready for QA · animLoop/pump/region/particles/Mochi changes reviewed; asleep loop-restart fix right; stats safe on quit; 0.72 paints/s shown in a 120 s spot check
  - 2026-11-28 · QA · Reopened · shown Mochi 0.76–1.19 paints/s over five 300 s runs (target ~0.5; 75 % walking, 25 % blinks); asleep 0 rAF but 0.49 paints/s from the z; A/B web +0.81 / host +0.42 (combined 1.23 % < 2 %, met); region band 34–38 px → WS-28
  - 2026-11-28 · Dev · In Progress · round 4 tuning in place (8 fps waddle, shorter/rarer walks, blinks 12–24 s, still z); not measured yet
  - 2026-11-29 · Dev · In Progress · round 4 version A measured (0.61, 0.45); version B series running
  - 2026-11-29 · Dev · In Review · version B: shown Mochi 0.33/0.47/0.41/0.41 paints/s over four 300 s runs (mean 0.41); asleep 0 paints in 120 s
  - 2026-11-30 · Dev · In Review · burst hunt: 3 × 300 s + 30 min probed runs 0.31–0.49 per 300 s, no burst; Mochi's own max 0.74 (model), so QA's 1.83 came from outside (likely pointer hovers, 14 paints each); no code change; acceptance proposed
  - 2026-11-30 · QA · Accepted · 3 x 300 s shown Mochi alone, 0.557 / 0.447 / 0.457 paints/s (mean 0.487), no pointer events, max window 0.557 <= 0.75; one 2 s burst in run 1 noted

---

## WS-20 · fsck's mascot stands on the neighbouring widget when its dock is at the screen top
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA (DeskSprite)
- **Observation:**
  - Default auto-placement puts fsck's dock at (770,24, 220×150) and DeskSprite's nest 18 px to its right, at
    (1008,24).
  - With the dock at the screen top, `dockSpot()` (`widgets/fsck/main.js`) puts the sleeping mascot beside it,
    at `r.x + r.w + W/2 − 6`, without checking for another widget there.
  - So fsck sits on the left edge of the DeskSprite nest and covers its status line ("…ange is exploring your
    desktop"). It did this in every snapshot of a 28 min chill run (DeskSprite QA, 2026-11-26, isolated
    instance, HEAD 1d12783).
- **Acceptance:** when the side spot overlaps another widget's rect, fsck picks the other side or a free spot
  below its dock, and never covers another widget's content while docked.
- **Dev notes (2026-11-27):**
  - **Fix (`widgets/fsck/main.js` `dockSpot()`):** with the dock at the screen top, fsck tries the right side, then the
    left. A side counts only if fsck's 64×80 box stays on screen and overlaps no other (non-expanded) widget. If both
    are taken, it sleeps under the dock. `sitOnDock()` already re-runs on every `layout` event, so it moves when a
    neighbour arrives.
  - **Verified** (dock at (770, 24); a dev widget instead of DeskSprite; alignment inspector off so fsck stays docked;
    12 s settle):
    - neighbour at (1008, 24), DeskSprite's spot: fsck at `[712,94–776,178]`, the left side, no overlap;
    - neighbour at (470, 24): right side `[984,94–1048,178]`;
    - neighbours on both sides: under the dock `[848,178–912,262]`, no overlap;
    - dock at the right screen edge: left side.
  - **Files:** `widgets/fsck/main.js` (`dockSpot()`).
- **Review (2026-11-27):**
  - Code (`widgets/fsck/main.js` `dockSpot()`):
    - right side, then left; a side counts only if fsck's 64×80 box stays on screen and overlaps no
      non-expanded widget;
    - otherwise "under the dock" at `{x: dock centre, y: dock bottom + H + 4}`.
    - `sitOnDock()` re-runs on `layout`, so fsck moves when a neighbour arrives or leaves.
  - **Live (isolated instance, port 47871), dock at (770, 24), probe widgets 260×180, 12 s settle each:**
    - neighbour at (1008, 24) → fsck at `[712,94–776,178]` (left), no overlap;
    - neighbour at (470, 24) → `[984,94–1048,178]` (right), no overlap;
    - neighbours on both sides → under the dock `[848,178–912,262]`, no overlap;
    - neighbours on both sides plus a widget at (770, 200) right under the dock → still `[848,178–912,262]`,
      **overlapping that widget**. The fallback spot is never checked.
  - **Required change:**
    1. Run the same `free()` test on the "under the dock" spot. If it's taken too, try another free spot
       (further down, or the nearest gap along the dock's bottom edge), or fall back to a place that covers
       nothing, e.g. sleeping inside the dock. The acceptance says fsck never covers another widget's content
       while docked.
- **Dev notes, review fix (2026-11-28):**
  - **Must-fix:** `dockSpot()` now runs the same `free()` test on every candidate, in order: right side, left side,
    under the dock (centre, left end, right end). `free()` also requires the spot to be above the screen bottom. If none
    is free, fsck sleeps inside its own dock (bottom-right corner, standing on the dock's bottom edge), so it never
    covers another widget.
  - **Verified** (dev instance, dock at (770, 24), dev widgets 260×180, alignment inspector off, 12 s settle):
    - neighbours on both sides → under the dock `[848,178–912,262]`, no overlap;
    - neighbours on both sides plus a widget at (770, 200) right under the dock (the reviewer's case) → inside the dock
      `[922,92–986,176]`, no overlap with any other widget;
    - neighbours on both sides plus a widget at (560, 200), which covers the left end but not the centre → under the
      dock's centre, no overlap.
    - The earlier cases (right side taken → left; left taken → right) are unchanged.
  - **Files:** `widgets/fsck/main.js` (`dockSpot()`).
- **Review, round 4 (2026-11-28):**
  - Code (`widgets/fsck/main.js` `dockSpot()`): every candidate (right, left, under the dock at centre / left end /
    right end) goes through the same `free()` test (on screen, above the screen bottom, no overlap with any other
    non-expanded widget); the last resort is inside fsck's own dock, which is excluded from `others`.
  - Live (isolated instance from the snapshot, port 47873, dock at (1058, 24), alignment inspector off, 12 s settle):
    - widgets on both sides → under the dock's centre `[1136,178–1200,262]`, no overlap;
    - plus the clock right under the dock (the round-3 case) → inside the dock `[1210,92–1274,176]`, no overlap with
      any other widget.
  - Note (non-blocking): inside the dock fsck stands over the right-hand value column of its own status list (the
    LAST EXIT … OPEN TICKETS numbers are partly covered, seen in a snapshot). It's the last resort and only covers
    its own widget, so acceptable.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot, isolated instance on port 47874. fsck dock at (770, 24) with the alignment
    inspector off; probe widgets 260×180; 12 s settle; fsck's rect checked against every other frame.

    | neighbours | fsck sleeps at | where | overlaps |
    |---|---|---|---|
    | right (1008, 24), the reported layout | `[712,94 – 776,178]` | left of the dock | none |
    | left (470, 24) | `[984,94 – 1048,178]` | right | none |
    | both sides | `[848,178 – 912,262]` | under the dock's centre | none |
    | both sides + left end under the dock (560, 200) | `[848,178 – 912,262]` | under the centre | none |
    | both sides + right under the dock (770, 200) | `[922,92 – 986,176]` | inside its own dock | none |
    | none | `[984,94 – 1048,178]` | right | none |

  - In the last-resort case fsck stands over the right-hand value column of its own list (`ev/ws20-inside-crop.png`),
    as the review noted. It only covers its own widget, so that's acceptable.
  - Test note: right after the layout change fsck happened to be awake on a run (`state: run`) and stood elsewhere
    for a moment, overlapping a probe. That's not the docked position; once asleep it went to the dock spot above.
- **History:**
  - 2026-11-26 · QA (DeskSprite) · Open · filed from the DeskSprite exploratory session
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · In Progress · sides chosen correctly and recomputed on layout; must-fix: the under-the-dock fallback isn't checked and overlapped a widget below in a live test
  - 2026-11-28 · Dev · In Review · review fix: every fallback spot is checked; inside the dock when all are taken
  - 2026-11-28 · Reviewer · Ready for QA · round 4: every fallback spot checked; inside the dock when all are taken, verified live
  - 2026-11-29 · QA · Accepted · docked fsck picks left/right/under/inside its dock and overlaps no other widget in all six layouts, including the reported one

## WS-21 · `ctx.host.open` needs no permission and opens any path (a .desktop file or script may launch)
- **Type:** Bug (security) · **Severity:** Medium · **Status:** Accepted · **Reporter:** Reviewer (via WS-1), filed by Dev
- **Observation:** `open` (`widgetsystem/server.py`) passes any string to `xdg-open`. On a `.desktop` file, a script
  or an executable, xdg-open may launch it, which is the same as `run` without the `shell` permission. The Navigator
  uses `open` for a repo URL and its own "Open folder" (a local path).
- **Acceptance:** `ctx.host.open` accepts only http(s) URLs (and mailto:); local paths need a permission or go
  through a shell-only route that the Navigator uses for folders. WIDGET_API's table says so.
- **Dev notes (2026-11-27):**
  - **Fix (`widgetsystem/server.py`, `open` route):** accepts `http(s)://` and `mailto:` links, and existing folders (an
    absolute path or a `file://` URL to a directory: the Navigator's "Open folder"). Anything else raises
    `PermissionError: open: only http(s) and mailto: links, or a folder`. A folder can't launch anything, so no new
    permission is needed. This replaces round 1's `-` guard.
  - **Docs:** WIDGET_API §Host services `open(url)` row updated.
  - **Verified:** new `test_open_refuses_files` in `tests/test_permissions.py` refuses a `.desktop` file (path and
    `file://`), `/bin/true`, `javascript:`, `-x`, a relative path and `smb://`. All 9 tests pass. Allowed values aren't
    exercised, because they would really open a browser or file manager.
  - **Files:** `widgetsystem/server.py` (`open` branch of `App.api`), `docs/WIDGET_API.md` (`open` row),
    `tests/test_permissions.py` (`test_open_refuses_files`).
- **Review (2026-11-27):**
  - What's right:
    - the allowed schemes are lowercased by `urlparse`, so `HTTP://` works and `FILE:///…` is refused;
    - custom scheme handlers (`smb:`, `steam:`, `javascript:` …) are refused;
    - `-x` and relative paths are refused;
    - a folder must be absolute and `isdir`, so a symlink to a directory is fine: gio reports
      `inode/directory` whatever its name;
    - `%00` raises inside `isdir` and nothing opens.
  - `python3 tests/test_permissions.py` passes 9/9. The WIDGET_API `open` row matches.
  - **Bypass (must-fix): the check and the `xdg-open` argument differ.** For `file://` URLs the server checks
    `unquote(url[7:])` as a path, but passes the raw `url` to `xdg-open`. gio parses `#` and `?` in a `file:`
    URI as fragment and query.
    - Reproduced with plain text files in a temp dir: a directory `d#` next to a file `d`, and `q?x` next to
      `q`.
    - The server's check (`isabs` and `isdir` of the decoded path) passes `file://…/d#` and `file://…/q?x`, but
      `gio info` on the same URLs resolves to the regular files `d` and `q` (`standard::type 1`).
    - So `file://<dir>/evil.desktop#` opens `evil.desktop` whenever a directory `evil.desktop#` exists beside
      it.
    - A widget can't create such a pair through the documented APIs (storage names are sanitized), and the
      shared page already allows more (WS-1 docs). But it is a check-vs-use gap in a security fix, and the fix
      is one line.
  - **Required change:**
    1. Validate exactly what gets opened. For the folder branch, pass `os.path.realpath(folder)` (the decoded
       path) to `xdg-open`, not the `file://` URL. A plain path with `#` is opened as that directory. Add
       `d#`/`q?x`-style cases to `test_open_refuses_files`, or a check that the opened argument is the resolved
       directory.
  - Observation (non-blocking): `mailto:` passes through untouched. Some mail clients have honoured
    `?attach=<local file>` in the past (an exfiltration risk if the user sends without looking). Consider
    dropping query parameters other than `subject`/`body`, or refusing `attach`.
- **Dev notes, review fixes (2026-11-28):**
  - **Must-fix (check vs use):** the new `_open_target()` (`widgetsystem/server.py`) returns exactly what goes to
    xdg-open.
    - Folders are passed as `os.path.realpath()` of the checked path, as a plain path, never the `file://` URL.
    - A `file://` URL with a host (other than `localhost`), a query or a fragment, or a raw `?`/`#` anywhere, is
      refused. Percent-encoded `%23`/`%3F` decode to literal characters of the path, which is then checked and passed
      as a plain path.
    - Symlinks resolve to their target before the `isdir` check: a link to a folder opens the folder, a link to a file
      is refused. A NUL or other bad path is refused.
    - `http(s)` needs a host and passes unchanged.
    - **mailto (the observation):** only `to`, `cc`, `bcc`, `subject` and `body` are allowed. `attach`, `attachment`
      and any other parameter are refused, in any case. WIDGET_API's `open` row says so.
  - **Verified:**
    - `gio info` on `file://…/d#` resolves to the file `d` (type 1), and on the plain path `…/d#` to the folder (type 2),
      so passing the path is right.
    - `tests/test_permissions.py`: 10/10.
      - `test_open_refuses_files` adds `d#`/`d` and `q?x`/`q` pairs, `%23` with a trailing `#`, `file://host/…`,
        `%00`, a symlink to a file, `http:/no-host` and two mailto attach variants. Every refusal also checks that
        xdg-open was never called.
      - The new `test_open_passes_exactly_the_checked_target` patches `Popen` and checks the exact argument: a plain
        path with `#`, `%23` → the `d#` folder's realpath, `file://localhost/…`, a symlink to a folder → its target,
        and web/mail links unchanged.
  - **Files:** `widgetsystem/server.py` (`MAILTO_PARAMS` + `_open_target()` above `themes_list()`; the `open` branch in
    `App.api` now one call), `tests/test_permissions.py` (`open_calls` helper, `test_open_refuses_files`,
    `test_open_passes_exactly_the_checked_target`), `docs/WIDGET_API.md` (`open` row).
- **Review, round 4 (2026-11-28):**
  - What's right:
    - the folder branch now passes the realpath that was checked, as a plain path. `d#`/`q?x`, `%23`, `%2F`, double
      encoding (`%252F` decodes once, to a name that doesn't exist), `%00`, `/x/sub/../file`, a symlink to a file and
      `-/…` are all refused or resolve to the checked folder. A plain absolute path goes to `gio open` as a path
      (`g_file_new_for_commandline_arg` checks "absolute" before "has a scheme"), so `#`, `?`, `%` and `:` in it are
      literal;
    - a leading `-` can't reach xdg-open: folders are absolute realpaths, links start with their scheme;
    - mailto `attach`/`ATTACH`/`%61ttach`/a bare `attach` key are refused; folders holding `.desktop` files only open
      the file manager.
    - `python3 tests/test_permissions.py` from the snapshot: 10/10. The tests do patch `Popen` and assert the exact
      argument (or none), so they test what they claim, for the cases they list.
  - **Bypass 1 (must-fix): whitespace and control characters make "http" a local path.** `urlparse` (Python 3.12)
    strips leading C0/space and deletes `\t\r\n` anywhere before parsing, but `_open_target` returns the raw string.
    - `" http://x/../../evil.desktop"`, `"\thttp://…"`, `"ht\ttp://…"`, `"h\nttp://…"` and `"\x0chttp://…"` all
      parse as http with a host and go to xdg-open unchanged (checked by calling `_open_target`).
    - xdg-open 1.1.3 passes the argument to `gio open` as is. gio sees no valid scheme, so it takes the string as a
      path relative to the host's cwd and folds `..` lexically. `gio info " http://x/../../evil.desktop"` resolved
      to the regular file `evil.desktop` (`application/x-desktop`), and `" http://x/../../../../../../../../../etc/hostname"`
      to `/etc/hostname`.
    - So any file on disk can be opened again, which is exactly what this ticket closes. Same class as round 3's
      must-fix (check one string, use another).
  - **Bypass 2 (must-fix): the mailto filter ignores the fragment.** `mailto:a@x?subject=hi#&attach=/etc/passwd`
    and `mailto:a@x#?attach=/etc/passwd` pass (`u.query` stops at `#`) and reach the mail client unchanged. A
    client that splits the raw string on `?` and `&` without treating `#` as a fragment would see `attach`. The
    default handler here is Firefox, so not exploitable on this machine, but WIDGET_API now promises "only to, cc,
    bcc, subject, body".
  - **Required changes:**
    1. Refuse any URL with a character ≤ U+0020 or U+007F anywhere (spaces in links and mail fields are `%20`
       anyway), or return `urlunsplit(urlsplit(url))` for http(s)/mailto so the opened string is the parsed one.
       Refusing is simpler and also covers newlines in folder paths (xdg-open's generic route `grep`s and `sed`s
       the argument line by line).
    2. Refuse mailto links with a fragment (`u.fragment` or a raw `#`).
    3. Add these to `test_open_refuses_files`: `" http://x/../../…"`, `"\thttp://…"`, `"ht\ttp://…"`, a `\n`
       inside a mailto body, and both `#` mailto variants.
  - Notes (non-blocking):
    - `file:sub` and `file:` are accepted and open a folder relative to the host's cwd. Harmless (still a folder,
      passed as an absolute realpath) but contradicts "relative paths are refused"; refusing a non-absolute
      `u.path` would be tidier.
    - `FILE://LOCALHOST/…` is refused (the netloc compare is case-sensitive). Safe side.
    - Check-then-open is still a race (a folder swapped for a file between `isdir` and gio). Needs a writer on the
      filesystem, which only `shell` grants, so acceptable.
    - http(s) always goes to the default browser (`x-scheme-handler/http`); no local handler route found.
- **Dev notes, review round 4 fixes (2026-11-29):**
  - **Bypass 1:** `_open_target()` refuses any URL containing a character ≤ U+0020 or U+007F, before parsing. So the
    string xdg-open gets is always the one `urlparse` saw: no leading spaces, tabs, newlines or control characters.
    A real link encodes them (`%20`). This also keeps newlines out of folder paths.
  - **Bypass 2:** mailto links with a fragment (`u.fragment` or a raw `#`) are refused.
  - **Non-blocking notes, also done:** a `file:` URL must have an absolute path (`file:sub`, `file:` are refused), and
    the `localhost` compare is case-insensitive (`FILE://LOCALHOST/…` opens the folder).
  - **Tests:** `test_open_refuses_files` adds `" http://x/../..<file>"`, `"\thttp://…"`, `"ht\ttp://…"`,
    `"h\nttp://…"`, `"\x0chttp://…"`, a DEL in an https URL, a `\n` inside a mailto body, both `#` mailto variants,
    `file:sub` and `file:`. Each also asserts xdg-open was never called. `test_open_passes_exactly_the_checked_target`
    adds `file://LOCALHOST/…`. `python3 tests/test_permissions.py`: 10/10.
  - **Docs:** the WIDGET_API `open` row mentions no `#` for mailto, and no spaces or control characters.
  - **Files (added hunks):** `widgetsystem/server.py` (`_open_target()`: the control-character check at the top,
    mailto fragment check, file: netloc lowercase + absolute-path check), `tests/test_permissions.py` (refusal list,
    LOCALHOST case), `docs/WIDGET_API.md` (`open` row).
- **Review, round 5 (2026-11-29):** code review passes (Ready for QA); QA found a regression, see below.
  - Checked: all three round-4 items are fixed as asked.
    - Any character ≤ U+0020 or U+007F is refused before parsing (`" http://x/../../f"`, `"\thttp://…"`,
      `"ht\ttp://…"`, `"h\nttp://…"`, `"\x0chttp://…"`, DEL).
    - mailto with `#` anywhere (fragment, or `?attach` hidden after it) is refused.
    - `file:sub`, `file:` and `file:////…` can't reach a relative path (`file:////x` becomes a realpath).
    - The string returned is the one checked: an http(s) URL always starts with `scheme://host`, a mailto link
      has only to/cc/bcc/subject/body keys, and a folder is an absolute realpath that passed `isdir`.
  - Bypass hunt, about 130 inputs through `_open_target` (script and a temp tree with `d#`, `q?x`, `sp%23`, symlinks
    to a file and a folder, `up -> ..`, an `evil.desktop` file and an `evil.desktop.d` folder), all refused or
    resolved to a checked folder.
    - Encodings: `%2e%2e`, `%2F`, `%252F` (decodes once), `%00`, `%E0%80` (invalid UTF-8), `%0A`.
    - Unicode: leading NBSP, U+2028, BOM, fullwidth `ｈttp`, a one-dot leader after `http`, a fullwidth `ａttach`
      key. None of them yields a scheme, so none is accepted.
    - `file:` variants: `FILE:`, `fIlE:`, `file:/x`, `file:x`, `file:////x`, `file://host/x`, `file://localhost:80/x`,
      `file://u@localhost/x`, `file://127.0.0.1/x`, `file://[::1]/x`, a query, a fragment, `file:///proc/self/cwd`.
    - Paths: `..`, `/x/dir/../evil.desktop`, a symlink to a file (refused), `up -> ..` (resolves to the folder it
      points to, fine), a leading `-`, `--help`, `/-x`, `~`, `$HOME`, relative paths.
    - Schemes: `javascript:`, `data:`, `smb:`, `ftp:`, `ssh:`, `steam:`, `vscode:`, `x-scheme-handler/http`.
    - mailto: `attach`, `ATTACH`, `%61ttach`, a bare `attach`, `attach%3D…`, `&amp;attach`, `a@x%3Fattach=…`.
  - xdg-open 1.1.3 read: it rejects an argument starting with `-` itself. In its generic route only `file:`/path
    arguments reach the `file_url_to_path`/mime code. We only pass an absolute realpath there, never a `file:` URL.
    `gio info` on a bare `…/d#`, `…/q?x`, `…/sp%23` and `…/a b` resolves to the folder (type 2, `inode/directory`).
  - `python3 tests/test_permissions.py` from the snapshot: 10/10.
  - Non-blocking notes (none opens a file):
    - `file://…/nl%0Ax` decodes `%0A` into a newline and passes the realpath of a folder whose name contains one. It
      needs such a folder to exist, and a bare path with a raw newline is refused, so the two forms are inconsistent.
      Run the control-character check on `real` too, or on the decoded path.
    - mailto: `?subject=hi;attach=/x` passes (`parse_qs` splits only on `&`), and so does `subject=hi%0d%0aBcc:e@x`
      (a decoded CR/LF in a header value; `bcc` is allowed anyway, so nothing new). A client that splits on `;`
      would see `attach`. Consider refusing `;` and decoded CR/LF in `to`/`cc`/`bcc`/`subject`.
    - `http://[` raises `ValueError` (reported to the widget as an error, nothing opens). A `PermissionError` would
      be tidier.
    - `HTTP://x` and `HtTpS://x` pass unchanged. gio reads the scheme case-insensitively, fine.
- **QA, round 5 (2026-11-29):** back to In Progress, one regression.
  - Method: isolated headless instance from the snapshot (port 47870), with a fake `xdg-open` first on PATH that logs
    its argv. Every call went through `POST /api/open` with the instance token, like a widget's `ctx.host.open`.
  - Passed (25 calls, xdg-open's log matches):
    - refused with no xdg-open call: the five whitespace/control variants, DEL, `\n` in a mailto body, both mailto
      `#` variants, `mailto …?attach=`, `file:sub`, `file:`, a file path, `file://…/d#`, `file://…/q?x`, `-x`,
      `javascript:`, `data:`, `smb:`, a symlink to a file;
    - opened exactly once with exactly the checked string: `http://x/ok`, `mailto:a@x?subject=hi&body=yo`, the plain
      path `…/d#` for `file://…/d%23`, the target folder for a symlink to a folder, `file://LOCALHOST/…`.
  - **Must-fix: the Navigator's "Open folder" no longer works for a folder whose path has a space.**
    `shell/lib/navigator.js` sends the raw `w.path`. I registered a dev folder `…/My Widgets/w1`
    (`widgetctl path add`; `widgetctl browse` lists it with that path) and called `open` with it:
    `PermissionError: open: no spaces or control characters (encode them, e.g. %20)`. The same folder as
    `file://…/My%20Widgets/w1` opens. The error message points at a fix the Navigator doesn't apply, and for a plain
    path `%20` would be literal. Folders with spaces are common (`My Documents`, `Google Drive`). Before WS-21 this
    button worked for them.
    - Fix, either one:
      1. In `_open_target`, for the plain-absolute-path and `file:` branches, only refuse control characters (< U+0020,
         U+007F) and allow U+0020. The path is passed as one argv element and starts with `/`, so a space can't
         change how gio or xdg-open reads it. Keep refusing spaces for http(s)/mailto (that was the bypass), or
      2. Make the Navigator send `'file://' + encodeURI(w.path)` (escape `#` and `?` too, e.g. `encodeURI` plus
         `.replace(/[#?]/g, encodeURIComponent)`).
    - Add a test: a folder with a space in its name opens, as a bare path and as `file://…%20…`, with the exact argument
      checked; keep the `" http://x/../…"` refusal.
    - Re-test: Navigator "Open folder" on a dev widget in a folder with a space (log shows the xdg-open call).
- **Dev notes, QA round 5 fixes (2026-11-29):**
  - **Must-fix (folders with a space):** `_open_target()` refuses control characters (< U+0020, U+007F) everywhere,
    but refuses U+0020 only outside the folder forms. A folder form is decided on the raw string: it starts with `/`
    or with `file:` (any case), so `" http://…"` (leading space) is still refused as a link with a space. The
    Navigator keeps sending the raw `w.path`; a plain absolute path goes to xdg-open as one argv element.
  - **Also fixed:**
    - a `file:` folder path is checked for control characters after percent-decoding (`%0A`, `%0a`);
    - mailto: decoded CR/LF or any other control character in the address or a parameter value is refused, and so
      is a `;` in the query (some clients split on it, `parse_qs` doesn't, so it could hide an `attach`);
    - `urlparse` raising `ValueError` (`http://[`, `https://[::1`) becomes `PermissionError: open: not a valid link`.
  - **Tests** (`tests/test_permissions.py`): `test_open_refuses_files` adds `file://…/nl%0Ax` and `%0a` (with that
    folder present, so the newline is what's refused), `subject=hi%0d%0aBcc:…`, `a@x%0Abcc:…`, `subject=hi;attach=…`,
    `http://[`, `https://[::1`, `http://x/a b`, a mailto subject with a raw space, and `file: http://x/../..<file>`.
    `test_open_passes_exactly_the_checked_target` adds a `My Widgets` folder as a bare path, as `file://…/My%20Widgets`
    and as `file://…/My Widgets`, each checked for the exact realpath argument. The earlier `" http://x/../…"`
    refusals stay. 10/10 pass; `tests/test_solo.py` passes.
  - **Live** (isolated instance, port 47860, a logging fake `xdg-open` first on PATH): registered a dev widget in
    `…/My Widgets/w1` (`widgetctl path add`), opened the Navigator, selected it and clicked "Open folder": xdg-open
    got exactly `…/My Widgets/w1`. The clock's "Open folder" still gets its plain path.
  - **Docs:** the WIDGET_API `open` row: spaces are fine in folders, `&` separators only, no line breaks in mailto
    fields.
  - **Files:** `widgetsystem/server.py` (`_open_target()`: the top character checks and `urlparse` try, the mailto
    `;`/control-character checks, the decoded-path check in the `file` branch), `tests/test_permissions.py`,
    `docs/WIDGET_API.md` (`open` row).
- **Review, round 6 (2026-11-29):** code review passes (Ready for QA); QA passes.
  - Read (snapshot with WS-27/31): control characters (< U+0020, DEL) are refused everywhere; a space only when the
    raw string starts with `/` or `file:` (`folder_form`). Those two forms can only end in the `realpath`/`isdir`
    branch, because a string starting with `/` has no scheme and `file:` is the file branch, so a space can never
    reach an http(s) or mailto string. The decoded `file:` path and every decoded mailto field get the
    control-character check too, `;` in a mailto query is refused, and `urlparse` errors are now a `PermissionError`.
  - Sweep around the new allowance (`_open_target` and live):
    - leading `/` with a scheme inside: `/http://x/../..` resolves to the folder `/` (a folder, so fine; the dev's
      realpath is what is opened), `/file:///etc`, `/javascript:…` don't exist as folders and are refused;
    - `//host`, `//etc`, `///`, `/../`, `/../../..`: collapse to a real folder (`/etc`, `/`) or are refused. They are
      folders, so nothing can launch;
    - trailing space: `<dir> ` opens only if a folder with that exact name exists; `/ ` and `<file> ` are refused;
    - leading space (` /tmp`, ` file:///tmp`, ` http://x/../..`), `file: ///x`, `file:// /x`, a space or NBSP in http(s)
      or mailto, `%0a`/`%09`/`%7f`/`%00` in `file:` and mailto: all refused (NBSP inside an http URL stays: it is not
      ≤ U+0020 and gio sees `http:` first);
    - `http://[`, `http://[::1` and `http://℀/` are refused cleanly.
  - Property fuzz: 400 000 random strings built from `/`, `..`, spaces, `%xx`, `file:`, `mailto:`, `?`, `#`, `;`,
    `attach=`, `%61ttach=`, tabs, newlines, NBSP, `[`, `@` and real paths. Every accepted result was one of: an
    existing folder's realpath (absolute, no control characters, equal to its own realpath), an http(s) URL with no
    space or control character, or a mailto link with no `#`, no `;` in the query and only to/cc/bcc/subject/body
    keys. 0 violations, 0 exceptions (26 000 accepted: 10 939 folders, 9 976 web, 6 211 mail).
  - `python3 tests/test_permissions.py`: 10/10.
- **QA, round 6 (2026-11-29): Accepted.** Headless isolated instance (port 47876) with a fake `xdg-open` on PATH
  that logs its arguments; 30 calls through `POST /api/open`.
  - The Navigator case works: a dev widget folder `My Widgets/w1` (the path `widgetctl browse` prints) opens, and so do
    `<dir>/My Widgets` as a bare path, `file://…/My%20Widgets` and `file://…/My Widgets`. In every case xdg-open
    got exactly one argument, the plain path with the space.
  - Also opened: `<dir>/d#`, a `trail ` folder, `http://x/ok`, `mailto:a@x?subject=hi%20there&body=yo` (each once, as given).
  - Refused with no xdg-open call: a bare `<dir>/My%20Widgets` (literal `%20`, no such folder), a file, a file reached
    through `…/My Widgets/../evil.desktop`, ` http://x/../../evil.desktop`, a space in http or mailto, `;` and a
    decoded CRLF in mailto, `http://[`, `javascript:`, `-x`, `file:sub`, `file://…/q?x`, `/tmp\n`.
  - Note (non-blocking): `/http://x/../..` and `//etc` open folders (`/`, `/etc`): legitimate, a folder can't launch.
- **History:**
  - 2026-11-26 · Dev · Open · filed from the WS-1 review
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · In Progress · must-fix: the check validates the decoded path but xdg-open gets the raw URL; '#'/'?' in a file:// URL makes gio open a file next to a validated folder
  - 2026-11-28 · Dev · In Review · review fixes: xdg-open gets the checked folder's realpath; '#'/'?'/host refused; mailto params limited; tests 10/10
  - 2026-11-28 · Reviewer · In Progress · round 4: " http://x/../../file" (leading space/tab/newline) parses as http but gio opens it as a local file; mailto '#' skips the attach filter
  - 2026-11-29 · Dev · In Review · round 4 fixes: refuse spaces/control chars and mailto fragments; file: must be absolute; tests 10/10
  - 2026-11-29 · Reviewer · Ready for QA · round 5 code review passes: the round-4 items are fixed, ~130 bypass inputs refused or reduced to a checked folder, tests 10/10
  - 2026-11-29 · QA · In Progress · live: refusals and exact-argument opens all pass, but the Navigator's "Open folder" is refused for a path with a space (regression)
  - 2026-11-29 · Dev · In Review · QA round 5 fixes: spaces allowed in folder paths (bare and file:), decoded control chars refused in file: paths and mailto fields, ';' in mailto refused, malformed URLs refused cleanly; tests 10/10
  - 2026-11-29 · Reviewer · Ready for QA · round 6 code review passes: spaces only reach the folder branch, decoded control chars and ';' refused, 400k-string fuzz 0 violations, tests 10/10
  - 2026-11-29 · QA · Accepted · live: Navigator folder with a space opens (bare, %20 and raw-space file: forms), all bypass probes refused, exact-argument opens only

## WS-22 · `track()` keeps a cleanup entry for every timer or loop ever started
- **Type:** Bug (memory) · **Severity:** Low · **Status:** Accepted · **Reporter:** Reviewer (via WS-1), filed by Dev
- **Observation:** `ctx.every`/`ctx.after`/`ctx.raf` push their stop function into `inst.disposers` and never
  remove it when the timer fires or is stopped. Mochi starts a `ctx.raf` loop per trip and a `ctx.after` per squash
  and blink, so the list grows by thousands of entries over a long session (until the next remount). This existed
  before round 1.
- **Acceptance:** finished or stopped timers/loops drop their disposer (e.g. a Set, deleted on stop or fire); the
  list stays bounded over a long Mochi run.
- **Dev notes (2026-11-27):**
  - **Fix (`shell/runtime.js` `makeCtx`):** `track()` wraps each cleanup in an entry that removes itself from
    `inst.disposers` when called (`untrack`). `ctx.after` untracks its entry when it fires. `ctx.every`/`ctx.raf`
    stop functions remove theirs when the widget stops them. `unmount()` swaps the list out before running it, so the
    self-removal can't disturb that loop.
  - **Verified:** Mochi's `disposers.length` was 4 at start and 4 after 40 jumps (each jump starts a loop and several
    `ctx.after` squash/blink timers; before, it grew with every one).
  - **Files:** `shell/runtime.js` (`untrack`/`track` in `makeCtx`, `ctx.after`, `Instance.unmount()` swap).
- **Review (2026-11-27):**
  - Code (`shell/runtime.js` `makeCtx`):
    - `track()` wraps each cleanup in an entry that untracks itself and then stops.
    - `ctx.after` untracks its entry before running the callback. `cancel` is already initialised then, because
      the callback is async.
    - `ctx.every`/`ctx.raf` stop functions remove their entry.
    - `unmount()` swaps `disposers` out before running them, so each entry's `untrack` hits the new empty list:
      no splice during iteration, and every cleanup runs exactly once.
    - A stop function called again after unmount, or twice, is harmless (`clearTimeout`/`clearInterval`/loop
      park are idempotent).
    - Leftover code from an earlier mount that starts timers lands in the current mount's list, so the next
      unmount clears it.
  - **Live (isolated instance, port 47871):** Mochi's `disposers.length` was 4 before and 4 after 30
    double-click jumps plus 30 `ctx.after(10)` and 30 started-and-stopped `ctx.every`. After a remount it was 5
    (that mount's live timers), not growing.
  - Verdict: Ready for QA.
- **QA, round 3 (2026-11-27):**
  - Frozen snapshot, isolated instance, Mochi alone (hour pinned to 14:00). `inst.disposers.length`:
    - at start: 5;
    - after 40 double-click jumps (each starts a loop and squash/blink `ctx.after` timers): 4;
    - after 10 × (`feed` + `say`): 4;
    - right after starting 30 × (`ctx.after(10)`, a started-and-stopped `ctx.every`, a started-and-stopped
      `ctx.raf`): 34. The 30 pending `after` timers are still tracked, as they should be;
    - 1 s later, with those timers fired: 4;
    - after a remount: 4.
  - The count stays flat under churn; only live timers are listed. The 300 s steady-state run under WS-19 ends at
    the same flat count (see the round-3 perf notes).
- **History:**
  - 2026-11-26 · Dev · Open · filed from the WS-1 review
  - 2026-11-27 · Dev · In Review · fixed and verified in the dev instance
  - 2026-11-27 · Reviewer · Ready for QA · self-removing track entries; after untracks on fire; unmount swap prevents double-runs; list flat at 4 after 30 jumps + timer churn
  - 2026-11-27 · QA · Accepted · disposers flat at 4–5 after 40 jumps, feed/say churn and 30 started/stopped timers; pending afters drop when they fire; 4 after remount

## WS-23 · Every frame the widget layer paints costs ≈0.9 % of a core and ≈0.5 points of iGPU, whatever its size
- **Type:** Performance · **Severity:** Medium · **Status:** Open · **Reporter:** perf engineer
- **Observation:**
  - Each visible change makes the host hand one frame of the whole 1854×1048 window to the X server: a *host
    paint*, counted by the opt-in host hook (`WIDGETSYSTEM_PERF_FRAMES`).
  - The cost per paint is roughly fixed. It grows with the paint rate, not with the changed area. It falls on
    three processes:
    - Xwayland: ≈0.42 % per paint;
    - the host python process: ≈0.27 %;
    - the web process: ≈0.20 %;
    - plus ≈0.54 points of Intel iGPU busy.
  - gnome-shell did not rise measurably (the Hidamari video wallpaper keeps it compositing anyway).
  - NVIDIA moved by less than ±1 point.
  - This is the floor that DS-11 described: "about 0.6 % per change, whatever its size".
- **Evidence:**
  - `tools/perf/perf_run.py run floor-…`, isolated instance from a worktree of 1d12783, 12 ABBA cycles of 5 s,
    2026-11-26. The test widget `tools/perf/floor/perf-floor` flips one box's colour at a fixed rate.
    Files: `perf/results/floor/2026-11-26-1d12783-floor-*.json`.
  - Values are A−B differences, % of one core (iGPU: points of busy), with 95 % CI where the metric is shared:

    | change | host paints/s | web | host | Xwayland | gnome-shell | iGPU |
    |---|---|---|---|---|---|---|
    | static (reference) | 0.0 | −0.1 | −0.1 | +4.3 ±6.3 | +1.5 ±3.6 | +9.3 ±9.3 |
    | 20×20 box, 10/s | 9.6 | +2.2 | +3.3 | −0.3 ±5.6 | +1.8 ±2.5 | −0.3 ±9.5 |
    | 20×20 box, 30/s | 27.8 | +6.0 | +8.2 | +11.4 ±6.2 | +2.9 ±2.3 | +15.3 ±8.0 |
    | 20×20 box, 60/s | 50.0 | +10.1 | +13.4 | +21.1 ±3.6 | +0.7 ±1.3 | +26.9 ±6.2 |
    | 200×200 box, 30/s | 27.8 | +7.3 | +8.5 | +12.9 ±3.8 | +1.4 ±3.4 | +21.5 ±7.4 |

  - A 100× larger changed area (20×20 → 200×200 at the same rate) added about +1.4 web points; Xwayland and the
    iGPU were the same within their CIs.
  - Two further observations:
    - A `ctx.every(1000/60)` timer produced only 50 paints/s.
    - An idle `requestAnimationFrame` loop produces no host paints at all (WS-19 covers its JS cost).
  - The desktop was busy:
    - background 1.3–2.3 cores;
    - other instances on ports 47851, 47852, 47861 (≈100 % in one run) and 47871;
    - the video wallpaper.

    So the 10/s row's shared numbers sit inside the noise (the empty-host null test reached ±8 points). The
    30/s and 60/s rows are clear of it.
- **What it means:**
  - A creature repainting at 10 fps costs ≈9 % of a core plus ≈5 iGPU points before any of its own JS.
  - A 60 fps fight costs ≈45 % plus ≈27 iGPU points.
  - That matches DeskSprite's measured 12.7 % in chill and ≈58 % in a fight (QA). Widgets can only lower their
    paint rate; the per-paint price is the host's.
- **Proposed fix:** measure first, then pick the change with the biggest cut. The variants are already scripted
  in `tools/perf/floor_run.py`:
  - **A separate small toplevel for creatures** (`x11-small`, `x11-small-move`). The whole-window copy in
    Xwayland and the host should then shrink with the window.
  - **A smaller layer window** (`x11-half`).
  - **Native Wayland** (`wayland-full`, `wayland-small`): no Xwayland copy, but layering breaks.
  - **The WebKit renderer path:** `WEBKIT_DISABLE_DMABUF_RENDERER`, `WEBKIT_DISABLE_COMPOSITING_MODE`, and accel
    NEVER/ON_DEMAND.
  - Then prototype the winner in the host.
- **Acceptance:**
  - With `floor-box20-30`, Xwayland + host python per paint ≤ 0.35 % of a core, down from ≈0.69 %. The iGPU per
    paint should be ≤ 0.3 points, down from ≈0.54.
  - The web process per paint stays at ≤ 0.2 %.
  - Click-through, keep-below layering and the input region keep working.
  - Re-measure `ds-awake` and `ds-fight` with the harness.
- **History:**
  - 2026-11-26 · perf engineer · Open · filed from the floor experiments (`docs/PERFORMANCE.md`)

## WS-24 · Navigator Browse shows only 2 widgets and its search can't find built-ins like the clock
- **Type:** UX · **Severity:** Medium · **Status:** Accepted · **Reporter:** user (via PM)
- **Observation (user, 2026-11-27):** in ✦ → Navigator…, *Installed* search finds the clock, but *Browse* lists only
  2 widgets in total (CyberTasks, DeskSprite: the contents of `registry/index.json`), and searching "clock" there
  finds nothing. To a user, Browse looks broken or empty.
- **Acceptance:**
  - Searching in Browse also finds widgets that are already available (built-ins and installed ones), shown as
    "Built-in" / "Installed" with an Add action instead of Install, or Browse shows an explicit hint pointing to the
    Installed tab when a search matches only installed widgets.
  - An empty result says why ("No community widget matches 'clock'. The Clock is built in: Installed tab").
  - Browse explains briefly where its list comes from and how to submit a widget (link to docs/NAVIGATOR.md).
- **Dev notes (2026-11-28):**
  - **Root cause:** Browse listed only `inIndex` entries (the community index: CyberTasks, DeskSprite). The server
    already returns built-in and installed widgets in the same list (`_merged`, `inIndex: false`), but only the
    Installed tab showed them.
  - **Fix (`shell/lib/navigator.js`):**
    - `visibleOn('browse')` = index ∪ installed. Local widgets appear with their existing status chip (Built-in /
      Installed / Dev folder) and "＋ Add to desktop" instead of Install.
    - A one-line intro at the top of Browse: "Community widgets from the WidgetSystem index, plus the ones already on
      this computer. Publish yours ↗" (opens docs/NAVIGATOR.md on GitHub through `open`).
    - Empty results say why: Browse → "No widget matches “q”, in the index or on this computer."; Installed with
      matches elsewhere → "Nothing installed matches “q”. Browse has N match(es)."
    - The empty detail pane counts only index entries.
  - **Verified** (dev instance):
    - Browse tab count 9: Boom, Clock [Built-in], Clock (HEAD) [Dev folder], CyberTasks, Hello, Mochi, System, fsck,
      DeskSprite [Coming soon].
    - Browse "clock" → Clock [Built-in] + Clock (HEAD), both with "＋ Add to desktop".
    - Browse "zzz" → the "no widget matches" line.
    - Installed "desksprite" → "Nothing installed matches “desksprite”. Browse has 1 match."
  - **Files:** `shell/lib/navigator.js` (`visibleOn`, `NAV_DOCS`, `filtered`/`filteredOn`, `renderBody()` intro and
    `none()`, `details()` count), `shell/navigator.css` (`.ws-nav-intro`).
- **Review, round 4 (2026-11-28):**
  - Code (`shell/lib/navigator.js`): Browse = `inIndex || installed`; the intro link opens an `https://` URL through
    `open` (still allowed after WS-21); `none()` and the intro go through `h()`; the server's `_merged` keeps one
    entry per id (index first, then local widgets not in it), and `_parse_index` drops duplicate index ids.
  - Live (isolated instance from the snapshot, port 47873), with a crafted index in the Navigator cache: an entry whose
    name, description, author, icon and tag hold `<img onerror>`/`<b id>` markup, and an entry with the built-in id
    `clock`:
    - every field renders as literal text, no element is created and no handler runs (the `icon` isn't an
      `https://` or `/w/` URL, so it's text too);
    - `clock` appears once, with the Built-in chip and "＋ Add to desktop";
    - Browse lists the index entry plus all local widgets (built-ins and dev folders) with their chips; searching
      "clock" finds it; a no-match query shows "No widget matches “…”, in the index or on this computer." with the
      query as text.
  - Note (non-blocking, predates this ticket): for an id that is both in the index and local, the card shows the
    index's name, description, author and repo (the crafted entry turned the built-in clock into "Clock from index"
    by "idx", still with the Built-in chip). Browse now shows built-ins, so this is easier to hit. For
    `source: builtin`, preferring the local manifest's fields would avoid a remote index relabelling them.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot, isolated instance on port 47874, the online index, plus a dev widget (Probe)
    and CyberTasks registered from a snapshot copy.
  - **Browse** shows 7 entries, Installed 6. The index entries (CyberTasks marked "Dev folder" with "＋ Daily Jobs" /
    "＋ Week Plan"; DeskSprite "Coming soon") plus every local widget with its chip: Clock, Mochi, System and fsck
    "Built-in", Probe "Dev folder", each with "＋ Add to desktop" instead of Install.
  - Searching "clock" in Browse finds the built-in Clock (chip "Built-in", "＋ Add to desktop").
  - A query matching nothing says why: "No widget matches “zzqx”, in the index or on this computer."
  - Browse opens with "Community widgets from the WidgetSystem index, plus the ones already on this computer.
    Publish yours ↗". The link opens `docs/NAVIGATOR.md` on GitHub (`NAV_DOCS`). I didn't click it, since `open`
    would launch a browser in the user's session.
  - The reviewer's non-blocking note stands: for an id that's both in the index and local, the card shows the index's
    texts. Not hit with the real index.
  - Perf: no ongoing cost.
- **History:**
  - 2026-11-27 · PM · Open · filed from the user's test
  - 2026-11-28 · Dev · In Review · Browse lists index + local widgets with Built-in/Installed chips; empty results explained
  - 2026-11-28 · Reviewer · Ready for QA · round 4: index and local merged without duplicates; remote names/descriptions render as text (crafted index checked live)
  - 2026-11-29 · QA · Accepted · Browse lists index + local widgets with Built-in/Dev folder chips and Add; 'clock' found; empty result explained; intro links to the publishing docs

## WS-25 · Widgets panel: show how many copies of each widget are on the desktop, with + and × buttons
- **Type:** Feature/UX · **Severity:** Medium · **Status:** Accepted · **Reporter:** user (via PM)
- **Observation (user, 2026-11-27):** in the ✦ Widgets gallery, the Add button adds another copy every time, but
  there is no way to remove one from there, and no sign of how many are already on the desktop.
- **Wanted:**
  - A widget with no copies shows the Add button as now.
  - With copies on the desktop, the card shows a counter (1, 2, 3…) with a **+** button (add another) and a **×**
    button (remove one; the most recently added, or ask which when several exist), per variant where variants exist.
  - Widgets that allow a single instance (`multiInstance: false`) show "On desktop" with × only.
  - Removing from the gallery asks for confirmation or offers undo, since the copy's storage is deleted.
- **Note:** this is the first piece of the Widget Manager (turn widgets on/off, per-copy controls, cost per widget).
- **Dev notes (2026-11-28):**
  - **Built:** the ✦ Widgets panel (`ui.gallery`) shows each card's copies on the desktop, per variant where there are
    variants.
    - No copies: the Add button as before.
    - Copies: `× N +`. + adds another; × removes the **newest** copy (the shell's instance map keeps the order copies
      were added, and boot restores it from layout.json).
    - If that copy has saved per-copy data (its `i-<id>` storage isn't empty), the card first asks inline: "Its saved
      data goes too. Keep / Remove". Removal goes through `Instance.close()`, which deletes that storage.
    - `multiInstance: false` widgets (fsck) show "On desktop ×" (no +).
    - Cards re-render after each action; the panel stays open.
  - **Verified** (dev instance, 2 Mochis on the desktop):
    - Mochi showed `× 2 +`. × asked (both had saved stats); Keep kept both; × → Remove removed the newest
      (`pet-q3w8u`; `pet-clst6` stayed); + brought it back to 2.
    - fsck: Add → "On desktop ×"; × removed it without asking (fsck keeps its data widget-wide, not per copy) → Add.
    - Snapshot in Night Cron looks right.
  - **Performance:** UI only, built when the panel opens; nothing runs while it's closed, so no idle cost.
  - **Files:**
    - `shell/lib/ui.js`: `gallery()` rewritten with `opts.count`/`remove`/`hasData`, `controls()` and `card()`.
    - `shell/shell.css`: `.ws-count-row`, `.ws-count`, `.ws-count-btn`, `.ws-count-on`/`.ws-count-ask`.
    - `shell/runtime.js`: `copiesOf`/`newestCopy` + `openGallery()` options.
  - **Next pieces of the Widget Manager (sketch, not built):**
    - **Enable/disable a widget without deleting its copies.** A per-widget `disabled` list in config.json.
      - Disabled widgets' instances stay in layout.json but aren't mounted, rendered like WS-5 placeholders but
        collapsed: hidden from the desktop, listed in the panel as "Off (N copies)" with a switch.
      - Turning a widget off unmounts its copies (no timers, no paints); turning it on mounts them where they were.
      - It needs a `widget.disable`/`enable` config key and a `disabled` flag in the registry's public list.
    - **Installed list with Update/Remove.** A second tab in the panel ("Installed") reusing the Navigator's
      `nav.index` data and actions (`nav.update`, `nav.remove`, the update-available badge).
      - Per widget: source (built-in, installed, dev folder), version, copies on the desktop, Update when available,
        Remove (not for built-ins; dev folders "Unregister").
      - Remove would first offer to remove its copies (today `widget-removed` closes them).
    - **Later:** a cost hint per widget (paints/s from the perf counters), so users can see what's expensive.
- **Review, round 4 (2026-11-28):**
  - Code (`shell/lib/ui.js` `gallery()`, `shell/runtime.js` `copiesOf`/`newestCopy`/`openGallery()`):
    - names, descriptions and counts go through `h()` as text nodes; no `innerHTML`;
    - × removes `copiesOf(...).at(-1)`. The instance map is only appended to (`addInstance`, boot in layout order)
      and deleted from (`close()`), so "newest" survives a restart. Removal goes through `close()`, which deletes
      `i-<id>` storage;
    - `hasData` reads the copy's loaded store (`mount()` always loads `i-<id>`); `multiInstance: false` shows
      "On desktop ×" (the registry defaults `multiInstance` to true, matching `addInstance`).
  - Live (isolated instance from the snapshot, port 47873; panel buttons clicked through `widgetctl eval`, no real
    input):
    - 2 Mochis → `× 2 +`; × asked "Its saved data goes too."; Keep kept both; × → Remove closed the newest
      (`pet-g1uqi`, the older `pet-z7482` stayed) and its `i-pet-g1uqi.json` is gone from disk;
    - a dev widget with variants A/B: two `vary:a` → "Vary A × 2 +", "Vary B Add"; × on A removed the newer A only;
      Add on B → B `× 1 +`, A unchanged;
    - fsck: "On desktop ×";
    - a dev widget named `<img src=x onerror=…>` with an HTML description renders as literal text; nothing ran.
  - Notes (non-blocking):
    - A copy of a widget with variants that has no `variant` (`widgetctl add vary`, or an old layout) is counted on
      no card, so the panel can't show or remove it (seen live: `vary-9i8rk` invisible to the panel). Counting it on
      the first variant's card would close the gap.
    - The confirm is keyed to the card, not the copy: if another copy is added (e.g. by `widgetctl`) while
      "Keep / Remove" is showing, Remove takes the newer one. Edge case.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot, isolated instance on port 47874, CyberTasks from its snapshot copy, demo data.
    Panel buttons clicked through `widgetctl eval` (no real input).
  - **Counts:** with fsck, two Mochis and a Daily Jobs on the desktop the panel showed Clock "Add", Daily Jobs
    "× 1 +", Mochi "× 2 +", Probe/System/Week Plan "Add", fsck "On desktop ×".
  - **+** on Mochi → a third copy (`pet-910e4`), card "× 3 +".
  - **×** on Mochi (the copy has saved stats) → "Its saved data goes too. KEEP / REMOVE":
    - Keep → nothing removed, "× 3 +";
    - × then Remove → the newest copy `pet-910e4` closed, the older `pet-4cb3j`/`pet-i1ebj` stayed, "× 2 +", and
      `storage/i-pet-910e4.json` was deleted.
  - **Variants:** Add on Week Plan → Week Plan "× 1 +", Daily Jobs unchanged at "× 1 +".
  - **No saved data:** a clock added and then × → removed at once, no confirm (nothing to lose).
  - **Single instance:** fsck "On desktop ×" → × removes it at once (its per-instance store is empty; its stats are in
    shared storage, which stays), and the card returns to "Add".
  - Reviewer's edge case confirmed, non-blocking: a copy without a variant (`widgetctl add cybertasks`) is counted on
    no card. Three CyberTasks copies were on the desktop, but the cards said Daily Jobs × 1 and Week Plan × 1. It can
    only come from `widgetctl` or an old layout.
  - Perf: no ongoing cost (the panel only renders on open and on clicks).
- **History:**
  - 2026-11-27 · PM · Open · filed from the user's test
  - 2026-11-28 · Dev · In Review · counts with + and × in the Widgets panel; newest copy removed, asks if it has data; single-instance shows On desktop
  - 2026-11-28 · Reviewer · Ready for QA · round 4: newest copy removed (storage deleted), confirm/keep, per-variant counts and text-only names verified live
  - 2026-11-29 · QA · Accepted · counts with + and × per widget and variant, confirm with Keep/Remove when the copy has data, newest copy removed with its storage, single-instance shows On desktop ×; variant-less copy edge case noted

## WS-26 · Mochi drops off its porch (or a nest) when it follows fsck, and when a high nest moves back down
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:**
  1. **Following fsck ignores ledges.** The "Mochi adores fsck" timer (`widgets/pet/main.js`, `ctx.every(4000)`)
     sets `pet.target = fx − 40` for any awake fsck within 300 px, without the surface bounds `decide()` uses. Mochi
     walks off whatever it stands on and falls. Since WS-2, a high nest's home is an 80 px porch, so this happens
     within seconds and Mochi drops ~850 px to the floor.
  2. **A porch that disappears drops Mochi.** If the nest is moved from the top band back down (y ≥ 120), the porch
     vanishes under Mochi and it falls to the floor instead of hopping onto the nest (the WS-2 reviewer's note).
- **Evidence (2026-11-27, frozen snapshot incl. WS-2/3/19 work, nest at (400, 24), porch x 620–700 at y 174):**
  - Item 1:
    - with fsck awake (state `work`), two 60 s watches: Mochi went `[660,174]` → `[626,411]` → floor after 4 s, and
      after 12 s in the second run (both at x ≈ 625, the porch's left edge);
    - after removing fsck: Mochi stayed on the porch for 95 s (`[661,171…174]`);
    - one WS-3 run landed on the porch from the left and walked off ~2 s later.
  - Item 2: nest moved from y 24 to 500 with Mochi on the porch → Mochi at `bottom 1045` (floor), nest at y 500.
- **Acceptance:**
  - Following fsck keeps Mochi on its current surface (clamp the target like `decide()` does), or Mochi jumps down
    deliberately and comes back home later.
  - When the porch disappears, Mochi hops onto the nest (`goHome()`) instead of falling.
- **Dev notes (2026-11-28):**
  - **Fix (`widgets/pet/main.js`):**
    1. **Following fsck:** the target is clamped to the surface Mochi stands on (`surfaceOf(pet.y)`, the same 14 px
       margins as `decide()`), and Mochi follows only from the ground. It walks to the edge of its porch or nest and
       watches fsck from there.
    2. **The porch disappears:** `updatePlatforms` calls `goHome()` when Mochi stands on the porch (`pet.on ===
       'porch'`) and the porch is gone because the nest moved back down, mirroring the WS-2 hop the other way.
    3. **Found while testing 2:** the hop home landed on another widget in the way (fsck's dock between the porch and
       the nest), and the WS-3 retries landed there again. While `homing`, the landing test now counts only the home
       surface (porch or nest) and the floor (`support(x, y, only)`), so Mochi passes over other widgets on its way
       home. This also helps Feed / Call home.
  - **Verified** (dev instance, nest at (400, 24), porch x 620–700 at y 174, fsck dock at (560, 400)):
    - Item 1: fsck kept awake ("Run fsck now" every 8 s) and within 300 px in 40 of 62 one-second samples. Mochi stayed
      on the porch the whole time (max bottom 174) and walked to its left edge (x 634) to watch. QA saw a fall within
      4–12 s.
    - Item 2:
      - nest moved from y 24 to 500 → Mochi on the nest at `[587, 500]` (before: the floor; then fsck's dock, before
        fix 3);
      - moved back up → Mochi on the porch `[661, 174]`;
      - dragged down in 40 px steps every 120 ms → Mochi on the nest `[470, 504]`.
  - **Performance:** no new drawing; only targets and landing changed.
  - **Files:** `widgets/pet/main.js` (`updatePlatforms` porch-gone hop; `support()` `only` parameter; airborne landing
    in `step()`; the fsck-follow timer's target clamp + `pet.ground`).
- **Review (in progress, paused 2026-11-28):** not started. To do: the WS-26 hunks in `widgets/pet/main.js` (stay on
  the surface while following fsck; while homing, land only on home or the floor); Feed, Call home and drag-drop;
  WS-2/WS-3 behaviour (porch, head room, arc arriving while descending, food only on arrival).
- **Review (2026-11-29, frozen snapshot):**
  - Code (`widgets/pet/main.js`; WS-26 hunks only):
    - **Following fsck:** only from the ground, with the target clamped to `surfaceOf(pet.y)` and the same 14 px
      margins as `decide()`. On the floor there's no surface, so the old screen-wide clamp applies.
    - **Porch gone:** `updatePlatforms` calls `goHome()` also when `pet.on === 'porch'` and the porch is gone.
    - **Homing:** while `homing`, `support(x, y, only)` counts only the home surface (porch or nest) and the
      floor, so the hop passes over other widgets. A miss lands on the floor and the WS-3 retries apply.
    - A drag sets `homing = 0`, so drag-drop still lands on any surface.
    - (The talk-off following belongs to WS-18; the timing and drawing changes in the same file are WS-19's.)
  - **Live** (copy of the snapshot, port 47880, throw-away `HOME` + XDG dirs; nest at (400, 24), so the porch
    is x 620–700 at y 174; fsck dock at (560, 400)):
    - Crack tickets filed beside the porch every 10 s kept fsck working near Mochi. It was awake within 300 px
      in 36 of 59 one-second samples, and Mochi stayed on the porch throughout (max bottom 174).
    - Nest moved down to y 500 → Mochi on the nest `[506, 500]`; moved back up → on the porch `[669, 174]`.
    - Mochi dropped on the floor at x 1400, then 🍎 → landed on the porch `[649, 174]`, food 40 → 65 (WS-3
      still holds).
    - Dragged and dropped above the clock (top y 300) → landed on the clock (`bottom 300`), so non-homing
      landings are unaffected.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Copy of the PM's frozen snapshot, isolated instance on port 47874, hour pinned to 14:00. Mochi's nest at
    (400, 24), so home is the porch at x 620–700, y 174. fsck's dock at (560, 400) 220 wide, i.e. between the porch
    and a lowered nest, as in the Dev notes.
  - **Item 1, following fsck: passes.** fsck kept awake ("Run fsck now" every 8 s, clicked via `widgetctl eval`) for
    70 s; sampled every 0.5 s: fsck awake and within 300 px in 93 of 139 samples. Mochi stayed on the porch the whole
    time (lowest feet y 174), walking between x 633 and 678 to watch.
  - **Item 2, the porch disappears / reappears: fails intermittently.** Mochi ends up on fsck's dock (the widget in
    between) and stays there:
    - first pass: nest 24 → 500 → Mochi on the nest; → 24 → porch `[663,174]`; dragged down in 40 px steps every
      120 ms → nest `[510,504]`. All correct.
    - then, starting with Mochi on the nest at y 504, the nest moved straight to y 24 → Mochi on **fsck's dock**
      `[607,400]`; nest moved back to 500 → Mochi stayed on the dock `[577,400]` (8 s later still there).
    - five more cycles (nest to 500 + a Feed, wait 5 s; then nest to 24, wait 5 s):
      - run 1: nest `513,500` → porch `665,174`, correct;
      - run 2: the porch vanished under Mochi → it landed on **fsck's dock** `763,400` instead of the nest, and the
        Feed didn't bring it home;
      - run 3: nest `509,500` → porch `665,174`, correct;
      - run 4: nest `510,500` → **fsck's dock** `602,400` instead of the porch;
      - run 5: nest `506,500` → porch `665,174`, correct.
    - Feed while Mochi stands on fsck's dock (nest at 500): home on the nest in 2 of 3 runs (`507,500`, `512,500`);
      in the third it stayed on the dock (`749,400`).
  - So fix 3 ("while homing, land only on home or the floor") doesn't always hold: in 2/5 cycles and 1/3 feeds Mochi
    stops on the widget between it and home. No errors in the log.
  - **To accept:** with a widget between the porch and the nest, the porch-gone hop, the nest-raised hop and Feed /
    Call home all end on the porch/nest in, say, 10 of 10 tries each. Mochi never stays parked on a neighbour after a
    hop home.
- **Dev notes, round 2 (2026-11-29):**
  - **Cause:** not the landing filter. A position trace (the pet's transform every 30 ms) of a failing cycle shows
    Mochi landing on the nest at 1.1 s, walking (fsck-follow) at 3.7 s, then at 5.1 s **jumping up onto the dock**.
    That jump is `decide()`'s "jump to another widget". `pet.next` (the rest before the next decision) only counts
    down while Mochi stands still, and a hop home didn't reset it. After the moves and hops the rest was often used
    up, so Mochi decided right after arriving home, and the dock (the nearest other widget) was a likely pick. The
    same explains Feed from the dock: Mochi did get home, then jumped straight back.
  - **Fix (`widgets/pet/main.js`, airborne landing in `step()`):** when a hop home lands at home, Mochi rests a
    full interval there (`pet.next = max(pet.next, (10–24 s) / speed)`), like after any other decision. The retry
    logic is unchanged (a miss or a moved home hops again, up to 3 times). Later wandering is unchanged too: after
    that rest Mochi may still choose to visit the dock, as it may visit any widget.
  - **Verified** (isolated instance, port 47860, nest at (400, 24) → porch x 620–700 at y 174, fsck's dock at
    (560, 400) 220×150; nest moved with `moveTo`, Feed/Call clicked in the nest, state read 5 s later):
    - before the fix, same setup: 1 of 5 and 1 of 8 cycles ended on the dock (as QA saw);
    - QA's cycle (nest → 500 + Feed, then → 24), 10×: **20/20** home (nest, porch);
    - the same without Feed (porch-gone hop and nest-raised hop alone), 10×: **20/20**;
    - Feed with Mochi dropped on the dock (nest at 500): **12/12** on the nest at +5 s (one had moved back to the
      dock by +12 s, after its rest: normal wandering);
    - Call home from the dock (nest at 24): **10/10** on the porch at +5 s and still there at +12 s.
  - **Performance:** no drawing change; Mochi just rests at home after a hop (if anything, fewer trips).
  - **Files:** `widgets/pet/main.js` (`step()`, the `homing` landing branch).
- **Review, round 3 (2026-11-29):** code review passes (Ready for QA).
  - The new hunk (`step()`, airborne landing): when a hop home lands and `atHome()`, `homing` is cleared and
    `pet.next = max(pet.next, (10 + rand·14) / speed)`, a full rest, like a normal decision. A miss still hops again
    (`else if (homing && --homing)`, up to 3 tries, then `homing` is 0 and the WS-3 floor fallback applies). When
    not homing, both branches are skipped, so ordinary landings are unchanged. The `support(x, y, only)` filter,
    the porch-gone `goHome()` and the clamp of the fsck-follow target are unchanged from round 2.
  - Diagnosis agrees with the trace in the Dev notes: `pet.next` only counts down while standing still, so a hop home
    left it near zero and `decide()` could jump to the nearest widget, fsck's dock.
- **QA, round 3 (2026-11-29): Accepted.** Isolated instance from the snapshot (port 47879, real window), demo layout
  plus fsck. Nest at (400, 24), so the porch is at y 174 (x 620–700); fsck's dock at (560, 400), 220 wide, between
  the porch and a lowered nest. Mochi's feet read from its element's bounding box every 0.5 s or at the end of each
  step; "porch / nest / dock" mean feet on that surface within 4 px and x inside it.
  - **Following fsck, 70 s:** fsck kept awake (`Run fsck now` every 8 s) and within 300 px in 112 of 139 samples.
    Mochi stayed on the porch throughout: lowest feet y 174, x between 634 and 674 (walking to the edge to watch).
  - **Nest moves, the case that failed before:** nest to y 500, 5 s, nest back to 24, 5 s, ten times: **10/10** nest
    then **10/10** porch (never the dock). Ten more with a Feed clicked 0.3 s after each move down: **10/10** nest,
    **10/10** porch.
  - **Feed from the dock** (nest at 500, Mochi dropped from the air onto the dock, check it is there, Feed): nest at
    +5 s **10/10**, and still on the nest at +12 s 10/10.
  - **Call home from the dock** (nest at 24): porch at +5 s **10/10**, still there at +12 s 10/10.
  - **Earlier acceptance still holds:**
    - WS-3: Mochi dropped on the floor with food 40, Feed: food still 40 right after the click, Mochi hopped onto the
      porch `[652, 174]`, food 65 on arrival (food only on arrival);
    - drag-drop onto another widget still lands on it (the clock moved to y 300, drop above it: feet at 300);
    - WS-2: the porch is used as home, and the nest comes back into use when the porch is gone (the cycles above).
  - Log: the only errors are `NotFoundError` from `el.setPointerCapture` at `main.js:219` on my synthetic drops (a
    made-up `pointerId`); a real pointer has one. Not related to this ticket.
- **History:**
  - 2026-11-27 · QA · Open · filed during the WS-2/WS-3 re-test
  - 2026-11-28 · Dev · In Review · fsck-follow stays on the current surface; porch gone → hop onto the nest; homing passes over other widgets
  - 2026-11-28 · Reviewer · In Review (unchanged) · review paused before starting
  - 2026-11-29 · Reviewer · Ready for QA · live: stays on the porch with fsck awake nearby (36/59 s), porch-gone hop onto the nest and back, Feed from the floor lands home, drag-drop still lands on other widgets
  - 2026-11-29 · QA · Reopened · item 1 passes (stays on the porch with fsck awake, 93/139 samples near); item 2 intermittent: Mochi ends on fsck's dock between porch and nest in 2 of 5 nest moves, and Feed from that dock gets home 2 of 3 times
  - 2026-11-29 · Dev · In Review · cause was decide() firing right after a hop home (used-up rest) and jumping to the dock; a hop home now ends with a full rest: 40/40 nest moves, 12/12 Feed and 10/10 Call home from the dock
  - 2026-11-29 · Reviewer · Ready for QA · round 3: a hop home ends with a full rest; retry logic and the home-only landing filter unchanged
  - 2026-11-29 · QA · Accepted · live: 20/20 nest moves home (10 with Feed), Feed from the dock 10/10, Call home 10/10, stays on the porch with fsck awake nearby (112/139 samples), WS-3 food on arrival and drag-drop intact

## WS-27 · Showing hidden widgets no longer fades them in (they pop in)
- **Type:** Bug (cosmetic, regression from WS-4) · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:** since WS-4, hidden layers get `display: none` (`body.ws-asleep`) 300 ms after hiding. On show,
  `toggleHidden()` removes `ws-asleep` and `ws-hidden` in the same instant. The layers come back from
  `display: none` already at their final opacity, so the 0.25 s opacity transition never starts. Hiding still fades
  out.
- **Evidence (2026-11-27, frozen snapshot of the working tree, `#ws-desk` computed opacity sampled every 20 ms from
  the same eval that toggles):**
  - show: `[3 ms 1.00] [45 1.00] [86 1.00] … [413 1.00]`, no CSS transition running;
  - hide: `[3 1.00] [44 0.76] [85 0.41] [125 0.20] [170 0.07] [217 0.01] [266 0.00]`, then `display: none`.
- **Acceptance:**
  - Show fades the layers in over ~0.25 s, as before WS-4. For example, remove `ws-asleep` first, force a style flush
    (or wait a frame), then remove `ws-hidden`.
  - WS-4 stays intact: 0 host paints while hidden.
  - The fade-in costs only the transition's few frames.
- **Dev notes (2026-11-28):**
  - **Root cause:** `toggleHidden()` removed `ws-asleep` (the `display: none` from WS-4) and `ws-hidden` together. The
    layers came back already at their final opacity, and the visible state had no transition of its own anyway.
  - **Fix:**
    - `shell/runtime.js` `toggleHidden()`: on show, it removes `ws-asleep` first, forces a style flush
      (`getComputedStyle(desk).opacity`) while the layers are still at opacity 0, then removes `ws-hidden`.
    - `shell/shell.css`: the visible state gets `transition: opacity .25s steps(4), visibility 0s`. The hidden
      state's fade is `steps(4)` too (it was smooth: a paint per vsync).
  - **Verified** (dev instance, stock layout: clock + sysmon + Mochi; `#ws-desk` opacity sampled every 20 ms from the
    eval that starts the sampler, toggle sent right after):
    - show: `0 … 0 → 0.25 (308 ms) → 0.5 → 0.75 → 1 (500 ms)`, a 4-step fade-in (QA saw `1.00` throughout);
    - hide: `1 → 0.75 → 0.5 → 0.25 → 0`, then `display: none`.
  - **Measured** (host paint counter; rAF available):
    - hidden for 60 s: **0 paints** (2 of 2 runs), so WS-4 is intact;
    - hiding (fade + asleep): 6 paints;
    - showing: 20–23 paints in the first second. With the fade disabled it is 12–14 (everything re-renders after
      `display: none`, and parked loops resume), so the fade itself costs ~6–9 paints, once per show.
  - **Files:** `shell/runtime.js` (`toggleHidden()` show branch), `shell/shell.css` (the base transition rule for the
    six layers and `steps(4)` in the `ws-hidden` rule).
- **Review, round 4 (2026-11-28):**
  - Code: on show, `toggleHidden()` drops `ws-asleep`, flushes style while `ws-hidden` still holds opacity 0, then
    drops `ws-hidden`; the base rule gives the visible state its own stepped transition. A show within 300 ms of
    hiding (not asleep yet) just reverses the running fade; `asleepTimer` is cleared either way.
  - Live (isolated instance from the snapshot, port 47873, paint counter on via `WIDGETSYSTEM_PERF_FRAMES`;
    `#ws-desk` sampled every 20 ms):
    - show: `0 (display none) → 0 (block) → 0.25 → 0.5 → 0.75 → 1` over ~300 ms, a 4-step fade-in;
    - hide: `1 → 0.75 → 0.5 → 0.25 → 0`, then `display: none`;
    - hidden for 30 s and again for 20 s: **0 paints** both times (WS-4 holds); showing: 24 paints in the first
      second (clock, sysmon, Mochi, fsck), in line with the dev's 20–23.
  - Verdict: Ready for QA.
- **QA (2026-11-29):**
  - Tested on a copy of the PM's frozen snapshot of the live trees (2026-11-29). Isolated instance on port 47874 with
    `XDG_*` and `WIDGETSYSTEM_CONFIG_DIR/DATA_DIR/CACHE_DIR` in a scratch dir, host paint counter on, demo data only.
    rAF was firing (139/s).
  - **The fade-in plays.** `#ws-desk` opacity sampled every 20 ms, starting in the same eval as the toggle:
    - show: `0 (none) → 0 (block) → 0.25 → 0.50 → 0.75 → 1.00` over ~290 ms, two runs;
    - hide: `1 → 0.75 → 0.50 → 0.25 → 0`, then `display: none`;
    - a show 120 ms into a fade-out reverses it (`0.75 → 0.81 → 0.94 → 1.00`), and `body` ends with no class.
  - **WS-4 holds:** hidden for 30 s, twice → **0 paints**, `body` = `ws-hidden ws-asleep`.
  - **But showing costs far more than the fade's few frames.** Paints in the first second after showing (via
    `widgetctl toggle`, so no menu animation is involved):
    - empty layer: **5** (the 4-step fade plus one), twice;
    - stock layout (clock, sysmon, Mochi): **32, 35, 34** (19–21 when toggled through the ✦ menu); after the first
      second, 1 paint in the next 2 s.
  - **Cause:** coming back from `display: none` restarts each frame's CSS entrance animation. `document.getAnimations()`
    300 ms after show: `ws-pop` (350 ms, `cubic-bezier`, not stepped) on all 3 frames, plus 300 ms `opacity` and
    `transform` transitions on the 3 `.ws-frame`s, still running at 700 ms. So every show replays the "new widget"
    pop at full frame rate on every frame, and the cost grows with the number of widgets. Before WS-4, hiding only
    changed opacity, so the pop never replayed.
  - **Reopened for that remainder only** (Low; a one-off cost per show, and visible as every frame popping in).
  - **To accept:**
    - Showing the stock layout costs about the fade's frames (≤ ~8 paints in the first second, vs 5 for an empty
      layer).
    - Frames don't replay their entrance pop on show. For example, skip the animation while waking
      (`body.ws-waking .ws-frame { animation: none }` for the show), or give `ws-pop` only to newly added frames via a
      class removed after it plays.
- **Dev notes, round 2 (2026-11-29):**
  - **Fix:** the entrance pop plays once per frame. When a frame's own `ws-pop` ends (`animationend`, target the
    frame itself), it gets the class `ws-entered`, and `.ws-frame.ws-entered { animation: none; }`. Coming back from
    `display: none` then has no animation to restart; the layers' 4-step opacity fade is unchanged. A frame added
    while the layer is asleep never played its pop, so it still pops in on show, as a new widget should.
  - **Files:** `shell/runtime.js` (`Instance` constructor: the `animationend` listener next to the `pointerdown`
    one), `shell/shell.css` (the `.ws-frame.ws-entered` rule under `@keyframes ws-pop`).
  - **Verified** (isolated instance, port 47860, host paint counter, stock layout clock + sysmon + Mochi; shown via
    `widgetctl toggle` after 3 s hidden, paints counted over the first second):
    - stock layout: **5, 5, 5, 7, 6** and 6, 5, 11, 6, 7 (the 11 had a Mochi move in it); empty layer: **5, 5, 5**;
    - control on the same build (`ws-entered` stripped from the frames before each show): 30, 28, 29, which
      reproduces QA's 32–35;
    - `document.getAnimations()` 50 ms after show: only the six stepped layer `opacity` transitions (250 ms,
      `steps(4)`); no `ws-pop`, no frame transitions. 300 ms after show: none;
    - `#ws-desk` opacity every 20 ms: `0 … 0 → 0.25 (243 ms) → 0.5 → 0.75 → 1 (432 ms)`, the 4-step fade-in;
    - a clock added while shown pops (`ws-pop` running, then `ws-entered`); a sysmon added while asleep pops on
      show;
    - WS-4: hidden 30 s → **0 paints** in 5 runs of 6 × 5 s samples. One earlier 30 s sample read 14 paints right
      after re-adding the three widgets; I couldn't reproduce it with the same sequence afterwards (0 every time).
  - **CPU/GPU** (A/B, 3 × 20 s per side, 5 show/hide cycles per 20 s, alternated; load average 1.3–1.6, another
    agent's instances running): fix web 3.9–4.5 %, host 2.4–2.7 %, iGPU busy 15–18 %, 64–66 paints; control web
    6.1–6.9 %, host 3.3–3.7 %, iGPU 19–21 %, 104–111 paints. So about 8 paints, ~0.5 % web and ~0.2 % host per
    show (CPU averaged over 4 s per cycle).
- **Review, round 5 (2026-11-29):** code review passes (Ready for QA).
  - `Instance` constructor: `animationend` on the frame itself, only for `ws-pop`, adds `ws-entered`; the CSS rule
    `.ws-frame.ws-entered { animation: none }` has specificity (0,2,0), lower than `body.ws-edit .ws-frame`
    (0,2,1), so the edit-mode wiggle still wins; `.ws-dragging` is unaffected. Nothing resets `el.className` after the
    constructor (`className = 'ws-frame'` is only set at creation), so the class survives restyling.
  - A frame created while the layers are `display: none` never gets an `animationend`, so it keeps its pop and plays
    it on show.
  - Side effect (an improvement): leaving edit mode used to restart `ws-pop` on every frame (the `animation`
    property switches back from `ws-wiggle`); entered frames now stay still.
  - Read: `toggleHidden()` and the stepped transitions are unchanged from round 4.
- **QA, round 5 (2026-11-29): Accepted.** Isolated instance from the snapshot (port 47875, real window, host paint
  counter via `WIDGETSYSTEM_PERF_FRAMES`, load average about 1.0–1.3). "First second" = paints from the show to
  about 1.3 s later (the counter is dumped every 250 ms); shown with `widgetctl toggle` after 3 s hidden.
  - **Paints after show:** stock layout (clock, sysmon, Mochi): **9, 6, 6, 14, 7** and **6, 5, 5, 5, 5, 6, 5, 5**
    (median 6; the 14 had Mochi walking); empty layer: **5, 5, 5**. Control on the same build (`ws-entered` stripped
    from the frames while hidden): **20, 21, 20**. Paints in the 2.5 s after: 0–5.
  - **Fade-in stays:** `#ws-desk` opacity every 20 ms: `0 (display none) → 0.25 (213 ms) → 0.5 → 0.75 → 1.0 (405 ms)`.
    `document.getAnimations()` 80 ms after the show: only the six layers' 250 ms `opacity` transitions; none at 1.3 s.
  - **Frame added while shown** pops (`ws-pop` running) and gets `ws-entered`. **Frame added while hidden** (body
    `ws-hidden ws-asleep`) has no class, and on show only it plays `ws-pop` plus its opacity/transform transitions;
    the other four frames don't.
  - **Hidden costs nothing:** 30 s hidden: **0 paints**.
  - **No regression (synthetic pointer events inside the instance):**
    - drag by the titlebar: frame moved 1530 → 1410, `ws-dragging` added and removed;
    - resize handle: 300 → 340 px wide;
    - expand: `left/top/width/height` transitions run, then 1854×1048; collapse restores;
    - edit mode: `ws-wiggle` on all four frames; leaving it leaves no animation at all (no pop replay).
- **History:**
  - 2026-11-27 · QA · Open · filed during the WS-4 round-3 re-test
  - 2026-11-28 · Dev · In Review · fade-in on show restored (stepped); 0 paints while hidden kept
  - 2026-11-28 · Reviewer · Ready for QA · round 4: 4-step fade-in on show and 0 paints while hidden verified live
  - 2026-11-29 · QA · Reopened · 4-step fade-in plays and hidden stays at 0 paints, but each show replays every frame's unstepped ws-pop entrance animation: 32–35 paints in the first second (stock layout) vs 5 on an empty layer
  - 2026-11-29 · Dev · In Review · entrance pop plays once per frame (ws-entered after animationend): show costs 5–7 paints in the first second (empty layer 5; control 28–30), hidden still 0
  - 2026-11-29 · Reviewer · Ready for QA · round 5 code review passes: ws-entered on the frame's own ws-pop end; edit wiggle still wins by specificity
  - 2026-11-29 · QA · Accepted · show costs 5–9 paints (empty layer 5, control 20), 4-step fade stays, frame added while hidden still pops, hidden 0 paints, drag/resize/expand/edit intact

## WS-28 · Clicks within ~35 px of a moving creature no longer reach the desktop (32 px region grid)
- **Type:** Bug (UX) · **Severity:** Low · **Status:** Accepted · **Reporter:** QA
- **Observation:** since WS-19, `updateRegion()` (`shell/runtime.js`) pads interactive overlays by 10 px and snaps
  them outward to a 32 px grid. The input region around a creature is up to ~42 px wider than the creature on each
  side; it was 10 px. Clicks in that band land on the widget layer (and do nothing) instead of the desktop. App
  windows are unaffected because they sit above the layer, so this only hits desktop icons and the wallpaper next to
  Mochi or other creatures.
- **Evidence (2026-11-28, frozen snapshot, read from the window's X input shape, no input injected):**
  - Mochi on the floor at x 898–954, y 995–1045 → input rect 864–992 × 960–1056 (128×96): 34 px left, 38 px right,
    35 px above. 12 288 px² blocked for a 2 800 px² creature.
  - On its nest: 19–21 px at the sides, 12 px above.
- **Acceptance:**
  - The band around a creature is at most ~20 px, e.g. a 16 px grid with the 10 px pad, or a smaller pad.
  - Region updates stay rare: at most ~0.3/s for a walking Mochi (the cost is ≈0.4 % of a core per update/s, WS-19's
    Dev notes).
- **Dev notes (2026-11-28):** not started. Paused for the day before any change.
  - **Next step:** in `shell/runtime.js` `updateRegion()` `addSnapped`, try `G = 16` (with the 10 px pad, the band is
    at most ~26 px). If that's too wide, use a 6 px pad with `G = 16`.
  - **Measure:** A/B of 32 vs 16 px with Mochi walking: region updates/s (fetch counter on `host.inputRegion`), web/host
    CPU, rAF available.
  - **Check:** the band from the X input shape (QA's method); acceptance is ≤ ~20 px and ≤ ~0.3 updates/s.
  - Keep it in its own hunk: the `addSnapped` lines belong to WS-19's uncommitted region work.
- **Dev notes (2026-11-29):**
  - **Fix (`shell/runtime.js` `updateRegion()`):**
    - interactive overlays snap to a **16 px grid with a 5 px pad** (was 32 px and 10 px), so the band around a
      creature is 5–20 px (was up to ~42);
    - **found while measuring:** on a 16 px grid, Mochi's 3 px waddle bob flips the top grid row on every step
      wherever its padded top edge sits within 3 px below a grid line (the floor of this 1048 px layer is one such
      spot): ~8 region updates/s while it walks there. Rows now have slack: `addSnapped()` keeps an element's
      previous rows while it stays inside them with at least 1 px of its pad (`snappedRows`, a WeakMap per
      element). Columns are always fresh. So a creature that only bobs in place never changes the region; any real
      move still updates it within a tick. Worst case the top band is 22 px for a while after a bob (rows from the
      raised pose).
  - **Measured** (isolated instance, port 47861, Mochi alone, region updates counted by wrapping `fetch` for
    `host.inputRegion`; the input shape read from the window with `XShapeGetRectangles`, QA's method):
    - **Bob in place** (Mochi asleep, so it doesn't move by itself; its transform toggled 3 px up and down at 8 Hz
      for 10 s at six feet heights 1048…1028): fix **0, 0, 0, 0, 0, 1** updates (the 1 is the first move to the new
      height); control (the same build with the slack disabled) **79, 1, 1, 79, 79, 1**.
    - **Natural behaviour on the floor**, 180 s per run, alternated (control, fix, control, fix): region updates
      0.20 / **0.21** / 0.27 / **0.11** per second (≤ 0.3: Mochi rests 10–24 s between short trips). Web/host CPU
      was the same within noise (control 1.26 / 1.37 %, fix 1.28 / 1.43 % and 1.18 / 1.27 %; one control CPU sample
      was invalid). Load average 1.0–4.0 (the 4.0 was a short spike in control 2).
    - **Band** from the X input shape, Mochi on the floor, fix run 2 (263 samples every 0.5 s): left **5–21**, right
      **5–20**, top **3–6**, bottom **8–11** px (QA: 34 left, 38 right, 35 above). Earlier fix run 1 had larger
      numbers only in samples where Mochi stood next to its nest and the two shapes merged.
  - **Files:** `shell/runtime.js` (`snappedRows` above `updateRegion()`; in `updateRegion()` the `G = 16`
    `addSnapped(el, pad)` helper and its call with pad 5). The 120 ms poll gating and `ui.onModalChange` in the same
    area are WS-19's lines.
- **Review + QA (2026-11-29, in progress; paused for the usage limit; snapshot snap11, uncommitted tree):**
  - **Measured live (same three 300 s runs as WS-19, Mochi walking naturally):** region updates 0.173 / 0.143 / 0.150 per
    second (acceptance <= 0.3), X shape changes identical, so each update is a real change.
  - **Finding (code, simulated, not yet confirmed live): the row slack in `addSnapped` has no upper bound.** The previous rows are
    kept while the element stays inside them with >= 1 px of pad. A creature that moves vertically by up to ~19 px after
    its rows were computed keeps those rows, so the band on the far side grows from 5-20 px up to 39 px (worst case from a
    node simulation of the grid logic, creature height 56, shift 19 px). It persists until the creature leaves the rows,
    for example after a landing from a short hop. The same keep-rows rule would also hold a much taller region if an
    interactive overlay ever shrank (new rect inside the old rows). Suggested fix: keep the previous rows only if they
    differ from the fresh rows by at most one grid step (`|y - prev[0]| <= G && |y1 - prev[1]| <= G`), which still absorbs
    the 3 px bob and caps the band at ~25 px.
  - **Not done yet:** live band measurement (walking on the floor and after hops, 0.5 s samples), the bob-in-place sweep
    (20 heights x 6 s), creatures at the screen edges (negative / over-wide rects), several creatures (fsck + Mochi).
    Dragging was only to be tested with synthetic pointer events from the page, not real input.
- **Dev notes (2026-11-30): row slack bounded (reviewer's finding).**
  - **Fix (`shell/runtime.js` `addSnapped()` in `updateRegion()`):** the previous rows are kept only if, besides the
    1 px pad rule:
    - they are at most one grid step from the fresh rows (`|y - prev[0]| <= G && |y1 - prev[1]| <= G`), as suggested;
    - and the band they leave above and below the element is at most `pad + G + 3` = 24 px (`cap`).
  - **Why the cap:** a node simulation of the grid logic showed the one-step rule alone still allows a 37 px band
    (rows from a pose up to ~31 px higher are still one step away). The cap is what bounds it. It also covers an
    overlay that shrinks.
  - **Simulation** (element 56 px tall, every start offset in 0.25 px steps, moves of −40…+40 px):

    | rule | max band after a move | worst bob (80 steps, 3 px) |
    |---|---|---|
    | before (pad rule only) | 39 px | 0 updates |
    | + one-step rule | 37 px | 0 |
    | + one-step rule + 24 px cap (new) | **24 px** | 0, or 1 right after an earlier move |
    | cap 21 (too tight) | 21 px | 80 (every step) |

  - **Live check** (isolated instance, Mochi alone and asleep, its overlay moved from the page; region updates
    counted by wrapping `fetch` for `host.inputRegion`; band read from the sent rects):
    - **Bob in place:** 20 feet heights 1048…1029, 6 s each, 3 px up/down at 8 Hz: **0 updates at every height**
      (the 4 updates of the run were the moves to a new height).
    - **Band after a vertical move:** 800 cases (32 start heights × moves of −24…+24 px, rows reset before each):
      max top **24**, bottom **24** px (simulated 39 before).
    - **Natural behaviour** (Mochi awake, 130 s; it stayed on its nest): 0.15 region updates/s; band on the nest
      left ≤ 21, right ≤ 20, top ≤ 12, bottom ≤ 21 px.
  - **Not re-run:** the floor walk and CPU (one extra comparison per overlay per 120 ms tick; no change to paints).
  - **Files:** `shell/runtime.js` (`addSnapped()`: the comment, `cap`, and the two added conditions).
- **Review + QA (2026-11-30, in progress; paused at the user's request; snapshot snap15 with the dev's cap fix; no verdict yet):**
  - **Diff read** (`shell/runtime.js` `addSnapped()` only): rows are kept only if the element has >= 1 px of pad inside them, the
    rows are within one grid step of the fresh rows, and the band they leave is <= pad + G + 3 = 24 px. That bounds the band and
    covers a shrinking overlay. Logic matches the dev's note.
  - **Live band, Mochi alone, 440 s of mixed actions** (floor drops at random x, hops home, jumps; X shape and page rect sampled
    every 0.5 s; band = distance from the creature's rect to the end of the contiguous shape run through its centre; stationary
    samples only; samples next to the nest merge with its rect and are excluded):

    | | left | right | top | bottom |
    |---|---|---|---|---|
    | on the floor, n = 210 (min / max px) | 8 / 19 | 4 / 15 | 6 / 22 | 7 / 7 |
    | all stationary samples, 2 runs (max px) | 19-20 | 18-20 | 12 / 22 | merge with nest |

    Top max 22 <= 24; sides stay 4-20. Region updates 0.23-0.28/s with random hops and drops, 0.10/s in a quiet stretch.
  - **Bob in place** (Mochi asleep, overlay moved from the page, 3 px at 8 Hz, 20 heights from 1048 to 1029, 6 s each): 3 updates in
    120 s (at heights 1045, 1034, 1029), each within 0.1 s of the first bob step and none after. Cause (checked by logging the
    shape): rows kept from the previous height leave a 22 px band, the first 3 px rise makes it 25 > 24, so the rows refresh
    once. That is the dev's own "0, or 1 right after an earlier move" case; no continuous resending.
  - **Screen edges:** dragging Mochi to the four corners and the top and bottom middle: the shape holds rects with negative origin
    or beyond the window (for example (-48, -16, 96, 80)), the pointer position stays inside the shape, no error in the log, Mochi
    settles on the floor afterwards. Same as before the fix (HEAD padded 10 px).
  - **Several creatures** (fsck dock and Mochi): per-creature sides 6-20 px and top 12-16 px except where a creature stands at the
    edge of its own dock or nest (the rects merge, 68-73 px at one side by design).
  - **Not done yet:** nothing blocking; a last look at the dev's second mixed run if the 0.5 s sampling should be repeated with the
    nest moved to the right edge. I'd accept WS-28 on this evidence once WS-19's verdict is settled (they share the tree).
- **QA final (2026-11-30):** the three 300 s runs above (snap18, cap fix) ran without error; combined with the earlier live band measurements (floor sides 4-20 px, top max 22 <= 24, bob in place no continuous resend, edges and several creatures fine) and the region updates of 0.1-0.3/s, accepted together with WS-19.
- **History:**
  - 2026-11-28 · QA · Open · filed from the WS-19 round-3 re-test
  - 2026-11-28 · Dev · Open · not started; plan noted
  - 2026-11-29 · Dev · In Review · 16 px grid + 5 px pad (band 5–21 px on the floor) and row slack so a bobbing creature doesn't resend the region (bob test 0 vs 79 updates/10 s); walking Mochi 0.11–0.21 updates/s
  - 2026-11-30 · Dev · In Review · reviewer's finding fixed: row slack kept only within one grid step and a 24 px band cap; bob sweep 0 updates at 20 heights, max band after a move 24 px (was 39)
  - 2026-11-30 · QA · Accepted · band and bob checks verified on snap18; shares the WS-19 acceptance runs

## WS-29 · Host services for break reminders: idle time, focused window, drawing above apps
- **Type:** Feature · **Severity:** Medium · **Status:** Open · **Reporter:** user (via PM), for DS-24
- **Need:** DS-24 (Orange climbs onto the focused app after ~90 min and asks for a break) needs three things the
  host doesn't offer yet:
  1. **Idle time** (`ctx.host.idle()` → seconds since the last input, plus an `idle`/`active`/`locked` event).
     On GNOME, Mutter's `org.gnome.Mutter.IdleMonitor` (`GetIdletime`) on the session bus, and
     `org.gnome.ScreenSaver` `ActiveChanged` for lock. Read-only, no permission needed beyond being a widget.
  2. **The focused window's rectangle** (`ctx.desktop.focusedWindow()` → `{x, y, w, h, title?, fullscreen}` or
     null). Hard on Wayland: native Wayland apps' positions aren't visible to other clients. Options to evaluate:
     - X11 / XWayland apps: `_NET_ACTIVE_WINDOW` + geometry via Xlib (works for XWayland windows only);
     - a tiny optional GNOME Shell extension exposing the focused window's frame rect over D-Bus (works for all
       apps; needs the user to enable it);
     - fallback: null, and widgets degrade (DS-24 shows the reminder on the widget layer instead).
     Privacy: return the rect and fullscreen flag; the title only if needed (default off).
  3. **Drawing above app windows** for a short scene: a small, separate, transparent, always-on-top,
     click-through-except-the-creature host window (the same idea as WS-23's "separate creature window", which
     also cuts the per-paint floor). It must never take focus and must disappear when the scene ends.
- **Acceptance:**
  - `ctx.host.idle()` returns sensible values; the events fire on idle, activity and lock/unlock.
  - `ctx.desktop.focusedWindow()` returns the right rect for an XWayland app, and for native apps either through
    the optional extension or null, documented.
  - A test overlay can be shown above a focused app's title bar for 30 s without taking keyboard focus, without
    blocking clicks outside the creature, and it goes away cleanly; 0 cost when not shown.
  - WIDGET_API documents all three, including the Wayland limits and the privacy choices.
- **History:**
  - 2026-11-28 · PM · Open · filed for DS-24 (break reminders)

## WS-30 · `--solo DIR --port N` crashes: `setup_solo()` is skipped when a port is given
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** Reviewer
- **Observation:** `main()` did `args.port = args.port or setup_solo(args)`. With `--port`, the `or` short-circuits, so
  `setup_solo()` never runs: no solo dirs, and `write_solo_config()` fails with
  `AttributeError: 'Namespace' object has no attribute 'solo_manifest'`.
- **Acceptance:** `--solo DIR --port N` starts on port N with the solo dirs; a test covers it.
- **Dev notes (2026-11-29):**
  - **Fix (`widgetsystem/__main__.py` `main()`):** `setup_solo()` always runs; its derived port is used only when
    `--port` isn't given.
  - **Test:** new `tests/test_solo.py` starts `python3 -m widgetsystem --solo <tmp widget> --port <free> --headless`
    with a throw-away `HOME` and XDG dirs. It checks the process is alive, the runtime file `solo-qa-solo.json` has
    the explicit port, `ctl.list` shows only the solo widget, and the solo config.json is in the solo folder with
    `solo: true` and that port.
    - Passes on the fix. Fails on the old line with the `solo_manifest` AttributeError (checked by temporarily
      restoring it).
  - **Files:** `widgetsystem/__main__.py` (`main()` solo branch), `tests/test_solo.py` (new).
- **Review (2026-11-29):** code review passes.
  - `main()` now calls `setup_solo(args)` unconditionally and takes its derived port only when `--port` is absent.
    `setup_solo` also sets the solo dirs, the instance name and `solo_manifest`, which `write_solo_config()` needs, so
    that was the whole bug. No other path used `args.port or …` before setup.
  - `tests/test_solo.py` starts a headless solo with `--port`, a throw-away `HOME`, XDG dirs stripped from the
    environment and its own runtime dir. It checks the runtime file `solo-qa-solo.json`, the explicit port,
    `ctl.list` (only the solo widget) and the solo `config.json` (`solo: true`, that port), then terminates the
    process. It never touches the user's folders (`~/.config/widgetsystem*` unchanged afterwards).
  - Run: 1/1 OK on the snapshot. With `__main__.py` from HEAD it fails with
    `AttributeError: 'Namespace' object has no attribute 'solo_manifest'`, so the test does discriminate.
- **QA (2026-11-29): Accepted.**
  - Live, throw-away `HOME` and runtime dir (no WidgetSystem dirs of the user touched), a solo widget `soloqa`:
    - `--solo DIR --port 47872` (with the window): serves on 47872, `widgetctl list` shows only the solo widget with
      one instance, the page's `location.port` is 47872 and it renders the SOLO frame; config in
      `~/.config/widgetsystem-solo/soloqa/widgetsystem/config.json` of the throw-away HOME with `port: 47872`,
      `solo: true`, `soloWidget: soloqa`; log in the solo data dir.
    - Without `--port`: serves on the id-derived port (47980 for `soloqa`), as before.
    - A second start with the same solo id and another port: "WidgetSystem is already running", exits 1.
    - `widgetctl quit` with `WIDGETSYSTEM_INSTANCE=solo-soloqa` stops it.
  - Note, not part of this ticket: no mode removes its runtime file (`<instance>.json` in `XDG_RUNTIME_DIR`) on quit
    or SIGTERM. `_already_running()` copes by probing the port, so it is harmless, but `widgetctl list` after a quit
    says "cannot reach" instead of "not running".
  - Housekeeping slip, mine: the no-`--port` check used the derived port 47980, outside my 47870–47889 range, for
    6 s in headless mode. Not 47800.
- **History:**
  - 2026-11-29 · Reviewer · Open · filed (via PM)
  - 2026-11-29 · Dev · In Review · setup_solo always runs; --port only overrides the port; test added
  - 2026-11-29 · Reviewer · Ready for QA · setup_solo always runs, --port only overrides the port; test passes and fails on the old line
  - 2026-11-29 · QA · Accepted · live solo with --port serves on it with the solo dirs; without --port the derived port; second start detected

## WS-31 · After a monitor round trip, a 7D Week Plan goes back off the right edge (WS-7's 'full' fit is forgotten)
- **Type:** Bug · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA (seen by the reviewer in WS-6 round 4)
- **Observation:** `fitAll()` (`shell/runtime.js`, WS-6) clears `cfg.home`/`cfg.fit` when a bigger screen lets a
  frame return home. For a frame WS-7 had shifted with `fit: 'full'` (a Week Plan in 7D), the 'full' mode is then
  gone. Back on the smaller screen, 'screen' mode finds the frame reachable (a strip and the title on screen) and
  leaves it hanging past the right edge, with its PLAN button off screen.
- **Steps** (frozen snapshot 2026-11-29, isolated instance, layer 1854 px):
  1. Week Plan at (1320, 250), click 7D → `{914, 250}`, `fit 'full'`, `home 1320` (WS-7, correct).
  2. Screen grows to 2600 px (simulated: `innerWidth` + `S.host.size`, `resize`): back at 1320, `home`/`fit` cleared.
  3. Screen back to 1854 (same simulation, or a reload): stays at `{1320, 250}`, 940 wide, right edge 2260, **PLAN
     button at x 2085, off screen** (`ev/ws6-week-roundtrip-crop.png`).
- **Acceptance:**
  - A frame keeps `fit: 'full'` until the user moves or resizes it, so after any screen round trip a 7D Week Plan is
    fully on screen again (PLAN visible) and returns to its home when there is room.
  - WS-6's pull-in and WS-7's home behaviour are unchanged otherwise.
- **Dev notes (2026-11-29):**
  - **Fix (`shell/runtime.js`):**
    - `Instance.fitOnScreen()`: when the frame is back at home, `cfg.home` is dropped but a `'full'` fit is kept.
      Only `moveTo()` and the end of a user drag/resize clear it ("this is home now"), as before.
    - `Instance.resize()` sets `cfg.fit = 'full'` itself, not only when the resize had to move the frame. Otherwise
      a second path had the same bug: 7D switched on the big screen fits without moving, so no fit was stored, and
      back on the small screen 'screen' mode left it hanging off (reproduced as the control below).
    - So once a widget sizes itself, every screen change applies the same rule as its resize does: whole on screen
      when it fits, back at home when there's room. Frames that never resized themselves keep WS-6's 'screen' rule.
  - **Verified** (isolated instance, port 47860, the real CyberTasks Week Plan registered from its folder, demo data;
    screen changes simulated like QA: `innerWidth` + `S.host.size.w` + a `resize` event; layer 1854 px):
    - QA's steps: (1320, 250) → 7D → `{914, 250}`, `fit 'full'`, `home 1320`, PLAN right edge 1721. Screen 2600 →
      back at 1320, `fit 'full'` kept, `home` dropped. Back to 1854 → `{914, 250}`, right edge 1854, **PLAN at
      1721**, `home 1320`. Twice more, same result. A shell reload in between also comes back at 914 (it was
      1320, PLAN at 2085).
    - PLAN → back at `{1320, 250}`, 330 wide.
    - 7D switched while on the 2600 screen (fits at 1320) → back to 1854 → `{914, 250}`, PLAN at 1721. Control: the
      same with `cfg.fit` deleted after the 7D (the old behaviour) → stays at 1320, right edge 2260, PLAN at 2127.
    - WS-6 unchanged: a 330-wide Week Plan the user parked at x 1700 (right edge 2030) stays there through a
      1854 → 2600 → 1854 round trip. A user move (`moveTo`) clears `fit`.
  - **Performance:** no rendering change; a frame moves once per screen change, as before.
  - **Files:** `shell/runtime.js`: `Instance.resize()` (`cfg.fit = 'full'`), `Instance.fitOnScreen()` (the
    home/fit line and its comments).
- **Review (2026-11-29):** code review passes (Ready for QA).
  - `fitOnScreen()`: when the frame is back at its home, `cfg.home` is dropped and a `'full'` fit stays; any other
    fit is dropped as before. `moveTo()` and the end of a user drag/resize still `delete cfg.home; delete cfg.fit`.
  - `resize()` now stores `fit = 'full'` before its `fitOnScreen('full')`, so a widget that sizes itself keeps the
    "whole on screen, home when there's room" rule even when the resize needed no move (7D on a big screen).
    The only widget in the snapshots that calls `ctx.frame.resize` is the CyberTasks Week Plan (`week.js`), so the
    rule change touches nothing else (DeskSprite's `resize()` is its own canvas).
  - Because the user's drag/resize/`moveTo` clears the fit, WS-6's "parked on purpose stays" is unaffected for frames
    the user placed.
- **QA (2026-11-29): Accepted.** Isolated instance (port 47875, real window 1854×1048), the real CyberTasks Week
  Plan registered from the snapshot's folder (`widgetctl path add`, `widgetctl add cybertasks:week`), demo data.
  Screen changes simulated as in the earlier rounds (`innerWidth`, `S.host.size.w`, a `resize` event); state read
  from `cfg` and the PLAN/7D button's `getBoundingClientRect()`.
  - Round trips: Week Plan at (1320, 250), 330 wide. 7D → `{914, 250}`, 940 wide, `fit 'full'`, `home 1320`, button
    right edge 1721. Then three times 1854 → 2600 → 1854: at 2600 it is back at 1320 (`fit 'full'` kept, `home`
    dropped, right edge 2260); at 1854 it is at 914 again, right edge 1854, **PLAN button right edge 1721 (on
    screen)**, `home 1320`.
  - Reload at 1854: `{914, 250}`, PLAN at 1721. Another reload after a 2600 visit: the same.
  - Back to PLAN: `{1320, 250}`, 330 wide, `home` null (the fit stays `'full'` while the user hasn't moved it).
  - Narrower screen: PLAN at 1320 on a 1500 px screen → pulled to 1170 with `home` 1320 and back to 1320 at 1854.
  - **WS-6 intact:** a Week Plan the user parked half off screen (`moveTo(1700, 250)`, right edge 2030, `fit` null)
    stays at 1700 through two 1854 → 2600 → 1854 round trips and a reload.
  - **User drag or resize clears the fit:** 7D (`fit 'full'`, `home 1320`), then a ctrl-drag of the frame:
    `{814, 270}`, `home`/`fit` null, and it stays there through 2600 → 1854. A drag of the resize handle: 940 → 910
    wide, `home`/`fit` null, stays at 914 through a round trip.
- **History:**
  - 2026-11-29 · QA · Open · filed from the WS-6 re-test (the reviewer's round-4 note, confirmed with the real Week Plan)
  - 2026-11-29 · Dev · In Review · 'full' fit kept until the user moves/resizes, and set by every widget resize: a 7D Week Plan comes back whole (PLAN at 1721) after 1854→2600→1854 round trips and a reload
  - 2026-11-29 · Reviewer · Ready for QA · code review passes: full fit kept at home, set by every widget resize, cleared by user move/drag/resize
  - 2026-11-29 · QA · Accepted · real Week Plan in 7D: 3 round trips 1854→2600→1854 and 2 reloads end whole on screen (PLAN at 1721); parked frame stays; drag/resize clear the fit

## WS-32 · The runtime file isn't removed on quit
- **Type:** Bug · **Severity:** Low · **Status:** Accepted · **Reporter:** QA (seen while testing WS-30)
- **Observation:** in every mode (normal, solo, `--port`), `$XDG_RUNTIME_DIR/<instance>.json` stays after
  `widgetctl quit`. It's harmless today, because `widgetctl` and `run.sh` check that the instance answers, but a stale
  file holds a dead port and token.
- **Acceptance:** a clean quit (`widgetctl quit`, SIGTERM) removes the runtime file, but only if it still names this
  process (`pid`), so a second instance's file is never deleted. A crash may leave it.
- **Dev notes (2026-11-29):**
  - **Fix (`widgetsystem/server.py`):** new `remove_runtime_file()` deletes `config.RUNTIME_FILE` only if its `pid`
    is this process (a second instance's file is left alone; a missing or unreadable file is ignored). `serve()`
    registers it with `atexit` right after writing the file, which covers the GTK quit (`Gtk.main_quit` → `main()`
    returns), SIGTERM (the existing handler calls `sys.exit(0)`) and Ctrl+C in headless mode. Headless `ctl.quit`
    ends with `os._exit(0)`, which skips atexit, so it calls `remove_runtime_file()` first. A crash may leave the
    file, as the acceptance allows. Solo mode uses the same `serve()`, so its `solo-<id>.json` is covered too.
  - **Test:** new `tests/test_runtime_file.py` (headless, throw-away HOME/XDG, free port): `ctl.quit` removes the
    file; SIGTERM removes it; a file rewritten with another pid survives the quit unchanged. 3/3 pass; the first two
    fail on HEAD's `server.py` (checked in a scratch copy). `test_permissions.py` and `test_solo.py` pass.
  - **Live (GTK host, isolated instance, port 47861):** old code: the file stayed after `widgetctl quit`. New code:
    gone after `widgetctl quit`, gone after `kill -TERM` (no traceback in the log), and kept when its `pid` was
    changed to another process before the quit. The process exited each time.
  - **Files:** `widgetsystem/server.py` (`import atexit`; `remove_runtime_file()` above `serve()`; the
    `atexit.register` line in `serve()`; the headless branch of `ctl.quit`), `tests/test_runtime_file.py` (new).
- **Review + QA (2026-11-30, snapshot snap13; verdict: Accepted):**
  - **Code:** `remove_runtime_file()` compares the file's `pid` with `os.getpid()` and ignores a missing or unreadable file. It is
    registered with `atexit` only after `serve()` writes the file, and a refused second start exits before that. Headless
    `ctl.quit` calls it before `os._exit(0)`.
  - **Live, GTK host, isolated instance (scratch XDG dirs):**

    | case | result |
    |---|---|
    | `widgetctl quit` | file removed, process gone |
    | `kill -TERM` | file removed, process gone, no traceback in the log |
    | file rewritten to name another pid, then `widgetctl quit` | file kept unchanged, process gone |
    | `kill -9` | file stays (allowed); `widgetctl list` / `quit` say "cannot reach WidgetSystem" and exit 1 |
    | start again over the stale file | starts, rewrites the file, `widgetctl list` works, quit removes it |

  - **Solo mode** (scratch HOME, exported clock widget, `run.sh`): `start` / `stop` remove `solo-<id>.json`; `kill -TERM` removes it;
    after `kill -9`, `run.sh list` reports it can't reach the instance and `run.sh start` replaces the stale file. Nothing was
    written outside the scratch HOME.
  - **Tests:** `test_runtime_file.py` 3/3, `test_permissions.py` 10/10, `test_solo.py` 1/1 (`unittest discover tests`: 14 OK).
  - **Small gap (non-blocking):** the SIGTERM handler is installed after `serve()`, so a SIGTERM in that short window kills the
    process with the default action and leaves the file (a crash may leave it).
- **History:**
  - 2026-11-29 · PM · Open · filed from the QA note
  - 2026-11-29 · Dev · In Review · a clean quit (ctl.quit, SIGTERM, headless or GTK) removes the runtime file if it still names this pid; test added
  - 2026-11-30 · QA · Accepted · quit, SIGTERM and solo remove the file; another pid's file kept; stale file after SIGKILL handled by widgetctl and run.sh; tests pass

## WS-33 · v0.1: `run.sh` and `widgetctl start` hide failures; the solo runner can't pick a port
- **Type:** Bug (UX) · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA (fresh-clone install test, 2026-11-30)
- **Observation (fresh clones of CyberTasks and DeskSprite, isolated HOME):**
  - `run.sh` and `widgetctl start` send output to /dev/null and always print "started <id>", also when the
    instance is already running, a dependency is missing, or Python crashes.
  - `run.sh` can't pass `--port`, so a port clash (solo ports are derived from the id, 47810-47999) has no workaround;
    a busy port only says "already running".
  - `./run.sh stop` when nothing runs prints `cannot reach WidgetSystem: <urlopen error [Errno 111] ...>` and exits 1.
  - The bundled `solo/` copies are stale (VERSION 1d12783): `--solo . --port N` still crashes there (WS-30 is fixed
    only in WidgetSystem). Re-export after this ticket.
- **Acceptance:**
  - start writes the log to a file, waits up to ~2 s for the runtime file / an answer, and prints either
    "started <id> on port N" or "failed to start, see <log>" (with the last log lines) and exits non-zero;
  - "already running" names the port and how to stop it; `run.sh --port N` (or `PORT=N ./run.sh`) works;
  - `run.sh stop` / `widgetctl quit` with nothing running says "<id> is not running" (exit 0 or 1, documented);
  - the change is made in `bin/widgetctl` and in the `run.sh` template written by `widgetctl export-solo`, then both
    widget repos are re-exported (main session commits the bundles).
- **Dev notes (2026-11-30):**
  - **Fix:**
    - `widgetctl start` (`start()`, new): if the instance answers, prints "<id> is already running on port N
      (<cmd> stop to stop it)", exit 0. Otherwise it appends a `--- <time> <cmd> start <args>` marker to the
      instance's log, starts it with stderr into that log (stdout dropped: the app writes its lines to the log
      itself), and waits up to 5 s (`START_WAIT`) for the runtime file to name the new pid and answer. Then it prints
      "started <id> on port N (<cmd> stop to stop it)", or "<id> failed to start, see <log>" with the last 6 lines
      this start wrote, exit 1. `--solo DIR` is made absolute and selects the `solo-<id>` instance and its log.
      A normal start answers in about 0.2 s.
    - `widgetctl stop` (new alias) / `quit` (`stop()`): "<id> is not running", **exit 0**, when nothing answers (no
      runtime file or a stale one). Otherwise it calls `ctl.quit`, waits up to 5 s for the pid to exit, and prints
      "stopped <id>". Other commands now say "<id> is not running (<cmd> start)".
    - Helpers: `runtime_file()`, `display_name()`, `default_log()` (solo path checked first, since `setup_solo` always
      sets it), `running()`, `pid_alive()`, `tail()`. `WIDGETCTL_CMD` names the tool in hints (run.sh sets it to `$0`).
    - `run.sh` template (`RUN_SH`): `./run.sh [start] [--port N] [other widgetsystem args]` runs
      `widgetctl start --solo "$PWD" ...`. Any other word goes to widgetctl (`stop`, `log`, `theme`, ...). POSIX sh,
      checked with `dash -n`, run with sh and bash. Only `--port` is supported, not `PORT=N`, because many shells
      export a `PORT` for other tools and it would silently move the widget.
    - `widgetsystem/__main__.py` `main()`: messages go to stderr (so they land in the log that start shows):
      "already running on port N" (`_already_running()` now returns the port), and "cannot listen on port N:
      Address already in use ... Start with --port N to pick another" instead of a traceback. With the window, it
      imports the GTK host and calls `Gtk.init_check()` **before** serving. Before this, a missing python3-gi /
      WebKit2GTK or no display crashed only after the server answered, so start would have said "started".
  - **Tests:** new `tests/test_widgetctl.py` (headless, throw-away HOME/XDG, free ports): start/already
    running/stop/stop again/quit messages and exit codes, the runtime file removed; failure on a port held by
    another socket (exit 1, log path and "cannot listen" shown); `export-solo` into a temp widget, then `run.sh
    --port N --headless`, `run.sh start` (already running), `stop`, `stop` again. All 4 test files pass.
  - **Live, exported runner** (`export-solo` into a scratch copy of CyberTasks, throw-away HOME and runtime dir,
    ports 47848-47857, short GUI runs; the real widget repos untouched):
    ```
    $ ./run.sh --port 47850        -> started cybertasks on port 47850 (./run.sh stop to stop it)
    $ ./run.sh                     -> cybertasks is already running on port 47850 (./run.sh stop to stop it)
    $ ./run.sh stop                -> stopped cybertasks
    $ ./run.sh stop                -> cybertasks is not running            (exit 0)
    $ ./run.sh   (derived port 47848 held by another program; id renamed dev33-1 for this)
    dev33-1 failed to start, see <HOME>/.local/share/widgetsystem-solo/dev33-1/widgetsystem/widgetsystem.log
      dev33-1 cannot listen on port 47848: Address already in use. Another program uses it? Start with --port N to pick another.
    $ env -u DISPLAY -u WAYLAND_DISPLAY ./run.sh --port 47854    (exit 1)
      cybertasks cannot open a display (run it in your desktop session, or use --headless)
    ```
    Also: a missing GTK module ("needs GTK 3 and WebKit2GTK 4.1 for Python ..."), and a syntax error in the
    runner (the traceback's last lines) both exit 1. `bash CyberTasks/run.sh ...` from another folder works, and
    its hints name `CyberTasks/run.sh`.
  - **For the PM:** re-export CyberTasks and DeskSprite (`widgetctl export-solo <dir>`); this also brings WS-30 into
    their bundled runners.
  - **Files:** `bin/widgetctl`, `widgetsystem/__main__.py`, `tests/test_widgetctl.py` (new).
- **History:**
  - 2026-11-30 · Dev · In Review · start waits and reports port or failure with the log; stop/quit idempotent; run.sh --port; GTK/display checked before serving
  - 2026-11-30 · Reviewer + QA · Accepted · see the review/QA note below
- **Review + QA (2026-11-30, frozen snapshot): Accepted.** No blocking findings; follow-ups below are Low.
  - **Code:**
    - `start()` appends a marker, starts the app with stderr in the instance's log and waits for the runtime file to
      name the child's pid and answer. A stale file after SIGKILL (dead port, old pid) can't be mistaken for success,
      and `serve()` writes the runtime file only after the bind, so a busy port leaves none. `--solo DIR` /
      `--solo=DIR` resolve to the `solo-<id>` instance, runtime file and log, and DIR is made absolute (the child runs
      with cwd = runner folder, which is also what finds `solo/widgetsystem`; the old `PYTHONPATH` isn't needed).
      Runtime files are per instance and per `XDG_RUNTIME_DIR`, so another instance's file is never read.
    - `run.sh`: valid POSIX sh (`dash -n`, run with sh and bash), `cd "$(dirname "$0")"` makes it work from any folder,
      `$PWD` and `$@` are quoted (path with a space works), `--port N`, `start --port N`, `stop`, `log`, `list`, `theme`
      pass through correctly.
    - `__main__.py`: GTK import and `Gtk.init_check()` run only without `--headless`, after the already-running check,
      so headless/browser mode never needs gi; the normal windowed start is unchanged (GUI starts below). Messages
      use `sys.exit(str)` (stderr, exit 1).
    - `install.sh` is unaffected: autostart runs `python3 -m widgetsystem` directly (not `widgetctl start`); the new
      pre-check only adds a clear stderr message if there is no display at login.
  - **Tests:** all 4 files in `tests/` pass on the snapshot (permissions 10, runtime_file 3, solo 1, widgetctl 3).
  - **Live** (throw-away HOME/XDG/WIDGETSYSTEM dirs, ports 47848-47866, exports of CyberTasks, DeskSprite and
    DeskSprite in a folder with a space; GUI runs of a few seconds, everything stopped afterwards):
    - `./run.sh` (DeskSprite, derived port 47848): started; again: "already running on port 47848"; with `--port`
      while running: same message; `stop`: "stopped"; `stop` again: "not running", exit 0.
    - `--port N`, `start --port N`, `sh /abs/path with space/run.sh`, `bash rel/run.sh` from another cwd: all start/stop
      and the hints show the path as typed.
    - Failures (exit 1, log path and last log lines on stderr): default port held by another program ("cannot
      listen on port 47848 ... Start with --port N"; `--port` workaround then starts), `env -u DISPLAY -u
      WAYLAND_DISPLAY` and `DISPLAY=:99` ("cannot open a display"), `--bogus` (argparse usage shown). With
      `--headless` and no display it starts fine. No runtime file is left by a failed start.
    - SIGKILL: stale `solo-desksprite.json` stays; `stop` says "not running"; `start` on the same or another port works.
    - Normal instance: `widgetctl start --port N` / second start (already running on N) / `quit` / `quit` again /
      `theme` when stopped ("not running (widgetctl start)", exit 1).
  - **Follow-ups (Low, none blocks the ticket):**
    1. `bin/widgetctl` `call()` still says "cannot reach WidgetSystem: <urlopen error ...>" (exit 1) for every other
       command after a crash left a stale file (`./run.sh list` after SIGKILL); use `display_name()` and
       "is not running". Only `start`/`stop` got the nicer text.
    2. Two simultaneous starts of one instance (`widgetctl start --headless --port A` and `--port B` in parallel):
       both pass the already-running check and both serve; one runtime file wins, the other process is orphaned
       (`stop` can't reach it) and the loser prints "still starting but doesn't answer", exit 1. Check-then-bind race,
       existed before; rare (autostart plus a manual start in the first seconds).
    3. `__main__.py` `main()`: `except OSError` around `serve(app)` also catches a runtime-file write failure
       (e.g. a read-only or foreign-owned `<instance>.json`) and reports it as "cannot listen on port N: Permission
       denied. Another program uses it?". Narrow it to the bind (or print the real path).
    4. `stop()` prints "stopped <id>" even if the pid is still alive after its 5 s wait; `pid_alive(0)` is true for a
       runtime file without `pid`, so that case always waits 5 s.
    5. Cosmetic: hints with a space in the path aren't quoted (`/path with space/run.sh stop`); `./run.sh --help` ends
       with "failed to start ... (nothing in the log)" because argparse help goes to the dropped stdout; the
       "already running" text from `__main__.py` (race path only) says `widgetctl stop` even for run.sh; the log's
       "serving on ...?token=" line can show up in the printed tail on "still starting".

## WS-34 · v0.1: README gaps found by the fresh-clone test
- **Type:** Docs · **Severity:** Medium · **Status:** Accepted · **Reporter:** QA (fresh-clone install test, 2026-11-30)
- **Observation:** "no pip packages" but `python3-gi-cairo` (host_gtk imports cairo) and `git` (Navigator,
  `widgetctl install`) are needed and not listed; no apt line; the default port 47800 and how to stop it aren't
  next to the Run block; CyberTasks/DeskSprite READMEs use `widgetctl` as if on PATH (only after `./install.sh`);
  DeskSprite README had a local path, a relative `../WidgetSystem` link and no clone line (fixed in DeskSprite
  fdeb01b); DeskSprite README says "install from the Navigator" but the registry says "coming soon" (user
  decision 2026-11-30: list it); DeskSprite README has no image.
- **Acceptance:** each README has a copy-pasteable clone + dependency + run + stop block that works on a fresh
  Ubuntu/GNOME; links resolve on GitHub; DeskSprite is installable from the Navigator.
- **QA retest (2026-11-30, fresh clones of all three public repos, isolated HOME/XDG/WIDGETSYSTEM_* dirs, ports 47840-47852):**
  Accepted. Passed: the five apt packages are named in all three READMEs; `bin/widgetctl start --headless --port N`
  prints the port and the stop command, a second start says "already running", `quit` stops it, a second `quit` says
  "not running"; `widgetctl install desksprite` and `install cybertasks` clone from the Navigator registry; `add` works
  on a GUI instance (headless answers "RuntimeError: no shell connected", expected); CyberTasks and DeskSprite
  `./run.sh --port N`, `stop`, a second `stop` (exit 0, "not running"), a busy port ("cannot listen on port N ...",
  exit 1), `./run.sh log` (token shown as `token=***`); tests: WidgetSystem 22 unittest OK, CyberTasks 67 node tests OK;
  every README link and image resolves (relative files exist, GitHub URLs return 200); fresh clones stay clean in `git status`.
  Remaining nits (none block v0.1): (1) the standalone runners' solo/VERSION says "WidgetSystem 70ebce9" while
  WidgetSystem has since changed `host_gtk.py` (opt-in promo studio mode only), so re-export before tagging if an exact
  match is wanted; (2) DeskSprite has no test suite (its README does not claim one; CyberTasks `python3 -m unittest`
  does not apply, it uses `npm test`); (3) `widgetctl add` on a headless instance prints "RuntimeError: no shell
  connected" instead of a plain sentence; (4) `tracker/TICKETS.md` is published in the WidgetSystem and DeskSprite repos
  (no personal data found, but confirm that is intended).

## WS-35 · widgetctl follow-ups from the WS-33 review
- **Type:** Bug (UX) · **Severity:** Low · **Status:** Accepted · **Reporter:** Reviewer (WS-33, 2026-11-30)
- **Items:**
  1. The "still starting" log tail can print the `serving on http://127.0.0.1:N/?token=...` line: keep the token out of
     terminal output (filter or mask it in the printed tail).
  2. `call()` still says "cannot reach WidgetSystem: <urlopen error ...>" after a crash (`./run.sh list` after SIGKILL):
     use `display_name()` and "is not running".
  3. `__main__.py main()`: `except OSError` around `serve(app)` also catches a failed runtime-file write and reports it
     as a busy port (repro: `chmod 400` the runtime file, then `start --headless --port N`).
  4. `stop()` prints "stopped" even if the pid is alive after 5 s; `pid_alive(0)` is true for a runtime file with no pid.
  5. Two parallel starts on different ports both pass the already-running check (pre-existing race; one process
     orphaned).
  6. Cosmetic: hints aren't quoted for paths with spaces; `./run.sh --help` ends with "failed to start (nothing in the
     log)"; the race-path "already running" text names `widgetctl stop` even for `run.sh`.
- **Acceptance:** 1-4 fixed with tests where practical; 5 either fixed (lock file) or documented; 6 tidied.
- **Dev notes (2026-11-30):**
  - **Fix** (all six, no new dependencies):
    1. `tail()` masks `token=...` as `token=***` in the log lines it prints (the log file itself is unchanged).
    2. `call()`: a refused connection (stale runtime file after a crash) now says "<name> is not running (<cmd> start)",
       exit 1, like `info()`. Other failures (timeout, reset) keep "cannot reach <name>: ..." with the real name.
    3. `__main__.py main()`: `except OSError` around `serve()` checks `e.filename`: a bind error has none and keeps
       "cannot listen on port N ..."; a runtime-file write error has the path and now says "<name> cannot write
       <file>: Permission denied".
    4. `pid_alive()` is false for a missing, zero or negative pid (`kill(0, 0)` signalled our own process group).
       `stop()` waits on the pid, or on the instance no longer answering when the file has no pid; if still alive
       after 5 s it exits 1 with "<name> was asked to quit but is still running after 5 s (pid N)" instead of "stopped".
    5. Fixed with a lock: `start()` takes `fcntl.flock(LOCK_EX)` on `<instance>.lock` next to the runtime file
       before the already-running check and holds it until the new instance answers (or fails), so a parallel start
       waits, then prints "already running". Released on exit; the child does not inherit it. Not covered: autostart,
       which runs `python3 -m widgetsystem` directly (the in-process `_already_running()` check stays as backstop).
    6. Hints use `HINT = shlex.quote(CMD)` (`'/path with space/run.sh' stop`); `start --help` / `-h` execs the app
       in the foreground so argparse's usage is printed instead of "failed to start"; the race-path "already running"
       text in `__main__.py` names `$WIDGETCTL_CMD` (run.sh sets it) instead of always `widgetctl`.
  - **Files:** `bin/widgetctl` (`call`, `pid_alive`, `start`, `tail`, `stop`, `HINT`; the `run.sh` template is
    unchanged, so the bundled runners only need a re-export to pick this up), `widgetsystem/__main__.py` (`main`),
    `tests/test_widgetctl.py`.
  - **Tests:** 5 new in `tests/test_widgetctl.py` (8 there, 22 in all, `python3 -m unittest discover tests` passes):
    call after SIGKILL ("WidgetSystem is not running (widgetctl start)", exit 1); `chmod 400` runtime file
    ("cannot write <file>", no "cannot listen"); two parallel starts on different ports (exactly one "started", one
    "already running", one `stop` stops everything, no orphan); `start --help` prints usage and a run.sh in a folder
    with a space hints `'<dir>/run.sh' start`; unit checks of `pid_alive(0/-1/None)` and the token mask in `tail()`.
    The "still alive after 5 s" branch of `stop()` is not tested (needs a process that ignores quit).
  - **Sample output:**
    ```
    $ ./run.sh list            (after kill -9)  -> qa-sp is not running ('/path with space/run.sh' start)
    $ widgetctl start --headless --port N   (runtime file chmod 400) -> WidgetSystem failed to start, see <log>
        WidgetSystem cannot write <XDG_RUNTIME_DIR>/widgetsystem.json: Permission denied
    $ widgetctl start ... & widgetctl start ...   -> started WidgetSystem on port A (widgetctl stop to stop it)
                                                     WidgetSystem is already running on port A (widgetctl stop to stop it)
    $ ... "still starting" tail:  WidgetSystem serving on http://127.0.0.1:N/?token=***
    ```
- **History:**
  - 2026-11-30 · Dev · In Review · items 1-6 fixed (start lock, honest stop, clearer call/write errors, token masked); 5 new tests
  - 2026-11-30 · Reviewer + QA · Accepted · see the review/QA note below
  - 2026-11-30 · PM · Accepted · fixed the review's 2 Low follow-ups before committing: the lock file open no longer
    tracebacks (parent dir created; on OSError start goes on without the lock), and `widgetctl log` masks the token too
    (checked: missing run dir starts, read-only run dir gives "cannot write", `log` shows only `token=***`; 22 tests pass)
- **Review + QA (2026-11-30, frozen snapshot): Accepted.** All six items meet the acceptance; two Low follow-ups below.
  - **Tests:** `python3 -m unittest discover tests` passes (22). Own repros (throw-away HOME/XDG/WIDGETSYSTEM dirs, ports
    47840-47869, headless plus short GUI runs of an exported DeskSprite copy, also in a folder with a space) below.
  - **1 token:** `start` success, "already running", failure, "still starting" and the `cannot write`/`cannot listen`
    errors never print the token (grep `token=` over all outputs: only `token=***`). Patched copy (child pid never
    matches) gave both the "still starting" and "failed to start" tails with the serving line masked; the log file
    itself is unchanged.
  - **2 call after crash:** after SIGKILL `list`, `send`, `add`, `eval`, `theme` say "<name> is not running (<cmd> start)",
    exit 1, for the normal instance and `./run.sh list`; `stop` says "not running", exit 0. A listener that accepts but
    never answers keeps "cannot reach WidgetSystem: timed out".
  - **3 write error vs busy port:** `chmod 400` runtime file, read-only run dir with an existing lock, and a directory in
    place of the file all give "cannot write <file>: <reason>"; a real busy port (held by another socket) still gives
    "cannot listen on port N ... Start with --port N", and leaves no runtime file.
  - **4 stop:** a stand-in server that ignores `ctl.quit` (with pid, and without pid): exit 1 after 5 s with "was asked to
    quit but is still running after 5 s (pid N)". A server that exits on quit, runtime file with no pid / `pid: 0` / real
    pid: "stopped" in about 0.15 s (before: 5 s for the no-pid case). Real instance, normal and with pid removed or
    zeroed in the file: "stopped" in 0.35-0.45 s, no leftover process.
  - **5 lock:** 4 parallel starts on 4 ports: one "started", three "already running on <that port>", one process, one
    `stop` ends it. Busy port first plus two others: the first fails, the second starts, the third says "already
    running". Lock file is `<instance>.lock` next to the runtime file in `XDG_RUNTIME_DIR` (solo and normal instance
    have separate locks and don't block each other). A starter SIGKILLed while it holds the lock (waiting for an
    answer): lock free at once, the child is alive and does not hold it, the next start says "already running" in
    0.14 s; starter killed before the child spawned: the next start works. A direct `python3 -m widgetsystem` while an
    instance runs is still refused (backstop). The empty `.lock` file stays after `stop` (harmless, flock is released
    on exit; no stale-lock problem).
  - **6 cosmetic:** hints quote a path with a space (`'<dir>/ds sp/run.sh' stop`, also in the `__main__.py` race-path text via
    `WIDGETCTL_CMD`); `start --help` and `./run.sh --help` print argparse usage, exit 0.
  - **Regression, WS-33 flow** (normal instance and exported DeskSprite run.sh, GUI and headless): start, start again,
    `--port` while running, `list`, `stop`, `stop` again (exit 0), `--port` start after SIGKILL on another port, busy
    port, no display ("cannot open a display", exit 1), `bash`/`sh` with relative and absolute paths: all as before.
  - **Follow-ups (Low, none blocks the ticket):**
    1. `start()` opens the lock file with no error handling: if `XDG_RUNTIME_DIR` points at a missing directory, is
       read-only with no lock file yet, or the lock file belongs to someone else (the `/tmp` fallback when
       `XDG_RUNTIME_DIR` is unset is shared by all users), `start` ends in a traceback
       (`FileNotFoundError` / `PermissionError` at `open(...lock, "w")`). HEAD started fine with a missing run dir.
       Create the parent (`mkdir(parents=True, exist_ok=True)`) and on `OSError` either continue without the lock or
       exit with a one-line message.
    2. `widgetctl log` / `./run.sh log` still print the log's `serving on ...?token=<live token>` line unmasked (also
       `url`, which is meant to). Not covered by the tail mask; mask it in `log` too (it can't use `tail` directly now)
       or accept it since the log file is the user's own.

## WS-36 · Proposal: safer widget installs from the Navigator (pinned, reviewed versions)
- **Type:** Security / design · **Severity:** Medium (before third-party widgets are listed) · **Status:** Accepted · **Reporter:** PM (user question, 2026-11-30)
- **Today:** `registry/index.json` lists repo URLs; `nav.install` clones the repo's current HEAD and `nav.update`
  fast-forwards to the remote HEAD. A widget's JS runs in the shell page with the full `ctx` (trusted code). So a
  listed widget's owner could push a harmful update and every user who presses Update gets it, unreviewed.
- **Proposal:**
  - The index pins each widget to a **commit SHA** (and a version). Install checks out exactly that commit;
    Update moves only to the SHA in a newer index. A new version = a pull request to WidgetSystem's index, which we
    review (diff since the last pinned SHA). This is the Homebrew / Obsidian community-plugin model.
  - Show "reviewed" vs "your own folder" clearly; widgets added with `widgetctl path add` stay possible, at the
    user's own risk.
  - Keep the existing checks (https GitHub URLs only, no code run at install, explicit `shell`/`network` consent).
- **Later (WS-38):** a real sandbox for third-party widgets.
- **Dev notes (2026-12-01): built; tested against GitHub; In Review.** Built on top of the uncommitted WS-37 tree.
  - **Index:** each entry has `sha` (full 40-char lowercase commit) and `version`. CyberTasks is pinned to
    `41f8ff3…` v0.1.0 (its remote HEAD and tag v0.1.0). DeskSprite is pinned to `3bec818…` v0.1.1 (tag v0.1.1).
    `navigator._clean_entry` keeps `sha` only if it matches `^[0-9a-f]{40}$`.
  - **Entries without a valid sha** stay listed as "unpinned · can't be installed": install and update refuse
    them. I chose that over installing HEAD because HEAD would skip the review, which is the point of this ticket.
    Over hiding the entry because a typo in a PR would then vanish silently. Private (coming soon) entries need
    no sha. The local `registry/index.json` fallback is pinned, so offline installs still work (test).
  - **Install** (`install_commands`): `git init`, `remote add origin <repo>`,
    `fetch --depth 1 --no-tags origin <sha>`, `-c core.hooksPath=/dev/null checkout -q --detach <sha>`. No
    clone, no submodules. HEAD must equal the sha. The same hidden-folder, manifest and permission checks as
    before. The pin goes in `<install>/.git/widgetsystem-pin.json` (`repo`, `sha`, `version`), which is outside the
    working tree, so it never makes the checkout look changed. GitHub serves a fetch by full SHA (checked:
    fresh install 0.66 s).
  - **Update:** "update available" = the index sha ≠ the installed sha (from the pin, or HEAD for installs from
    before pinning). No network, so the old `ls-remote` checks are gone. Update refuses:
    - edited or untracked files (`git status --porcelain`);
    - local commits (HEAD ≠ pin);
    - an origin that isn't the entry's repo (read with `git config remote.origin.url`, since `get-url` applies
      insteadOf);
    - unpinned entries.

    Then it fetches the pinned sha, checks the new `widget.json` (id, undeclared permissions, consent for new
    `shell`/`network`), checks it out detached and rewrites the pin. It never pulls a branch. A pinned sha
    older than the installed one is also a move (to the reviewed version).
  - **Test hook:** `WIDGETSYSTEM_INDEX_URL` (https or file://) replaces the online index, read fresh every time,
    never cached, footer "test index". Documented for authors testing their registry PR. It's also how the e2e
    test below swaps pins.
  - **UI** (`shell/lib/navigator.js`, `shell/navigator.css`):
    - a mono line on the cards and in Source: `✓ reviewed · v0.1.1 · 3bec818`, `your folder · not reviewed`,
      `unpinned · can't be installed`, `installed before pinning · <sha>`, `not in the index · not reviewed`;
    - the "Dev folder" chip is now "Your folder";
    - Install is disabled for unpinned entries; Update only shows for pinned index widgets;
    - "The index now pins v… · …" when an update is available; progress labels say "Fetching…".

    Only render-time code, no timers: 0 paints in 20 s with the panel open and idle.
  - **widgetctl:** `browse` shows `reviewed: v0.1.1 · 3bec818`, `installed: …`, and "your folder, not reviewed"
    or "unpinned, can't install". `install` prints `fetching desksprite v0.1.0 · 4b7a73f (reviewed commit)` and
    `installed … v… · sha`. `update` prints `from -> to (vX)`. `uninstall` is unchanged.
  - **Docs:** `docs/NAVIGATOR.md` (pinned model, publishing = PR bumping sha/version, diff review, testing with
    `WIDGETSYSTEM_INDEX_URL`, review checklist + not allowed, security section, API fields). README: one sentence.
  - **WS-37 files also touched:** `docs/WRITING_WIDGETS.md`, listing section only:
    - the `version` wording: "the release users see; keep it equal to widget.json";
    - "an entry without a sha can't be installed";
    - a new "Test your entry first" bullet.
  - **Verified** (isolated instance, port 47845, all dirs in scratchpad/ws36, `WIDGETSYSTEM_INDEX_URL` = a scratch
    index file):
    - `install qa-unpinned` (no sha) is refused.
    - `install desksprite` at an old pin `4b7a73f` (v0.1.0) fetched from GitHub: HEAD = 4b7a73f, pin written,
      clean status, hooks are samples only.
    - Index pins `840ea8f` (not the remote HEAD `3bec818`): browse says "update available"; `update` gives HEAD
      840ea8f, not HEAD of main.
    - Index = real pin `3bec818`: `update` gives 3bec818; a second `update` says "already up to date".
    - A local edit to `style.css` with a different pin: update refused naming the file; HEAD and the edit
      untouched.
    - `path add` of a scaffolded folder shows "your folder, not reviewed"; update on it is refused.
    - Navigator in Night Cron and Glass (snapshots): reviewed lines, the update chip, "The index now pins …",
      unpinned card with no Install button, test-index footer. Readable in both.
    - Tests: new `tests/test_navigator.py` (12 tests). It covers sha format (10 bad forms), the pinned local
      index, the offline fallback to it, the exact install commands, update detection, unpinned refusal, dirty
      files and local commits refused with nothing fetched or changed, and a changed repo refused. It also has
      offline end-to-end runs with real git against a local upstream (via `url.insteadOf`): install c1, then
      update to the pinned c2 while upstream HEAD is c3; an install from before pinning (on a branch) updates
      to the pin; a missing sha leaves no folder behind. Whole suite: 38 OK.
  - **Notes / open:**
    - DeskSprite's `widget.json` at `3bec818` still says `"version": "0.1.0"` although the commit is tagged v0.1.1.
      The index says 0.1.1. The guide and the checklist ask for them to match: a DeskSprite version bump next
      release.
    - Until this is pushed, the online index on GitHub has no shas, so a running instance with this code shows
      the online entries as unpinned (can't install) until the new index is live. Code and index ship in the
      same push. A cached old index can show this for up to an hour (↻ fixes it).
- **Review + QA (2026-12-03, frozen copy HEAD 959b50e + the WS-36 files; isolated instance, port 47870, data in scratchpad/qa36):**
  - **Review: no High or Medium findings.** Security checks, all by reading `navigator.py` and by running them:
    - **Only the pinned commit can land.** Install: `init`, `remote add`, `fetch --depth 1 --no-tags origin <sha>`, detached checkout,
      then `HEAD == sha` is verified before the manifest check and the move into place. Update: fetch of the pinned sha only,
      `widget.json` read with `git show <sha>:widget.json` before checkout, so a new permission is caught before hot reload;
      checkout detached; no branch is ever pulled or merged. A moved branch or a new push upstream changes nothing.
    - **The client sends only an id.** POSTing extra `sha`/`repo` to `nav.install` and `nav.update` is ignored; `../../x` is "not in the index".
    - **Git safety.** Arguments are lists (no shell); sha is 40 lowercase hex, so it can't be an option; the repo must match
      `https://github.com/<o>/<r>`, so `ext::` and `--upload-pack=` entries are refused (tested, nothing run); hooks off for checkout
      (`core.hooksPath=/dev/null`), the fetched repo's hooks are never copied (only the init templates' samples exist), no
      `.gitmodules` handling, nothing from the repo is executed. Config can't come from the fetched repo.
      Pinning by sha also closes repo-takeover: a new owner of the URL can't produce the pinned commit.
    - **Index sources.** The `WIDGETSYSTEM_INDEX_URL` override is env-only (not from config), never cached, can't fall back to the
      cache or the local copy, shows "test index" in the panel and `WIDGETSYSTEM_INDEX_URL` in `browse`; `repo` rules still apply
      to it, so it can point only at GitHub https repos. The cache holds only a previously fetched index (reviewed shas; it can lag a
      withdrawn pin by up to an hour, as documented). The local fallback is the checkout's own pinned `registry/index.json`.
    - **Update safety.** Refused for edited files, untracked files, local commits (HEAD != pin), an origin that isn't the entry's repo
      (read with `config --get`, not `get-url`), a non-GitHub origin, unpinned entries, dev folders and links; an install from before
      pinning (no pin file, on a branch) moves to the pin. Cleanup: a failed install leaves no `.installing-*` folder (tested with
      a sha the remote doesn't have). The pin lives in `.git/widgetsystem-pin.json`, so it never dirties the tree; parsing needs a
      valid sha or the file is ignored.
  - **Lows (none blocks):**
    1. `SHA_RE`, `REPO_RE` and `ID_RE` use `match` with `$`, which accepts a trailing newline: `sha + "\n"` and `https://github.com/a/b\n`
       pass `_clean_entry` (verified) and the sha is stored with the newline. Harmless (list args; git just fails to find the ref), but use
       `fullmatch`. A test for it is missing.
    2. `WIDGETSYSTEM_INDEX_URL` accepts any scheme `urllib` knows (`http://`, `ftp://`...), docs say https or file://. Restrict to those two.
    3. Update/install run git with the user's global/system config, so a global filter (git-lfs smudge, `diff.external`...) applies to the
       fetched files. A trusted binary, but `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1` in `_git` would close it.
    4. Transition: a cached pre-WS-36 index (no shas) wins over the pinned local copy while the network is down, so every entry shows as
       unpinned until the cache is replaced (tested; ↻ with network fixes it). Same for the first hour after the code ships without the index.
    5. "✓ reviewed" on an installed card comes from the pin file only: it doesn't check that HEAD still equals the pin or that the tree is
       unchanged (update does refuse). A plain copied folder in the widgets folder whose id is in the index shows "installed before pinning".
    6. Malformed index entries (invalid `repo`) still show "✓ reviewed · …" with an enabled Install, and only fail on click. An installed widget
       whose index entry lost its sha shows "installed" in `browse` with no hint that Update is refused.
    7. Glass: the yellow "your folder · not reviewed" line is faint on the white card; readable, but low contrast.
    8. The "Test your entry first" bullet (guide and NAVIGATOR.md) should say to `widgetctl stop` a running instance first, because
       `start` on a running one ignores the new environment.
  - **Docs vs code:** NAVIGATOR.md (pinned model, commands, fields, API table, security list), the guide's listing section and CONTRIBUTING's
    last line match the code (`sha`, `version`, 40-char lowercase, unpinned = can't install, fetch commands, pin location, update refusals,
    "within an hour" and the ↻). The WS-37 coupling points are all met. Only the scheme claim (Low 2) is off.
  - **QA (real GitHub, isolated; every helper is bash and refuses to run outside scratchpad/qa36):**
    - Online index (still unpinned until this is pushed): both entries "unpinned, can't install"; `install desksprite` refused.
    - File:// index with the real pins: `install desksprite` (widgetctl): HEAD `3bec818` = pin, 0 changed files, pin file correct
      (2.7 s wall including the CLI), detached, `origin` = the https URL, no `.gitmodules`. `nav.install` over the panel's HTTP API
      for CyberTasks: HEAD `41f8ff3` = pin, clean, pin written.
    - Older pin (`4b7a73f`, v0.1.0, a tag, not the remote HEAD `3bec818`): "update available" shown, `update` gave HEAD `4b7a73f`
      ("updated 3bec818 -> 4b7a73f (v0.1.0)"), then "installed, no update". Back to the real pin: "update available", `update` gave
      `3bec818`, the next `update` said "already up to date (3bec818)".
    - Refusals: edited `style.css` (file named, HEAD and edit untouched), untracked file, a local commit (HEAD stayed `2419181`),
      changed origin (`evil/DeskSprite`), non-GitHub origin (`file://`); after restoring them the update worked.
    - Pre-pinning install (a plain shallow clone on `main`, no pin file): shown as "installed before pinning: 3bec818", updated to the
      pin (detached `4b7a73f`) and a pin file written; a pre-pinning install already on the pinned commit just gets its pin file written and says up to date.
    - Unpinned entry (uppercase sha) refused and labelled; `qa-bad` (sha the remote lacks) fails with git's message and leaves no temp folder;
      `ext::` and `--upload-pack=` repos refused, `/tmp/pwned` not created. A scaffolded folder added with `path add` shows "your folder,
      not reviewed", update says it is a dev folder, `uninstall` unregisters it.
    - Offline: with the network down and a cache, "cached" source with the stale (unpinned) entries (Low 4); no cache: "local copy", pinned.
    - Panel snapshots, both themes: Night Cron: "✓ reviewed · v0.1.0 · 4b7a73f", "UPDATE AVAILABLE" chip, "unpinned · can't be
      installed" (no Install button), "TEST INDEX (WIDGETSYSTEM_INDEX_URL)" footer; Glass: "Your folder" chip + line, reviewed lines, test-index
      footer. Readable in both (Low 7).
    - **Idle paints with the panel open** (desktop otherwise empty): **0 in 60 s** in Night Cron and **0 in 60 s** in Glass. No timer was added
      (render-time code only).
    - **Tests:** `python3 -m unittest discover -s tests` in the snapshot: 38 OK (9.4 s).
- **History:**
  - 2026-12-01 · Dev · In Review · index pins sha+version (CyberTasks 41f8ff3 v0.1.0, DeskSprite 3bec818 v0.1.1); install fetches exactly that commit (no hooks, no submodules, pin in .git); update = sha comparison, moves only to the pinned sha, refuses edited checkouts; UI and widgetctl show reviewed/your folder; NAVIGATOR.md; 12 tests + live GitHub e2e
  - 2026-12-03 · Review · Ready for QA · no High/Medium; 8 Lows (newline in `$` regexes, index URL schemes, global git config, stale unpinned cache offline, "reviewed" label from pin file only, malformed entries, Glass contrast, test-entry doc)
  - 2026-12-03 · QA · Accepted · live GitHub install and update by pin (older pin, back to the real pin, up to date), exact sha and pin file checked, dirty/untracked/local-commit/origin refusals, pre-pinning install, unpinned refused, offline fallback, both themes, 0 idle paints with the panel open, 38 tests OK

## WS-37 · Proposal: "Write your first widget" guide + `widgetctl new` scaffold + listing rules
- **Type:** Docs / DX · **Severity:** Medium (before inviting widget authors in the post) · **Status:** Accepted · **Reporter:** PM (user question, 2026-11-30)
- **Today:** `docs/WIDGET_API.md` is a full reference, and the README has a short "Writing a widget" section, but
  there's no step-by-step path from zero to a listed widget.
- **Proposal:**
  - `docs/WRITING_WIDGETS.md`: create (`widgetctl new <id>` → widget.json, main.js, style.css, README, run.sh via
    export-solo), run it (`widgetctl path add .`, hot reload, devtools), use the theme tokens and kit classes,
    storage, performance rules (paints cost CPU: no idle loops), permissions, standalone mode, and how to get
    listed (own GitHub repo + a PR to `registry/index.json` that pins a SHA, see WS-36; review checklist).
  - The layout stays one repo per widget (like CyberTasks and DeskSprite): authors own their code, widgets run
    standalone, and the registry is the single reviewed list. Built-ins stay in WidgetSystem/widgets/.
  - A `CONTRIBUTING.md` and a widget template repo.
- **Dev notes (2026-12-01): built; tested; In Review.**
  - **`widgetctl new <id> [dir] [--name "..."]`** (`bin/widgetctl` `new_widget`): copies `templates/starter/` into
    `dir` (default `./<id>`), fills in id, name and year, prints the next steps (`path add`, `add`, `export-solo`).
    - The id is checked with the registry's own `ID_RE` (imported from `widgetsystem/registry.py`). It refuses a
      non-empty folder or a file, and a name with control characters. The name goes into `widget.json` JSON-escaped.
    - Files: `widget.json` (from `widget.json.tmpl`, so the template folder is never picked up as a widget),
      `main.js`, `style.css`, `README.md`, `LICENSE` (MIT, "Your Name"), `.gitignore` (from `gitignore`).
    - The starter is a click counter: `ctx.storage` for the count, a `.ws-big` number, a `.ws-seg` progress bar,
      `.ws-btn` buttons, a frame title, one number setting, a menu item, confetti every N clicks. Theme variables
      only, plus one Night Cron touch. No loop or timer; a comment says why (every paint costs CPU). DOM writes
      only when the value changed.
    - The templates live in the repo, not in `widgetctl`, so they can become the "template repo" later.
      `export-solo` doesn't bundle them; `new` from a solo runner says the template is missing.
  - **Fix found on the way:** `widgetctl path add <relative path>` registered the path relative to the server's
    working directory (the WidgetSystem repo), so the README's `widgetctl path add my-widget` only worked with
    an absolute path. widgetctl now sends an absolute path (`path add` and `path remove`).
  - **Docs:** new `docs/WRITING_WIDGETS.md` (11 sections, zero to listed, with a review checklist and a "not
    allowed" list). New `CONTRIBUTING.md`. README "Writing a widget" is now 3 commands and a link. One line in
    WIDGET_API.md pointing to the guide. The listing section follows WS-36 (`sha` + `version` per entry,
    review of the diff between pinned SHAs).
  - **Verified** on an isolated instance (port 47843, all XDG/WIDGETSYSTEM dirs in the scratchpad):
    - `new hello-starter` in the scratchpad, then `path add hello-starter` (relative) and `add`: it renders in
      Night Cron and Glass (snapshots checked); 13 clicks → "13", 3 of 10 segments lit. With `{"goal":4}`:
      4 segments, and confetti fires.
    - Hot reload (edit `main.js`): remounted (new shadow root), count kept (3 → 3).
    - Idle paints (`WIDGETSYSTEM_PERF_FRAMES`, only the starter on the desktop): **0** in 30 s, 3 times (Glass x2,
      Night Cron). One click = 1 paint. One earlier 30 s Glass window, right after a theme switch with the
      widget mounted, counted 30 paints; it didn't repeat in the next 4 windows (with and without the widget),
      so it was most likely the theme switch settling or the real mouse over the layer.
    - `export-solo` on a copy, then `./run.sh --port 47844` with a scratch HOME: started, 1 instance, a click
      counts, `./run.sh stop` stops it.
    - Tests: 4 new in `tests/test_widgetctl.py` (files and loader check with `registry.load_manifest`,
      placeholders filled in, no loop APIs in `main.js`; default dir and name; bad ids, non-empty folder, file,
      multi-line name; relative `path add`). Whole suite `python3 -m unittest discover -s tests`: 26 OK (the
      unclosed-socket ResourceWarning is there on HEAD too).
  - **Open:**
    - `docs/NAVIGATOR.md` "Publishing a widget" still describes today's unpinned flow (users get the default
      branch). WS-36 should update it and the Navigator. Until then the guide describes the pinned process
      before the code enforces it.
    - Not done: a separate template repo on GitHub (needs the user's account).
- **Review + QA (2026-12-01, on a frozen copy of the WS-37 tree; isolated instance, port 47870, solo on 47871, scratch HOME):**
  - **Review: no High or Medium findings. Lows (none blocks):**
    1. `widgetctl new` accepts an id with a trailing newline (`ID_RE` ends in `$`, which matches before a final `\n`;
       the registry loader accepts it too). Use `fullmatch` in `new` (and ideally in `ID_RE`'s users).
    2. The name check (`ord(c) < 32`) lets U+2028/U+2029 through. The name goes into the `//` header comment of
       `main.js`, and JavaScript treats U+2028 as a line end: `--name $'a\u2028b'` gives a `main.js` that fails with a
       SyntaxError (`node --check` confirmed). Refuse all of `str.splitlines()`'s line breaks, or leave the name out
       of the comment.
    3. An id equal to a built-in (`clock`, `sysmon`, `pet`, `fsck`) is accepted, but the scanner lets built-ins win ("first
       path wins"), so the new widget silently never shows up. Refuse built-in ids in `new` or say so in the guide.
    4. Paint-cost wording in the guide (section 7) and the `main.js` header comment: "each paint costs about 1 % of a core"
       is per paint **per second** (PERFORMANCE.md: about 0.9 % of a core per paint/s). "60 times a second costs about
       45 %" is right only with the 50 paints/s rate limit, and WIDGET_API.md says "about 25 %" for one 60 fps animation.
       Say "each paint per second", and use one figure.
    5. Guide section 2: "Edit any file and save: ... remounts". The watcher ignores `.md`/`.txt`/`.log` files and the `docs`,
       `tracker`, `test(s)`, `solo` folders (confirmed: editing README.md does not remount).
    6. `main.js` comment "for window-wide events use ctx.on()": `ctx.on` is for ctx events (`settings`, `resize`, `key`,
       `pointer`...), not DOM events on `window`. Reword.
    7. `path remove <relative>` now resolves against the caller's folder, like `add`. An entry that an older widgetctl
       registered as a wrong path (repo folder + the relative name) can no longer be removed by that relative name from
       elsewhere; use the absolute path or the Navigator. Harmless; absolute paths and `~` behave as before.
    8. `export-solo` prints "exported runner  to ..." (empty revision) when the checkout isn't a git repo.
  - **Review: checked and fine.** `new`: id validation (`ID_RE`, usage errors, `a_b`, `-x`, empty), refuses a non-empty
    folder and a file, accepts an empty folder, a name with quotes/backslashes/non-ASCII is JSON-escaped correctly in
    `widget.json` (round-trips), files are 0664 under the umask (no exec bits), output shows copy-paste steps with
    `shlex` quoting. `path add` fix is right: the server resolves paths against its own cwd (the repo), so sending
    an absolute path is the only correct form; absolute paths and duplicates (`./x`, absolute, `../work/x`) all
    collapse to one entry. The starter uses `ctx` exactly as WIDGET_API.md documents (storage, settings event,
    menu.add, particles.burst), has no loop or timer, writes the DOM only on change, and uses theme variables plus
    one Night Cron touch; 48 lines of JS, readable. `templates/starter` is not scanned as a widget (no
    `widget.json` in it; scanning the repo root finds only `widgets/*`). Anchors in the guide and README resolve;
    every command, ctx member, variable, kit class, menu label, file name and path in the three docs exists; no
    home or scratchpad paths, no personal data (LICENSE "Your Name", index example author "you"), no secrets.
  - **WS-36 coupling (expected, not a defect):** guide section 11 says the Navigator installs the pinned `sha` and Update
    moves only to a newer index entry. Today `_clean_entry` silently drops `sha`/`version`, `nav.install` clones the
    default branch, and NAVIGATOR.md "Publishing a widget" still says users get the default branch. If WS-36 names the
    fields differently (`commit`, `rev`...), or doesn't require `version`, or keeps unpinned entries for some widgets,
    update the section 11 example JSON and bullets, the checklist ("installs from the pinned commit") and CONTRIBUTING's
    last line ("pins a commit") in the same ticket. Don't publish the guide link in the post before WS-36 lands.
  - **QA, following the guide literally (scratch dir):** `new my-widget` (from the guide's commands), `path add my-widget`
    (RELATIVE, from the folder that contains it) registered the absolute path; `add` worked; `path remove` + `path add`
    with `my-widget`, `./my-widget`, absolute and `../work/my-widget`: one entry. Click via `eval` per the guide's
    `[data-id=<id>] .ws-content` recipe: 13 clicks, "13", 3 of 10 segments; confetti at 10. One click = **1 paint**.
    Hot reload (edit `main.js`): new shadow root, count kept (14 to 14), "[reload] my-widget" in the log. Settings
    dialog (menu: Reset counter, Settings..., Reload widget, Remove all present): goal 4 gives 4 segments, 14 % 4 = 2 lit,
    no remount; the count and the goal survived `widgetctl stop` + `start`. Storage file `i-<id>.json` holds `{"count": 14}`.
    `url`, `send`, `snapshot`, `eval`, `log -n` behave as described; `devtools` not run (opens a window). The perf recipe's
    `WIDGETSYSTEM_PERF_FRAMES=... widgetctl start` works (env reaches the background host).
  - **Screenshots** (`widgetctl snapshot`, both themes, 1854x1048 layer): Night Cron: red header "MY WIDGET", glowing mono
    number, cyan segments, cyan primary button + outlined Reset, cut corners: right. Glass: frosted card over the wallpaper,
    dark readable text, blue segments and primary button, rounded: right. No clipping or overflow.
  - **export-solo + run.sh** (scratch HOME, port 47871): `new solo-w`, `export-solo solo-w`, `./run.sh --port 47871`
    started; click x3 counts 3; `./run.sh theme glass` OK; stop, start again: still 3 (data in the scratch HOME's
    `.local/share/widgetsystem-solo/solo-w/`); `./run.sh stop` stops it, a second stop says "not running", rc 0. `new` run from
    the bundled `solo/bin/widgetctl` says the template is missing (as the dev notes say).
  - **Idle paints** (`WIDGETSYSTEM_PERF_FRAMES`, only the starter on the desktop, no mouse over the layer by me):
    Night Cron: 0 paints in 3x30 s right after a switch (settled 12 s), then **0 in 480 s**. Glass: 0 in the first two 30 s
    windows after a switch, then a **28-paint burst** (within one 2 s sample) in the third (about 100 s after the switch);
    in the next 600 s Glass run **19 paints** in two bursts (3 at 85 s, 16 at 247 s); a further 600 s Glass run with a DOM
    mutation/pointer/animation logger and a gsettings poll: **0**. So not tied to the theme switch itself (the bursts came
    1.5 to 4 minutes later), only seen in Glass (0 in 8 min of Night Cron), 3 bursts of 3, 16 and 28 paints in about 20 min of
    Glass, none in the last 10 min. Not caused by wallpaper or colour-scheme changes (gsettings and the wallpaper file's
    mtime did not change), not by widget code (no timers, no DOM writes; the logger saw no mutations while the second
    Glass run was clean). The user's real mouse over the layer, or something
    on the desktop, is the most likely source; the logger was only installed for the last (clean) run, so it is not
    proven. Not a WS-37 defect; if it matters, a longer Glass run with the logger on and a pointer trace would settle it.
  - **Tests:** `python3 -m unittest discover -s tests` in the snapshot: 26 OK (5.8 s; the unclosed-socket ResourceWarning
    is the known one).
- **History:**
  - 2026-12-01 · Dev · In Review · `widgetctl new` + templates/starter, WRITING_WIDGETS.md, CONTRIBUTING.md, README section; relative `path add` fixed; 4 tests
  - 2026-12-01 · Review · Ready for QA · no High/Medium; 8 Lows (id trailing newline, U+2028 in --name, built-in ids shadow, paint-cost wording, hot-reload "any file", ctx.on comment, path remove legacy, empty rev)
  - 2026-12-01 · QA · Accepted · guide followed literally: new, relative path add, add, hot reload (count kept), settings, storage across restart, both themes, export-solo + run.sh; 26 tests OK; idle 0 paints in Night Cron (480 s), Glass shows rare 3 to 28-paint bursts (not reproduced on demand, not theme-switch or widget related); docs describe WS-36 pins before the code enforces them (WS-36 to update the guide, NAVIGATOR.md, CONTRIBUTING)

## WS-38 · Idea (future): sandbox third-party widgets
- **Type:** Security · **Severity:** — · **Status:** Open (idea) · **Reporter:** PM (2026-11-30)
- **Idea:** run non-built-in widgets in a sandboxed iframe (no same-origin access, a CSP without network unless the
  `network` permission is granted) with `ctx` as a postMessage bridge, so a widget can only do what its declared
  permissions allow. Big change to the runtime (overlays, bubbles, layers cross the frame); do it before opening
  the registry to many authors.

## WS-39 · Creatures can act on each other: actor pokes
- **Type:** Feature (API) · **Severity:** Medium · **Status:** Accepted · **Reporter:** PM (user request, 2026-12-01; for DS-22, DS-23)
- **Today:** `ctx.desktop.actors()` lists other widgets' creatures read-only. Nothing lets one creature affect
  another, so Orange can't freeze fsck or pet Mochi.
- **Plan:** `ctx.desktop.poke(actorId, {kind, ...data})` → `{ok}` or `{rejected}`; the owner widget gets an
  `actor-poke` event `{actor, from, kind, data}` and decides what to do (it may ignore it). Kinds to start with:
  `freeze` (`{ms}`, capped), `pet`, `greet`, `tease`, `tag`. Host rate limit per pair, only actors on screen, no
  pokes while hidden. Document in WIDGET_API.md (API v2.1).
- **Acceptance:** unit/QA test: a poke reaches only the target's widget, rate limits hold, unknown kinds are
  delivered (widgets may extend them) but `freeze` longer than the cap is clamped.
- **Design (Dev, 2026-12-01; covers WS-39, WS-40, DS-22, DS-23):**
  - **API.** `ctx.desktop.poke(actorId, {kind, ...data})` → `{ok: true, kind, data}` (data as delivered, e.g. the
    clamped `ms`) or `{rejected: 'unknown' | 'self' | 'kind' | 'hidden' | 'offscreen' | 'rate' | 'too-big'}`. Only the
    widget that owns the actor gets `actor-poke` `{actor, kind, data, from: {id, widget, actor}}` (`from.actor`: the
    poker's first actor, `{id, name, role, kind, layer, rect}` or null, so the target can face it). `kind` matches
    `[a-z][a-z0-9-]{0,23}`; known kinds `freeze`, `pet`, `greet`, `tease`, `tag`, unknown ones are delivered as is.
    Data is JSON, ≤ 1 KB. The rules live in a pure module (`shell/lib/pokes.js`) so they are unit-tested with node.
  - **Host caps.** Per pair (poking instance → target actor): ≥ 2 s apart and ≤ 6 per minute. `freeze.ms` is clamped
    to 300–8000 (default 3000), and a target can't be frozen again until 20 s after its last freeze ends (so at most
    ~30 % of the time). No pokes while widgets are hidden; the target must be on screen (rect inside the window, not a
    back-layer actor covered by a sheet unless it shows through a tear); no self-pokes.
  - **fsck (WS-40).** Repair start = max(`repairDelay`, sample): 20 % 0–4 s, 55 % 10–20 s, 25 % 20–50 s, hard cap 55 s
    after the tear opened (repair ≈ travel 2–6 s + work 3.5 s, waits and defences ≤ 20 s more, so it ends well inside
    the 90 s TTL). Travel: roll on the same surface under ~240 px; a desk-lamp hop (anticipation crouch, stretch on
    take-off, lean along the arc, squash on landing, overshoot, settle; arms trail) for gaps up to ~420 px across and
    ~260 px up; a spring hop (a coil pops out under the wheel, 1–3 bouncing arcs, retracts on landing) beyond that.
    With a sheet open it enters the front layer from the nearer screen edge and hops up to the hole. The CRT reboot
    stays for 8 % of trips, and as the fallback (hidden, carried, > 760 px up). `actor-poke freeze`: iced look, `T`
    STAT, shiver bursts and log lines; jobs pause (waits stretch, the claim is renewed), thaws, grumbles, resumes; a
    click cracks the ice early. pet/greet/tease/tag get a line and a face, rate limited by its talk limiter.
  - **Mochi (DS-23, WS side).** `actor-poke`: pet → hearts, squash, "purr"; greet → hop + reply, sometimes a greet
    back; tag → hops away, then tags back once; tease → turns away; freeze → 1.5 s shiver; `gift` → nom. On its
    existing 4 s timer, when Orange is awake within ~220 px on its layer: at most once per 3 min, 25 % per tick, it
    greets or tags him (walks to 50 px beside him, never onto him).
  - **DeskSprite (DS-22/DS-23).** Orange's hitbox registers as actor `{role: 'creature', name, kind: 'stickman'}`; its
    `state` (the act, or `sleep`/`fight`) is updated from his existing 1 s timer. After tearing in he chains a *hole
    show* (15–50 s of beats: sit and dangle, wave, peek, 20 % nap). When fsck claims his tear and arrives, he defends
    on 45 % of repairs: freeze 50 % (wind-up, frost beam, `freeze` 4–6 s), shoo 25 % (`tease {defence:'shoo'}`, fsck
    backs off 2–3 s), argue 25 % (stands in the hole, a two-line exchange); never two defended repairs in a row, never
    the same defence twice in a row, none when the tear is older than 55 s or urgent. Moments: a social act (greet,
    pet, tag/chase, cookie gift to Mochi; wave at or tease fsck) at weight 3 with a shared 2 min cooldown, only when
    the other creature is awake, on his layer and within 600 px; incoming pokes get a reply (wave back, tag back,
    taunt, a short ice stun). fsck scans him on ≤ 35 % of patrols ("PID orange: suspicious").
  - **Paint budget.** No new timers or loops. Pokes are events. fsck's hops run on its existing 30 fps loop that only
    runs while it moves (a hop ≈ 1 s of frames, shorter than the roll it replaces); the freeze shiver paints in 8 fps
    bursts only while frozen. Mochi reuses its move loop; Orange's actor state is a plain object write (no DOM); his
    show, defences and moments are acts in his existing chill loop (sitting still skips frames as today).
- **Dev notes (2026-12-01): built as designed; In Review.**
  - **Changed:**
    - `shell/lib/pokes.js` (new, 66 lines): the rules, pure (no DOM): kind check, JSON ≤ 1 KB, self/unknown/hidden/
      offscreen rejections, per-pair limit (2 s gap, 6/min), freeze clamp 300–8000 ms (default 3000) and the 20 s
      re-freeze cooldown per target. Constants exported as `POKE`, `KNOWN_KINDS`.
    - `shell/runtime.js:9` import; `:724` `ctx.desktop.poke(actorId, spec)`; `:774` `actorInfo()` (factored out of
      `actorsList()`, same output); `:790` the host side: `find` (mounted instances' connected actors), `hidden`
      (`S.hidden`), `visible` (rect inside the window; a back-layer actor under an open sheet only when its centre is
      inside a tear polygon), `deliver` (`owner.emit('actor-poke', …)`, only to the owner), `fromActor` (the poker's
      first actor).
    - `docs/WIDGET_API.md`: version line `v2.1`, the section title, a table row and an "Actor pokes (v2.1)" paragraph
      in the actors section. Nothing else in the file touched (the WS-37 line at the top is untouched).
    - `tests/test_pokes.py` (new): 7 tests. The module is run in node with a fake clock (copied to a temp dir as
      `.mjs`; skipped without node): routing (one delivery, to the owner only, payload incl. `from.actor`), unknown
      kinds delivered, every rejection (`unknown`, `self`, `kind`×3, `too-big` incl. a cyclic object, `offscreen`,
      `hidden`, 0 deliveries), the pair rate limit sequence (gap, other target, other poker, 6/min, recovery after a
      minute), the freeze clamp (60000→8000, 10→300, missing/NaN→3000) and the cooldown (rejected while frozen and
      19 s after the thaw, accepted at 20 s), the documented constants, and the runtime wiring.
  - **Verified:** `python3 -m unittest discover -s tests`: 45 tests OK (38 before + 7). Live, isolated instance
    (port 47841, Mochi, fsck, DeskSprite, CyberTasks): a DeskSprite `greet` to fsck reached only fsck (`from.actor`
    null: Orange registers with DS-23); a second poke 0 s later → `rate`; `high-five` to Mochi delivered as is;
    Mochi's `freeze {ms: 99999}` to fsck → delivered with `ms: 8000`, `from.actor` = Mochi; Mochi poking itself →
    `self`; Mochi with CyberTasks expanded → `offscreen`; widgets hidden → `hidden`; shown again → ok.
  - **Perf:** no timer, loop or DOM write added; a poke costs one `getBoundingClientRect` per call (only when a
    widget pokes). Idle and scene A/B are in the WS-40 / DS-22 / DS-23 notes (measured with the whole batch).
- **Review + QA (2026-12-03, frozen copy HEAD 959b50e + the WS-39 files; isolated instance, port 47871, data in scratchpad/qa39):**
  - **Review: no High or Medium findings.**
    - **Routing is right.** `deliver` emits `actor-poke` on the owner instance only; `from` is built by the host (`id`, manifest
      `widget`, first actor), is not forgeable by the poker, and doesn't leak the instance object (`inst` absent: verified live).
      `Instance.emit` wraps each handler in try/catch, so a hostile payload can't throw into the poker.
    - **Rules read and probed in node.** Kind regex (24 chars ok, 25 refused, uppercase/empty/leading digit refused), data from
      `JSON.parse(JSON.stringify(rest))` (cycles and BigInt become `too-big`), `__proto__` in data stays an own property (no
      global pollution), pair limit counted only on success (a refused poke consumes no slot), freeze cooldown checked before
      anything is recorded, `hidden` first, `unknown` before `kind`.
    - **Per-pair state is bounded.** Keys exist only for real targets; `prune` runs at 256 pairs and drops idle ones: 2,000 distinct
      targets in one minute = 6 MB, 20,000 = 19 MB, and 10 minutes later one poke clears them. (CPU: see Low 5.)
    - **Abuse in the trusted-widget model.** A poke is a message: the target decides what it means, so a hostile widget can't
      freeze or move anything that doesn't implement it. Spam is capped per (poker instance, target actor) at 6 per minute, and
      freezes per target at one per (ms + 20 s), across all pokers. Every installed widget already has full page access, so
      this adds no new power; the real risk is a target trusting `data` (Low 1 and 3).
  - **Lows (none blocks):**
    1. `data` is not forced to be a plain object: a spec with a `toJSON` can make it `null`, an array or a string (verified).
       With `kind: 'freeze'` and a string, `data.ms = ...` throws a TypeError out of `poke` (into the poker only); with `null`
       the target's handler gets `data: null` and probably throws in its own handler (caught and logged by `emit`). Reject
       anything that isn't a plain object after the parse. Numbers like `ms: false` or `[5]` coerce to 300 instead of the default.
    2. "At most 1 KB" is `JSON.stringify(...).length` in UTF-16 units, not bytes: 1,024 ASCII chars pass, 1,025 fail, but 400 emoji
       (about 1.6 KB in UTF-8) pass. Say "1024 characters of JSON" or measure bytes.
    3. The docs don't tell target authors that `data` and `kind` come from any widget. Add one line: treat them as untrusted
       (no `innerHTML`, copy known fields with a spread rather than `Object.assign({}, data)`, because an own `__proto__` key
       survives the JSON round trip).
    4. WIDGET_API.md: `actor-poke` is described only in the new paragraph, not in the "Events" table; and `'self'` is described as
       "your own actor", but the code compares instances, so a sibling instance of the same widget can poke (probably what you
       want; say so).
    5. `prune` scans every entry on each accepted poke once 256 pairs are live, so thousands of live pairs make pokes slow
       (20,000 distinct targets in one minute: 4 s in total). Only a widget with thousands of actors gets there; run the prune at
       most every few seconds if you care. `frozenUntil` is pruned only when the pairs map is.
  - **Docs vs code:** the constants, kinds, clamp, cooldown, rejection reasons and the `from.actor` shape in WIDGET_API.md match
    `pokes.js` and `runtime.js` (all `rejected` values seen live). Only Lows 2 to 4.
  - **QA** (three instances of a scaffolded test widget, `widgetctl new`, each with one actor; the widget records every
    `actor-poke` and exposes its `ctx` on `window` for `widgetctl eval`):
    - **Routing:** A pokes B's actor: B got 1 event (payload `actor`, `kind`, `data`, `from.id/widget`, `from.actor.id`), C and A got 0.
    - **Pair limits:** 2.1 s pokes A to B: 6 accepted in 12 s, then every one refused (`rate`) from 14 s to 58 s, accepted again at 60 s;
      two pokes 0 s apart: second `rate`; another target or another poker at once: ok.
    - **Kinds:** `Freeze!`, empty, `1abc`, 25 characters, null/missing/string spec: `kind`; `high-five` delivered as is.
    - **Self/unknown:** `self` for the poker's own actor, `unknown` for a bad id.
    - **Freeze:** `ms: 99999` gave 8000 in the result; a second poker 0.2 s later: `rate`; 26.3 s later (cooldown ends at 28 s): `rate`;
      29.5 s: ok and `ms: 10` gave 300; 20.8 s later: ok (default 3000 with no `ms`); `'2500'` gave 2500; `null` gave 3000. A refused freeze
      consumed no pair slot (a `pet` right after it went through).
    - **Visibility:** target moved fully left, right, below, `display:none`, or with its right edge at x=0: `offscreen`; half inside the
      window: ok; restored: ok. `widgetctl toggle` (hidden): `hidden` (even for self and unknown ids); shown again: ok.
    - **Sheet:** with a widget expanded (back-layer actors covered): `offscreen` for the other actor and for the sheet widget's own;
      the target moved to the front layer: ok; back again: `offscreen`; with a tear polygon over the target: ok (it shows through the hole);
      an actor outside the hole: `offscreen`; collapsed: ok.
    - **Paints:** idle with three widgets and three actors and no pokes: **0 in 60 s** in Night Cron and **0 in 60 s** in Glass.
      200 pokes in one tick (2 accepted, 198 refused): **0 paints**.
    - **Tests:** `python3 -m unittest discover -s tests` in the snapshot: 33 OK (the 7 poke tests run with node).
- **History:**
  - 2026-12-01 · PM · Open · filed for DS-22/DS-23
  - 2026-12-01 · Dev · In Review · `ctx.desktop.poke` + `actor-poke`, rules in `shell/lib/pokes.js`, docs v2.1, 7 unit tests
  - 2026-12-03 · Review · Ready for QA · no High/Medium; 5 Lows (data not forced to a plain object, 1 KB counted in characters, untrusted-data note missing in docs, events table and 'self' wording, prune cost at thousands of pairs)
  - 2026-12-03 · QA · Accepted · routing to the owner only, every rule verified live (kind, 1 KB, 2 s gap and 6/min, freeze clamp and 20 s cooldown, hidden, offscreen, sheet-covered with and without a tear, self); 0 idle paints in both themes and 0 for 200 pokes; 33 tests OK
  - 2026-12-03 · PM · Accepted · before commit fixed review Lows: `data` must be a plain object (`rejected: 'data'`), the 1 KB limit counts UTF-8 bytes, docs: `actor-poke` in the Events table + untrusted-data note; tests extended (prune cost left as Low)

## WS-40 · fsck: varied repair timing, walks and spring-jumps to the job, can be frozen
- **Type:** Feature · **Severity:** Medium · **Status:** Accepted · **Reporter:** user (via PM, 2026-12-01)
- **Today:** fsck waits the repair delay (default 8 s), claims the tear at once, and "reboots" next to it (CRT off,
  teleport, CRT on) whenever the target isn't on its own surface within 600 px.
- **Plan:**
  - **Not always immediately:** the start of a repair varies (sometimes right away, often 10–20 s, sometimes up to
    ~1 min), staying well inside the 90 s TTL; the `repairDelay` setting becomes the minimum.
  - **Travel with style:** mostly walk/roll and **jump** between surfaces: a squash-and-stretch hop with
    anticipation and follow-through (desk-lamp style), and on longer gaps a **spring hop** (it pops a spring under
    its wheel and bounces in arcs). The reboot-teleport stays as a rare move or a fallback (unreachable spots,
    hidden layer).
  - **Can be frozen** (WS-39 `freeze` poke): iced look, `T` STAT, shivering log lines, the claim isn't released
    while frozen; thaws, grumbles, resumes. Also reacts to other pokes (Mochi/Orange, DS-23).
  - Paint budget: frames only while moving (as today), no new idle loops.
- **Acceptance:** over 10 tears, fsck reaches the hole by walking/jumping in at least 7; the start time varies;
  freeze shows, holds, thaws and the repair completes; perf while travelling within noise of today's roll.
- **Dev notes (2026-12-03): built as designed (WS-39 Design), the pause's open items closed; In Review.**
  - **Changed** (only `widgets/fsck`; commit with WS-40 alone, DS-22/DS-23 blocks in `main.js` come later and are marked):
    - `main.js:70-196` position and move scripts: `me.lift` (spring height), `pose` (squash/stretch and lean as a CSS
      transform on the canvas, written only on change), `play()`/`runScript()` timed phases on the existing 30 fps
      loop (only while moving). `:201` `lampHop` (a glance 35 %, crouch leaning back, stretch and lean on take-off, a
      slight stretch falling, squash on landing, overshoot, settle; arms trail; dust). `:223` `springHop` (the coil pops
      with an overshoot, 1–3 arcs off surfaces on the way, a small boing before a tall rise, compress, retract).
      `:303` `enterFront` / `:313` `exitFront` (a sheet open: in from the nearer screen edge, out the same way).
    - `:332` `go()` planner: roll < 240 px on one surface (or 40 % < 520 px), hop chains along a surface, a lamp hop up
      to 420 px across and 260 px up, beyond that a spring. **New since the pause:** the long leg up (the floor to a
      hole) is not always one spring: 55 % of the time (`:377` `launchSpot`) it first rolls (< 200 px, or half the
      time < 340 px) or hops along its surface to a launch spot (140–300 px short for a lamp hop, 20–110 px under the
      target for a spring), sizes the jump up 60 % of the time (`:387` `sizeUp`: looks up, leans back, a knee bounce,
      now and then a line like "Δy = 380 px. Fine."), then a lamp hop or a straight-up boing… BOING. Trips log as
      `approach-hop` / `approach-spring`. The CRT reboot stays for 8 % of far trips and as the fallback (hidden,
      behind a sheet, y < H+30, > 760 px up); `:340` going home from in front of a sheet by reboot now switches off
      visibly first (it used to vanish without the CRT effect).
    - **New since the pause, PM decision:** a session that is already running skips a tear that isn't due yet.
      `:499` `notDue` / `dueTear` (the due time `repairWait` gave it; a drop onto it or a sev-3 update, `:862`, makes it
      due at once), used by `pickTicket` (`:501`), and the patrol stops between widgets when a tear is due (`:709`).
      The varied wait (`:879` `repairWait`: max(`repairDelay`, 20 % 0–4 s / 55 % 10–20 s / 25 % 20–50 s), cap 55 s
      after the tear opened) is kept; `:870` `resumeDue` starts the next session at the due time.
    - `:597` `repairTear`: claims, travels, waits beside a busy hole (renewing the claim), repairs.
    - `:914` `freeze` / `:944` `thaw` / `:966` `onPoke` (WS-39 `actor-poke`): iced look, STAT `T`, shiver bursts
      (8 fps × 0.5 s every ~1.4 s), log lines; waits stretch while frozen, the claim is renewed; a click cracks the ice;
      frozen mid-hop freezes on landing. pet/greet/tease/tag: a face and a rate-limited line. `:989` `el.fsckDebug`
      (test hook: trips, waits, frozen, job, me; read-only, no cost).
    - `src/sprite.js` ice drawing and the `cold` face; `style.css` the spring; `src/lines.js` the WS-40 groups
      (`reboot`, `spring`, `sizeUp`, `frozen`, `shiver`, `thaw`, `iceClick`, `pet`, `greet`, `tease`, `tag`).
  - **Verified** (isolated studio instance 1280×720, port 47841; Orange paused so only filed tears count):
    - **10-tear run** (one tear at a time at random spots on the expanded Daily Jobs; times from the ticket events,
      open → claim / first patch / closed): t2 14.1 s wait, 15.6/19.9/21.5 s, enter+hop · t3 15.5/19.6/21.2, enter+hop
      · t4 20.9/28.7/30.3, enter+approach-spring · t5 19.7/24.6/26.2, enter+spring · t6 9.5/13.9/15.5, enter+hop · t7
      9.5/16.7/18.3, enter+approach-spring (hops) · t8 15.5/24.9/26.5, enter+spring, **frozen** by a Mochi `freeze`
      4500 ms poke at 19.3 s: iced 19.3–23.9 s, claim held, repair finished · t9 41.0/46.3/47.9, enter+spring · t10
      17.6/20.1/21.8, reboot · t11 12.4/16.7/18.3, enter+hop. **9 of 10 walked/jumped in** (1 reboot), claims 9.5–41 s
      after opening, all resolved by fsck, the longest 47.9 s (TTL 90 s). Six more tears while recording clips:
      enter+hop, spring, spring, approach-spring/roll, and the skip test below.
    - **Skip test:** tear A claimed, then tear B filed (due 16.2 s): A repaired at 16.3 s, the session went home
      instead of taking B, B claimed at 17.7 s (≥ its due time) and repaired at 24.3 s.
    - Visuals checked frame by frame: lamp hop (crouch, stretch, arc, squash, pad), approach (stops under the hole,
      leans back, spring pops, small boing, BOING up). A 400 px approach roll looked dull (≈6 s), hence the roll limit.
    - `python3 -m unittest discover -s tests`: 45 OK. `node --check` (as `.mjs`): `main.js`, `src/lines.js`,
      `src/sprite.js` OK.
  - **Perf A/B** (live tree vs a `git archive HEAD` copy at 59f693d incl. DeskSprite HEAD; normal full-screen layer,
    1854×1048; Daily Jobs, clock, DeskSprite, Mochi, fsck; hour pinned 14:00; Orange held asleep (dormant), Mochi asleep;
    2 rounds in ABBA order, 3 × 20 s windows per instance; web process CPU from `/proc` (pidstat agrees within
    0.1 points), host paints from `WIDGETSYSTEM_PERF_FRAMES`, callbacks from `?perf`; mean ± 95 % CI, n = 6):
    - **Idle, everyone asleep:** web 2.58 ± 0.33 % (live) vs 3.41 ± 1.15 % (HEAD; one window at 6.2 %, the rest
      2.4–3.5 %); host python 1.97 ± 0.21 vs 2.40 ± 0.44 %; host paints 1.76 ± 0.30 vs 2.30 ± 0.77 /s; page frames
      0 vs 0. Callbacks per second identical: fsck 0.34 vs 0.35 `every` (its 3 s timer), 0 raf, 0 paints; Mochi
      4.45/4.46, DeskSprite 7.6/7.6, clock 1/1. **Within noise, 0 new idle loops.**
    - **fsck travel** (a patrol, "Run fsck now", started before each window): web 11.0 ± 1.1 % vs 6.6 ± 1.7 %; host
      8.2 ± 0.7 vs 6.0 ± 1.0 %; paints 12.6 ± 1.0 vs 9.1 ± 1.3 /s; fsck rAF frames 7.5 vs 0.9 /s. The difference is
      what the ticket asks for: HEAD reboots (0 frames) on almost every patrol leg on this layout and rolled in only one
      of 6 windows; WS-40 walks and hops instead (≈150 frames per patrol). Per frame it's no dearer: the same 30 fps
      loop, ≈ 0.70 % web per frame/s (live) vs ≈ 0.95 % (HEAD's roll window), and a hop covers in ~1 s what a roll needs
      4–6 s for. So per moving second it matches today's roll; per patrol it costs ~5 s of motion that used to be a
      teleport.
  - **Open question for review/PM:** the acceptance says "perf while travelling within noise of today's roll". Met per
    frame and per moving second; a patrol scene costs more than HEAD because HEAD mostly teleported. If that's too
    much, the patrol could reboot more often (e.g. 30 % of patrol legs), leaving the walking for repairs.
  - **Notes:** a harness glitch in the first run (my page-side list polling missed 3 open tickets) was cross-checked
    against the host's ticket events; the numbers above are from the events.
- **Review (2026-12-03, frozen copy HEAD 59f693d + the WS-40 fsck files; isolated instance, port 47872, scratchpad/qa40):
  Changes requested (1 Medium). QA not started; the rest of the checklist waits for the fix.**
  - **Medium 1: a left-open `error` ticket is re-asked every ~26 s (regression of WS-14).** `resumeDue()` (new, runs after
    every session) restarts a session at the `due` time of every open ticket the widget handles, and `due` entries are only
    dropped when the ticket closes. When the user ignores the "Restart / Leave it" question, `doctor()` returns `timeout`,
    leaves the ticket open and adds it to `skipped`; the next session clears `skipped`, so `resumeDue` (due time already in
    the past, `soon('ticket', 300)`) starts a new session at once, which asks again. Verified live: error ticket filed
    against the clock, nobody answered: WS-40 claims at 4, 30, 56, 82, 108 s (a session, a CRT boot and the question every
    ~26 s for as long as the ticket lives, 10 min TTL); HEAD (same test): claim at 4 s, release at 25 s, nothing more in 80 s.
    The same shape retries any ticket a session gave up on without closing it (e.g. a tear that is `mending`) every 300 ms.
    Fix idea: `resumeDue` only for tickets that became due *during* the session and weren't picked (drop a `due` entry when
    its ticket is picked or skipped; or only consider tears), and never for `skipped` ids.
  - **Low 2: freezing a sleeping fsck leaves it awake-looking.** `thaw` always sets face `strain` then `idle`, so a fsck that
    was asleep (dock says "sleeping", STAT S) wakes with its eyes open (compared frames: `- -` before, `o_o` after).
    Restore `before.face` when it was `sleep`.
  - **Low 3: a session that starts while frozen overwrites the ice.** A ticket that falls due during a freeze starts a
    session (`boot()` does `setState('R')`, `setLook({face:'idle'})`), so the iced fsck shows STAT `R`, green LED and the
    normal face under the ice (verified: orphan filed 0.1 s after a freeze; frame at 5 s), and `thaw` then restores the old
    `S` while it is awake. Keep `look`/STAT writes behind `frozen`, or have `startSession` wait for the thaw.
  - **Low 4: the quick bucket is a spike at 8 s.** With the default `repairDelay` 8, `max(8 s, 0–4 s)` makes 20 % of repairs
    start at exactly 8.0 s ("sometimes right away" never happens; only `repairDelay` 0 gives 0–4 s). Scale the bucket
    (`rnd(min, min + 4 s)`) or document it. The cap also wins over the minimum, which is fine (options are 0, 8, 30).
  - **Low 5: three tears at once can queue near the TTL.** Each tear's cap is 55 s after it opened but repairs run one after
    another (~10-15 s each, plus boot): worst case the third starts at ~70 s and ends at ~85 s of 90. Not seen, rare, tight.
  - **Low 6: DS-22 leftovers (only inert-ness checked).** With no defence poke nothing changes: `waitOr(1500)` is `wait(1500)`,
    `onDefence` runs only for `tease` with `data.defence`. But `holeWait` stays `true` when the job is aborted inside the
    hole-wait loop (drag, SIGSTOP), so a later `defence` poke would be queued and fire on the next repair; reset it in
    `abortJob`.
  - **Low 7: `el.fsckDebug`** is a test hook left on the overlay element in production code (read-only, free; fine to keep
    but say so, or guard it).
  - **Read and found sound:** the travel planner (`go`: roll, hop chains, lamp hop, spring, launch spot, enter/exit front,
    reboot fallback for hidden, behind a sheet and too high; a tear vanishing mid-trip just lets the trip finish and the
    repair returns false), dragging mid-hop (`abortJob` resets lift/pose/script and rejects `pending`; the drop resumes), the
    loop (`step` stops when idle; frozen stops it; thaw restarts it; no other timers besides the 3 s `every`, the freeze burst
    timers, which are cancelled on thaw, and `awaitLanding`'s 100 ms polling until the landing), freeze handling (claim renewed
    at freeze and thaw, 8 s max is well inside the 20 s claim timeout; a click or drag cracks the ice; frozen mid-hop freezes
    on landing; waits stretch, `thawWaiters` rejected on abort), the repair wait never past 55 s after opening (`born` is
    `Date.now()`), the skip rule for a running session, and hidden (loops are parked by the host; new trips use the 0-frame
    path).
- **Dev notes, Round 2 (2026-12-03): the review's Medium and 6 Lows fixed; In Review.** Only `widgets/fsck/main.js`.
  - **Medium 1 (WS-14 regression):** `:507` `pickTicket` drops a ticket's `due` entry when it picks it, and `:883`
    `resumeDue` also drops entries of `skipped` tickets. So only tickets that fell due during a session and weren't
    picked get a follow-up session; a ticket a session already took (an unanswered `error`, a tear that is `mending`)
    waits for the next cron run, as in HEAD. **Scenario test** (live, isolated instance; a script in the scratchpad,
    not a repo test, because fsck has no headless test harness): an `error` ticket filed against the clock and left
    unanswered: claim at 3.2 s, the question, release at 26.5 s, **nothing more in 115 s** (before the fix: claims every
    ~26 s). Note: a later session (cron, or one started for a tear) asks again once, by WS-14's rule; seen in the
    three-tear test below, where the open error was asked first (sev 2), which delayed the first tear's claim to 33 s.
  - **Low 2:** `:965` `thaw` from a freeze in its sleep restores the sleep: face `- -`, blue LED, STAT `S`, no "strain"
    face. Verified: before `sleep/S/blue`, frozen `cold/T/blue/ice`, 0.1 s and 1.4 s after the thaw `sleep/S/blue`, dock
    "active (sleeping)".
  - **Low 3:** `:513` `startSession` during a freeze waits for the thaw (it queues itself on the thaw waiters), so
    `boot()` never draws under the ice. Verified: freeze 4.5 s, an orphan filed 0.1 s later (due 2.5 s): at 1, 3 and
    4.3 s still `cold/T/blue/ice` and actor state `stopped`; at 5 s booted (`idle/R/green`), then repaired the orphan.
  - **Low 4 (decision):** the three `repairDelay` options now pick a style instead of a floor: **0** = right away
    (0–4 s), **8 (default)** = the designed mix (20 % 0–4 s, 55 % 10–20 s, 25 % 20–50 s), **30** = patient (the mix,
    never before 30 s). The setting's label ("Delay before repairing tears") still fits. Verified over 2 000 samples
    each: default 20.1 % ≤ 4 s, 55.5 % 10–20 s, 24.5 % > 20 s, median 15.5 s, max 49.9 s; 0: all 0–4 s; 30: min 30,
    max 50 s.
  - **Low 5:** `:892` `repairWait` lowers the cap by 15 s for every tear that was already waiting when this one opened
    (55 / 40 / 25 s, floor 4 s), since repairs run one after another. Verified with three tears filed at once: waits
    14.0 / 34.9 (cap 40) / 12.1 s (cap 25); closed at 40.2 / 46.0 / 51.8 s (TTL 90 s), even with the open error asked
    first.
  - **Low 6 (DS-22 line, marked):** `abortJob` resets `holeWait`, `defence` and `nudge`.
  - **Low 7:** `:1056` `el.fsckDebug` exists only when the page sets `localStorage['ws-debug-fsck'] = '1'` before fsck
    mounts (checked: absent without it). The hook gained `look` and `sample` (for the tests above).
  - **Checks:** `python3 -m unittest discover -s tests` OK; `node --check` OK; no errors in the instance log.
  - **Perf idle spot-check** (same method as round 1; 1 round, 3 × 20 s each, live vs HEAD 59f693d, everyone asleep):
    web 3.00 ± 0.37 % vs 2.40 ± 0.06 %, host 2.20 vs 1.88 %, host paints 2.17 vs 1.63 /s, page frames 0 vs 0. Callbacks
    per second the same as HEAD (fsck 0.32 `every`, 0 raf, 0 paints; Mochi 4.47, DeskSprite 7.6, clock 1). The 0.6-point
    gap is within this machine's window-to-window spread (round 1: live 2.0–3.2 %, HEAD 2.4–6.2 %): no new idle work.
  - **DS-22 code in this file** (marked `DS-22`): loads, and is inert without a defence poke (`waitOr` is `wait`, the
    `|| defence` arm of the hole-wait loop never runs).
- **Re-review + QA, Round 2 (2026-12-03, frozen copy HEAD 59f693d + the round-2 fsck files; isolated instances, ports 47872-47874,
  data in scratchpad/qa40): Accepted. Review: no High/Medium left, all seven findings fixed as described.**
  - **Review:** `pickTicket` drops the `due` entry of a picked ticket and `resumeDue` drops `skipped` ones, so nothing a session
    already took is resumed (error ticket, mending tear). `startSession` queues itself on the thaw waiters while frozen (several
    queued starts are harmless: `sessionOn` guards; drag/SIGSTOP thaw just finds `carried`/`stopped`). `thaw` restores sleep when
    `!awake && !sessionOn`. `repairWait`: 0 = 0-4 s, 8 = mix, 30 = mix with a 30 s floor; cap 55/40/25 s by tears ahead (floor 4 s).
    `abortJob` resets `holeWait/defence/nudge`; `holeWait` is now set from the claim, so a defence that arrives during travel is
    answered at the hole (DS-22 behaviour, inert without a poke). `fsckDebug` only behind `localStorage['ws-debug-fsck']`.
    No new regression found. Remaining nit (Low, no action): a freeze poked mid-hop starts its timer at the landing, so the
    iced time can exceed `ms` by the rest of the hop (about 1-3 s); harmless, the host cooldown is longer.
  - **Error ticket asked once:** error filed against the clock and left unanswered, both instances at once: round 2 claim 4 s, release
    25 s, **nothing more in 100 s** (round 1: every ~26 s); HEAD: claim 4, release 27, nothing more. Same as HEAD.
  - **10 forced tears** (expanded sheet host, tears at random spots, one filed at a time; my driver let a few overlap, which also
    exercised the queue; times from ticket events, open to claim / first patch / resolved): 2.1->3.5/11.6/13.2 s enter+approach-spring;
    42.8->44.2/52.0/53.6 enter+approach-spring; 49.9->54.8/57.9/59.5 enter+approach-spring+spring+hop; 16.1->17.5/27.0/28.6
    enter+approach-spring; 16.2->21.1/26.6/28.2 enter+approach-spring+spring; 25.0->26.4/35.4/37.0 enter+approach-hop; 3.6->5.9/8.4/10.0
    hop; 15.0->16.6/22.6/24.2 approach-hop+enter+spring; 26.3->27.8/35.2/36.8 enter+approach-spring; 15.1->16.5/22.5/24.1 enter+spring.
    **10 of 10 reached the hole by hopping/springing (0 reboots on the way in; reboots only seen leaving),** all repaired by fsck,
    claims 3.5-54.8 s after opening (waits 2.1, 3.6 | 15.0, 15.1, 16.1, 16.2 | 25.0, 26.3, 42.8, 49.9: 20 % within 4 s, 40 % in 10-20 s,
    40 % above 20 s), the longest tear closed at 59.5 s (TTL 90 s). Arrival mix: lamp hop 3, approach-spring/spring 7.
  - **Three tears at once:** waits 21.9 / 15.6 / 15.9 s, claims 28.7 / 17.0 / 34.5, closed 33.5 / 27.7 / 41.6 s. A tear opened while
    fsck was working was never taken before its wait (claims always >= wait; a later tear waited its own 15.6 s while another was repaired).
  - **Freeze:** (1) during travel: poke mid-hop was deferred to the landing (`cold`/STAT `T`/blue/`ice`, actor state `stopped`,
    claim still `fsck-1`), thawed after ~4 s and the repair finished. (2) during a repair (after the first patch, progress 0.35):
    `cold T blue ice` for 4 s, claim kept, thawed to `work D amber` (progress 0.7), resolved at 12.2 s. (3) asleep: before
    `sleep S blue`, during `cold T blue ice` (state `stopped`), after the thaw `sleep S blue` (Low 2 fixed, also checked 3 s later).
    Early crack by click not exercised live this round (unchanged code path, verified round 1).
  - **Visuals** (studio 1280x720 clips): entering from the right screen edge it makes lamp-style arcs (stretch up, arm up), bounces up
    to the hole, lands on the ledge beside it with a rolling/wheel pad; the frozen look is clear (blue ice block, icicles under the
    brim, cold `O O` face, STAT T) and the log line "T state. Temperature: also T." is funny. At contact-sheet scale the arc and the
    freeze read well; I could not judge squash/stretch detail frame by frame beyond that (dev checked it in round 1).
    Frames: scratchpad/qa40/hop_strip3.png (entry hop and landing, then iced), hop_strip.png (frozen with its line), clips clip1.mkv, clip2.mkv.
  - **Perf** (normal 1854x1048 layer, HEAD instance and round-2 instance running side by side, same scenario script, web process CPU
    from `/proc`, host paints from `WIDGETSYSTEM_PERF_FRAMES`, 30 s slices):
    - **Idle, everyone asleep** (2 x 14 s, both instances): web 1.35 / 1.28 % vs HEAD 1.57 / 1.57 %, host 1.50 / 1.42 vs 1.42 / 1.35 %,
      paints 0.50 / 0.42 vs 0.50 / 0.50 per s. Within noise, nothing new idle.
    - **10-minute realistic window** (a patrol at 0 s, one expanded-sheet tear at ~160 s, another at ~340 s; fsck repaired the first
      in 25 s and the second in 40 s, HEAD in 14 s each): web average **3.85 % vs 2.36 %** (+1.5 points of a core), host 2.93 vs 2.21 %,
      paints 2.99 vs 1.91 per s. Quiet slices are identical (median 1.43 vs 1.33 %). Extra cost is bounded to the minutes with motion:
      patrol slice 11.2 vs 4.7 %, and the long second repair 21.8 % in one 30 s slice (it also holds the full-screen sheet open for
      longer, 40 s vs 14 s, and that sheet itself costs about 8 % in both). Over a 15-minute cron cycle: roughly +1 % web CPU. Accepted:
      brief, bounded, and it is what walking and jumping cost.
  - **Tests:** `python3 -m unittest discover -s tests` in the snapshot: 45 OK.
- **History:**
  - 2026-12-01 · PM · Open · user request (with DS-22)
  - 2026-12-02 · Dev · In Progress · paused at the user's request
  - 2026-12-03 · Dev · In Review · finished: running sessions skip tears not yet due (PM), approach rolls/hops before the long jump up, 10-tear run 9/10 walked/jumped, freeze verified, perf A/B (idle within noise; patrol walks instead of teleporting)
  - 2026-12-03 · Review · Changes requested · Medium: `resumeDue` re-runs a session every ~26 s for an `error` ticket the user left open (WS-14 regression, verified vs HEAD); 6 Lows (thaw wakes a sleeping fsck, session during freeze overwrites the ice, 8 s spike, three-tear queue, holeWait not reset, debug hook); QA not started
  - 2026-12-03 · Dev · In Review · Round 2: resumeDue only for unpicked tickets (error asked once), thaw keeps the sleep, no boot under the ice, repairDelay styles (0/8/30), queue-aware cap, holeWait reset, debug hook behind a flag; idle spot-check unchanged
  - 2026-12-03 · QA · Accepted · Round 2: all 7 findings verified fixed (error ticket asked once like HEAD, sleep restored, no boot under the ice, queue-aware cap); 10/10 tears reached by hops/springs, waits 2-50 s, longest tear closed at 59.5 s; three at once and freezes (travel, repair, asleep) hold the claim and finish; idle within noise; 10-min average web 3.85 % vs 2.36 % HEAD (+1.5, bounded to the motion); 45 tests OK

## WS-41 · Follow-ups from the WS-36 and WS-37 reviews (Lows)
- **Type:** Bug / polish · **Severity:** Low · **Status:** Accepted · **Reporter:** Reviewer (WS-36, WS-37; filed by PM 2026-12-03)
- **WS-37 (`widgetctl new`, guide, starter):**
  1. Ids and sha checks use `re.match(...$)`, which accepts a trailing newline: use `fullmatch` (also in navigator.py).
  2. `--name` with U+2028/U+2029 passes the control-character check and breaks the `//` header comment in main.js.
  3. An id equal to a built-in (`clock`, `sysmon`, `pet`, `fsck`) is accepted but never shows up (built-ins win): refuse it.
  4. Paint cost wording: say "per paint per second" and use one figure across the guide, the starter comment,
     WIDGET_API.md and PERFORMANCE.md.
  5. The guide says any saved file remounts the widget; `.md/.txt/.log` and `docs/ tracker/ tests/ solo/` don't.
  6. The starter's comment "window-wide events use ctx.on()" is wrong (ctx.on is for ctx events).
  7. `path remove` of a relative name no longer matches entries registered under the old relative behaviour (harmless).
  8. `export-solo` prints an empty revision when the source isn't a git checkout.
- **WS-36 (pinned installs):** see the WS-36 review notes for all eight; the main ones:
  1. `WIDGETSYSTEM_INDEX_URL` accepts any urllib scheme: allow only https and file.
  2. git runs with the user's global config (e.g. LFS filters): run install/update git with an isolated config
     (`GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`) or `-c` overrides.
  3. Offline, a stale pre-pinning cache beats the pinned local index copy: prefer the newer or pinned one.
- **Acceptance:** each item fixed or explicitly declined in Dev notes; tests for 1–3 of each list.
- **Dev notes (2026-12-04): all items fixed or declined; In Review.**
  - **WS-37:**
    1. Fixed: `fullmatch` for ids, sha, repo and pin sha in `widgetsystem/navigator.py` and `registry.py` (id, variant id), `widgetctl new`. Tests: `test_trailing_newline_is_not_a_valid_id_sha_or_repo`, `test_new_refuses_builtin_ids_and_trailing_newline`.
    2. Fixed: `new` refuses any name where `splitlines()` isn't one line (U+2028/2029, NEL, VT, FF) and DEL (`bin/widgetctl` new_widget). Test `test_new_refuses_unicode_line_breaks_in_the_name`.
    3. Fixed: `new` refuses ids of the widgets in `widgets/` (`builtin_ids()` reads their widget.json, so it follows the folder, not a hard-coded list). Same test file.
    4. Fixed: one wording and figure everywhere: "each paint per second costs about 1 % of a core" (PERFORMANCE.md says ≈0.9 %); 60/s is capped at about 45 % by the 50 paints/s limit. WRITING_WIDGETS.md section 7, starter `main.js` header, WIDGET_API.md (was "25 %"), PERFORMANCE.md.
    5. Fixed: guide section 2 lists the exceptions (.md/.txt/.log; docs, tracker, test, tests, solo).
    6. Fixed: starter comment now says ctx.on is for ctx events (settings, resize, key...).
    7. Declined: harmless (old wrong registrations can still be removed by absolute path or in the Navigator); changing it would reintroduce the cwd bug.
    8. Fixed: `export-solo` prints "unknown" when the source isn't a git checkout (also in VERSION; it already did there).
  - **WS-36:**
    1. Fixed (see WS-37 1): `fullmatch` for sha/repo/id; a repo with a trailing newline is now unpinned.
    2. Fixed: `_check_scheme` in `navigator.py` allows only https and file for `WIDGETSYSTEM_INDEX_URL` and the default URL; other schemes give the "unreadable" message (not fetched). Test `test_index_url_scheme_is_https_or_file`. (urllib's own redirect handling is unchanged.)
    3. Fixed: `_git` merges `GIT_ENV` (`GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`). The e2e tests, which serve github.com/qa/* through a global url rewrite, patch `nav.GIT_ENV` to their file. Test `test_git_runs_without_user_or_system_config` (a real git run with a user config sees nothing).
    4. Fixed for the offline fallback: a cache with fewer pinned entries than the local index loses to the local copy (`load_index`, `_pinned_count`); a pinned cache still wins. Test `test_stale_cache_without_pins_loses_to_the_pinned_local_index`. Not changed: a fresh (under an hour) pre-pinning cache while online; the first refresh/TTL replaces it.
    5. Fixed: with `checkUpdates` (Navigator, `widgetctl browse`) "reviewed" needs HEAD on the pin; local commits give `changedSincePin` and the label "changed since install" (`_installed_sha`, `_merged`, navigator.js `pinInfo`). A copied or linked folder now shows "your folder · not reviewed", no longer "installed before pinning". Test `test_reviewed_label_needs_head_on_the_pin`. Declined: checking for edited files (a `git status` per card on every browse; Update already refuses them).
    6. Fixed: an entry with an invalid `repo` is parsed as unpinned (no "reviewed", no enabled Install; private entries exempt); `widgetctl browse` adds ", update refused (unpinned)" for an installed widget whose entry lost its sha. Test `test_malformed_repo_is_unpinned_not_reviewed`.
    7. Fixed: Glass light: `.ws-nav-pin.warn` is #8a5a00 (`shell/navigator.css`); Night Cron and Glass dark keep the theme yellow. Checked in isolated snapshots (port 47880) in both themes.
    8. Fixed: "stop a running instance first" in WRITING_WIDGETS.md and NAVIGATOR.md, plus the https/file only note.
  - **WS-39 Low (prune per poke):** fixed: `prune` in `shell/lib/pokes.js` runs at most every 5 s (3000 distinct targets: 16 ms, checked in node). No change in behaviour below 256 pairs.
  - **Tests:** `python3 -m unittest discover -s tests`: 53 tests OK. Not touched: widgets/pet, widgets/fsck, DeskSprite. No change needed there. Note: `widgetctl new` now refuses `pet` and `fsck` as ids (they are built-ins here).
- **Review (2026-12-05, Reviewer): Ready for QA.** No High or Medium. All items are fixed as described and minimal; the WS-37 #7 and dirty-tree declines are agreed (old wrong `path add` entries were stored as absolute paths under the server's cwd, so `path remove <absolute path>` still removes them; a `git status` per card on every browse isn't worth it, Update already refuses edited files). `fullmatch` is used at every sha/repo/id/variant check (no `.match` left outside tests; the `$` in the patterns can't match before a trailing newline under `fullmatch`). Every git call in install/update goes through `_git`, which merges `GIT_ENV`. The prune throttle can't grow without bound (keys exist only for real actors and instances) and rate limiting is unchanged. Docs figures agree (1 % per paint per second, 45 % at the 50 paints/s limit, 9 % at 10/s, PERFORMANCE 0.9 %). Lows, none blocking:
  1. Git isolation needs git 2.32+ (`GIT_CONFIG_GLOBAL` is ignored by older git, e.g. Debian 11 / Ubuntu 20.04): there the user's config still applies. `GIT_CONFIG_COUNT/PARAMETERS`, `GIT_DIR`, `GIT_SSH_COMMAND`, `GIT_EXEC_PATH` from the server's environment are still inherited. Cheap hardening: also point `HOME` and `XDG_CONFIG_HOME` at an empty folder for git, and drop `GIT_*` from the inherited env. Trade-off (not a defect): settings that only live in git config (`http.proxy`, `http.sslCAInfo`, credential helpers) no longer apply to installs; `https_proxy` in the environment still does. Worth one line in NAVIGATOR.md.
  2. WRITING_WIDGETS section 2 lists the hot-reload exceptions incompletely: the watcher (`registry.py` `WATCH_SKIP_DIRS`) also skips `node_modules`, `dist`, `build`, `__pycache__`, `.venv` and any dot-folder. A widget whose `entry` lives in `dist/` won't reload.
  3. `changedSincePin` is also true when `git rev-parse HEAD` fails (git missing, 5 s timeout): the card would say "changed since install" without a reason. Only reachable when git is broken.
  4. `widgetctl browse` says just "installed" for a copied or linked folder (the Navigator says "your folder · not reviewed"), and a card with local commits says "update available" although Update will refuse until reinstalled.
  5. The prune throttle has no regression test (only the dev's one-off node run); with `Date.now` going backwards the 5 s window suppresses pruning until the clock catches up (harmless, memory only).
  6. NAVIGATOR.md / guide: `widgetctl stop` also stops the user's own desktop instance; say to run a plain `widgetctl start` afterwards.
- **QA (2026-12-05, QA): Accepted.** Frozen snapshot = HEAD 6bec45a + the WS-41 files (diff checked: 14 files, no others). All instances isolated (all XDG_* and WIDGETSYSTEM_*_DIR under the scratch dir, ports 47871-47877, own HOME for the git-config test), all stopped at the end.
  - `python3 -m unittest discover -s tests`: 53 tests OK (12 s).
  - `widgetctl new`: good id OK; `clock`, `sysmon`, `pet`, `fsck` refused with the built-in message; `Clock` and `ok-id<newline>` refused as invalid ids; names with U+2028, U+2029, NEL, VT, FF, DEL refused ("one line"); `Café Münch 日本語 🚀`, quotes and backslash, ZWJ are accepted and widget.json stays valid JSON (also accepted: U+202E, harmless in the user's own name). `export-solo` from a non-git copy: "exported runner unknown", VERSION "WidgetSystem unknown".
  - file:// index with entries for a foreign repo, a repo and a sha ending in a newline, a 6-char sha, a private entry and an id ending in a newline: the first four show "unpinned, can't install" and refuse install with the right message, the private one "coming soon", the newline id is dropped. Real GitHub install of DeskSprite at its pin 3bec818 works (2.8 s, HEAD = pin, pin file written). With a hostile `~/.gitconfig` (url rewrite of github.com, `core.hooksPath`, a required LFS filter) the snapshot installs fine and HEAD 6bec45a fails ("fetching the reviewed commit failed"): isolation proven, and the normal path still works.
  - Labels (Navigator DOM + `browse`): reviewed (`reviewed · v0.1.1 · 3bec818`), local commit gives `changed since install · <sha>` (browse: "changed since install", Update refuses with "local commits"), pin file removed gives `installed before pinning`, `.git` removed or a symlink gives `your folder · not reviewed` (Navigator), dev folder `your folder · not reviewed`. Index entry whose repo became `http://` while installed: `browse` shows "update refused (unpinned)" and `update` refuses.
  - Glass: "your folder · not reviewed" and "changed since install" use #8a5a00 on the light card: contrast 5.9:1 on white (AA), legible in the snapshot. Glass dark keeps #ffbd2e (computed style checked), Night Cron keeps the theme yellow (screenshots read).
  - Index URL: `http://127.0.0.1:47874/...` (a listening test server), `ftp://`, `data:` are refused with "only https:// and file:// index URLs are allowed" and the test server's access log stayed empty (nothing fetched); `HTTPS://` is accepted (connection refused, as it should).
  - Idle paints with the Navigator open (host paint counter, 30 s, 3 s + 6 s settle): empty layout 0 paints, 0.99 % of a core; stock layout (clock, system, Mochi) snapshot 0.60 and 0.66 paints/s (3.2 and 3.8 % of a core) against HEAD 0.63 and 0.80 paints/s (3.6 and 4.2 %): no change from this ticket.
  - pokes.js (node): 3000 distinct pairs in 3 s take 9.8 ms; rate limit unchanged (2 s gap, 6 per minute).
  - Lows from the review stay open as optional follow-ups (see Review above); no QA finding above Low.
- **History:**
  - 2026-12-03 · PM · Open · collected from the WS-36/WS-37 reviews
  - 2026-12-04 · Dev · In Review · all WS-36/WS-37 Lows fixed except WS-37 #7 (declined) and the dirty-tree "reviewed" check (declined); WS-39 prune throttled; 53 tests OK
  - 2026-12-05 · Reviewer · Ready for QA · no High/Medium; 6 Lows noted, the two declines agreed
  - 2026-12-05 · QA · Accepted · 53 tests OK; new/browse/install/http-refusal/label checks pass; real DeskSprite install works and survives a hostile gitconfig (HEAD fails); idle paints with the Navigator open unchanged (0 on an empty layout)

## WS-43 · Follow-ups from the WS-41 review (Lows)
- **Type:** Bug / polish · **Severity:** Low · **Status:** Open · **Reporter:** Reviewer (WS-41; filed by PM 2026-12-05)
- **Items:**
  1. Git isolation relies on `GIT_CONFIG_GLOBAL` (git ≥ 2.32); older git still reads the user's config, and inherited
     `GIT_*` env (GIT_CONFIG_COUNT/PARAMETERS, GIT_DIR, GIT_SSH_COMMAND, GIT_EXEC_PATH) passes through. Also set
     `HOME`/`XDG_CONFIG_HOME` to an empty dir and drop inherited `GIT_*`. Note in NAVIGATOR.md: proxies/CA/credential
     helpers set only in git config don't apply to installs (env `https_proxy` does).
  2. WRITING_WIDGETS §2: the hot-reload exceptions also include node_modules, dist, build, __pycache__, .venv and
     dot-folders (an `entry` in dist/ won't reload).
  3. `changedSincePin` is true when `git rev-parse HEAD` fails (git missing/timeout): show "unknown" instead.
  4. `widgetctl browse`: say "your folder, not reviewed" for copied/linked folders like the Navigator; don't say
     "update available" for a checkout with local commits that Update refuses.
  5. A regression test for the pokes prune throttle (and a backwards clock).
  6. Docs telling authors to `widgetctl stop` should add "then `widgetctl start` to get your desktop back".
- **History:**
  - 2026-12-05 · PM · Open · collected from the WS-41 review

## WS-42 · Speech bubbles are cut off at the screen's left and top edges
- **Type:** Bug (cosmetic) · **Severity:** Low · **Status:** Open · **Reporter:** PM (seen in DS-22/WS-40 frames, 2026-12-03)
- **Observation:** a creature near the left screen edge (fsck frozen beside a tear: "T state. Temperature: also T.") or
  under the top edge (a tear near the top) gets a bubble that runs off screen, so the start of the line is missing.
- **Expected:** `ctx.say` bubbles stay fully on screen: shift them horizontally inside the screen (the tail still
  points at the anchor) and flip below the anchor when there's no room above.
- **Acceptance:** anchors at x = 0–40 px and y = 0–40 px show the whole bubble in both themes; no extra paints.
- **History:**
  - 2026-12-04 · PM · Open · filed from DS-22/WS-40 frame review

## WS-44 · Mochi's tag-back fails silently next to Orange (DS-23 QA Lows)
- **Type:** Bug (cosmetic) · **Severity:** Low · **Status:** Open · **Reporter:** QA (DS-23, filed by PM 2026-12-06)
- **Items:**
  1. Same-height widgets: `sameSurface` in `widgets/pet/main.js` compares only heights, so with Orange on a
     neighbouring widget at the same height (widgets in a row), Mochi walks to the end of its own widget and gives up.
     Compare the surface (widget id / x range), not only y.
  2. Hop down to the floor: the hop sometimes lands on a widget on the way down, more than 120 px from Orange, and
     the visit is dropped (1 in 3 tries). Aim the hop at a spot on his surface, or retry once from where it landed.
  3. A tag-back visit doesn't set `lastVisit`, so Mochi's own visit can follow a tag game a few seconds later.
- **Acceptance:** with Orange on a neighbouring same-height widget and on the floor below, Mochi's tag-back reaches
  him (or says nothing and does nothing) in 5 of 5 tries; no visit within 60 s after a tag game; no new timers.
- **History:**
  - 2026-12-06 · PM · Open · collected from the DS-23 QA

## Performance notes, round 1 (2026-11-25)

A/B in the QA instance, 3 alternations × 10 s (hidden case 15 s), means shown as *with* vs *without*.
Columns: QA web process % · QA host % · Xwayland % · gnome-shell % · iGPU busy % (1 − Δrc6/Δt, card2) · NVIDIA util % · NVIDIA W.

| scenario | web | host | Xwayland | gnome-shell | iGPU | NV util | NV W | verdict |
|---|---|---|---|---|---|---|---|---|
| empty vs empty (noise) | 0.25 / 0.30 | 0.35 / 0.25 | 21.6 / 23.2 | 15.4 / 18.4 | 55 / 66 | 2.5 / 0.8 | 2.16 / 2.17 | noise band |
| default layout vs empty | 3.20 / 0.30 | 2.80 / 0.47 | 20.4 / 17.1 | 16.2 / 20.9 | 54 / 66 | 0.7 / 0.0 | 2.29 / 2.26 | Mochi → WS-19 |
| Mochi vs empty | 2.73 / 0.33 | 2.63 / 0.47 | 24.4 / 18.8 | 20.6 / 15.6 | 65 / 49 | 0.5 / 0.2 | 2.35 / 2.30 | WS-19 |
| hidden vs visible (Mochi) | 5.53 / 3.09 | 3.27 / 2.71 | 25.5 / 19.7 | 16.7 / 14.2 | 59 / 50 | 5.0 / 0.2 | 2.34 / 2.35 | WS-4 |
| sysmon vs empty | 0.70 / 0.37 | 0.87 / 0.47 | 23.4 / 23.2 | 16.4 / 15.0 | 58 / 55 | 4.4 / 5.6 | 2.38 / 2.33 | fine (2 s ticks) |
| fsck (sleeping) vs empty | 0.40 / 0.33 | 0.40 / 0.40 | 23.5 / 27.5 | 17.3 / 17.7 | 56 / 62 | 2.8 / 3.2 | 2.47 / 2.50 | idles well |
| CyberTasks day+week vs empty | 0.93 / 0.33 | 1.23 / 0.37 | 21.8 / 23.5 | 17.9 / 14.8 | 60 / 59 | 5.5 / 2.6 | 2.43 / 2.37 | fine |
| clock analog vs digital | 0.93 / 0.43 | 0.80 / 0.40 | 25.1 / 20.2 | 17.8 / 15.7 | 58 / 53 | 2.9 / 0.3 | 2.47 / 2.43 | WS-13 |
| clock expanded vs normal | 1.47 / 1.10 | 0.80 / 0.87 | 19.1 / 21.9 | 14.9 / 15.0 | 50 / 54 | 1.5 / 3.1 | 2.48 / 2.45 | fine (1 Hz seconds) |

**Desktop state while measuring:** busy. The Hidamari video wallpaper was running: Xwayland ≈ 20 %, gnome-shell
≈ 15 %, iGPU 50–66 % busy with nothing from the QA instance on screen. The user's own WidgetSystem instance (host +
web process) used 15–25 % throughout, and the system was 6–9 % busy overall. Under this background, Xwayland,
gnome-shell and GPU deltas below ~5 % (GPU ~12 points) are not meaningful. The web/host process numbers are. Raw
rows: `ev/perf.log`.

## Performance notes, round 2 (2026-11-27, QA re-test of WS-1/2/3/4/5/10)

Frozen snapshot (worktree of 1d12783 + the 2026-11-27 13:35 working-tree diff, which includes in-progress WS-19
work), isolated instance on port 47881, hour pinned to 14:00, host paint counter on. AB/BA alternation, 3 s settle.
Columns are mean A vs mean B, % of one core; the last column is the paired A−B with a 95 % CI.

| scenario | cycles | web | host | Xwayland | gnome-shell | iGPU busy | host paints/s | web A−B |
|---|---|---|---|---|---|---|---|---|
| ~~hidden Mochi vs empty layer (WS-4)~~ **invalid: the hide failed, so this row is Mochi *shown*; see round 3** | 8 × 15 s | 1.28 / 0.57 | 1.28 / 0.83 | 1.25 / 0.68 | 17.3 / 17.5 | 62.8 / 61.2 | 0.90 / 0 | +0.71 ±0.26 |
| Mochi shown vs empty layer (WS-2/3, WS-19 progress) | 6 × 10 s | 1.62 / 0.80 | 1.42 / 1.00 | 1.37 / 0.72 | 17.8 / 18.6 | 60.7 / 53.5 | 0.95 / 0 | +0.82 ±0.21 |
| stock layout hidden vs shown | 4 × 10 s | 1.43 / 1.82 | 1.60 / 1.62 | 1.35 / 1.40 | 17.4 / 16.7 | 59.7 / 63.0 | 0.77 / 1.23 | −0.40 ±0.75 |

- **Desktop:** busy with ordinary work. The Hidamari wallpaper was running but its video wasn't loading Xwayland
  (Xwayland ≈ 0.7–1.4 %, unlike round 1's ≈ 20 %). gnome-shell ≈ 17 %. Several Chrome processes used 9–27 %, and
  the user's own instance (port 47800) was running. System busy 5–11 %. iGPU deltas under ~10 points are noise
  here; the instance's own CPU and the paint counter are the solid numbers.
- **rAF availability:** each sample ends with a 1 s rAF probe. All samples had rAF (≈ 144/s). Earlier the same day,
  rAF didn't fire at all for a while (timers did): WebKit suspends rAF when the layer is fully covered by windows.
  While that's the case, Mochi doesn't move and a perf run understates the cost. **Record rAF availability with
  every perf run.**
- **NVIDIA:** the dGPU sits in P8 at ≈ 1.5 W with and without our layer (20 s of 1 Hz readings in each of four
  phases). The 19–107 W readings in the A/B (and one bogus 590 W) appear when `nvidia-smi` itself wakes the dGPU to
  P0 for a few seconds. They're a measurement artifact, not a cost of the widgets. Polling `nvidia-smi` every second
  can keep waking the GPU, so prefer reading the power state without waking it, or sample less often.

## Performance notes, round 3 (2026-11-27 night and 2026-11-28, QA re-test of WS-4/7/8/9/12/16/19/22)

Frozen snapshots of the working trees (WidgetSystem f12fe55 + diff; CyberTasks 6824218 + diff), isolated instance on
port 47881, host paint counter on, hour pinned to 14:00 for Mochi. AB/BA alternation with a 3 s settle; values are %
of one core, mean A / mean B, and the paired A−B with a 95 % CI. rAF availability was probed at the end of every
sample, and **every sample had rAF** (the layer was never covered).

| scenario | runs | web | host | host paints/s | page rAF calls/s | A−B (web / host) |
|---|---|---|---|---|---|---|
| hidden Mochi vs empty layer (WS-4, hide confirmed 8/8) | 8 × 15 s | 0.95 / 0.84 | 0.93 / 0.94 | 0 / 0 | 0 / 0 | +0.11 ±0.07 / −0.01 ±0.08 |
| stock layout hidden, `say`/`feed`/`jump` sent (WS-4) | 60 s | – | – | **0 paints in 60 s** | – | – |
| Mochi alone hidden, `say`/`feed`/`jump` sent (WS-4) | 60 s | – | – | **0 paints in 60 s** | – | – |
| shown Mochi vs empty (WS-19, 11-27 snapshot) | 8 × 15 s | 1.63 / 0.82 | 1.38 / 0.91 | 0.58 / 0 | 0.72 / 0 | +0.81 ±0.14 / +0.47 ±0.11 |
| shown Mochi vs empty (WS-19, 11-28 snapshot) | 8 × 15 s | 1.55 / 0.74 | 1.33 / 0.91 | 0.56 / 0 | 0.71 / 0 | +0.81 ±0.27 / +0.42 ±0.14 |
| shown Mochi steady state (WS-19) | 5 × 300 s | 1.40–1.83 | 1.53–1.99 | **0.76–1.19** (mean ≈ 0.93) | 1.8–2.6 | – |
| asleep Mochi (WS-19) | 120 s | 1.21 | 1.18 | 0.49 | **0** | – |
| asleep Mochi vs empty (WS-19) | 6 × 15 s | 1.38 / 0.70 | 1.14 / 0.87 | 0.62 / 0 | 0.05 / 0 | +0.68 ±0.27 / +0.27 ±0.22 |
| asleep Mochi vs empty (WS-19, 11-27 snapshot) | 6 × 15 s | 1.87 / 0.87 | 1.60 / 1.02 | 0.75 / 0 | 0.52 / 0 | +1.00 ±0.36 / +0.58 ±0.21 |

- **Desktop:** busy. Other agents' WidgetSystem instances (port 47852 and others) and, on 11-28, the user's own
  instance were running; background 0.9–3.7 cores (11-27) and 1.3–1.9 cores (11-28). Xwayland ran at 6–17 % with
  nothing of ours changing, so its A−B (±4–5 points) and gnome-shell's are not evidence this round. Instance CPU,
  paint counts and rAF counts are.
- **Correction:** the round-2 row "hidden Mochi vs empty layer" measured Mochi *shown*: the hide call failed
  (shell quoting). Round 3's scripts log `hidden = true` after every hide.
- **Mochi's steady-state paints by source** (300 s, 228 paints): walking/jumping 172 frames (≈75 %), blinks 56
  frames (≈25 %). A sleeping Mochi paints 0.5/s from the "z" stepping every 2 s.
- **Not measured this round:** CyberTasks (WS-7/8/16), the fsck dock (WS-9) and the ✦ menu (WS-12). These change
  only on user action, so they have no ongoing cost.

## Performance notes, round 4 (2026-11-29, QA re-test of WS-6/11/13/15/17/20/24/25/26/27)

A copy of the PM's frozen snapshot of the live trees, isolated instance on port 47874 (solo runs on 47878, a
normal-mode compatibility instance on 47875), host paint counter on. Own-process CPU in % of one core. rAF was
firing (139/s) when checked. The desktop was busy: background 1.7–3.8 cores, another agent's instance on 47851. So
only own-process CPU and paint counts are used.

| scenario | web % | host % | host paints/s | note |
|---|---|---|---|---|
| analog clock, seconds off (WS-13) | 0.43, 0.47 | 0.70, 0.67 | 0.033 | 2 DOM mutations in 65 s |
| analog clock, seconds on (WS-13) | 1.60, 1.30 | 1.43, 1.33 | 1.00 | as before the fix |
| empty layer (reference) | 0.33 | 0.67 | 0 | |
| hidden, stock layout, 30 s × 2 (WS-27 / WS-4) | – | – | **0** | |
| show, empty layer (WS-27) | – | – | 5 in the first second | the 4-step fade |
| show, stock layout (WS-27) | – | – | **32–35** in the first second | every frame replays its unstepped `ws-pop`; WS-27 reopened |

WS-6, WS-20, WS-24 and WS-25 only act on events (boot, screen change, layout change, panel clicks), so they have no
ongoing cost. WS-26 changes only Mochi's targets and landings (no new drawing).

