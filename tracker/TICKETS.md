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
- **Type:** Bug · **Severity:** Medium · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-7 · Week Plan's 7D switch grows the widget off the right edge (PLAN button out of reach)
- **Type:** Bug · **Severity:** Medium · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-8 · CyberTasks 7D: on a busy day the rows squash and their titles overlap
- **Type:** Bug · **Severity:** Medium · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-9 · fsck dock: the status line is invisible in Glass and cut off in Night Cron
- **Type:** Bug · **Severity:** Medium · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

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
- **Type:** Bug · **Severity:** Medium · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-12 · The ✦ menu runs off the bottom edge and covers the ✦ button
- **Type:** Bug · **Severity:** Low · **Status:** Open · **Reporter:** QA
- **Observation:** `launcherMenu()` opens at `r.top - 170`, and `ui.menu()` clamps it using a size measured before
  the menu has its final width. The long "Characters may tear full-screen widgets" item wraps to two lines after
  positioning. The menu ends 13–23 px below the window, so "Reload all" is cut, and the menu sits on top of the ✦
  button.
- **Evidence:** `{"menuBottom":1061.4,"ih":1048}` on 11-25 (1071 on 11-21; `ev/02-launcher-menu-crop.png`).
- **Acceptance:**
  - The menu opens fully inside the window, above the ✦ button and not covering it, in both themes.
  - The clamp is computed after layout, or the menu is anchored with `bottom`.
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-14 · fsck logs "restart declined" when nobody answered
- **Type:** Bug · **Severity:** Low · **Status:** Open · **Reporter:** QA
- **Observation:** when a widget crashes, fsck offers Restart / Leave it for 18 s. If the user doesn't answer
  (`askRestart` → `'timeout'`), `doctor()` handles it like "Leave it": it says "Restart declined. Logged." / "Fine. It
  stays broken.", sets LAST EXIT 1 and logs `EXIT 1 (restart declined)`.
- **Evidence:** a dev widget throwing in `mount` → fsck: "hello: QA boom" → (no click) → "Restart declined. Logged.";
  dock LAST EXIT 1; log `error hello: QA boom: EXIT 1 (restart declined)` (11-21 and 11-25).
- **Acceptance:**
  - A timeout is reported as such (e.g. "No answer. Leaving it for now.") and isn't logged as a decline.
  - Ideally the error ticket stays open so the next run asks again.
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-15 · `run.sh` (solo runner): `log` shows the wrong file, `start` claims success when already running, an empty solo layout can't be recovered
- **Type:** Bug · **Severity:** Low · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-16 · CyberTasks: the overdue badge cuts off the date
- **Type:** Bug · **Severity:** Low · **Status:** Open · **Reporter:** QA
- **Observation:** in Daily Jobs at the default 320 px width, "OVERDUE 24.11" renders as "OVERDUE 24…"
  (scrollWidth 88 > clientWidth 82). At the minimum width (260) it becomes "OVERD…" with no date at all. The date is
  the useful part. (On 11-21: "OVERDUE 20…", "OVERDUE 18…", "OVERDUE 19…".)
- **Evidence:** `[["OVERDUE 24.11",88,82]]`, `ev/08-ct-night-crop.png`.
- **Acceptance:**
  - The full date is visible at the default size: a shorter label like "⚠ 24.11" or "LATE 24.11", with the title
    truncating first.
  - At the minimum width at least the date stays.
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-17 · Docs vs reality (README, WIDGET_API, CyberTasks README, widget index)
- **Type:** Docs · **Severity:** Low · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-18 · Polish: small UX gaps found while testing the shell and built-ins
- **Type:** Improvement · **Severity:** Low · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-4 · "Hide widgets" makes a moving creature's animation loop spin at the display rate forever (hidden costs more CPU than visible)
- **Type:** Bug (performance) · **Severity:** Medium · **Status:** Reopened · **Reporter:** QA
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
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Review · ctx.raf loops parked while hidden; hidden Mochi at empty level
  - 2026-11-26 · Reviewer · Ready for QA · loops park/resume correctly, nothing leaks on unmount, 0 rAF while hidden; hidden Mochi ≈ +0.5 pt over empty in my A/B
  - 2026-11-27 · QA · Reopened · 0 rAF while hidden (fixed), but the hidden layer still paints 0.9/s (blinks, bubbles): hidden Mochi +0.71 web / +0.45 host / +0.57 Xwayland over empty

