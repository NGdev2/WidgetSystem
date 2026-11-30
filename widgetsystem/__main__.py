"""Entry point: `python3 -m widgetsystem [--headless] [--port N] [--debug] [--solo DIR [--variant a,b] [--theme ID]]`."""
import argparse
import hashlib
import json
import os
import shlex
import signal
import sys
import time
import urllib.request
from pathlib import Path

config = None  # imported in main(), after solo mode has set up its own paths


def _already_running():
    """The port of this instance if it is already running (its runtime file answers), else None."""
    try:
        info = json.loads(config.RUNTIME_FILE.read_text())
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ctl.list", data=b"{}",
                                     headers={"X-WS-Token": info["token"]})
        urllib.request.urlopen(req, timeout=1)
        return info["port"]
    except Exception:  # noqa: BLE001
        return None


def setup_solo(args):
    """Standalone mode: separate config/data dirs, runtime file and port, so a solo widget never
    touches (or collides with) a full WidgetSystem running at the same time."""
    wdir = Path(args.solo).expanduser().resolve()
    manifest = json.loads((wdir / "widget.json").read_text())
    wid = manifest.get("id") or wdir.name
    home = Path.home()
    # Only WidgetSystem's own folders move (config.py reads these; same places as before). The process keeps the
    # user's XDG dirs, so gsettings/dconf (wallpaper, dark mode), the icon theme and .desktop files are the user's
    # (WS-11): overriding XDG_CONFIG_HOME made dconf read an empty database.
    os.environ["WIDGETSYSTEM_CONFIG_DIR"] = str(home / ".config" / "widgetsystem-solo" / wid / "widgetsystem")
    os.environ["WIDGETSYSTEM_DATA_DIR"] = str(home / ".local/share" / "widgetsystem-solo" / wid / "widgetsystem")
    os.environ["WIDGETSYSTEM_CACHE_DIR"] = str(home / ".cache" / "widgetsystem-solo" / wid)
    os.environ["WIDGETSYSTEM_INSTANCE"] = f"solo-{wid}"
    args.solo_dir, args.solo_id, args.solo_manifest = wdir, wid, manifest
    return 47810 + int(hashlib.sha1(wid.encode()).hexdigest(), 16) % 190


def write_solo_config(args):
    m = args.solo_manifest
    variants = args.variant.split(",") if args.variant else [v["id"] for v in m.get("variants") or []]
    store = config.Store()
    store.config.update({
        "solo": True, "port": args.port, "widgetPaths": [str(args.solo_dir)], "launcher": False,
        "soloWidget": args.solo_id, "soloVariants": variants,
        # an explicit --theme wins, then a theme chosen earlier (widgetctl theme), then the widget's own
        "theme": args.theme or (store.config.get("theme") if store.config.get("solo") else None) or m.get("theme", "night-cron"),
    })
    store.save_config()


def main():
    ap = argparse.ArgumentParser(prog="widgetsystem")
    ap.add_argument("--headless", action="store_true", help="server only; open the shell in a browser")
    ap.add_argument("--port", type=int)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--solo", metavar="DIR", help="run one widget standalone, without the full system")
    ap.add_argument("--variant", help="solo: comma-separated variants to show (default: all)")
    ap.add_argument("--theme", help="solo: theme id (default: the widget's \"theme\" or night-cron)")
    args = ap.parse_args()
    if args.solo:
        port = setup_solo(args)          # always: it also sets the solo dirs and reads the manifest (WS-30)
        args.port = args.port or port
    global config
    from . import config as _config
    config = _config
    if args.solo:
        write_solo_config(args)

    # Messages go to stderr: `widgetctl start` sends stderr to the log and shows its end (WS-33).
    name = args.solo_id if args.solo else "WidgetSystem"
    running = _already_running()
    if running:
        cmd = shlex.quote(os.environ.get("WIDGETCTL_CMD", "widgetctl"))     # run.sh sets it (WS-35)
        sys.exit(f"{name} is already running on port {running} ({cmd} stop to stop it)")

    if not args.headless:
        # Fail before serving, so `widgetctl start` doesn't report a start that dies right after (missing
        # python3-gi / WebKit2GTK, no display).
        try:
            from .host_gtk import Gtk
        except (ImportError, ValueError) as e:
            sys.exit(f"{name} needs GTK 3 and WebKit2GTK 4.1 for Python (python3-gi, python3-gi-cairo, "
                     f"gir1.2-webkit2-4.1): {e}")
        ok = Gtk.init_check(None)
        if not (ok[0] if isinstance(ok, tuple) else ok):
            sys.exit(f"{name} cannot open a display (run it in your desktop session, or use --headless)")

    from .server import App, serve
    app = App(port=args.port, debug=args.debug)
    try:
        serve(app)
    except OSError as e:
        if e.filename:        # not the bind: the runtime file could not be written (WS-35)
            sys.exit(f"{name} cannot write {e.filename}: {e.strerror or e}")
        sys.exit(f"{name} cannot listen on port {app.port}: {e.strerror or e}. Another program uses it? "
                 "Start with --port N to pick another.")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    if args.headless:
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
        return

    from .host_gtk import GtkHost
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app.host = GtkHost(app)
    app.host.run()


if __name__ == "__main__":
    main()
