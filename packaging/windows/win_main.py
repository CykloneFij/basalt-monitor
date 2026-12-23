"""Frozen-app entry: the package sits at the bundle root."""
import sys

from basalt_monitor.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
