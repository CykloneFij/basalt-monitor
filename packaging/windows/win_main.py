"""Frozen-app entry: the package sits at the bundle root."""
import os
import sys

if getattr(sys, "frozen", False):
    # PyInstaller's own pyi_rth_gi hook OVERWRITES GI_TYPELIB_PATH with its
    # small gi_typelibs dir (static analysis only — no Gtk), after our
    # rthook has run.  This entry script executes after every runtime hook,
    # so re-prepend the full typelib dirs the spec bundled, before gi loads.
    _dirs = []
    for _b in filter(None, (getattr(sys, "_MEIPASS", None),
                            os.path.dirname(sys.executable))):
        for _s in ("girepository-1.0",
                   os.path.join("_internal", "girepository-1.0"),
                   "gi_typelibs",
                   os.path.join("_internal", "gi_typelibs")):
            _d = os.path.join(_b, _s)
            if os.path.isdir(_d) and _d not in _dirs:
                _dirs.append(_d)
    if _dirs:
        _old = os.environ.get("GI_TYPELIB_PATH", "")
        os.environ["GI_TYPELIB_PATH"] = os.pathsep.join(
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

from basalt_monitor.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
