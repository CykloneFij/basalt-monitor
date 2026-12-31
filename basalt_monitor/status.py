"""The window's top: the header strip and Strata's hero row.

StatusSection is the TUI's header row (model, engine, uptime, state,
slots).  HeroRow ports the web console's hero — app.js's drawHero plus
the experts column of drawExperts: decode, prefill and the experts'
share as big figures with their 60 s charts, the expert map in the
third column with its key line under it.
"""
from __future__ import annotations

import math

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

from . import palette as P
from .formatters import (best_read, fmt, is_num, mk, nice, read_rate,
                         real_read, tail60, tick, uptime)
from .mapview import ExpertMap
from .widgets import SparkChart

FG, DIM, FG2 = P.FG, P.FG3, P.FG2


class StatusSection(Gtk.Box):
    """Two header lines: the engine's, and the mirror's.

    Line one is the TUI's header row (model, engine, uptime, state,
    slots, phase); line two carries the OpenCode mirror segment and
    exists only while a service is configured — so updates never
    reflow the header, only a config change shifts it by one line.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.label = Gtk.Label(xalign=0, wrap=True)
        self.label.set_markup("")
        self.append(self.label)
        self.agent_label = Gtk.Label(xalign=0, wrap=True)
        self.agent_label.set_visible(False)
        self.append(self.agent_label)
        self._last = None
        self._agent = None      # mirror segs: list of segs, or None

    def update(self, st: dict, sl: list, m: dict):
        lv = m.get("live") or {}
        slots = lv.get("slots") or {}
        phase = lv.get("phase") or ""
        if st.get("asleep"):
            word, col = "asleep", P.WARN
        elif st.get("loaded"):
            word, col = "loaded", P.OK
        else:
            word, col = "off", FG2
        quant = (m.get("engine") or {}).get("quant")
        segs = [
            ("basalt ", DIM, False),
            ((st.get("model") or "?") + (f" ({quant})" if quant else ""), FG, True),
            ("  ·  engine ", DIM, False), (st.get("engine") or "?", None, False),
            ("  ·  up ", DIM, False), (uptime(st.get("uptime_s")), None, False),
            ("  ·  ", DIM, False), (word, col, True),
            ("  ·  slots ", DIM, False),
            (f"{slots.get('active', '?')}/{slots.get('total', '?')}", None, False),
        ]
        if phase:
            segs += [("  ·  ", DIM, False), (phase, P.PANEL_CYAN, False)]
        self._rerender(segs)

    def _rerender(self, segs):
        markup = mk(*segs)
        if markup != self._last:
            self.label.set_markup(markup)
            self.label._markup = markup
            self._last = markup

    def set_agent(self, seg):
        """Mirror segs (list of (text, colour, bold)) or None to hide.
        Its own line: the engine line never moves when it appears."""
        if seg != self._agent:
            self._agent = seg
            if seg:
                self.agent_label.set_markup(mk(*seg))
                self.agent_label.set_visible(True)
            else:
                self.agent_label.set_markup("")
                self.agent_label.set_visible(False)


def _lab(text: str, *classes) -> Gtk.Label:
    lab = Gtk.Label(xalign=0, label=text)
    for c in classes:
        lab.add_css_class(c)
    return lab


def _clear(box):
    while True:
        c = box.get_first_child()
        if c is None:
            return
        box.remove(c)


def _heat_hex(t: float) -> str:
    """console-kit's heatAt as a markup colour."""
    r, g, b = P.heat_at(t)
    return "#{:02X}{:02X}{:02X}".format(*(round(c * 255) for c in (r, g, b)))


def _heat_top(best, v) -> int:
    """console-kit's heatTop: the ramp's span for one figure."""
    return max(400, math.ceil(max(best or 0, v or 0) * 1.1 / 100) * 100)


RAM_OUTLINE = "#A4AEB8"   # the web console's .sw.ram stroke


