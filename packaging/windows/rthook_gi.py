"""Runtime hook: point PyGObject at the bundled typelibs before gi loads.

PyInstaller runs runtime hooks in the frozen process before the main
script, which is early enough for GI_TYPELIB_PATH to take effect.  The
bundle layout moved in PyInstaller 6 (contents under _internal), so both
shapes are probed; MON_GI_DEBUG=1 prints what was found.
"""
import os
import sys

_debug = bool(os.environ.get("MON_GI_DEBUG"))
_cands = []
for _base in filter(None, (getattr(sys, "_MEIPASS", None),
                          os.path.dirname(sys.executable))):
    _cands.append(os.path.join(_base, "girepository-1.0"))
    _cands.append(os.path.join(_base, "_internal", "girepository-1.0"))

_tl = next((c for c in _cands if os.path.isdir(c)), None)
if _debug:
    print(f"[rthook] _MEIPASS={getattr(sys, '_MEIPASS', None)}", file=sys.stderr)
    for c in _cands:
        n = ""
        if os.path.isdir(c):
            names = sorted(os.listdir(c))
            n = f"  ({len(names)} files, e.g. {names[:3]})"
        print(f"[rthook] {'FOUND' if _tl == c else 'miss ':5} {c}{n}",
              file=sys.stderr)
if _tl:
    _old = os.environ.get("GI_TYPELIB_PATH")
    os.environ["GI_TYPELIB_PATH"] = _tl + (os.pathsep + _old if _old else "")
