"""Desktop host for Linux/X11: one transparent, undecorated WebKit window that lives
below all normal windows, is hidden from Alt-Tab/taskbar/overview, and only accepts
mouse input where widgets actually are (XShape input region). Everything else
clicks through to the desktop.
"""
import ctypes
import os

WAYLAND_SESSION = bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"
# Opt-in for tools/promo: WIDGETSYSTEM_STUDIO="WxH" makes the layer an opaque, always-on-top WxH window centred
# on the monitor, with WIDGETSYSTEM_STUDIO_BACKDROP (a PNG) painted behind the widgets, so a recording of that
# area shows nothing of the real desktop. It takes no real pointer input and doesn't track the pointer. Off unless set.
STUDIO = os.environ.get("WIDGETSYSTEM_STUDIO")
# On Wayland sessions (e.g. GNOME Wayland) run through XWayland: Wayland ignores keep-below,
# skip-taskbar and window positioning, which is exactly what a desktop layer needs.
os.environ.setdefault("GDK_BACKEND", "x11")

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("WebKit2", "4.1")
gi.require_foreign("cairo")
import cairo  # noqa: E402
from gi.repository import Gdk, GdkX11, GLib, Gtk, WebKit2  # noqa: E402,F401  (GdkX11: Gdk.Window.get_xid)


