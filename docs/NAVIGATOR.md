# Navigator

The Navigator is WidgetSystem's widget browser, like an editor's extensions view. It lists the
widgets you have and the ones in the public index, and installs, updates and removes them.

Every widget in the index is pinned to one **reviewed commit**. Install checks out exactly that commit,
and Update moves only to the commit a newer index pins, never to the author's latest push. Cards show
where the code comes from: `✓ reviewed · v0.1.1 · 3bec818` for a pinned index widget, `your folder ·
not reviewed` for a folder you registered yourself.

Open it from the **✦** menu (**Navigator…**) or with `widgetctl navigator`.

- **Installed** lists every widget WidgetSystem found: built-ins, your installs, and your own folders (`widgetctl path add`).
- **Browse** lists the public index plus the widgets already on this computer (marked *Built-in*,
  *Installed* or *Your folder*, with **Add to desktop** instead of **Install**), so a search there finds
  everything. Widgets that aren't public yet show as *Coming soon*.
- Select a card to see its details: description, variants, permissions, repository and local
  path. **Add to desktop** has one button per variant (for example *Daily Jobs* and *Weekly Schedule*).
- **↻** reloads the index. *Update available* means the index pins another commit than the one you
  have; checking needs no network.

From a terminal:

```
widgetctl browse [--refresh]     the index with installed state, reviewed and installed version + commit
widgetctl install <id> [--yes]   fetch the reviewed commit into ~/.local/share/widgetsystem/widgets/<id>
widgetctl update <id>            move an install to the commit the index pins now
widgetctl uninstall <id>         delete an install, or unregister a dev folder
widgetctl navigator              open the panel
```

## Where widgets come from

| source | where | update | remove |
|---|---|---|---|
| Built-in | `WidgetSystem/widgets/` | updates with WidgetSystem | not possible |
| Installed | `~/.local/share/widgetsystem/widgets/<id>` (`$XDG_DATA_HOME` is honored) | to the commit the index pins (refused if you changed files there) | deletes the folder. A symlink there is only unlinked |
| Your folder | a path registered with `widgetctl path add` (not reviewed) | you manage it | unregisters the path. Nothing is deleted |

Removing a widget closes its instances on the desktop. Its shared data
(`storage/w-<id>.json`) stays, so a reinstall picks up where you left off.

## The index

The index is `registry/index.json` in this repository:

```json
{
  "version": 1,
  "widgets": [
    {
      "id": "cybertasks",
      "name": "CyberTasks",
      "description": "Daily and weekly jobs with routines, in Night City style.",
      "repo": "https://github.com/NGdev2/CyberTasks",
      "sha": "41f8ff33e31d558759c2e0e3f1567703fe1a4997",
      "version": "0.1.0",
      "author": "NGdev2",
      "icon": "https://raw.githubusercontent.com/NGdev2/CyberTasks/main/assets/icon.svg",
      "tags": ["productivity", "tasks"],
      "permissions": [],
      "variants": ["day", "week"]
    }
  ]
}
```

| field | |
|---|---|
| `id` | must equal the `id` in the repo's `widget.json` (`[a-z0-9-]`) |
| `repo` | `https://github.com/<owner>/<repo>`, nothing else (no `.git`, no branch, no other hosts) |
| `sha` | the reviewed commit: the full 40-character, lowercase commit hash. An entry without a valid `sha` is listed as *unpinned* and can't be installed or updated |
| `version` | the release this commit is, as shown to users (`0.1.1`). Keep it equal to `version` in `widget.json` at that commit |
| `icon` | an emoji, or an `https://` image URL (shown before the widget is installed) |
| `permissions` | must list every permission the widget's `widget.json` asks for |
| `variants` | variant ids, for display before install |
| `private` | optional. `true` shows the entry as *Coming soon*, and it can't be installed |

The running WidgetSystem reads the index from
`https://raw.githubusercontent.com/NGdev2/WidgetSystem/main/registry/index.json` and caches it for
an hour in `~/.local/share/widgetsystem/navigator-index.json`. When GitHub can't be reached it uses
the cache. Without a cache it uses the `registry/index.json` in your checkout. The footer of the
panel tells you which copy you're seeing.

## Publishing a widget

Step by step, with a starter: [WRITING_WIDGETS.md](WRITING_WIDGETS.md).

1. Put your widget in a **public GitHub repository** with `widget.json` at the root (see
   [WIDGET_API.md](WIDGET_API.md)). You own it; the index only points to a commit of it.
2. Push the commit you want to release and copy its hash (`git rev-parse HEAD`).
3. Open a pull request on WidgetSystem that adds your entry to `registry/index.json`, with that `sha`
   and its `version`. Use the same `id` as your `widget.json` and list the same `permissions`.
4. Once it is merged, it appears in everyone's Navigator within an hour (or right away with ↻).

