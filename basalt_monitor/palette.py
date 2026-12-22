"""The strata palette, ported from serve/web/app.css (:root)."""
from __future__ import annotations

# basalt darks
BG = "#090B0D"        # --basalt-950
SURFACE = "#0C0F12"   # --basalt-900
RAISED = "#1E252B"    # --basalt-700
BASALT_800 = "#12161A"  # --basalt-800: chart troughs, map stones
BASALT_500 = "#56616C"  # --basalt-500: slot ticks, power-limit dashes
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
GLASS = "#6E9CC9"     # --glass: KV-cache segments

# expert tiers (app.css --t-*)
TIER = {0: "#C2CAD0", 1: "#9A86E0", 2: "#5E6A75", 3: WARN}
# tier cell fills for the map's stone pass
TIER_MAP_FILL = {0: "#C2CAD0", 1: "#9A86E0", 2: "#12161A", 3: "#12161A"}
TIER_MAP_STROKE = {0: None, 1: None, 2: "#56616C", 3: "#56616C"}
# rgba(154,164,173, α) composited over SURFACE: the tokens chart's read bars
# (.5) and its legend swatch (.6) — cairo has no alpha in hex markup
GREY_50 = "#535A60"
GREY_60 = "#61686F"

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


def hex_rgb(s: str):
    """A #rrggbb string → (r, g, b) floats 0..1."""
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


def heat_at(t: float):
    """console-kit's heatAt: a position on the ember ramp → (r, g, b) floats 0..1."""
    t = min(1.0, max(0.0, t))
    i = next((k for k, s in enumerate(HEAT_STOPS) if s[0] >= t), len(HEAT_STOPS) - 1)
    b = HEAT_STOPS[max(1, i)]
    a = HEAT_STOPS[max(0, i - 1)]
    f = 0.0 if b[0] == a[0] else (t - a[0]) / (b[0] - a[0])
    return tuple((ca + (cb - ca) * f) / 255 for ca, cb in zip(a[1], b[1]))