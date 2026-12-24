"""Frozen-app entry: the package sits at the bundle root."""
import os
import sys

if getattr(sys, "frozen", False):
    # PyInstaller's own pyi_rth_gi hook OVERWRITES GI_TYPELIB_PATH with its
    # small gi_typelibs dir (static analysis only — no Gtk), after our
    # rthook has run.  This entry script executes after every runtime hook,
    # so re-prepend the full dirs the spec bundled (typelibs AND GSettings
    # schemas), before gi/gio load.  GSETTINGS_SCHEMA_DIR rides the same
    # pattern: GTK4 on Windows reads org.gnome.desktop.interface at startup
    # and aborts (exit 0xC0000409) when the compiled schema is missing —
    # the 2026-12-24 laptop crash.
    for _var, _subs in (
            ("GI_TYPELIB_PATH",
             ("girepository-1.0",
              os.path.join("_internal", "girepository-1.0"),
              "gi_typelibs",
              os.path.join("_internal", "gi_typelibs"))),
            ("GSETTINGS_SCHEMA_DIR",
             ("glib-2.0/schemas",
              os.path.join("_internal", "glib-2.0", "schemas")))):
        _dirs = []
        for _b in filter(None, (getattr(sys, "_MEIPASS", None),
                                os.path.dirname(sys.executable))):
            for _s in _subs:
                _d = os.path.join(_b, _s)
                if os.path.isdir(_d) and _d not in _dirs:
                    _dirs.append(_d)
        if _dirs:
            _old = os.environ.get(_var, "")
            os.environ[_var] = os.pathsep.join(
                _dirs + ([_old] if _old else []))

# MON_GI_DEBUG=1: print what the GI environment actually looks like once
# every runtime hook has run — the CI's window into bundle failures.
if getattr(sys, "frozen", False) and os.environ.get("MON_GI_DEBUG"):
    tl = os.environ.get("GI_TYPELIB_PATH", "")
    print(f"[win_main] GI_TYPELIB_PATH={tl!r}", file=sys.stderr)
    for d in filter(None, tl.split(os.pathsep)):
        if os.path.isdir(d):
            names = sorted(os.listdir(d))
            gtk = [f for f in names if f.lower().startswith(("gtk", "gdk"))]
            print(f"[win_main] {d}: {len(names)} files; gtk/gdk: {gtk}",
                  file=sys.stderr)
        else:
            print(f"[win_main] {d}: NOT A DIRECTORY", file=sys.stderr)

# PyGObject's cairo.Context converter: pygobject imports gi._gi_cairo
# dynamically, so static analysis misses it — the frozen bundle shipped
# without it and every DrawingArea draw threw (blank charts/map,
# 2026-12-24).  Anchor it here; the spec's hiddenimports is the belt.
try:
    import gi._gi_cairo  # noqa: F401
except ImportError:
    print("basalt-monitor: gi._gi_cairo missing — cairo widgets will not "
          "draw", file=sys.stderr)

from basalt_monitor.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
