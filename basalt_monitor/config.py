"""Defaults and paths — the TUIs' conventions, kept."""
from __future__ import annotations

import os

# same defaults as basalt-dashboard.py / basalt-monitor.py
DEF_URL = "http://127.0.0.1:8080"
DEF_KEY_FILE = "/mnt/data/strata/api-key.txt"

APP_ID = "io.github.cyklonefij.basalt_monitor"
TIER_NAME = {0: "VRAM", 1: "peer", 2: "CPU", 3: "SSD"}

# polling model from the TUIs: base tick 500 ms, fast 100 ms while the map is hot
BASE_TICK = 0.5
FAST_TICK = 0.1

STATE_FILE = os.path.join(os.environ.get("XDG_STATE_HOME") or
                          os.path.expanduser("~/.local/state"),
                          "basalt-monitor", "state.json")

# the device's connection conf (url + api key), 0600 — see conf.py
CONF_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or
                         os.path.expanduser("~/.config"),
                         "basalt-monitor", "config.json")

# the offline last-stats cache (M12) — same dir as STATE_FILE, and the
# throttled save interval: the last write is always < CACHE_EVERY s old
# when the app quits or the engine drops.
LAST_FILE = os.path.join(os.path.dirname(STATE_FILE), "last-stats.json")
CACHE_EVERY = 5.0