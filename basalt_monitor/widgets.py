"""Small cairo chart widgets shared by the bottom views.

Pure GTK4 + cairo — no theme nodes, no CSS — so the Android port re-implements
each one 1:1 on a Compose Canvas (Windows: WinUI): same feed() data in, same
geometry out.  Every widget draws from its last feed(); an empty feed draws
nothing.  Values may be None anywhere (gaps); formatters.is_num guards.
"""
from __future__ import annotations

import math

import cairo
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from . import palette as P
from .formatters import is_num, stats, tick


class SparkChart(Gtk.DrawingArea):
    """Line sparkline: values oldest → newest, None breaks the line.
    Auto-scales to the data's min..max; flat data sits mid-height.
    fill=True shades under the line.

    feed(lo=..., hi=...) switches to the hardware charts' fixed-axis mode
    (app.js sbChart): y = clamp(100 - (v - lo) / (hi - lo) * 100, 1, 99), a
    gradient fill under each segment (accent or grey tint, .16 to .02) and,
    with hline=True, the dashed BASALT_500 limit line at the top."""

    def __init__(self, height=24, color=P.ACCENT, fill=False):
        super().__init__()
        self.set_draw_func(self._on_draw)
        self.set_size_request(-1, height)
        self.set_hexpand(True)
        self._vals: list = []
        self._color = color
        self._fill = fill
        self._axis = None
        self._hline = False

    def feed(self, values, color=None, lo=None, hi=None, hline=None):
        self._vals = list(values)
        if color is not None:
            self._color = color
        self._axis = ((float(lo), float(hi))
                      if is_num(lo) and is_num(hi) and hi > lo else None)
        self._hline = bool(hline)
        self.queue_draw()

    def _on_draw(self, _area, cr, W, H):
        vals = self._vals
        if W < 4 or H < 4:
            return
        if self._axis is not None:
            self._draw_sb(cr, W, H)
            return
        nums = [v for v in vals if is_num(v)]
        if len(nums) < 2 or W < 4 or H < 4:
            return
        lo, hi = min(nums), max(nums)
        flat = hi == lo
        step = W / max(len(vals) - 1, 1)

        def pt(i, v):
            frac = 0.5 if flat else (v - lo) / (hi - lo)
            return i * step, H - 2.0 - frac * (H - 4.0)

        if self._fill:
            pts = [pt(i, v) for i, v in enumerate(vals) if is_num(v)]
            if pts:
                cr.set_source_rgba(*P.hex_rgb(self._color), 0.18)
                cr.move_to(pts[0][0], H)
                for x, y in pts:
                    cr.line_to(x, y)
                cr.line_to(pts[-1][0], H)
                cr.close_path()
                cr.fill()
        cr.set_line_width(1.5)
        cr.set_source_rgb(*P.hex_rgb(self._color))
        pen = False
        for i, v in enumerate(vals):
            if not is_num(v):
                pen = False
                continue
            x, y = pt(i, v)
            if pen:
                cr.line_to(x, y)
            else:
                cr.move_to(x, y)
                pen = True
        cr.stroke()

    def _draw_sb(self, cr, W, H):
        """sbChart mode: fixed axis, gradient area fill, optional dashed top."""
        vals = self._vals
        lo, hi = self._axis
        span = hi - lo
        step = W / max(len(vals) - 1, 1)

        def pt(i, v):
            frac = min(99.0, max(1.0, 100.0 - (v - lo) / span * 100.0))
            return i * step, frac / 100.0 * H

        # the base line at the bottom, as strata's baseLine
        cr.set_line_width(1.0)
        cr.set_source_rgb(*P.hex_rgb(P.LINE))
        cr.move_to(0.0, H - 0.5)
        cr.line_to(W, H - 0.5)
        cr.stroke()
        if self._hline:
            cr.set_source_rgb(*P.hex_rgb(P.BASALT_500))
            cr.set_line_width(1.0)
            cr.set_dash([2.0, 3.0])
            cr.move_to(0.0, 1.0)
            cr.line_to(W, 1.0)
            cr.stroke()
            cr.set_dash([])
        # the tint: accent for the accent stroke, grey otherwise (sbChart)
        tint = (P.hex_rgb(P.ACCENT) if self._color == P.ACCENT
                else (154 / 255, 164 / 255, 173 / 255))
        # gradient-filled segments, None breaking the line
        seg, top = [], H
        for i, v in enumerate(vals):
            if not is_num(v):
                if len(seg) > 1:
                    self._fill_seg(cr, seg, tint, H)
                seg = []
                continue
            seg.append(pt(i, v))
        if len(seg) > 1:
            self._fill_seg(cr, seg, tint, H)
        cr.set_line_width(1.5)
        cr.set_source_rgb(*P.hex_rgb(self._color))
        pen = False
        for i, v in enumerate(vals):
            if not is_num(v):
                pen = False
                continue
            x, y = pt(i, v)
            if pen:
                cr.line_to(x, y)
            else:
                cr.move_to(x, y)
                pen = True
        cr.stroke()

    @staticmethod
    def _fill_seg(cr, seg, tint, H):
        """One segment's area: the SVG gradient spans the polygon's box,
        .16 at its top to .02 at the bottom."""
        top = min(y for _, y in seg)
        g = cairo.LinearGradient(0.0, top, 0.0, H)
        g.add_color_stop_rgba(0.0, *tint, 0.16)
        g.add_color_stop_rgba(1.0, *tint, 0.02)
        cr.set_source(g)
        cr.move_to(seg[0][0], H)
        for x, y in seg:
            cr.line_to(x, y)
        cr.line_to(seg[-1][0], H)
        cr.close_path()
        cr.fill()


