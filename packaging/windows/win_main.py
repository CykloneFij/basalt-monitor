"""Frozen-app entry: the package sits at the bundle root."""
import os
import sys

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
