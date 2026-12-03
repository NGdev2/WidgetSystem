# WidgetSystem

**Desktop widgets that live on your wallpaper, not in your window list.** Glass or neon panels,
a task planner, and characters that walk across your screen, tear full-screen panels like paper
and get patched up by a grumpy repair daemon. Every widget is a small HTML/CSS/JS folder.

![WidgetSystem with the Night Cron theme: the stickman tears through a full-screen widget, and fsck patches the hole](docs/media/hero.gif)

- **Not an app you Alt-Tab to.** One transparent layer below all your windows: hidden from Alt-Tab,
  the taskbar and the overview. Clicks on empty space go to your desktop. "Hide widgets" takes the
  layer out of rendering, so hidden widgets cost next to nothing.
- **Themes.** **Night Cron** (default): dark maroon panels, red frames, cyan selection, cut corners,
  with its personality taken from computing culture (cron jobs, daemons, `EXIT 0`, and a daily
  "on this day in computing" line). **Glass**: frosted cards that follow your light/dark setting.
- **Living characters.** They walk on your widgets, sleep, talk, and react to what your computer
  is doing. When a widget goes full screen, they live *behind* it.
- **Run widgets standalone or together.** Every widget repo ships `./run.sh`; inside WidgetSystem
  you install them from the **Navigator**, each pinned to a reviewed commit (updates come only when
  a new commit has been reviewed).
- **Hot reload, a small API, no build step.** Write a widget in a folder, save, see it on your desktop.

## The cast

| | |
|---|---|
| **fsck** (built in) | The system's repair daemon, in a hi-vis vest that says `fsck`. It sleeps on its dock until cron wakes it. Then it patches torn panels, seals cracks after fights, moves lost objects to lost+found, offers to restart crashed widgets, and checks your CPU, memory, battery and widget alignment. It speaks in log lines and touches no files. |
| **Mochi** (built in) | A small blob that needs food and fun, follows fsck around "helping", and naps at night. |
| **[DeskSprite](https://github.com/NGdev2/DeskSprite)** (install from the Navigator, or run it standalone with `./run.sh`) | An Animator-vs-Animation stickman. Your installed apps come alive as characters. Draw weapons and fight him. Sometimes he tears his way through your full-screen widgets. |

![Orange rides a widget while it's dragged; Mochi gets fed](docs/media/mochi-and-orange.gif)

## Widgets

| | |
|---|---|
| **[CyberTasks](https://github.com/NGdev2/CyberTasks)** | Daily Jobs + Week Plan with routines (every day, days of the week, day of the month, yearly, one date), streaks and carry-over |
| clock, system monitor | built in |
| yours | `widgetctl new`, see [docs/WRITING_WIDGETS.md](docs/WRITING_WIDGETS.md) |

![CyberTasks: tick the day's jobs, then the 7-day schedule](docs/media/cybertasks.gif)

![Night Cron and Glass](docs/media/themes.png)

## Run

```bash
# Debian/Ubuntu (most of it is preinstalled on Ubuntu 22.04+):
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 git

git clone https://github.com/NGdev2/WidgetSystem && cd WidgetSystem
bin/widgetctl start              # or run it in the foreground: python3 -m widgetsystem
bin/widgetctl quit               # stop it
./install.sh                     # optional: widgetctl on your PATH + start at login
```

You need Linux with an X11 desktop (GNOME, Xfce, …) or GNOME on Wayland (through XWayland, which
GNOME runs by default), Python 3.10+, GTK 3 and WebKit2GTK 4.1 with the Python GObject bindings and
cairo. There are no pip packages. `git` is only needed to install widgets from the Navigator. The
local control port is 47800 (`--port N` picks another); it listens on 127.0.0.1 only and needs a token.
Tested on Ubuntu with GNOME on Wayland.

The widget layer covers your **primary monitor** only. With several monitors, widgets live on the
primary one. After a monitor or resolution change, widgets that would end up off screen are pulled
back within reach, and they return to their old spot when the bigger screen does.

- **✦ button** (bottom right): add widgets (the Widgets panel shows how many copies are on the desktop,
  with + and ×), open the Navigator (browse the widget index; built-ins and installed widgets are listed
  too), edit the layout, switch themes, hide all widgets.
- **Right-click a widget** for its menu. **Drag any empty spot** of a widget to move it (or Ctrl+drag
  anywhere on it). **Esc** leaves edit mode or full screen.
- **`widgetctl`**: `list · add <widget>[:variant] · install <id> · theme <id> · send <target> <json> · edit · snapshot out.png · log · new <id>`

![✦ → Navigator → install DeskSprite](docs/media/navigator.gif)

## Writing a widget

```bash
widgetctl new my-widget         # a working starter: widget.json, main.js, style.css, README, LICENSE
widgetctl path add my-widget    # register the folder, then
widgetctl add my-widget         # put it on the desktop; save any file to hot-reload
```

**[docs/WRITING_WIDGETS.md](docs/WRITING_WIDGETS.md)** goes from there to a widget in the Navigator:
debugging, theme variables and kit parts, storage, performance rules, permissions, standalone mode
(`widgetctl export-solo`), and how to get listed. The full API: [docs/WIDGET_API.md](docs/WIDGET_API.md).
Contributing to WidgetSystem itself: [CONTRIBUTING.md](CONTRIBUTING.md).

## How it works

```
python3 -m widgetsystem
 ├─ server.py     HTTP on 127.0.0.1 · JSON API (token) · server-sent events · widget files
 ├─ registry.py   finds widget folders, hot reload
 ├─ navigator.py  install / update / remove from the widget index
 └─ host_gtk.py   one transparent X11 window (XWayland on GNOME Wayland): at the bottom of the
                  window stack (on Wayland: above the desktop icons, below your apps), skip-taskbar,
                  click-through outside widgets (XShape input region), keyboard focus on click
shell/            the web runtime: frames, themes, layers (back · sheet · front), tickets, effects
themes/           night-cron, glass
widgets/          clock, sysmon, pet (Mochi), fsck
templates/starter the starter widget `widgetctl new` copies
```

The web runtime doesn't know which platform it runs on, so the same shell runs in a normal
browser for development (`widgetctl url`). A native Wayland (layer-shell), macOS or Windows host
would be a new host window that loads the same page.

## Why not Conky, Plasma widgets, Eww or AGS?

| Option | What it lacks |
|---|---|
| Conky | Text and graphics only. No real UI or interactivity |
| KDE Plasma widgets | Only work inside Plasma |
| GNOME extensions / Cinnamon desklets | Tied to one desktop, and they break between versions |
| Eww, AGS/Astal, Quickshell | Built on Wayland layer-shell (not supported by GNOME), and aimed at status bars |
| Übersicht, Rainmeter | macOS and Windows only |

Not affiliated with CD PROJEKT RED. The Night Cron theme is inspired by the look of Cyberpunk-style
UIs. Its fonts are Rajdhani and Share Tech Mono (SIL OFL).

## License

MIT, see [LICENSE](LICENSE). The fonts in `themes/night-cron/fonts/` (Rajdhani, Share Tech Mono) are under the
SIL Open Font License; their licence texts are next to them.
