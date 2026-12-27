"""Entry point: python -m basalt_monitor [--url] [--key-file] [--probe].

The connection lives in this device's conf (~/.config/basalt-monitor/
config.json, written by the window's connect dialog); --url and
--key-file override it for one run without touching the conf.  --probe
fetches one snapshot and prints a summary — the headless check the
TUIs' --once plays for the GUI.
"""
from __future__ import annotations

import argparse
import sys

from . import conf


def read_key(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError as e:
        sys.exit(f"basalt-monitor: cannot read key file {path}: {e}")


def probe(base: str, key: str) -> int:
    from .client import BasaltClient, BasaltError
    try:
        st, sl, m = BasaltClient(base, key).collect()
    except BasaltError as e:
        sys.exit(f"basalt-monitor: engine is not running at {base}: {e}")
    em = m.get("experts_map") or {}
    tier = em.get("tier") or []
    routed = em.get("routed") or []
    print(f"status : model={st.get('model')} engine={st.get('engine')} "
          f"loaded={st.get('loaded')} uptime={st.get('uptime_s')}s")
    print(f"slots  : {len(sl)} slot(s), states={[s.get('state') for s in sl]}")
    lv = m.get("live") or {}
    print(f"live   : state={lv.get('state')} queued={lv.get('queued')} kv={lv.get('kv')}")
    print(f"map    : {len(tier)} cells, total={em.get('total')}, "
          f"window={em.get('window_s')}s, routed_nonzero={sum(1 for v in routed if v)}")
    print(f"requests: {len(m.get('requests') or [])} recent")
    return 0


def resolve(a) -> tuple[str, str, str, str]:
    """CLI beats the saved conf; empty strings mean "not configured".
    The mirror pair has no CLI override — it rides the conf."""
    saved = conf.load()
    url = a.url or saved["url"]
    key = read_key(a.key_file) if a.key_file else saved["key"]
    return url, key, saved["agent_url"], saved["agent_pass"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="basalt-monitor",
                                 description="GTK4 desktop monitor for the Basalt engine.")
    ap.add_argument("--url", default=None,
                    help="server base url (default: the saved connection)")
    ap.add_argument("--key-file", default=None,
                    help="read the api key from this file (default: the saved key)")
    ap.add_argument("--probe", action="store_true",
                    help="fetch one snapshot, print a summary and exit")
    ap.add_argument("--selftest", action="store_true",
                    help="import gi/Gtk/cairo, print versions, exit — the "
                         "frozen build's health check")
    ap.add_argument("--smoke", action="store_true",
                    help="launch the real app + window for ~1 s and quit — "
                         "the frozen build's GUI health check")
    a = ap.parse_args(argv)
    if a.selftest:
        # fail clean: an unhandled exception in the frozen windowed exe
        # left the process alive 14+ min after printing its traceback
        # (CI evidence 2026-12-24) — one stderr line and exit 1 instead.
        try:
            import gi
            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
            import cairo
            ver = ".".join(str(v) for v in
                           (Gtk.get_major_version(), Gtk.get_minor_version(),
                            Gtk.get_micro_version()))
            # the CSS path is GI-stack-sensitive (load_from_data arity and
            # argument types differ between PyGObject builds) — the
            # 2026-12-23 zip shipped broken because this check stopped at
            # imports.  Exercise it for real.
            from .window import CSS, load_css
            load_css(Gtk.CssProvider(), CSS)
        except Exception as e:
            print(f"selftest FAILED: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(f"selftest ok: gtk {ver} · cairo {cairo.version} · css loaded")
        return 0
    if a.smoke:
        # mirrors run_app's shape without blocking forever: activate
        # creates the window, a 1 s timeout quits, verdict on stdout.
        # Same clean-fail wrapper as --selftest: an unhandled exception
        # in the frozen windowed exe deadlocks exit (CI evidence).
        try:
            import gi
            gi.require_version("Gtk", "4.0")
            from gi.repository import GLib, Gtk
            from .window import APP_ID, CSS, MonitorWindow, load_css
            app = Gtk.Application(application_id=APP_ID)
            provider = Gtk.CssProvider()
            load_css(provider, CSS)

            seen: list = []

            def on_activate(a):
                win = MonitorWindow(a, "", "")
                Gtk.StyleContext.add_provider_for_display(
                    win.get_display(), provider,
                    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                win.present()
                # converter guard: a bare DrawingArea's draw func must
                # receive a real cairo.Context — when gi._gi_cairo is
                # missing from the bundle GTK throws per frame and the
                # func never runs (the 2026-12-24 blank-canvas bug).
                probe = Gtk.Window(title="smoke-probe")
                da = Gtk.DrawingArea()
                da.set_draw_func(
                    lambda w, cr, *rest: seen.append(type(cr).__name__))
                probe.set_child(da)
                probe.present()
                GLib.timeout_add(1500, app.quit)

            app.connect("activate", on_activate)
            rc = app.run([])
        except Exception as e:
            print(f"smoke FAILED: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        if not seen:
            print("smoke FAILED: draw func never received a cairo.Context "
                  "(gi._gi_cairo converter missing from the bundle)",
                  file=sys.stderr)
            return 1
        print(f"smoke ok: app + window ran and quit cleanly "
              f"(rc={rc}, converter {seen[0]})")
        return 0
    url, key, a_url, a_pass = resolve(a)
    if a.probe:
        if not url or not key:
            sys.exit("basalt-monitor: no connection configured — pass "
                     "--url and --key-file, or connect in the GUI first")
        return probe(url, key)
    from .window import run_app
    return run_app(url, key, a_url, a_pass)


if __name__ == "__main__":
    raise SystemExit(main())