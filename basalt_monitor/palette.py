"""The strata palette, ported from serve/web/app.css (:root)."""
from __future__ import annotations

# basalt darks
BG = "#090B0D"        # --basalt-950
SURFACE = "#0C0F12"   # --basalt-900
RAISED = "#1E252B"    # --basalt-700
LINE = "#1A2026"
LINE_SOFT = "#14191E"

# text
FG = "#E9ECEE"
FG2 = "#A7B0B8"
FG3 = "#7E8993"       # the dimmest text

ACCENT = "#FF7A3D"
WARN = "#E9C341"      # --sulfur, also the SSD tier
ERR = "#D93A5B"       # --garnet
OK = "#A3B84B"        # --olivine

# expert tiers (app.css --t-*)
TIER = {0: "#C2CAD0", 1: "#9A86E0", 2: "#5E6A75", 3: WARN}
# tier cell fills for the map's stone pass
TIER_MAP_FILL = {0: "#C2CAD0", 1: "#9A86E0", 2: "#12161A", 3: "#12161A"}
TIER_MAP_STROKE = {0: None, 1: None, 2: "#56616C", 3: "#56616C"}

# the ember ramp (console-kit.js HEAT stops, 0..1)
HEAT_STOPS = [
    (0.00, (42, 51, 60)),
    (0.30, (90, 42, 30)),
    (0.48, (184, 64, 26)),
    (0.64, (242, 102, 43)),
    (0.82, (255, 181, 71)),
    (1.00, (255, 241, 214)),
]
EMBER = ("#B8401A", "#F2662B", "#FFB547")   # e0/e1/e2 in the TUIs

# strata's dark-theme panel hues (dashboard TUI comments)
PANEL_CYAN = "#22d3ee"
PANEL_VIOLET = "#a78bfa"
PANEL_AMBER = "#fbbf24"
CHART_GREEN = "#00d75f"