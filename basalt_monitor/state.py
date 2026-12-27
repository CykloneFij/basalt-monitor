"""The TUIs' shared state file — our toggles survive restarts.

Port of basalt-monitor.py's load_tool_state/save_tool_state (lines 41-72):
type-checked defaults on load, atomic merge-into-shared-file on save, and
neither function ever raises.  config.STATE_FILE is read at call time so
tests can point it elsewhere.
"""
from __future__ import annotations

import json
import os

from . import config

TOOL = "monitor"
# width/height: window size everywhere; x/y: win32 only — on Wayland the
# compositor owns placement and GTK4 has no say in it.  pos: whether x/y
# is a real saved position (0,0 is a place a window can actually sit).
DEFAULTS = {"view": 0, "grid": True, "recent": 5, "width": 0, "height": 0,
            "x": 0, "y": 0, "pos": False}


def load() -> dict:
    """Our toggles from the shared state file; defaults on any problem.

    (The TUI's one-liner chokes on a non-dict JSON — AttributeError slips
    past its except clause; this keeps the documented never-raise promise.)
    """
    try:
        with open(config.STATE_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    saved = data.get(TOOL) if isinstance(data, dict) else None
    if not isinstance(saved, dict):
        saved = {}
    out = dict(DEFAULTS)
    for k, v in saved.items():
        if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
            out[k] = v
    return out


def save(state: dict):
    """Merge our section into the shared file; atomic, never raises."""
    try:
        with open(config.STATE_FILE, encoding="utf-8") as f:
            allst = json.load(f)
        if not isinstance(allst, dict):
            allst = {}
    except (OSError, ValueError):
        allst = {}
    allst[TOOL] = state
    try:
        os.makedirs(os.path.dirname(config.STATE_FILE), exist_ok=True)
        tmp = f"{config.STATE_FILE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(allst, f)
        os.replace(tmp, config.STATE_FILE)
    except OSError:
        pass