class StackedBar(Gtk.DrawingArea):
    """Horizontal stacked segments on a BASALT_800 trough (strata's .sbar).
    feed(segments, total=None): [(value, colorhex), ...]; total defaults to
    the segment sum — a positive remainder stays trough-coloured (the "free"
    part).  Segment values above the total are clipped."""

    def __init__(self, height=12):
        super().__init__()
        self.set_draw_func(self._on_draw)
        self.set_size_request(-1, height)
        self.set_hexpand(True)
        self._segs: list = []
        self._total = 0.0

    def feed(self, segments, total=None):
        self._segs = [(float(v), c) for v, c in segments
                      if is_num(v) and v > 0]
        tot = float(total) if is_num(total) and total > 0 else 0.0
        self._total = tot or sum(v for v, _ in self._segs)
        self.queue_draw()

    def _on_draw(self, _area, cr, W, H):
        if W < 2 or H < 2 or self._total <= 0:
            return
        cr.set_source_rgb(*P.hex_rgb(P.BASALT_800))
        cr.rectangle(0, 0, W, H)
        cr.fill()
        x = 0.0
        for v, c in self._segs:
            w = min(v, self._total) / self._total * W
            cr.set_source_rgb(*P.hex_rgb(c))
            cr.rectangle(x, 0, w, H)
            cr.fill()
            x += w
            if x >= W:
                break


class VBars(Gtk.DrawingArea):
    """Vertical bars, oldest at the left.  feed(bars, vmax=None): each item a
    number or a (lo, hi) pair stacked (lo in lo_color at the bottom, hi in
    hi_color on top); None items stay empty.  vmax defaults to the tallest
    bar (min 1); a visible value always gets at least 1 px of height.
    frac: the bar's share of its slot's width (strata's step * .62)."""

    def __init__(self, height, lo_color, hi_color=None, gap=2.0, frac=1.0):
        super().__init__()
        self.set_draw_func(self._on_draw)
        self.set_size_request(-1, height)
        self.set_hexpand(True)
        self._bars: list = []
        self._vmax = None
        self._lo, self._hi = lo_color, hi_color
        self._gap = gap
        self._frac = frac

    def _parts(self, b):
        """The (value, color) segments of one bar item."""
        if b is None:
            return []
        if isinstance(b, (tuple, list)):
            out = []
            for j, v in enumerate(b):
                if is_num(v) and v > 0:
                    col = self._lo if j == 0 or self._hi is None else self._hi
                    out.append((float(v), col))
            return out
        return [(float(b), self._lo)] if is_num(b) and b > 0 else []

    def feed(self, bars, vmax=None):
        self._bars = list(bars)
        self._vmax = float(vmax) if is_num(vmax) and vmax > 0 else None
        self.queue_draw()

    def _on_draw(self, _area, cr, W, H):
        bars = self._bars
        if not bars or W < 4 or H < 2:
            return
        hi = self._vmax
        if hi is None:
            hi = max([sum(v for v, _ in self._parts(b)) for b in bars]
                     + [0.0]) or 1.0
        slot = W / len(bars)
        w = max(1.0, slot * self._frac - self._gap)
        for i, b in enumerate(bars):
            parts = self._parts(b)
            if not parts:
                continue
            x = i * slot + (slot - self._gap - w) / 2
            y = H
            for v, c in parts:
                h = max(1.0, v / hi * H)
                y -= h
                cr.set_source_rgb(*P.hex_rgb(c))
                cr.rectangle(x, y, w, h)
                cr.fill()


