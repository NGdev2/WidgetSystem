#!/usr/bin/env python3
"""Minimal stand-in for the desktop host (widgetsystem/host_gtk.py) for floor experiments.

One transparent, undecorated, click-through GTK3 window with a WebKit2GTK 4.1 view, set up like the
real host, showing a page that changes one element at a fixed rate. It lets tools/perf/floor_run.py
vary what the real host can't switch at run time: window size, hardware-acceleration policy and the
GDK backend (XWayland vs native Wayland).

  probe.py --size full|WxH [--pos X,Y] [--accel always|never|ondemand] [--mode box|canvas|fullcanvas|move]
           [--px 20] [--fps 30]
stdin commands: "on" (start changing), "off" (stop), "quit". The window takes no input at all
(empty input region), so it never steals a click even when it sits above other windows.
"""
import argparse
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--size", default="full")
ap.add_argument("--pos", default=None)
ap.add_argument("--accel", default="always", choices=["always", "never", "ondemand"])
ap.add_argument("--mode", default="box", choices=["box", "canvas", "fullcanvas", "move"])
ap.add_argument("--px", type=int, default=20)
ap.add_argument("--fps", type=float, default=30)
ap.add_argument("--move-window", action="store_true", help="move the whole window 2 px per change (a creature window following its creature)")
args = ap.parse_args()
os.environ.setdefault("GDK_BACKEND", "x11")

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
gi.require_foreign("cairo")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk, WebKit2  # noqa: E402

PAGE = """<!doctype html><html><head><style>html,body{margin:0;background:transparent;overflow:hidden}
#e{position:absolute;left:%(x)dpx;top:%(y)dpx}</style></head><body><div id="e"></div><script>
const mode = '%(mode)s', px = %(px)d, fps = %(fps)f;
const e = document.getElementById('e');
let tick, k = 0, timer = 0;
const color = () => ((k ^= 1) ? '#ff3b30' : '#34c759');
if (mode === 'box' || mode === 'move') {
  e.innerHTML = `<div style="width:${px}px;height:${px}px;background:#ff3b30"></div>`;
  const b = e.firstChild;
  tick = mode === 'box' ? () => { b.style.background = color(); } : () => { k = (k + 1) %% 40; b.style.transform = `translateX(${k}px)`; };
} else if (mode === 'canvas') {
  e.innerHTML = `<canvas width="${px}" height="${px}"></canvas>`;
  const g = e.firstChild.getContext('2d');
  tick = () => { g.fillStyle = color(); g.fillRect(0, 0, px, px); };
} else {
  const W = innerWidth, H = innerHeight;
  e.style.left = e.style.top = '0px';
  e.innerHTML = `<canvas width="${W}" height="${H}"></canvas>`;
  const g = e.firstChild.getContext('2d');
  tick = () => { g.clearRect(0, 0, W, H); g.fillStyle = color(); g.fillRect(%(x)d, %(y)d, 20, 20); };
}
window.setRun = (on) => { clearInterval(timer); timer = on ? setInterval(tick, 1000 / fps) : 0; return on; };
</script></body></html>"""


def main():
    win = Gtk.Window(title="ws-perf-probe")
    win.set_decorated(False)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_keep_below(True)
    win.set_accept_focus(False)          # never take the keyboard from the user's apps
    win.set_focus_on_map(False)
    win.set_resizable(False)
    win.stick()
    win.set_app_paintable(True)
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        win.set_visual(visual)
    display = Gdk.Display.get_default()
    mon = display.get_primary_monitor() or display.get_monitor(0)
    wa = mon.get_workarea()
    if args.size == "full":
        w, h, x, y = wa.width, wa.height, wa.x, wa.y
    else:
        w, h = (int(v) for v in args.size.split("x"))
        x, y = wa.x + wa.width - w - 40, wa.y + 200
    if args.pos:
        x, y = (int(v) for v in args.pos.split(","))
    win.move(x, y)
    win.set_size_request(w, h)
    win.resize(w, h)
    # the changing element sits near the window's centre (inside the window for every size we test)
    ex, ey = max(0, w // 2 - args.px // 2), max(0, h // 2 - args.px // 2)

    settings = WebKit2.Settings()
    settings.set_hardware_acceleration_policy({
        "always": WebKit2.HardwareAccelerationPolicy.ALWAYS, "never": WebKit2.HardwareAccelerationPolicy.NEVER,
        "ondemand": WebKit2.HardwareAccelerationPolicy.ON_DEMAND}[args.accel])
    view = WebKit2.WebView.new_with_settings(settings)
    view.set_background_color(Gdk.RGBA(0, 0, 0, 0))
    win.add(view)
    frames = os.environ.get("WIDGETSYSTEM_PERF_FRAMES")    # count paints like the host's opt-in hook
    if frames:
        paints = [0]
        view.connect("draw", lambda *_: paints.__setitem__(0, paints[0] + 1) or False)

        def dump():
            with open(frames + ".tmp", "w") as f:
                f.write(f'{{"draw": {paints[0]}}}')
            os.replace(frames + ".tmp", frames)
            return True
        GLib.timeout_add(250, dump)
    win.connect("destroy", lambda *_: Gtk.main_quit())

    def no_input(*_):
        win.input_shape_combine_region(cairo.Region())   # click-through everywhere
    win.connect("realize", no_input)
    view.load_html(PAGE % {"x": ex, "y": ey, "mode": args.mode, "px": args.px, "fps": args.fps}, "http://localhost/")
    win.show_all()
    no_input()

    mover, pos = [0], [0]

    def on_stdin(src, cond):
        line = sys.stdin.readline()
        if not line or line.strip() == "quit":
            Gtk.main_quit()
            return False
        cmd = line.strip()
        if cmd in ("on", "off"):
            view.evaluate_javascript(f"setRun({'true' if cmd == 'on' else 'false'})", -1, None, None, None, None, None)
            if args.move_window:
                if mover[0]:
                    GLib.source_remove(mover[0])
                    mover[0] = 0
                if cmd == "on":
                    def step():
                        pos[0] = (pos[0] + 2) % 200
                        win.move(x - pos[0], y)
                        return True
                    mover[0] = GLib.timeout_add(int(1000 / args.fps), step)
        print(f"ok {cmd}", flush=True)
        return True
    GLib.io_add_watch(GLib.IOChannel.unix_new(sys.stdin.fileno()), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, on_stdin)
    print(f"ready {w}x{h}+{x}+{y} backend={os.environ.get('GDK_BACKEND')} accel={args.accel}", flush=True)
    Gtk.main()


if __name__ == "__main__":
    main()