## WS-13 · Analog clock ignores "Show seconds" and repaints every second
- **Type:** Bug (performance) · **Severity:** Low · **Status:** Open · **Reporter:** QA
- **Observation:** in analog mode the seconds hand is always drawn and rotated every second
  (`widgets/clock/main.js`, `.hand.s`), even with `seconds: false` (the default). Digital mode respects the setting
  and touches the DOM once a minute. Each tick recomposites the full-screen layer.
- **Evidence:** A/B, 3 × 10 s, analog vs digital (2026-11-25): QA web process 0.93 % vs 0.43 %, host 0.8 % vs 0.4 %
  (Xwayland +4.8 points, inside the noise band). On 11-21: analog 1.7 % + 1.1 % vs digital 0.35 % + 0.35 %.
- **Acceptance:**
  - Analog mode hides the seconds hand when "Show seconds" is off and then updates once a minute.
  - With seconds on, the cost stays as it is now.
- **History:**
  - 2026-11-25 · QA · Open · filed

## WS-19 · Mochi is the main idle CPU cost: ~2.4 % web + ~2.2 % host on average, and its loop wakes at 144 Hz to draw 40 fps
- **Type:** Performance · **Severity:** Medium · **Status:** In Progress · **Reporter:** QA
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
- **Dev notes (2026-11-26, in progress):**
  - **Done:**
    - `ctx.raf` paces frames with a timer and requests one animation frame only when a frame is due (`animLoop` in
      `shell/runtime.js`, shared with WS-4). Mochi's 40 fps loop makes ~40 rAF calls/s while moving instead of 144.
    - Speech bubbles no longer rAF at every vsync. Review follow-up (also done): a loop now repositions only its own
      instance's bubbles (`liveBubbles` entries carry `inst`), and a bubble's timer slows to 2 Hz while widgets are
      hidden. Particles run at ~40 fps.
    - Input region: interactive overlay rects are padded and snapped outward to a 32 px grid (`updateRegion`). The
      120 ms poll only runs while some instance has interactive overlays (plus a 1 s safety check). Modals report
      open/close through `ui.onModalChange` (`shell/lib/ui.js`).
    - Mochi (`widgets/pet`): no blur filter on `.shadow` (radial gradient instead); `.body`/`.eye` transitions use
      `steps()`; `renderNest()` writes only changed text/classes; stats are saved on the first life tick and then
      once a minute (was every 5 s).
  - **Measured (round 1 of this ticket; dev instance, 5 × 15 s A/B Mochi vs empty, hour pinned to 14:00; web / host %):**
    - before: Mochi **3.55 / 2.87** vs empty 0.32 / 0.39; rAF 25.0/s; region updates 22.4 per 30 s
    - after: Mochi **1.83 / 1.91** vs empty 0.17 / 0.32; rAF 3.1/s; region updates 16.8 per 30 s
    - Delta over empty: 5.7 → 3.25 points. The acceptance target (< 2 % combined) is not met yet.
  - **Started, not finished:** measuring what a region update costs (A/B on an empty layout, 4 injected
    `host.inputRegion` calls/s vs none). The run was cut short; its one row (A: web 0.20, host 0.33) hints that region
    updates are cheap, so the remaining cost may be the frames themselves (40 fps compositing while Mochi moves).
  - **Next step:**
    1. Re-run that region-cost A/B (4 × 15 s).
    2. If region updates are cheap, A/B Mochi at `fps: 30` vs 40, and check the perf agent's frame counter
       (`WIDGETSYSTEM_PERF_FRAMES`) for frames per trip.
    3. Otherwise try a 64 px grid or a rate limit for overlay-only region changes.
    4. Re-measure Mochi vs empty after the WS-2/3 changes (exact integration, `pet.on`) and the bubble change.
  - **Files so far:** `shell/runtime.js` (`animLoop` incl. per-instance bubbles, `say()` pump/`follower`,
    `updateRegion` snapping, region poll + `ui.onModalChange`), `shell/lib/ui.js`, `shell/lib/particles.js`,
    `widgets/pet/style.css`, `widgets/pet/main.js` (`renderNest` guards, life tick `lifeTicks`/`st.t`).
- **History:**
  - 2026-11-25 · QA · Open · filed
  - 2026-11-25 · Dev · In Progress · paced ctx.raf, grid-snapped region, Mochi write guards; 5.7 → 3.25 points, region left
  - 2026-11-26 · Dev · In Progress · bubble follow-up from WS-1 review done; region-cost measurement to redo

---