class GtkHost:
    def __init__(self, app):
        self.app = app
        self._region_key = None
        self._back_timer = 0
        self._xlib = None           # (libX11, Display*) for focus without raising (Wayland), False if unavailable
        self.studio = None
        self.win = Gtk.Window(title="WidgetSystem")
        self.win.set_wmclass("widgetsystem", "WidgetSystem")
        self.win.set_decorated(False)
        self.win.set_skip_taskbar_hint(True)
        self.win.set_skip_pager_hint(True)
        if STUDIO:
            w, h = (int(v) for v in STUDIO.lower().split("x"))
            back = os.environ.get("WIDGETSYSTEM_STUDIO_BACKDROP")
            self.studio = (w, h, cairo.ImageSurface.create_from_png(back) if back else None)
            self.win.set_keep_above(True)
            self.win.connect("draw", self._studio_draw)
        elif WAYLAND_SESSION:
            self.win.connect("map-event", lambda *_: self._send_to_back_soon(300))
        else:
            self.win.set_keep_below(True)
        self.win.set_resizable(False)
        self.win.stick()
        self.win.set_app_paintable(True)

        screen = self.win.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.win.set_visual(visual)
        else:
            app.log("[host] warning: no compositing / RGBA visual, transparency unavailable")

        self._place()
        screen.connect("monitors-changed", lambda *_: self._place(notify=True))
        self.win.connect("configure-event", self._on_configure)

        settings = WebKit2.Settings()
        settings.set_enable_developer_extras(True)
        settings.set_enable_write_console_messages_to_stdout(app.debug)
        settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ALWAYS)
        # WebKit's own storage (localStorage, HTTP cache) in WidgetSystem's folders, not in "$XDG_DATA_HOME/<program
        # name>" (`__main__.py` under python -m, shared with any such app). Solo mode thus stays separate without
        # overriding XDG_DATA_HOME (WS-11, WS-18 item 7).
        from . import config
        data = WebKit2.WebsiteDataManager(base_data_directory=str(config.DATA_DIR / "webkit"),
                                          base_cache_directory=str(config.CACHE_DIR / "webkit"))
        self.view = WebKit2.WebView(web_context=WebKit2.WebContext.new_with_website_data_manager(data), settings=settings)
        self.view.set_background_color(Gdk.RGBA(0, 0, 0, 0))
        self.view.connect("context-menu", lambda *_: True)  # the shell draws its own menus
        self.view.connect("web-process-terminated", self._on_crash)
        # A click on a widget should give the layer keyboard focus (typing, Esc). Connected on
        # the view because WebKit consumes the press before the window would see it.
        self.view.connect("button-press-event", self._on_press)
        self.win.add(self.view)
        self.win.connect("destroy", lambda *_: Gtk.main_quit())
        self.win.connect("realize", lambda *_: self._apply_region([], False))

        # Opt-in for tools/perf: count the window's paints (frames handed to the X server) into a file.
        # Off unless WIDGETSYSTEM_PERF_FRAMES names that file: then nothing is connected.
        if os.environ.get("WIDGETSYSTEM_PERF_FRAMES"):
            self._perf_paints = 0
            self.view.connect("draw", self._perf_count)
            GLib.timeout_add(250, self._perf_dump, os.environ["WIDGETSYSTEM_PERF_FRAMES"])
        self.view.load_uri(f"http://127.0.0.1:{app.port}/?token={app.token}&host=gtk")
        self.win.show_all()
        self._apply_region([], False)

    def _place(self, notify=False):
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        if self.studio:
            geo = mon.get_geometry()
            w, h = self.studio[:2]
            self._studio_geom(geo.x + (geo.width - w) // 2, geo.y + (geo.height - h) // 2, mon.get_scale_factor())
            self.win.move(*self.geom["origin"].values())
            self.win.set_size_request(w, h)
            self.win.resize(w, h)
            if notify:
                self.app.bus.emit("host", self.info())
            return
        # Use the work area (not the full monitor): an undecorated screen-sized window
        # would be treated as fullscreen by Mutter and jump above everything.
        wa, geo = mon.get_workarea(), mon.get_geometry()
        self.geom = {"origin": {"x": wa.x, "y": wa.y}, "size": {"w": wa.width, "h": wa.height},
                     "monitor": {"x": geo.x, "y": geo.y, "w": geo.width, "h": geo.height},
                     "scale": mon.get_scale_factor()}
        self.win.move(wa.x, wa.y)
        self.win.set_size_request(wa.width, wa.height)
        self.win.resize(wa.width, wa.height)
        if notify:
            self.app.bus.emit("host", self.info())

    # The window manager may shift the window away from panels and docks (top bar, Ubuntu dock)
    # without shrinking it, even when the reported work area is the whole monitor. Fit the window
    # to the visible part of the monitor from wherever it actually landed.
    def _on_configure(self, _win, ev):
        gw = self.win.get_window()
        if gw is None:
            return False
        _, x, y = gw.get_origin()            # root coordinates (ev.x/ev.y are relative to the WM frame)
        if self.studio:
            if (x, y) != tuple(self.geom["origin"].values()):
                self._studio_geom(x, y, self.geom["scale"])
                GLib.idle_add(lambda: self.app.bus.emit("host", self.info()) and False)
            return False
        geo = self.geom["monitor"]
        w, h = geo["x"] + geo["w"] - x, geo["y"] + geo["h"] - y
        if w > 200 and h > 200 and (ev.width, ev.height) != (w, h):
            self.win.set_size_request(w, h)
            self.win.resize(w, h)
        if (x, y, ev.width, ev.height) != (self.geom["origin"]["x"], self.geom["origin"]["y"], self.geom["size"]["w"], self.geom["size"]["h"]):
            self.geom["origin"] = {"x": x, "y": y}
            self.geom["size"] = {"w": ev.width, "h": ev.height}
            GLib.idle_add(lambda: self.app.bus.emit("host", self.info()) and False)
        return False

    def info(self):
        return {"kind": "gtk-x11", **self.geom}

    # studio mode (tools/promo): the window is the whole "monitor"
    def _studio_geom(self, x, y, scale):
        w, h = self.studio[:2]
        self.geom = {"origin": {"x": x, "y": y}, "size": {"w": w, "h": h},
                     "monitor": {"x": x, "y": y, "w": w, "h": h}, "scale": scale}

    def _studio_draw(self, win, cr):
        back = self.studio[2]
        if back:
            cr.scale(win.get_allocated_width() / back.get_width(), win.get_allocated_height() / back.get_height())
            cr.set_source_surface(back, 0, 0)
        else:
            cr.set_source_rgb(0.05, 0.02, 0.04)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        return False

    def _perf_count(self, *_):
        self._perf_paints += 1
        return False

    def _perf_dump(self, path):
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            f.write(f'{{"draw": {self._perf_paints}}}')
        os.replace(tmp, path)
        return True

    def _on_crash(self, view, reason):
        self.app.log(f"[host] web process terminated ({reason}), reloading")
        GLib.timeout_add(1000, lambda: (view.reload(), False)[1])

    # called from HTTP threads
    def set_input_region(self, rects, full):
        GLib.idle_add(self._apply_region, rects, full)

    def show_devtools(self):
        GLib.idle_add(lambda: self.view.get_inspector().show())

    # Global pointer: X11 lets us read the cursor even where the window is click-through.
    def set_pointer_tracking(self, on):
        GLib.idle_add(self._set_pointer_tracking, on)

    def _set_pointer_tracking(self, on):
        if self.studio:
            return False
        if on and not getattr(self, "_ptr_timer", None):
            self._ptr_last = None
            self._ptr_timer = GLib.timeout_add(33, self._poll_pointer)
        elif not on and getattr(self, "_ptr_timer", None):
            GLib.source_remove(self._ptr_timer)
            self._ptr_timer = None
        return False

    def _poll_pointer(self):
        seat = Gdk.Display.get_default().get_default_seat()
        _, x, y = seat.get_pointer().get_position()
        pos = (x - self.geom["origin"]["x"], y - self.geom["origin"]["y"])
        if pos != self._ptr_last:
            self._ptr_last = pos
            self.view.evaluate_javascript(f"window.__wsPointer&&window.__wsPointer({pos[0]},{pos[1]})", -1,
                                          None, None, None, None, None)
        return True

    def _on_press(self, _view, event):
        if not self.win.is_active():
            self._take_focus(event.time)    # keyboard focus for typing and Esc
        if WAYLAND_SESSION and not self.studio:
            # GNOME raises a window that is clicked for real: go back under the apps right away, in this same
            # main-loop turn, instead of 150 ms later (WS-10). Lowering keeps the keyboard focus.
            self._send_to_back()
        return False

    def _take_focus(self, time):
        """Keyboard focus for the layer. On Wayland this is a plain XSetInputFocus: Mutter follows it (and
        updates _NET_ACTIVE_WINDOW) without raising, while activating the window (present) raises the whole
        layer above the apps (WS-10). X11 sessions keep present(): keep-below windows aren't raised."""
        if WAYLAND_SESSION and self._xlib is not False:
            try:
                if self._xlib is None:
                    x = ctypes.cdll.LoadLibrary("libX11.so.6")
                    x.XOpenDisplay.restype = ctypes.c_void_p
                    x.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
                    x.XFlush.argtypes = [ctypes.c_void_p]
                    dpy = x.XOpenDisplay(None)   # our own connection; GDK ignores X errors on displays it didn't open
                    self._xlib = (x, dpy) if dpy else False
                if self._xlib:
                    x, dpy = self._xlib
                    x.XSetInputFocus(dpy, self.win.get_window().get_xid(), 2, time)   # 2 = RevertToParent
                    x.XFlush(dpy)
                    return
            except (OSError, AttributeError) as e:
                self.app.log(f"[host] focus without raise unavailable ({e}); using present()")
                self._xlib = False
        self.win.present_with_time(time)

    def focus(self):
        def do():
            self._take_focus(Gdk.CURRENT_TIME)
            self.view.grab_focus()
            if WAYLAND_SESSION and not self.studio:
                self._send_to_back()
            return False
        GLib.idle_add(do)

    # GNOME Wayland: Ubuntu's desktop-icons extension (DING) keeps its full-screen transparent
    # window at the bottom of the *normal* layer with lower(). A keep-below window sits in the
    # layer under that, so DING covered it and took every click. On Wayland we stay in the normal
    # layer instead and lower ourselves to its bottom. Mapping a throwaway 1x1 popup then makes
    # DING lower itself again (it does on every window map), which leaves the stacking
    # wallpaper < DING < WidgetSystem < apps. Without DING the popup is harmless.
    def _send_to_back_soon(self, delay=150):
        if self._back_timer:
            GLib.source_remove(self._back_timer)
        self._back_timer = GLib.timeout_add(delay, lambda: setattr(self, "_back_timer", 0) or self._send_to_back())
        return False

    def _send_to_back(self):
        if self._back_timer:
            GLib.source_remove(self._back_timer)
        self._back_timer = 0
        gw = self.win.get_window()
        if gw is None:
            return False
        gw.lower()
        poke = Gtk.Window(type=Gtk.WindowType.POPUP)
        poke.set_default_size(1, 1)
        poke.move(-20, -20)
        poke.show()
        gw.get_display().flush()   # send the lower now, not at the end of this main-loop turn
        GLib.timeout_add(80, lambda: (poke.destroy(), False)[1])
        return False

    def eval_js(self, script):
        """Run JavaScript in the shell page (dev/testing). Returns the result as JSON text."""
        import threading
        done = threading.Event()
        result = {}

        def finished(view, res):
            try:
                value = view.evaluate_javascript_finish(res)
                result["value"] = value.to_json(0) if not value.is_undefined() else None
            except Exception as e:  # noqa: BLE001
                result["error"] = str(e)
            done.set()

        GLib.idle_add(lambda: self.view.evaluate_javascript(script, -1, None, None, None, finished) and False)
        done.wait(10)
        if "error" in result:
            raise RuntimeError(result["error"])
        return result.get("value")

    def snapshot(self, path):
        """Render the widget layer (transparent background) to a PNG. Blocks until written."""
        import threading
        done = threading.Event()
        result = {}

        def finished(view, res):
            try:
                surface = view.get_snapshot_finish(res)
                surface.write_to_png(path)
                result["path"] = path
            except Exception as e:  # noqa: BLE001
                result["error"] = str(e)
            done.set()

        GLib.idle_add(lambda: self.view.get_snapshot(
            WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.TRANSPARENT_BACKGROUND, None, finished) and False)
        done.wait(10)
        if "error" in result:
            raise RuntimeError(result["error"])
        return result.get("path")

    def quit(self):
        GLib.idle_add(Gtk.main_quit)

    def _apply_region(self, rects, full):
        if self.studio:              # a recording is driven by script: real clicks go to the windows below
            rects, full = [], False
        key = ("full",) if full else tuple(tuple(int(v) for v in r) for r in rects)
        if key == self._region_key or not self.win.get_realized():
            return False
        self._region_key = key
        if full:
            self.win.input_shape_combine_region(None)
        else:
            region = cairo.Region([cairo.RectangleInt(int(x), int(y), max(1, int(w)), max(1, int(h)))
                                   for x, y, w, h in rects])
            self.win.input_shape_combine_region(region)
        return False

    def run(self):
        Gtk.main()