class _Hex(Gtk.DrawingArea):
    """A legend swatch: the 9×10 hexagon in a tier's colour.  The ram
    style (CPU and SSD with the map up) draws it dark with a light
    outline, the way the web console's map draws those cells."""

    def __init__(self, color: str, outline: bool = False):
        super().__init__()
        self.set_size_request(9, 10)
        self.set_valign(Gtk.Align.CENTER)
        self._color = color
        self._outline = outline
        self.set_draw_func(self._on_draw)

    def _on_draw(self, _area, cr, W, H):
        cr.move_to(W / 2, 0)
        for x, y in ((W, H * .25), (W, H * .75), (W / 2, H),
                     (0, H * .75), (0, H * .25)):
            cr.line_to(x, y)
        cr.close_path()
        if self._outline:
            cr.set_source_rgb(*P.hex_rgb(P.BASALT_800))
            cr.fill_preserve()
            cr.set_source_rgb(*P.hex_rgb(RAM_OUTLINE))
            cr.set_line_width(1.1)
            cr.stroke()
        else:
            cr.set_source_rgb(*P.hex_rgb(self._color))
            cr.fill()


class HeroRow(Gtk.Box):
    """The web console's hero: DECODE | PREFILL | EXPERTS.  Each figure
    column carries its qualifier, its 60 s chart with the axis tick, and
    its sub line; the third column holds the expert map and its key."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=48)
        self.set_margin_top(14)
        self.set_margin_bottom(10)
        # vexpand anywhere inside the hero makes the root box feed the
        # hero the surplus instead of the bottom (measured) — so the map
        # and the charts stay fixed-height and the bottom expands
        self.map = ExpertMap()
        self.map.set_vexpand(False)
        self.map.set_size_request(-1, 300)

        # the box splits surplus equally across the columns (measured),
        # so a column's natural width moving with its mode text pumps the
        # whole row (~20 px typical, ~150 px on a worst-case flip); the
        # reserves pin each column's nat to its CSS worst case and
        # freeze the row.  Cost: the floor also binds the min.
        self._dc = self._figure_column("DECODE", 230)
        self._pc = self._figure_column("PREFILL", 300)
        self._append_expert_column()

    def _figure_column(self, title: str, reserve: int) -> dict:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(reserve, -1)
        box.set_hexpand(True)
        self.append(box)
        krow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        krow.append(_lab(title, "bp-hero-k"))
        krow.append(_lab("", "bp-hero-kq"))
        box.append(krow)
        fig = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        v = _lab("-", "bp-hero-v")
        fig.append(v)
        u = _lab("tok/s", "bp-hero-u")
        u.set_valign(Gtk.Align.END)
        fig.append(u)
        box.append(fig)
        sub = _lab("", "bp-hero-s")
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(sub)
        crow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ch = SparkChart(330, P.FG2, fill=True)
        crow.append(ch)
        tk = _lab("", "bp-hero-tk")
        tk.set_valign(Gtk.Align.START)
        crow.append(tk)
        box.append(crow)
        return {"box": box, "k": krow.get_first_child(),
                "kq": krow.get_last_child(), "v": v, "u": u, "sub": sub,
                "ch": ch, "tk": tk}

    def _append_expert_column(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(340, -1)
        self.append(box)
        krow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._ek = _lab("EXPERTS", "bp-hero-k")
        krow.append(self._ek)
        self._ekq = _lab("", "bp-hero-kq")
        krow.append(self._ekq)
        box.append(krow)
        fig = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._ev = _lab("-", "bp-hero-v")
        fig.append(self._ev)
        self._eswatch = _Hex(P.TIER[0])
        fig.append(self._eswatch)
        en = _lab("VRAM", "bp-hero-un")
        en.set_valign(Gtk.Align.END)
        fig.append(en)
        box.append(fig)
        self._eleg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                             spacing=22)
        box.append(self._eleg)
        box.append(self.map)
        self._ekey = _lab("", "bp-hero-key")
        self._ekey.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(self._ekey)

    # --- update: one full tick's worth of figures ---

    def update(self, st, sl, m):
        live = m.get("live") or {}
        reqs = m.get("requests") or []
        best = m.get("best") or {}
        hist = m.get("history") or {}
        eng = m.get("engine") or {}
        slots = sl or []
        act = sum(1 for s in slots if s.get("is_processing"))
        total = (live.get("slots") or {}).get("total") or 1
        r = reqs[0] if reqs else {}
        self._fill_dec(live, reqs, best, hist, act, total)
        self._fill_pre(live, reqs, best, hist)
        self._fill_exp(m, r, eng)
        self.feed_map(m)

    def feed_map(self, m):
        """The fast tick moves the map alone."""
        self.map.feed(m.get("experts_map"))

    def _fill_dec(self, live, reqs, best, hist, act, total):
        generating = live.get("state") == "generating"
        rd = next((x for x in reqs if is_num(x.get("decode_tok_s"))), None)
        last = rd.get("decode_tok_s") if rd else None
        live_dec = generating and is_num(live.get("tok_s"))
        dec = live.get("tok_s") if live_dec else last
        if live_dec:
            qual = ("all slots · " if total > 1 else "") + "last 2 s"
        elif last is not None:
            qual = "last request"
        else:
            qual = ""
        c = self._dc
        c["kq"].set_text(qual)
        bd = (best.get("decode") or {}).get("tok_s")
        c["v"].set_markup(self._figure(f"{dec:.1f}" if is_num(dec) else None,
                                       dec, live_dec, bd))
        if total > 1:
            sub = (f"{total} slots · {act} busy" if act
                   else f"{total} slots · idle")
        else:
            sub = f"1 slot · {'busy' if act else 'idle'}"
        c["sub"].set_text(sub)
        self._chart(c, tail60(hist.get("tok_s")), dec, live_dec)

    def _fill_pre(self, live, reqs, best, hist):
        reading = live.get("state") == "reading"
        rp = next((x for x in reqs if real_read(x)), None)
        last_pre = read_rate(rp) if rp else None
        live_pre = (reading and is_num(live.get("prefill_tok_s_mean"))
                    and live["prefill_tok_s_mean"] > 0)
        pre = live["prefill_tok_s_mean"] if live_pre else last_pre
        qual = ""
        if not live_pre and last_pre is not None:
            qual = "last request" if rp is (reqs[0] if reqs else None) \
                else "last read"
        bp = best_read(best, reqs)
        c = self._pc
        c["kq"].set_text(qual)
        c["v"].set_markup(self._figure(fmt(pre) if is_num(pre) else None,
                                       pre, live_pre, (bp or {}).get("tok_s")))
        r = reqs[0] if reqs else {}
        c["sub"].set_text(self._prompt_line(r))
        vals = [v if is_num(v) and v > 0 else (0.0 if v == 0 else None)
                for v in tail60(hist.get("prefill_tok_s_mean"))]
        self._chart(c, vals, pre, live_pre)

    @staticmethod
    def _figure(text, v, live, best):
        """One hero figure: the value, or a dash; the heat tint only
        while the engine is actually moving."""
        if text is None:
            return "-"
        if not live:
            return text
        t = max(.56, min(1.0, max(0.0, v / _heat_top(best, v))))
        return f'<span foreground="{_heat_hex(t)}">{text}</span>'

    @staticmethod
    def _chart(c, vals, shown, live):
        vmax = nice(max([40, shown if is_num(shown) else 0]
                        + [v for v in vals if is_num(v)]))
        c["ch"].feed(vals, color=P.ACCENT if live else P.FG2, lo=0, hi=vmax)
        c["tk"].set_text(tick(vmax))

    @staticmethod
    def _prompt_line(r):
        """last prompt 180,227 tok in 0.47 s · 100% cached (four forms)."""
        if not is_num(r.get("prompt_tokens")):
            return ""
        tok = fmt(r["prompt_tokens"])
        secs = (f"{r['prompt_ms'] / 1000:.2f}"
                if is_num(r.get("prompt_ms")) else None)
        hit = (round(r["reused"] / r["prompt_tokens"] * 100)
               if r["prompt_tokens"] > 0 and is_num(r.get("reused"))
               else None)
        if secs is not None:
            return (f"last prompt {tok} tok in {secs} s"
                    + (f" · {hit}% cached" if hit is not None else ""))
        return f"last prompt {tok} tok" + (f" · {hit}% cached"
                                           if hit is not None else "")

    def _fill_exp(self, m, r, eng):
        """The experts column: the tier split of the last request's
        routed lookups — the first tier is the figure, the rest the
        legend; the resident case has no ledger and is all VRAM."""
        resident = (not eng.get("spill") and is_num(eng.get("expert_slots"))
                    and is_num(eng.get("expert_total"))
                    and eng["expert_total"] > 0
                    and eng["expert_slots"] >= eng["expert_total"])
        peer = r.get("pcie_share") if is_num(r.get("pcie_share")) else None
        hit = 1.0 if resident else (r.get("hit_rate")
                                    if is_num(r.get("hit_rate")) else None)
        spill = eng.get("spill")
        if spill:
            ssd = (r.get("ssd_share") if is_num(r.get("ssd_share"))
                   else (0.0 if hit is not None else None))
        else:
            ssd = 0
        tiers = [("VRAM", P.TIER[0],
                  None if hit is None else hit * (1 - (peer or 0)))]
        if peer is not None:
            peers = max(0, len((m.get("hardware") or {}).get("gpus") or []) - 1)
            name = (f"Peer cards ×{peers}" if peers > 1
                    else "Peer card" if peers == 1 else "Over PCIe")
            tiers.append((name, P.TIER[1], peer))
        tiers.append(("CPU", P.TIER[2],
                      None if hit is None else
                      max(0.0, (1 - hit) * (1 - (peer or 0)) - (ssd or 0))))
        if spill:
            tiers.append(("SSD", P.TIER[3], ssd))
        ram = bool(m.get("experts_map"))
        val = lambda x: f"{x * 100:.1f}%"
        first = tiers[0]
        self._ev.set_markup("-" if first[2] is None else val(first[2]))
        self._eswatch._color = first[1]
        self._eswatch._outline = False
        self._eswatch.queue_draw()
        _clear(self._eleg)
        for name, color, v in tiers[1:]:
            entry = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            entry.append(_Hex(color, outline=ram and color != P.TIER[0]
                              and color != P.TIER[1]))
            entry.append(_lab(name, "bp-leg-k"))
            entry.append(_lab("-" if v is None else val(v), "bp-leg-b"))
            self._eleg.append(entry)
        self._ekq.set_text("last request" if r else "")
        self._ekey.set_text(self._key_line(m, eng, r, resident, hit, spill))
        # the web console tints the column's title and its key line while
        # experts are read from the SSD (.exp.spill .k)
        for lab in (self._ek, self._ekey):
            if spill:
                lab.add_css_class("bp-warn")
            else:
                lab.remove_css_class("bp-warn")

    @staticmethod
    def _key_line(m, eng, r, resident, hit, spill):
        """The line under the map: the SSD warning, the map's shape, or
        the held count with where the lookups were served."""
        if spill:
            gib = (spill.get("bytes") or 0) / 1024 ** 3
            return (f"{fmt(spill.get('experts'))} experts on SSD "
                    f"({gib:.1f} GiB) · needs {gib:.1f} GiB more RAM")
        em = m.get("experts_map") or {}
        tier = em.get("tier") or []
        if tier:
            per = max(1, round((em.get("total") or 0) / len(tier)))
            return f"{fmt(per)} experts a cell · Glow: busier than usual"
        held = ""
        if is_num(eng.get("expert_slots")) and is_num(eng.get("expert_total")):
            held = (f"{fmt(min(eng['expert_slots'], eng['expert_total']))} "
                    f"of {fmt(eng['expert_total'])} in VRAM")
        if resident:
            status = "All in VRAM"
        elif hit is None:
            status = "no lookups reported" if r else "no request yet"
        else:
            status = "last request's lookups"
        return f"{held} · {status}" if held else status
