"""Runtime hook: point PyGObject at the bundled typelibs before gi loads.

PyInstaller runs runtime hooks in the frozen process before the main
script, which is early enough for GI_TYPELIB_PATH to take effect.
"""
import os
import sys

_base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
_tl = os.path.join(_base, "girepository-1.0")
if os.path.isdir(_tl):
    _old = os.environ.get("GI_TYPELIB_PATH")
    os.environ["GI_TYPELIB_PATH"] = _tl + (os.pathsep + _old if _old else "")