## WS-20 · fsck's mascot stands on the neighbouring widget when its dock is at the screen top
- **Type:** Bug · **Severity:** Low · **Status:** Open · **Reporter:** QA (DeskSprite)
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
- **History:**
  - 2026-11-26 · QA (DeskSprite) · Open · filed from the DeskSprite exploratory session

## WS-21 · `ctx.host.open` needs no permission and opens any path (a .desktop file or script may launch)
- **Type:** Bug (security) · **Severity:** Medium · **Status:** Open · **Reporter:** Reviewer (via WS-1), filed by Dev
- **Observation:** `open` (`widgetsystem/server.py`) passes any string to `xdg-open`. On a `.desktop` file, a script
  or an executable, xdg-open may launch it, which is the same as `run` without the `shell` permission. The Navigator
  uses `open` for a repo URL and its own "Open folder" (a local path).
- **Acceptance:** `ctx.host.open` accepts only http(s) URLs (and mailto:); local paths need a permission or go
  through a shell-only route that the Navigator uses for folders. WIDGET_API's table says so.
- **History:**
  - 2026-11-26 · Dev · Open · filed from the WS-1 review

## WS-22 · `track()` keeps a cleanup entry for every timer or loop ever started
- **Type:** Bug (memory) · **Severity:** Low · **Status:** Open · **Reporter:** Reviewer (via WS-1), filed by Dev
- **Observation:** `ctx.every`/`ctx.after`/`ctx.raf` push their stop function into `inst.disposers` and never
  remove it when the timer fires or is stopped. Mochi starts a `ctx.raf` loop per trip and a `ctx.after` per squash
  and blink, so the list grows by thousands of entries over a long session (until the next remount). This existed
  before round 1.
- **Acceptance:** finished or stopped timers/loops drop their disposer (e.g. a Set, deleted on stop or fire); the
  list stays bounded over a long Mochi run.
- **History:**
  - 2026-11-26 · Dev · Open · filed from the WS-1 review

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
- **Type:** UX · **Severity:** Medium · **Status:** Open · **Reporter:** user (via PM)
- **Observation (user, 2026-11-27):** in ✦ → Navigator…, *Installed* search finds the clock, but *Browse* lists only
  2 widgets in total (CyberTasks, DeskSprite: the contents of `registry/index.json`), and searching "clock" there
  finds nothing. To a user, Browse looks broken or empty.
- **Acceptance:**
  - Searching in Browse also finds widgets that are already available (built-ins and installed ones), shown as
    "Built-in" / "Installed" with an Add action instead of Install, or Browse shows an explicit hint pointing to the
    Installed tab when a search matches only installed widgets.
  - An empty result says why ("No community widget matches 'clock'. The Clock is built in: Installed tab").
  - Browse explains briefly where its list comes from and how to submit a widget (link to docs/NAVIGATOR.md).
- **History:**
  - 2026-11-27 · PM · Open · filed from the user's test

## WS-25 · Widgets panel: show how many copies of each widget are on the desktop, with + and × buttons
- **Type:** Feature/UX · **Severity:** Medium · **Status:** Open · **Reporter:** user (via PM)
- **Observation (user, 2026-11-27):** in the ✦ Widgets gallery, the Add button adds another copy every time, but
  there is no way to remove one from there, and no sign of how many are already on the desktop.
- **Wanted:**
  - A widget with no copies shows the Add button as now.
  - With copies on the desktop, the card shows a counter (1, 2, 3…) with a **+** button (add another) and a **×**
    button (remove one; the most recently added, or ask which when several exist), per variant where variants exist.
  - Widgets that allow a single instance (`multiInstance: false`) show "On desktop" with × only.
  - Removing from the gallery asks for confirmation or offers undo, since the copy's storage is deleted.
- **Note:** this is the first piece of the Widget Manager (turn widgets on/off, per-copy controls, cost per widget).
- **History:**
  - 2026-11-27 · PM · Open · filed from the user's test

## WS-26 · Mochi drops off its porch (or a nest) when it follows fsck, and when a high nest moves back down
- **Type:** Bug · **Severity:** Low · **Status:** Open · **Reporter:** QA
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
- **History:**
  - 2026-11-27 · QA · Open · filed during the WS-2/WS-3 re-test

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
| hidden Mochi vs empty layer (WS-4) | 8 × 15 s | 1.28 / 0.57 | 1.28 / 0.83 | 1.25 / 0.68 | 17.3 / 17.5 | 62.8 / 61.2 | 0.90 / 0 | +0.71 ±0.26 |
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

