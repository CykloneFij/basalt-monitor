"""The last good stats — what the screen shows while the engine is down.

The window saves the (status, slots, metrics) triple on every full tick,
throttled (config.CACHE_EVERY) plus once on quit; a launch that can't
dial replays the cached triple through the same render path, with the
age on the banner.  load()/save() never raise — the promise state.py and
conf.py make — and config.LAST_FILE is read at call time so tests can
point it elsewhere.
"""
from __future__ import annotations

import json
import os
import time

from . import config


def save(payload) -> None:
    """Store (status, slots, metrics) with its timestamp; atomic, quiet."""
    try:
        os.makedirs(os.path.dirname(config.LAST_FILE), exist_ok=True)
        tmp = f"{config.LAST_FILE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"ts": time.time(), "payload": payload}, f)
        os.replace(tmp, config.LAST_FILE)
    except (OSError, ValueError, TypeError):
        pass


def load():
    """(ts, payload) or None — nothing cached, or the file is junk."""
    try:
        with open(config.LAST_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    ts, payload = data.get("ts"), data.get("payload")
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        return None
    if (not isinstance(payload, list) or len(payload) != 3
            or not isinstance(payload[0], dict)
            or not isinstance(payload[1], list)
            or not isinstance(payload[2], dict)):
        return None
    return float(ts), tuple(payload)


def age(ts: float, now: float | None = None) -> str:
    """How old the cache is, in words: just now / N min ago / 1h 02m ago."""
    d = max(0.0, (now if now is not None else time.time()) - ts)
    if d < 90:
        return "just now"
    if d < 5400:
        return f"{int(d // 60)} min ago"
    h, m = int(d // 3600), int(d % 3600 // 60)
    return f"{h}h {m:02d}m ago"