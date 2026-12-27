"""The connection conf — the engine url and api key, stored on this device.

Written once from the window's connect dialog and read by every later
launch (the desktop entry's bare run included).  The pair lives in a
0600 file under the user's config dir: per device, never synced, never
printed, never committed.  load()/save() never raise — the promise
state.py makes — and config.CONF_FILE is read at call time so tests
can point it elsewhere.
"""
from __future__ import annotations

import json
import os

from . import config


def load() -> dict:
    """{"url", "key", "agent_url", "agent_pass"} — empty strings where
    nothing is stored.  A conf written before the mirror fields existed
    simply loads "" for them."""
    try:
        with open(config.CONF_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        return {"url": "", "key": "", "agent_url": "", "agent_pass": ""}
    out = {}
    for k in ("url", "key", "agent_url", "agent_pass"):
        v = data.get(k)
        out[k] = v if isinstance(v, str) else ""
    return out


def usable(c: dict) -> bool:
    """Whether a conf can dial: a url and a key, both non-empty."""
    return bool(c.get("url")) and bool(c.get("key"))


def save(url: str, key: str, agent_url: str = "", agent_pass: str = ""):
    """Write the pair (+ the optional mirror pair), mode 0600; atomic,
    never raises."""
    try:
        os.makedirs(os.path.dirname(config.CONF_FILE), exist_ok=True)
        tmp = f"{config.CONF_FILE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"url": url, "key": key,
                       "agent_url": agent_url, "agent_pass": agent_pass}, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, config.CONF_FILE)
    except OSError:
        pass
