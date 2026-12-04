# Writing your first widget

From an empty folder to a widget in everyone's Navigator. A widget is a small folder of HTML, CSS and
JavaScript: no build step, no npm. The full reference is [WIDGET_API.md](WIDGET_API.md); this guide is
the path through it.

You need WidgetSystem running (`bin/widgetctl start`, see the [README](../README.md#run)). Below,
`widgetctl` means `bin/widgetctl` in your WidgetSystem checkout, or just `widgetctl` if you ran
`./install.sh`.

## 1. Create it

```bash
widgetctl new my-widget                    # in ./my-widget
widgetctl new my-widget ~/code/my-widget --name "My Widget"
```

The id is what the registry and the Navigator know your widget by: lowercase letters, digits and `-`,
starting with a letter or a digit. `new` refuses a folder that already has files in it.

You get a working starter, a click counter that remembers its count:

```
my-widget/
  widget.json   the manifest: id, name, size, frame, settings, permissions
  main.js       mount(ctx) runs once per instance on the desktop
  style.css     your styles; they only apply inside your widget
  README.md     for your repository
  LICENSE       MIT; replace "Your Name"
  .gitignore
```

## 2. Run it, with hot reload

```bash
widgetctl path add my-widget    # once: WidgetSystem now scans this folder
widgetctl add my-widget         # put an instance on the desktop
```

Edit a file and save: every instance of the widget remounts within about a second (not for `.md`, `.txt`
and `.log` files, or inside `docs/`, `tracker/`, `test/`, `tests/` and `solo/`). Position, size,
settings and storage are kept. Right-click the widget for its menu (settings, reload, remove).

## 3. Debug it

- `widgetctl url` prints a URL for the same shell in a normal browser. Open it in Chrome or Firefox for
  full devtools. Your widget runs there exactly as on the desktop.
- `widgetctl devtools` opens the WebKit inspector on the real desktop window.
- `ctx.log(...)` writes to the browser console and to the log. `widgetctl log -n 100` prints the log,
  `widgetctl log -f` follows it. Mount errors and uncaught exceptions are there too, and the frame shows
  the error with a Reload button.
- `widgetctl snapshot out.png` renders the widget layer to a PNG, even when windows cover the desktop.
- `widgetctl eval '<js>'` runs JavaScript in the shell page. Your widget's content is in
  `document.querySelector('[data-id=<instance id>] .ws-content').shadowRoot` (`widgetctl list` shows
  instance ids).

## 4. The manifest

The starter's `widget.json`:

```json
{
  "id": "my-widget",
  "name": "My Widget",
  "version": "0.1.0",
  "description": "A starter widget: a click counter that remembers its count.",
  "icon": "🧩",
  "entry": "main.js",
  "size": { "w": 240, "h": 170, "minW": 180, "minH": 140 },
  "frame": { "look": "glass", "showTitle": true, "title": "My Widget" },
  "permissions": [],
  "settings": [
    { "key": "goal", "type": "number", "label": "Confetti every", "min": 2, "max": 50, "step": 1, "default": 10 }
  ]
}
```

| field | what it does |
|---|---|
| `id`, `name`, `version`, `description`, `icon` | how the gallery and the Navigator show it. `icon` is an emoji or a relative image path |
| `entry` | the ES module with `mount` (default `main.js`). `style.css` is picked up by itself |
| `size` | default size of a new instance, its limits, and `resizable` |
| `frame` | the default look: `glass`, `tint`, `solid` or `clear` (nothing: for creatures), the title, padding, radius… The user can change it per instance |
| `settings` | fields for the auto-generated settings dialog: `string`, `number`, `boolean`, `select`, `color` |
| `permissions` | `shell` and/or `network`, only if you call `ctx.host.run` / `ctx.host.fetch` (section 8) |
| `variants` | several gallery entries from one folder (for example a day and a week view) |
| `expandable`, `multiInstance` | can go full screen; more than one copy allowed (both default to true) |

All fields: [WIDGET_API.md §2](WIDGET_API.md#2-manifest-widgetjson).

## 5. `ctx` essentials

`mount(ctx)` gets one object with everything. The ones you'll use first:

```js
export function mount(ctx) {
  ctx.root.innerHTML = '<div class="ws-big"></div>';     // your content, inside a shadow root
  const n = ctx.storage.get('n', 0);                       // per-instance storage, saved to disk
  ctx.storage.set('n', n + 1);
  ctx.root.querySelector('.ws-big').textContent = `Mounted ${n + 1} times`;
  ctx.on('settings', (s) => { /* the user saved the settings dialog: re-render */ });
  ctx.menu.add({ label: 'Say hi', action: () => ctx.say('Hi!') });   // right-click menu + speech bubble
}
```

- **Content:** `ctx.root` (your element), `ctx.settings`, `ctx.setSetting(key, value)`,
  `ctx.asset('img/x.png')` for files in your folder.
- **Storage:** `ctx.storage.get/set/delete/all` is per instance; `ctx.shared` is the same API shared by
  all instances of your widget (the others get a `shared` event). Reads are synchronous; writes are
  saved to disk shortly after.
- **Frame:** `ctx.frame.setTitle()`, `.resize()`, `.expand()`, `.collapse()`, `.getRect()`.
- **Events:** `ctx.on(name, fn)` for `settings`, `resize`, `theme`, `visibility`, `message`, `key`,
  `pointer`, … It returns an `off()` function.
- **Timers:** `ctx.every(ms, fn)`, `ctx.after(ms, fn)`, `ctx.raf(fn, {fps})`. Use these, not
  `setInterval` or `window.addEventListener`: they're cleaned up on hot reload and removal. Listeners
  on your own elements go away with them.
- **Fun:** `ctx.say(text)`, `ctx.particles.burst({preset: 'confetti'})`,
  `ctx.overlay.create()` for things that leave the box.
- **Host:** `ctx.host.notify()`, `ctx.host.stats()`, `ctx.host.open(url)`, and the two that need a
  permission, `ctx.host.fetch()` and `ctx.host.run()`.

## 6. Look right in every theme

WidgetSystem has two themes, **Night Cron** (dark maroon, red frames, cut corners) and **Glass**
(frosted cards that follow the system light/dark setting). Users switch with the ✦ menu or
`widgetctl theme glass`. Build on the theme's variables and kit classes and you don't have to design
for each one:

```css
.count { color: var(--ws-fg-strong); }
.hint  { color: var(--ws-fg-muted); }
.card  { background: var(--ws-panel-bg); border: 1px solid var(--ws-border); border-radius: var(--ws-radius-sm); }

/* an optional touch for one theme */
.ws-root[data-theme="night-cron"] .count { font-family: var(--ws-font-mono); text-shadow: 0 0 14px var(--ws-glow); }
```

```html
<button class="ws-btn primary">Save</button> <button class="ws-btn">Cancel</button>
<div class="ws-seg"><i class="on"></i><i class="on"></i><i></i></div>
<span class="ws-tag accent">new</span>
```

Never hard-code colours for text and backgrounds: what's readable in dark Night Cron isn't in light
Glass. Check both: `widgetctl theme glass`, then `widgetctl theme night-cron`. The variables and kit
classes: [WIDGET_API.md, Theme](WIDGET_API.md#theme).

## 7. Performance rules

All widgets share one full-screen transparent window. **Any visible change in any widget repaints that
window, and each paint per second costs about 1 % of a core** (the web process, our host and the X
server together). A widget that changes something 10 times a second costs about 9 % of a core; at 60
a second the rate limit (50 paints/s) caps it at about 45 %. So:

1. **No idle loops.** A widget that shows nothing new does nothing: no `ctx.raf` or `ctx.every` just to
   check whether something changed. Render when an event says so (a click, `settings`, `shared`,
   `message`). The starter has no loop at all.
2. **Write to the DOM only when the value changed.** Setting the same text or `transform` again still
   repaints. Compare first, as the starter does.
3. **Tick as slowly as you can.** A clock needs `ctx.every(1000)` and repaints once a minute without
   seconds. Animations: `ctx.raf(fn, {fps: 30})`, and stop the loop when nothing moves.
4. **No infinite CSS animations** (or use `steps(n)` so they repaint a few times a second). No
   `backdrop-filter` or `filter: blur()` on things that move.
5. **Pause when hidden:** the `visibility` event tells you when the user hid the widgets.

**Measure it.** Start an instance with the host's paint counter on, leave your widget alone, and read
the count twice:

```bash
widgetctl stop
WIDGETSYSTEM_PERF_FRAMES=/tmp/frames.json widgetctl start
cat /tmp/frames.json; sleep 30; cat /tmp/frames.json      # {"draw": N}: paints so far
```

An idle widget should add **0 paints** in those 30 s (keep the mouse away from the widgets; hovering
repaints too). Close other animated widgets first, or measure an empty desktop for comparison. How the
project measures CPU and GPU, and what's allowed: [PERFORMANCE.md](PERFORMANCE.md).

## 8. Permissions

Most widgets need none. Two exist:

| permission | allows | example |
|---|---|---|
| `network` | `ctx.host.fetch(url)`: a fetch from the host, with no CORS limits | a weather widget |
| `shell` | `ctx.host.run(cmd)`: any shell command, as the user | a widget that shows `git status` |

Declare them in `widget.json` (`"permissions": ["network"]`). The Navigator shows them and asks the user
before installing a widget that wants `shell` or `network`; an update that adds one asks again.

Permissions say what you intend; they are not a sandbox. Every widget runs in the same page with full
access, which is why listed widgets are reviewed (section 11). Ask only for what you use.

## 9. Standalone mode

Your widget can also run without a WidgetSystem install:

```bash
widgetctl export-solo my-widget     # writes my-widget/run.sh and a copy of the runner in my-widget/solo/
cd my-widget && ./run.sh            # ./run.sh stop · ./run.sh theme glass · ./run.sh log
```

Solo mode shows only your widget (one instance per variant), on its own port and with its own data, so
it can run next to a full WidgetSystem. Set `"theme": "glass"` or `"night-cron"` in `widget.json` for
its default look. Commit `run.sh` and `solo/` so people can clone and run; run `export-solo` again to
update the bundled runner.

## 10. Beyond the box: layers, actors, tickets

For creatures and desktop toys (see Mochi, fsck and DeskSprite):

- **Overlays** leave the frame: `ctx.overlay.create({interactive: true})` gives an element in window
  coordinates that can walk over other widgets. Use `"look": "clear"` for the home widget and
  `ctx.desktop.widgets()` to find things to stand on.
- **Layers:** when a widget goes full screen it becomes the *sheet*. Overlays in the `back` layer are
  behind it, `front` is above it; `el.setLayer()` moves between them (climbing through a hole).
- **Actors:** pass `actor: {role, name, kind}` to `overlay.create` and other widgets see your creature
  in `ctx.desktop.actors()`.
- **Tickets** are work orders any widget can file and any widget can fix: a `tear` cuts a hole in the
  sheet, `crack`, `orphan`, `error` and others are jobs for a repair creature like fsck. The host
  enforces the rules (no tears near the pointer, caps, timeouts).

All of it: [WIDGET_API.md, Layers, sheets, tickets & actors](WIDGET_API.md#layers-sheets-tickets--actors-api-v2).

## 11. Publish and get listed

**Your repository.** One repo per widget, like
[CyberTasks](https://github.com/NGdev2/CyberTasks) and [DeskSprite](https://github.com/NGdev2/DeskSprite):
a public GitHub repo with `widget.json` at the root, a README with a screenshot, the LICENSE, and
`run.sh` + `solo/` if you want people to run it without WidgetSystem. You own the code; the Navigator
only lists it.

**The Navigator index** is [`registry/index.json`](../registry/index.json) in WidgetSystem. Each entry
pins one reviewed commit of your repo. The Navigator installs exactly that commit, and **Update** moves
users only to the commit in a newer index, never straight to your latest push.

```json
{
  "id": "my-widget",
  "name": "My Widget",
  "description": "One or two sentences: what it does.",
  "repo": "https://github.com/you/my-widget",
  "sha": "0123456789abcdef0123456789abcdef01234567",
  "version": "0.1.0",
  "author": "you",
  "icon": "🧩",
  "tags": ["productivity"],
  "permissions": [],
  "variants": []
}
```

- `id` and `permissions` must match your `widget.json` at that commit. `repo` is
  `https://github.com/<owner>/<repo>` and nothing else. `sha` is the full 40-character, lowercase
  commit hash (an entry without one can't be installed). `version` is the release users see; keep it
  equal to the `version` in `widget.json` at that commit.
- **To get listed:** open a pull request on WidgetSystem that adds your entry. Push the commit first,
  then copy its hash (`git rev-parse HEAD`).
- **To release an update:** a pull request that changes `sha` and `version`. Reviewers read the diff
  between the old and the new commit (`https://github.com/you/my-widget/compare/<old>...<new>`), so
  small, focused releases get merged faster.
- **Test your entry first:** `widgetctl stop`, then
  `WIDGETSYSTEM_INDEX_URL=file:///path/to/WidgetSystem/registry/index.json widgetctl start`
  runs WidgetSystem on your edited index (a running instance ignores the new environment; https:// and file:// only); then `widgetctl install my-widget` as users will.
- After the merge, the widget shows up in everyone's Navigator within an hour (↻ refreshes it at once).

Widgets you add with `widgetctl path add` keep working as before. They're your own folders, outside
the review, at your own risk.

### Review checklist

Reviewers check every new entry and every diff between pinned commits:

- **It works:** installs from the pinned commit, mounts without errors in both themes, `widget.json`
  passes the loader (`id` matches the entry), the README says what it does.
- **It's honest:** it does what the description says. The permissions are the ones it uses, and each
  `shell` or `network` use is explained in the README.
- **It's cheap:** 0 paints while idle, no loop that runs when nothing changes, loops stopped while
  hidden (section 7).
- **It stays in its lane:** it uses `ctx` and its own shadow root only; no reaching into the shell
  page, other widgets' DOM or storage, or the core's API directly; it cleans up with `ctx` timers and
  events.

**Not allowed:**

- code that's obfuscated or minified without its source, or that loads and runs code at runtime
  (remote scripts, `eval` of fetched text, `new Function` on downloaded data);
- sending data anywhere the README doesn't mention: no tracking or analytics without consent;
- touching the user's files, or running commands, beyond what the README explains and the permission
  declares;
- reading or changing other widgets' data or the shell's state;
- secrets in the repository (API keys, tokens), ads, crypto mining, and anything harmful or illegal.

A widget that breaks these rules after it's listed is removed from the index.
