"""The expert map view: 576 hex cells — tier stone, ember heat, sparks, ripples.

A port of the strata web page's map (app.js): the same column-shape picker,
the same stone (each cell's tier, lifted by its recent lookups), the same
heat overlay from heat.py.  Drawn while there is heat; under reduced motion
only still frames, one per server map.
"""
from __future__ import annotations

import math

import cairo
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib  # noqa: E402

from . import palette as P
from .heat import HeatField

MAP_SHAPES = [72, 64, 48, 36, 32, 24, 18, 16, 12]   # column counts of a full 576 block
GAP = 2.0
FRAME_MS = 22   # ~45 frames a second is plenty: the web page's own cap


def layout(n: int, W: float, H: float, g: float = GAP) -> dict:
    """mapLayout: the shape whose cells come out largest for the panel."""
    best = None
    if n == 576:
        for c in MAP_SHAPES:
            r = n // c
            wW = W / (c + .5) - g
            wH = ((H - r * g * .87) / (r * .75 + .25)) / 1.1547
            w = max(3.0, min(wW, wH))
            if best is None or w > best["w"] + .01 \
                    or (abs(w - best["w"]) <= .01 and c == 36):
                best = {"c": c, "r": r, "w": w, "h": w * 1.1547}
        return best
    for c in range(8, 91):
        w = W / (c + .5) - g
        r = math.ceil(n / c)
        h = w * 1.1547
        need = r * (h * .75 + g * .87) + h * .25
        if w > 3 and need <= H and (best is None or w > best["w"]):
            best = {"c": c, "r": r, "w": w, "h": h}
    return best or {"c": 40, "r": math.ceil(n / 40), "w": 8.0, "h": 9.2}


class ExpertMap(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.set_draw_func(self._on_draw)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self._tier: list = []
        self._recent: list = []
        self.field = HeatField(0)
        self._timer = 0
        self._last = 0
        self._still = False
        self.connect("unmap", lambda *_: self._stop_timer())
        self.connect("map", lambda *_: self._kick())

    # --- data ---

    def feed(self, em):
        """One experts_map from /metrics: the stone and the heat targets."""
        em = em or {}
        tier = em.get("tier") or []
        n = len(tier)
        if n and n != self.field.n:
            field = HeatField(n)
            field.still = self._still
            self.field = field
        self._tier = tier
        self._recent = em.get("recent") or []
        self.field.feed(em.get("routed"))
        if n:
            total = em.get("total") or 0
            self.set_tooltip_text(
                f"{n} cells · {total:,} experts · ~{max(1, round(total / n)):,} per cell")
        self._kick()

    def set_still(self, still: bool):
        """Reduced motion: keep the heat, drop the sparks and ripples."""
        self._still = still
        self.field.still = still
        if still:
            if self.field.rate:
                for i in range(self.field.n):
                    self.field.heat[i] = self.field.target(i)
            self.field.spark = [0.0] * self.field.n
            self._stop_timer()
        else:
            self._kick()
        self.queue_draw()

    # --- animation ---

    def _kick(self):
        if self._still or self._timer:
            self.queue_draw()
            return
        self._last = GLib.get_monotonic_time()
        self._timer = GLib.timeout_add(FRAME_MS, self._tick)
        self.queue_draw()

    def _stop_timer(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self):
        now = GLib.get_monotonic_time()
        dt = min(.1, (now - self._last) / 1e6)
        self._last = now
        busy = self.field.step(dt)
        self.queue_draw()
        if not busy:
            self._timer = 0
        return busy

    # --- drawing ---

    def _on_draw(self, _widget, cr, width, height):
        self._paint(cr, width, height)

    def _paint(self, cr, W: float, H: float):
        n = len(self._tier)
        if not n or W < 4 or H < 4:
            return
        cr.set_source_rgb(*P.hex_rgb(P.BG))
        cr.paint()
        lay = layout(n, W, H)
        c, w, h = lay["c"], lay["w"], lay["h"]
        R = h / 2
        sx = w + GAP
        sy = h * .75 + GAP * .87
        ox = 1.0                                    # flush left with the text above
        oy = (H - (lay["r"] * sy + h * .25)) / 2    # centred in the height
        xs = [0.0] * n
        ys = [0.0] * n
        for i in range(n):
            row, col = divmod(i, c)
            xs[i] = ox + w / 2 + col * sx + (sx / 2 if row % 2 else 0)
            ys[i] = oy + h / 2 + row * sy
        self._stone(cr, xs, ys, R)
        self._heat(cr, xs, ys, R)

    def _stone(self, cr, xs, ys, R):
        """Each cell's tier at a low opacity, lifted by its recent lookups
        against the typical cell's."""
        recent = self._recent
        if recent:
            med = sorted(recent)[len(recent) >> 1] or 1
        else:
            med = 1
        for i, t in enumerate(self._tier):
            v = (recent[i] if i < len(recent) else 0) or 0
            op = .14 + .26 * (1 - math.exp(-v / med / 6))
            self._hex(cr, xs[i], ys[i], R)
            cr.set_source_rgba(*P.hex_rgb(P.TIER_MAP_FILL.get(t, "#12161A")), op)
            cr.fill_preserve()
            stroke = P.TIER_MAP_STROKE.get(t)
            if stroke:
                cr.set_source_rgba(*P.hex_rgb(stroke), 1.0)
                cr.set_line_width(1.0)
                cr.stroke()
            else:
                cr.new_path()

    def _heat(self, cr, xs, ys, R):
        """The routing over the stone: the ember scale by heat, a spark lifts
        it toward gold, the hot ones glow, the busiest ripple."""
        field = self.field
        heat, spark = field.heat, field.spark
        for i in range(field.n):
            hv, s = heat[i], spark[i]
            v = max(hv, s * .9)
            if v < .04:
                continue
            col = P.heat_at(.3 + .56 * min(1.0, hv + s * .45))
            self._hex(cr, xs[i], ys[i], R * .96)
            cr.set_source_rgba(*col, min(1.0, v * 1.15))
            cr.fill()
            if s > .3:
                cr.set_operator(cairo.OPERATOR_ADD)
                self._hex(cr, xs[i], ys[i], R * .5)
                cr.set_source_rgba(*P.heat_at(.9), (s - .3) * .8)
                cr.fill()
            if v > .5:
                cr.set_operator(cairo.OPERATOR_ADD)
                self._hex(cr, xs[i], ys[i], R * 2)
                cr.set_source_rgba(*col, (v - .5) * .3)
                cr.fill()
            cr.set_operator(cairo.OPERATOR_OVER)
        if field.rip:
            cr.set_operator(cairo.OPERATOR_ADD)
            cr.set_line_width(1.0)
            for r in field.rip:
                a = r["a"]
                self._hex(cr, xs[r["i"]], ys[r["i"]], R * (1.1 + a * 2.4))
                cr.set_source_rgba(*P.heat_at(.7 + .16 * (1 - a)),
                                   .28 * (1 - a) * (1 - a))
                cr.stroke()
            cr.set_operator(cairo.OPERATOR_OVER)

    @staticmethod
    def _hex(cr, x: float, y: float, R: float):
        cr.new_path()
        for k in range(6):
            a = math.pi / 3 * k - math.pi / 2
            px = x + math.cos(a) * R
            py = y + math.sin(a) * R
            if k:
                cr.line_to(px, py)
            else:
                cr.move_to(px, py)
        cr.close_path()