class SlotStrip(Gtk.Box):
    """strata's slotStrip: the slot's decode rate over 60 s as a line on a
    0..max axis (y = 100 - 6 - min(v, max)/max * 90), the tokens accepted per
    window as faint BASALT_500 ticks (height v/amax * 22) from the bottom, a
    header line with the axis max and the accept average, and the base line.
    The line is the accent while the slot runs, FG3 when idle."""

    def __init__(self, height=44):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_size_request(-1, height)
        self._head_l = Gtk.Label(xalign=0)
        self._head_l.add_css_class("meta")
        self._head_r = Gtk.Label(xalign=1)
        self._head_r.add_css_class("meta")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        head.append(self._head_l)
        head.append(self._head_r)
        self.append(head)
        self._chart = Gtk.DrawingArea()
        self._chart.set_draw_func(self._on_draw)
        self._chart.set_hexpand(True)
        self._chart.set_vexpand(True)
        self.append(self._chart)
        self._vals: list = []
        self._acc: list = []
        self._vmax = 0.0
        self._run = False

    def feed(self, values, accepts, vmax, running=False):
        self._vals = list(values)
        self._acc = [v if is_num(v) and v > 0 else None for v in accepts]
        self._vmax = float(vmax) if is_num(vmax) and vmax > 0 else 0.0
        self._run = bool(running)
        self._head_l.set_text(f"Decode · last 60 s · {tick(vmax)} max")
        st = stats(self._acc)
        self._head_r.set_text(f"{st['avg']:.2f} tok / window" if st else "")
        self._chart.queue_draw()

    def _on_draw(self, _area, cr, W, H):
        if W < 4 or H < 2 or self._vmax <= 0:
            return
        n = len(self._vals)
        if n < 2:
            return

        def x(i):
            return i / (n - 1) * W

        def y(v):
            return (100.0 - 6.0 - min(v, self._vmax) / self._vmax * 90.0) / 100.0 * H

        # the base line
        cr.set_line_width(1.0)
        cr.set_source_rgb(*P.hex_rgb(P.LINE))
        cr.move_to(0.0, H - 0.5)
        cr.line_to(W, H - 0.5)
        cr.stroke()
        # the accept ticks
        amax = max([1.0] + [v for v in self._acc if is_num(v)])
        cr.set_source_rgb(*P.hex_rgb(P.BASALT_500))
        cr.set_line_width(1.0)
        for i, v in enumerate(self._acc):
            if not is_num(v):
                continue
            xi = x(i)
            cr.move_to(xi, H)
            cr.line_to(xi, H - v / amax * 22.0 / 100.0 * H)
            cr.stroke()
        # the decode-rate line, None breaking it
        cr.set_line_width(1.4)
        cr.set_source_rgb(*P.hex_rgb(P.ACCENT if self._run else P.FG3))
        pen = False
        for i, v in enumerate(self._vals):
            if not is_num(v):
                pen = False
                continue
            xi, yi = x(i), y(v)
            if pen:
                cr.line_to(xi, yi)
            else:
                cr.move_to(xi, yi)
                pen = True
        cr.stroke()


class HexCells(Gtk.DrawingArea):
    """strata's cellBlock: a 15x4 block of hex cells in the tier colours, one
    cell per 1/60 of the total weight.  feed(parts): [(colorhex, weight), ...];
    the first tier absorbs the rounding remainder.  The block scales to fit
    (SVG xMinYMax meet): left-aligned, bottom-aligned, uniform scale."""

    C, R = 15, 4

    def __init__(self, height=36):
        super().__init__()
        self.set_size_request(-1, height)
        self.set_hexpand(True)
        self.set_draw_func(self._on_draw)
        self._cols: list = []

    def feed(self, parts):
        parts = [(c, float(w)) for c, w in parts if is_num(w) and w > 0]
        n = self.C * self.R
        tot = sum(w for _, w in parts) or 1.0
        k = [math.floor(w / tot * n + 0.5) for _, w in parts]   # JS Math.round
        if k:
            k[0] += n - sum(k)
        col = []
        for (c, _), ki in zip(parts, k):
            col.extend([c] * max(0, ki))
        self._cols = col
        self.queue_draw()

    def _on_draw(self, _area, cr, W, H):
        cols = self._cols
        if not cols or W < 4 or H < 4:
            return
        w = 10.0
        h = w * 1.1547
        sx = w + 1.6
        sy = h * 0.75 + 1.4
        vb_w = self.C * sx + sx / 2
        vb_h = (self.R - 1) * sy + h
        s = min(W / vb_w, H / vb_h)
        dx = 0.0                                   # xMin
        dy = H - vb_h * s                          # yMax: bottom-aligned
        for i, c in enumerate(cols):
            r, col = divmod(i, self.C)
            cx = (w / 2 + col * sx + (sx / 2 if r % 2 else 0)) * s + dx
            cy = (h / 2 + r * sy) * s + dy
            rad = h / 2 * s
            cr.set_source_rgb(*P.hex_rgb(c))
            for q in range(6):
                a = math.pi / 3 * q - math.pi / 2
                px, py = cx + math.cos(a) * rad, cy + math.sin(a) * rad
                if q:
                    cr.line_to(px, py)
                else:
                    cr.move_to(px, py)
            cr.close_path()
            cr.fill()