**Releasing an update** is a pull request that changes `sha` and `version`. Reviewers read the diff from
the last pinned commit to the new one (`https://github.com/<you>/<repo>/compare/<old>...<new>`), so small
releases get merged faster. Pushing to your repository alone changes nothing for users. If an update adds
the `shell` or `network` permission, the entry must list it, and users have to accept it.

**Test your entry before the pull request:** stop any running instance (`widgetctl stop`; `start` on a running
one ignores the new environment), start one with your edited index (an `https://` or `file://` URL; other
schemes are refused), then install and update from it as users will.

```bash
widgetctl stop
WIDGETSYSTEM_INDEX_URL=file:///path/to/WidgetSystem/registry/index.json widgetctl start
widgetctl browse && widgetctl install <id>
```

The override is read fresh on every request and never cached; the Navigator's footer says
"test index" while it is on.

### Review checklist

For every new entry and every diff between pinned commits, reviewers check that:

- the pinned commit installs, mounts without errors in Night Cron and Glass, and its `widget.json`
  passes the loader with the same `id` and permissions as the entry (and, ideally, the same `version`);
- it does what the description says, and every `shell` or `network` use is explained in its README;
- it costs nothing while idle (0 paints, no loop that runs when nothing changes; see
  [PERFORMANCE.md](PERFORMANCE.md));
- it only uses `ctx` and its own shadow root: it doesn't reach into the shell page, other widgets' DOM
  or storage, or the core's API.

Not allowed: obfuscated or minified code without its source; loading and running code at runtime
(remote scripts, `eval` or `new Function` on fetched text); sending data anywhere the README doesn't
mention, or tracking without consent; touching files or running commands beyond what the README
explains and the permissions declare; secrets in the repository; ads, crypto mining, or anything harmful.
A listed widget that breaks these rules is removed from the index.

## Security

- The panel and `widgetctl` only send a widget **id**. The git URL and the commit always come from
  the index, and only `https://github.com/<owner>/<repo>` URLs are accepted.
- Only the pinned commit is fetched. `git` runs directly (no shell), with a timeout and without
  credential prompts: `git init`, `git remote add origin <repo>`,
  `git fetch --depth 1 --no-tags origin <sha>`, then `git -c core.hooksPath=/dev/null checkout --detach <sha>`.
  Submodules are never initialised. The result must be exactly `<sha>`. It goes into a hidden folder
  first and is moved into place only after its `widget.json` passes the checks. Otherwise it is deleted.
- The installed commit and version are recorded in `.git/widgetsystem-pin.json` in the install
  (outside the working tree).
- **Nothing from a fetched repository is executed by the installer.** No install scripts, no
  hooks, no npm. A widget's code only runs later, inside the shell page, like every other widget.
- A widget whose `widget.json` asks for permissions its index entry doesn't declare is refused.
  `shell` and `network` need an explicit confirmation that names them, in the panel, at the
  `[y/N]` prompt, or with `--yes`. The server enforces this too.
- **Update** fetches the commit the index pins now and checks its `widget.json` before checking it out
  (`git fetch --depth 1 origin <sha>`, `git checkout --detach <sha>`). That way, a new dangerous
  permission is caught before hot reload would load the code. It never pulls a branch. It only touches
  installs whose `origin` is the index entry's GitHub https URL.
- **Update refuses a checkout you changed**, edited or added files, or commits on top of the installed
  one, and tells you so instead of overwriting your work. Undo the changes (`git checkout .`) or
  remove and reinstall the widget. Installs from before pinning (on a branch, no pin file) update to the
  pinned commit like any other.
- **Remove** only deletes folders that resolve to a path inside the user widgets folder.
  Built-ins are never touched. Dev folders are only unregistered.
- Widgets aren't sandboxed from each other or from the page. Only install widgets whose
  authors you trust, as with editor extensions.

## Server API

`POST /api/nav.<op>` (token-protected), or `ctl.nav.<op>` from widgetctl. Errors come back as
`{ok: false, error}` with a readable message.

| op | params | returns |
|---|---|---|
| `index` | `{refresh?, checkUpdates?}` | `{widgets: [...], source: remote\|cache\|local\|override, fetchedAt, error, userWidgets}`. Each widget is its index entry (`sha` or `null`, `indexVersion`) plus `installed`, `source` (`builtin`\|`user`\|`dev`), `version` (from `widget.json`), `path`, `updatable`, `updateAvailable`, `installedSha`, `installedVersion`, `pinned`, `inIndex`, `linked`, `devPath`, `localIcon`, `manifestPermissions`, `variantInfo`. Installed widgets that aren't in the index appear with `inIndex: false` |
| `install` | `{id, acceptPermissions?}` | the merged widget entry |
| `update` | `{id, acceptPermissions?}` | `{updated, from, to, version, widget}` |
| `remove` | `{id}` | `{removed: [ids], kind: deleted\|unlinked\|unregistered, path}` |

Events: `widgets` after every change, `widget-changed` after an update, and `widget-removed`
`{id}` for each widget that was uninstalled. The shell closes that widget's instances.
