"""The bottom block: Strata's four views — recents, stats, slots, hardware.

Full port of the basalt dashboard's console panes: console-panes.js
(requests/queue, ctxHistory, lastList/cacheList, slotCards/slotRows) and
app.js (sessionList, drawStats, sbTable/labelledBar/vramSplit/gpuDetail/
gpuRich/gpuFoot/drawHw), with app.css's dense bottom-view rules translated
to GTK boxes (layout) and view-scoped CSS classes (colour/typography —
window.py).  Keys 1-4 switch views.

Each page builds its widgets once and feeds them in update(); only the
visible page is fed (the others catch up when switched to), as Strata draws
only the open pane.  Tables with variable row counts are the one exception:
they are rebuilt from their feed data each tick.
"""
from __future__ import annotations

import cairo
import math
import time
from collections import deque

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

from . import palette as P
from .formatters import (API, best_read, big, cached, clock, dur, ep, fmt,
                         gib1, is_num, kc, kn, lim, link, mss, nice,
                         read_rate, real_read, short_cpu, short_gpu, stats,
                         busy_stats, tail60, uptime)
from .widgets import HexCells, SlotStrip, SparkChart, StackedBar, VBars

VIEW_NAMES = ("recents", "stats", "slots", "hardware")


# ---------------------------------------------------------------- helpers --

def _js_round(x: float) -> int:
    """JS Math.round: halves round up (Python's round() is banker's)."""
    return math.floor(x + 0.5)


def _clamp(x, lo, hi):
    return min(hi, max(lo, x))


def _lbl(text="", *classes, xalign=0) -> Gtk.Label:
    lab = Gtk.Label(xalign=xalign, label=text)
    for c in classes:
        lab.add_css_class(c)
    return lab


def _h3(title: str, extra: str = "") -> Gtk.Box:
    """A pane heading (.pane h3): mono uppercase left, its meta right."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    t = _lbl(title.upper(), "bp-h3")
    t.set_hexpand(True)
    row.append(t)
    if extra:
        row.append(_lbl(extra, "bp-h3-s"))
    return row


def _h4(title: str, extra: str = "", hot: bool = False) -> Gtk.Box:
    """A card heading (.scard h4 / .hw h4): mono uppercase, meta right.
    hot=True styles the meta as a GPU-card number — bright, 13px,
    weight 500 (bp-sb-num) — instead of the dim meta grey."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    t = _lbl(title.upper(), "bp-h4")
    t.set_hexpand(True)
    t.set_ellipsize(Pango.EllipsizeMode.END)
    row.append(t)
    if extra:
        row.append(_lbl(extra, "bp-sb-num" if hot else "bp-h4-s"))
    return row


def _kv(k: str, v) -> Gtk.Box:
    """A key/value row (.kv > div): dt left, mono dd right.  v may be a
    (text, unit) pair — the unit a smaller dim span (.u)."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    row.add_css_class("bp-kv")
    a = _lbl(k, "bp-kv-k")
    a.set_hexpand(True)
    a.set_ellipsize(Pango.EllipsizeMode.END)
    row.append(a)
    d = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    d.set_halign(Gtk.Align.END)
    if isinstance(v, tuple):
        d.append(_lbl(v[0], "bp-kv-v"))
        d.append(_lbl(v[1], "bp-u"))
    else:
        d.append(_lbl(v, "bp-kv-v"))
    row.append(d)
    return row


def _table(headers, rows, row_cls=None) -> Gtk.Grid:
    """A data table: headers are (text, right?), cells text or
    (text, *classes); row_cls names each row's extra class ("live").
    Rebuilt per tick by the callers whose columns move."""
    g = Gtk.Grid()
    g.set_column_spacing(12)
    for j, (h, right) in enumerate(headers):
        lab = _lbl(h, "bp-th-r" if right else "bp-th")
        lab.set_xalign(1 if right else 0)
        g.attach(lab, j, 0, 1, 1)
    for i, row in enumerate(rows, 1):
        rc = row_cls[i - 1] if row_cls else ""
        for j, cell in enumerate(row):
            right = headers[j][1]
            if isinstance(cell, tuple):
                text, classes = cell[0], list(cell[1:])
            else:
                text, classes = cell, []
            if right:
                classes.append("bp-td-r")
            lab = _lbl(text, "bp-td", *classes)
            if rc:
                lab.add_css_class(rc)
            lab.set_xalign(1 if right else 0)
            g.attach(lab, j, i, 1, 1)
    return g


def _clear(box):
    while True:
        child = box.get_first_child()
        if child is None:
            return
        box.remove(child)


def _kn_local(n) -> str:
    """The requests table's short counts: 16.7k, 1.2k, 167k, 1.2M."""
    if n >= 1e6:
        return f"{n / 1e6:.1f}M"
    if n >= 1e5:
        return f"{_js_round(n / 1e3)}k"
    if n >= 1e3:
        return f"{n / 1e3:.1f}k"
    return str(_js_round(n))


def _accept(s):
    """Drafts accepted over offered, only past 20 drafts (else None)."""
    off = s.get("drafts_offered")
    if is_num(off) and off > 20:
        return _js_round((s.get("drafts_accepted") or 0) / off * 100)
    return None


def _prefix_hit(s):
    r, p = s.get("reused"), s.get("prompt_tokens")
    if is_num(r) and is_num(p) and p > 0:
        return _js_round(r / p * 100)
    return None


def _has_drafts(s) -> bool:
    """A model with no drafting has no figures to show."""
    return is_num(s.get("drafts_offered")) or is_num(s.get("draft_len"))


def _slot_word(s) -> str:
    if not s.get("is_processing"):
        return "Idle"
    return "Reading" if s.get("state") == "prefill" else "Decoding"


def _pct_of(a, b) -> int:
    return _js_round(a / b * 100) if b else 0


def _bar4(frac) -> StackedBar:
    """strata's .bar4: a 4px FG2 fill on a BASALT_800 trough."""
    b = StackedBar(height=4)
    b.feed([(_clamp(frac or 0, 0, 1), P.FG2)], total=1.0)
    return b


def _secs(v) -> str:
    """ui.seconds: 12.3 s, or - without the figure."""
    return f"{v:.1f} s" if is_num(v) else "-"


# --------------------------------------------------------------- bottom --

class BottomPanel(Gtk.Box):
    """The bottom block: Strata's four views in a stack, keys 1-4 switch.

    update(st, sl, m) feeds the visible page only; a page switched to
    catches up from the last feed, as Strata draws only the open pane.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add_css_class("bp")
        self._view = 0
        self._recent = 10
        self._data = None
        self._pages = (RecentsPage(), StatsPage(), SlotsPage(), HardwarePage())
        self._stack = Gtk.Stack()
        for page, name in zip(self._pages, VIEW_NAMES):
            # each view scrolls itself: a hidden view's content must not
            # stretch the stack, or every view inherits its height
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_propagate_natural_width(True)
            sc.set_child(page)
            self._stack.add_named(sc, name)
        self._stack.set_vexpand(True)
        self.append(self._stack)

    @property
    def view(self) -> int:
        return self._view

    def set_view(self, n: int):
        self._view = _clamp(int(n), 0, 3)
        self._stack.set_visible_child_name(VIEW_NAMES[self._view])
        self._feed()

    def set_recent(self, n: int):
        self._recent = n if n in (5, 10, 20) else 10
        self._pages[0].set_recent(self._recent)
        self._feed()

    def update(self, st, sl, m):
        self._data = (st, sl, m)
        self._feed()

    def _feed(self):
        if self._data is not None:
            self._pages[self._view].update(*self._data)


# --------------------------------------------------------------- recents --

class RecentsPage(Gtk.Box):
    """View 1 — RECENTS (drawReq): the queue over the recent requests.

    The requests table shows at most `recent` rows (the r key: 5/10/20,
    newest first); the draft/expert columns follow every listed request,
    as console-panes' requestsPane decides them before the cut.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("bp-page")
        self._recent = 10
        self.append(_h3("Queue"))
        self._queue = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.append(self._queue)
        self.append(_h3("Recent requests"))
        self._reqs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.append(self._reqs)

    def set_recent(self, n):
        self._recent = n if n in (5, 10, 20) else 10

    def update(self, _st, _sl, m):
        live = m.get("live") or {}
        reqs = m.get("requests") or []
        total = (live.get("slots") or {}).get("total") or 1
        self._fill_queue(live)
        # with several models loaded the table lists all of theirs, not just
        # this engine's live request
        listed = (m.get("loaded_requests") or reqs) if live.get("models") else reqs
        self._fill_requests(live, listed[:self._recent], listed, total > 1)

    def _fill_queue(self, live):
        _clear(self._queue)
        q = live.get("queue") or []
        n = live.get("queued") or 0
        if not n and not q:
            self._queue.append(
                _lbl("Queue empty · no request is waiting", "bp-qnone"))
            return
        toks = sum(r["prompt_tokens"] for r in q
                   if is_num(r.get("prompt_tokens")))
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        row.add_css_class("bp-qsum")
        row.append(_lbl(f"{fmt(max(n, len(q)))} prompt waiting"))
        row.append(_lbl(f"{fmt(toks)} tok to read"))
        self._queue.append(row)
        rows = [[API.get(r.get("api")) or r.get("api") or "-",
                 fmt(r["prompt_tokens"]) if is_num(r.get("prompt_tokens"))
                 else "-",
                 mss(r.get("waited_s") or 0)] for r in q]
        self._queue.append(_table([("API", False), ("Prompt tok", True),
                                   ("Waiting", True)], rows))

    def _fill_requests(self, live, reqs, all_reqs, multi):
        _clear(self._reqs)
        many = isinstance(live.get("models"), list)

        def busy(x):
            return x.get("state") in ("reading", "generating")

        # the running requests come first, then the finished ones, newest
        # first; a request that did not simply stop is marked on its id
        run = ([x for x in live["models"] if busy(x)] if many
               else [live] if not multi and busy(live) else [])
        draft = any(_has_drafts(r) for r in all_reqs)
        hit = any(is_num(r.get("hit_rate")) for r in all_reqs)
        headers = [("Time", False), ("ID", False)]
        if many:
            headers.append(("Model", False))
        if multi:
            headers.append(("Slot", False))
        headers += [("Endpoint", False), ("Duration", True), ("Prompt", True),
                    ("Cache", True), ("Prefill", True), ("TTFT", True),
                    ("Output", True), ("Rate", True)]
        if draft:
            headers.append(("Draft", True))
        if hit:
            headers.append(("Experts", True))

        def tok(v):
            return _kn_local(v) if is_num(v) else "-"

        rows, row_cls = [], []
        now = time.time()
        for x in run:
            el = x.get("elapsed_s")
            row = [clock(now - (el or 0)), "Running"]
            if many:
                row.append((x.get("model") or "-", "dim"))
            if multi:
                row.append(("-", "dim"))
            tps = x.get("tok_s")
            row += ["-", _secs(el), "-", "-", "-", tok(x.get("generated")),
                    f"{tps:.1f}" if is_num(tps) else "-"]
            if draft:
                row.append("-")
            if hit:
                row.append("-")
            rows.append(row)
            row_cls.append("bp-live")
        for r in reqs:
            f = r.get("finish")
            odd = ("bp-err" if f == "error" else "bp-warn") if f and f != "stop" else ""
            idt = str(r.get("id", "-")) + (f" · {f}" if odd else "")
            p = r.get("prompt_tokens")
            ph = _prefix_hit(r)
            row = [clock(r.get("time")), (idt, odd) if odd else idt]
            if many:
                row.append((r.get("model") or "-", "dim"))
            if multi:
                row.append((f"s{int(r['slot']) + 1}", "dim")
                           if is_num(r.get("slot")) else ("-", "dim"))
            tps = r.get("decode_tok_s")
            row += [ep(r.get("path")), _secs(r.get("duration_s")),
                    tok(p) if is_num(p) and p > 0 else "-",
                    f"{ph}%" if ph is not None else "-",
                    tok(read_rate(r)) if real_read(r) else "-",
                    _secs(r.get("ttft_s")), tok(r.get("output_tokens")),
                    f"{tps:.1f}" if is_num(tps) else "-"]
            if draft:
                a = _accept(r)
                row.append(f"{a}%" if a is not None else "-")
            if hit:
                hr = r.get("hit_rate")
                row.append(f"{hr * 100:.1f}%" if is_num(hr) else "-")
            rows.append(row)
            row_cls.append("")
        if not rows:
            self._reqs.append(_lbl("No requests yet", "bp-qnone"))
            return
        self._reqs.append(_table(headers, rows, row_cls))


# ------------------------------------------------------------------ stats --

class StatsPage(Gtk.Box):
    """View 2 — STATS (drawStats): the tokens of the recent requests, the
    last request with the best since the server started, and the totals.

    The chart column keeps its VBars and only refuels; the two fixed
    columns are small and rebuild each tick, cacheList included or not.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add_css_class("bp-page")
        # the chart column: heading + "Last n", legend, bars with ticks
        chart = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        chart.set_hexpand(True)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        t = _lbl("Tokens per request".upper(), "bp-h3")
        t.set_hexpand(True)
        self._cx_meta = _lbl("", "bp-h3-s")
        head.append(t)
        head.append(self._cx_meta)
        chart.append(head)
        self._cx_none = _lbl("No requests yet", "bp-qnone")
        self._cx_none.set_visible(False)
        chart.append(self._cx_none)
        legend = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        legend.add_css_class("bp-lg")
        for text, cls in (("Prompt read", "bp-sw-read"),
                          ("Generated", "bp-sw-gen")):
            item = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            sw = Gtk.Box()
            sw.add_css_class("bp-sw")
            sw.add_css_class(cls)
            item.append(sw)
            item.append(_lbl(text))
            legend.append(item)
        self._legend = legend
        chart.append(legend)
        self._bars = VBars(72, P.GREY_50, P.ACCENT, frac=0.62)
        ticks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        ticks.add_css_class("bp-ticks")
        self._tk_top = _lbl("", "bp-tick", xalign=1)
        self._tk_mid = _lbl("", "bp-tick", xalign=1)
        self._tk_mid.set_vexpand(True)
        self._tk_mid.set_valign(Gtk.Align.CENTER)
        self._tk_bot = _lbl("0", "bp-tick", xalign=1)
        ticks.append(self._tk_top)
        ticks.append(self._tk_mid)
        ticks.append(self._tk_bot)
        self._mid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._mid.set_margin_top(14)
        self._mid.set_margin_bottom(20)
        self._mid.set_vexpand(True)
        self._mid.append(self._bars)
        self._mid.append(ticks)
        chart.append(self._mid)
        self._xl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self._xl.append(_lbl("Oldest"))
        latest = _lbl("Latest", xalign=1)
        latest.set_hexpand(True)
        self._xl.append(latest)
        chart.append(self._xl)
        # the two fixed columns: last/best + cache, then the totals
        self._col2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._col2.add_css_class("bp-stats-col")
        self._col2.set_size_request(230, -1)
        self._col3 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._col3.add_css_class("bp-stats-col")
        self._col3.set_size_request(180, -1)
        # one row, so the chart flexes to the tallest column's height
        # and its bottom lines up with the columns' in every state
        row = Gtk.Grid()
        row.set_column_spacing(40)
        row.set_valign(Gtk.Align.START)
        row.attach(chart, 0, 0, 1, 1)
        row.attach(self._col2, 1, 0, 1, 1)
        row.attach(self._col3, 2, 0, 1, 1)
        self.append(row)

    def update(self, _st, _sl, m):
        live = m.get("live") or {}
        reqs = m.get("requests") or []
        self._fill_chart(reqs)
        self._fill_last(m.get("best") or {}, reqs)
        self._fill_cache(m.get("conversation"), live)
        self._fill_totals(m.get("totals"))

    def _fill_chart(self, reqs):
        """ctxHistory: stacked columns, one per recent request, oldest
        first — prompt read under generated, scaled to the largest."""
        bars = []
        for r in reqs[:24][::-1]:
            p = r.get("prompt_tokens") or 0
            bars.append((p - _clamp(r.get("reused") or 0, 0, p),
                         r.get("output_tokens") or 0))
        if not bars:
            self._cx_meta.set_text("")
            for w in (self._legend, self._mid, self._xl):
                w.set_visible(False)
            self._cx_none.set_visible(True)
            return
        top = nice(max([1] + [p + g for p, g in bars]) / 1.15)
        self._cx_meta.set_text(f"Last {len(bars)}")
        self._tk_top.set_text(kc(top))
        self._tk_mid.set_text(kc(top / 2))
        self._bars.feed(bars, vmax=top)
        for w in (self._legend, self._mid, self._xl):
            w.set_visible(True)
        self._cx_none.set_visible(False)

    def _fill_last(self, best, reqs):
        """lastList: the newest request, then the best decode and prefill
        since the server started."""
        _clear(self._col2)
        r = reqs[0] if reqs else None
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        col.append(_h3("Last request"))
        kv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        kv.add_css_class("bp-kvs")
        pt = r.get("prompt_tokens") if r else None
        if r and is_num(pt):
            ms = r.get("prompt_ms")
            v = (f"{fmt(pt)} tok in {(ms / 1000):.2f} s" if is_num(ms)
                 else f"{fmt(pt)} tok")
        else:
            v = "-"
        kv.append(_kv("Prompt", v))
        reused = r.get("reused") if r else None
        hit = (f"{_js_round(reused / pt * 100)}%"
               if r and is_num(pt) and pt > 0 and is_num(reused) else "-")
        kv.append(_kv("Prefix cache hit", hit))
        tps = r.get("decode_tok_s") if r else None
        kv.append(_kv("Decode",
                      f"{tps:.1f} tok/s" if is_num(tps) else "-"))
        col.append(kv)
        col.append(_h3("Best since the server started"))
        kv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        kv.add_css_class("bp-kvs")
        bd = best.get("decode")
        kv.append(_kv("Decode",
                      f"{fmt(bd.get('tok_s'), 1)} tok/s" if bd else "-"))
        bp = best_read(best, reqs)
        kv.append(_kv("Prefill",
                      f"{fmt(bp.get('tok_s'))} tok/s" if bp else "-"))
        col.append(kv)
        self._col2.append(col)

    def _fill_cache(self, conv, live):
        """cacheList: only when something is cached — or parking was
        refused — with a model up."""
        up = conv is not None and live.get("state") not in (
            "unloaded", "asleep", "loading")
        refused = bool(up and is_num(conv.get("refused"))
                       and conv["refused"] > 0)
        has = cached(conv, live)
        if not has and not refused:
            return
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        col.append(_h3("Conversation cache"))
        kv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        kv.add_css_class("bp-kvs")
        if has:
            kv.append(_kv("Cached", f"{conv.get('parked')} chat cached · "
                                    f"{gib1(conv.get('bytes'))} GiB"))
            if is_num(conv.get("evictions")):
                kv.append(_kv("Evicted to make room",
                              fmt(conv["evictions"])))
        if refused:
            kv.append(_kv("Parking refused", fmt(conv["refused"])))
        if has and is_num(conv.get("restored")):
            ms = conv.get("restored_ms")
            v = (f"{fmt(conv['restored'])} tok in {round(ms)} ms"
                 if is_num(ms) else f"{fmt(conv['restored'])} tok")
            kv.append(_kv("Last restore", v))
        col.append(kv)
        self._col2.append(col)

    def _fill_totals(self, totals):
        """sessionList: the session's figures, or the served line alone."""
        _clear(self._col3)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        col.append(_h3("Totals"))
        kv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        kv.add_css_class("bp-kvs")
        col.append(kv)
        t = totals if is_num((totals or {}).get("requests")) else None
        if not t:
            kv.append(_kv("Requests served", "-"))
        else:
            since = t.get("since")
            if is_num(since) and since > 0:
                lt = time.localtime(since)
                when = (f"{time.strftime('%b', lt)} {lt.tm_mday}, "
                        f"{lt.tm_year}, {lt.tm_hour % 12 or 12}:"
                        f"{lt.tm_min:02d} "
                        f"{'AM' if lt.tm_hour < 12 else 'PM'}")
            else:
                when = "-"
            pms, dms = t.get("prompt_ms") or 0, t.get("decode_ms") or 0
            written, prompt = t.get("written") or 0, t.get("prompt") or 0
            reused = t.get("reused") or 0
            kv.append(_kv("Requests served", fmt(t.get("requests"))))
            kv.append(_kv("Tokens written", fmt(t.get("written"))))
            kv.append(_kv("Prompt tokens", fmt(t.get("prompt"))))
            kv.append(_kv("Reused from cache", fmt(t.get("reused"))))
            kv.append(_kv("Time reading", dur(t.get("prompt_ms"))))
            kv.append(_kv("Time generating", dur(t.get("decode_ms"))))
            kv.append(_kv("Average decode",
                          f"{written / (dms / 1000):.1f} tok/s"
                          if dms > 0 else "-"))
            kv.append(_kv("Average read",
                          f"{fmt((prompt - reused) / (pms / 1000))} tok/s"
                          if pms > 0 else "-"))
            kv.append(_kv("Counting since", when))
        self._col3.append(col)


# ------------------------------------------------------------------ slots --

def _fig_row(main, small="", hot=False, fig=False):
    """A section's headline: .xl (the request's figure, small text under)
    or .big (the context's number with its unit)."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    row.append(_lbl(main, ("bp-xl-hot" if hot else "bp-xl") if not fig
                    else "bp-big-b"))
    if small:
        row.append(_lbl(small, "bp-u" if fig else "bp-small"))
    return row


def _kvs(rows):
    """The .kv.sm block; a None row (a PENDING field) is left out."""
    kv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    kv.add_css_class("bp-kvs")
    for r in rows:
        if r:
            kv.append(_kv(r[0], r[1]))
    return kv


def _settled(s, last):
    """An idle slot keeps its context and drafting counts but no request
    figures; those come from its last request (console-panes' settled)."""
    if s.get("is_processing") or not last:
        return s
    out = dict(s)
    out["prompt_tokens"] = last.get("prompt_tokens")
    out["reused"] = last.get("reused")
    out["generated"] = last.get("output_tokens")
    out["ttft_s"] = last.get("ttft_s")
    for k_src, k_last in (("draft_len", "draft_len"),
                          ("drafts_offered", "drafts_offered"),
                          ("drafts_accepted", "drafts_accepted")):
        if out.get(k_src) is None:
            out[k_src] = last.get(k_last)
    return out


def _slot_parts(s):
    """slotParts: the used context split into cached prefix, prompt read,
    generated and other — scaled so the parts fit the used tokens."""
    prompt = s.get("prompt_tokens") or 0
    cached = _clamp(s.get("reused") or 0, 0, prompt)
    read = prompt - cached
    gen = s.get("generated") or 0
    n = s.get("n_ctx") or 1
    used = s.get("ctx_used") or 0
    known = cached + read + gen
    k = min(1.0, used / known) if known > 0 else 0.0
    return {"n": n, "used": used, "cached": cached * k, "read": read * k,
            "gen": gen * k, "other": max(0.0, used - known * k)}


# the slot figures a prefilling slot stops reporting; the last value
# seen is kept so the drafting and expert sections never vanish
_FIG_KEYS = ("accept_pos", "draft_len", "drafts_offered",
             "drafts_accepted", "hit")


class SlotsPage(Gtk.Box):
    """View 3 — SLOTS (drawSlots): 1 slot is one full card, 2 side by
    side, 4 a 2x2 grid; past 4, two columns of compact rows.  With more
    than 4 slots only the busy and the recently-run ones are listed."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add_css_class("bp-page")
        self._body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._body.set_vexpand(True)
        self.append(self._body)
        self._fig = {}   # slot id -> the last figures the server sent

    def _last_fig(self, s):
        """A figure the server omits this tick (prefill sends no draft
        or lookup counts) keeps its last value, so the sections hold
        their column instead of vanishing mid-request."""
        mem = self._fig.setdefault(s.get("id"), {})
        out = dict(s)
        for k in _FIG_KEYS:
            if s.get(k) is not None:
                mem[k] = s[k]
            elif mem.get(k) is not None:
                out[k] = mem[k]
        return out

    def update(self, _st, sl, m):
        live = m.get("live") or {}
        total = (live.get("slots") or {}).get("total") or 1
        reqs = m.get("requests") or []
        tok = (m.get("history") or {}).get("slot_tok_s") or []
        all_slots = sl or []
        series = {}
        for s in all_slots:
            i = s.get("id")
            series[i] = tail60(tok[i] if is_num(i) and 0 <= i < len(tok)
                               else [])
        _clear(self._body)
        if not all_slots:
            self._body.append(self._slots_down(total))
            return
        shown = [s for s in all_slots
                 if total <= 4 or s.get("is_processing")
                 or any(is_num(x) and x > 0
                        for x in series.get(s.get("id")) or [])]
        n = len(shown)
        if not n:
            self._body.append(self._sidle(total))
            return
        if n > 4:
            self._body.append(self._slot_rows(shown, series))
            return
        # the strips' axis covers each card's number too, so an idle
        # strip's axis is not under it
        vals = []
        for s in shown:
            if s.get("is_processing"):
                vals.append(s.get("tok_s"))
            else:
                ml = [r for r in reqs
                      if r.get("slot") == s.get("id")
                      or (r.get("slot") is None and s.get("id") == 0)]
                vals.append((ml[0] or {}).get("decode_tok_s") if ml else None)
        mx = nice(max([20] + [v for v in vals if is_num(v)]
                      + [x for a in series.values() for x in a
                         if is_num(x)]))
        size = "full" if n == 1 else "half" if n == 2 else "quarter"
        cards = Gtk.Grid()
        cards.add_css_class("bp-scards")
        cards.set_column_homogeneous(True)
        cards.set_column_spacing(48 if n == 2 else 32)
        cards.set_row_spacing(22)
        for i, s0 in enumerate(shown):
            s = self._last_fig(s0)
            col, row = (i % 2, i // 2) if n >= 3 else (i, 0)
            cards.attach(self._slot_card(s, series[s.get("id")], reqs,
                                         mx, size), col, row, 1, 1)
        self._body.append(cards)

    def _sidle(self, total):
        """No slot is up, though slots exist: the quiet line."""
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        row.append(_lbl("No slots in use", "bp-sidle-b"))
        row.append(_lbl(" %d slots available. Busy and recent ones are "
                        "listed here." % total))
        return row

    def _slots_down(self, total):
        """No slot is up at all (no model, a load, sleep): the cards'
        layout, quiet, two sections each."""
        n = min(max(1, total), 4)
        cards = Gtk.Grid()
        cards.add_css_class("bp-scards")
        cards.set_column_homogeneous(True)
        cards.set_column_spacing(48 if n == 2 else 32)
        cards.set_row_spacing(22)
        for k in range(n):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.add_css_class("bp-card")
            card.add_css_class("bp-idle")
            head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            head.add_css_class("bp-chead")
            head.append(_lbl(f"Slot {k + 1}", "bp-chead-b"))
            card.append(head)
            grid = Gtk.Grid()
            grid.add_css_class("bp-secs")
            grid.set_column_homogeneous(True)
            grid.set_column_spacing(20)
            sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sec.append(_h4("Last request"))
            sec.append(_fig_row("-", "tok/s"))
            grid.attach(sec, 0, 0, 1, 1)
            sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sec.append(_h4("Context"))
            sec.append(_fig_row("-", "", fig=True))
            bar = StackedBar(height=12)
            bar.feed([], total=1.0)
            sec.append(bar)
            grid.attach(sec, 1, 0, 1, 1)
            card.append(grid)
            cards.attach(card, k % 2, k // 2, 1, 1)
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        wrap.add_css_class("bp-sdown")
        wrap.set_vexpand(True)
        wrap.append(cards)
        return wrap

    def _slot_rows(self, slots, series):
        """Past 4 slots: two columns of compact rows, the first taking
        the odd one out."""
        if len(slots) > 4:
            h = (len(slots) + 1) // 2
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=48)
            row.append(self._sl_block(slots[:h], series))
            row.append(self._sl_block(slots[h:], series))
            return row
        return self._sl_block(slots, series)

    def _sl_block(self, rows, series):
        """One dense .sl column: the header, then a row per slot — name,
        rate, the 60 s spark, output, context, acceptance."""
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        col.add_css_class("bp-sl")
        max_v = nice(max([20] + [x for s in rows
                                 for x in series.get(s.get("id")) or []
                                 if is_num(x)]))
        heads = [("Slot", False), ("tok/s", True), ("Last 60 s", False),
                 ("Output tok", True), ("Context", True), ("Accept", True)]
        g = Gtk.Grid()
        g.add_css_class("bp-rw-h")
        g.set_column_spacing(18)
        for j, (text, right) in enumerate(heads):
            lab = _lbl(text, "bp-th-r" if right else "bp-th")
            lab.set_xalign(1 if right else 0)
            g.attach(lab, j, 0, 1, 1)
        col.append(g)
        for s in rows:
            ser = series.get(s.get("id")) or []
            run = bool(s.get("is_processing"))
            pre = s.get("state") == "prefill"
            acc = _accept(s)
            api = API.get(s.get("api")) or s.get("api") or ""
            if not run:
                rate = "-"
            elif pre:
                pfd, pt = s.get("prefill_done"), s.get("prompt_tokens")
                rate = (f"{min(100, _js_round(pfd / pt * 100))}%"
                        if is_num(pfd) and is_num(pt) and pt else "…")
            else:
                rate = fmt(s.get("tok_s"))
            g = Gtk.Grid()
            g.add_css_class("bp-rw")
            if not run:
                g.add_css_class("bp-idle")
            g.set_column_spacing(18)
            nm = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            nm.append(_lbl(f"Slot {int(s.get('id') or 0) + 1}", "bp-rw-nm"))
            nm.append(_lbl(" · ", "bp-rw-u"))
            nm.append(_lbl(api, "bp-rw-hot" if run else "bp-rw-api"))
            g.attach(nm, 0, 0, 1, 1)
            g.attach(self._align(_lbl(rate, "bp-rw-rate", "bp-td-r"), 1),
                     1, 0, 1, 1)
            spark = SparkChart(36, P.FG2)
            spark.set_vexpand(True)
            spark.feed(ser, color=P.FG2, lo=0, hi=max_v)
            g.attach(spark, 2, 0, 1, 1)
            g.attach(self._out_cell(s), 3, 0, 1, 1)
            g.attach(self._ctx_cell(s), 4, 0, 1, 1)
            acc_cell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            acc_cell.set_halign(Gtk.Align.END)
            if acc is not None:
                acc_cell.append(_lbl(str(acc), "bp-td-r"))
                acc_cell.append(_lbl("%", "bp-u"))
            else:
                acc_cell.append(_lbl("-", "bp-td-r"))
            g.attach(acc_cell, 5, 0, 1, 1)
            col.append(g)
        return col

    @staticmethod
    def _align(w, x):
        w.set_halign(Gtk.Align.END if x else Gtk.Align.START)
        return w

    def _out_cell(self, s):
        """Output tok: the count, /limit when known, the bar under it."""
        run = bool(s.get("is_processing"))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        box.set_halign(Gtk.Align.END)
        box.set_valign(Gtk.Align.START)
        if not run:
            box.append(_lbl("-", "bp-td-r"))
            return box
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        line.append(_lbl(fmt(s.get("generated")), "bp-td-r"))
        mx = s.get("max_tokens")
        if is_num(mx) and mx > 0:
            line.append(_lbl(f"/{lim(mx)}", "bp-u"))
            box.append(line)
            box.append(_bar4(s.get("generated", 0) / mx))
        else:
            box.append(line)
        return box

    def _ctx_cell(self, s):
        """Context: used / total and the bar under it."""
        used, n = s.get("ctx_used") or 0, s.get("n_ctx") or 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        box.set_halign(Gtk.Align.END)
        box.set_valign(Gtk.Align.START)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        line.append(_lbl(kn(used), "bp-td-r"))
        line.append(_lbl(f"/{kn(n)}", "bp-u"))
        box.append(line)
        box.append(_bar4(used / n if n else 0))
        return box

    def _slot_card(self, s, ser, reqs, mx, size):
        """One card: the head (Slot N · API · endpoint), the sections
        grid, then the decode strip — not on quarter cards."""
        run = bool(s.get("is_processing"))
        X = self._sections(s, ser, reqs, size)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("bp-card")
        card.add_css_class(f"bp-{size}")
        if not run:
            card.add_css_class("bp-idle")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        head.add_css_class("bp-chead")
        head.append(_lbl(f"Slot {int(s.get('id') or 0) + 1}", "bp-chead-b"))
        head.append(_lbl("·", "bp-chead-sep"))
        head.append(_lbl(API.get(s.get("api")) or s.get("api")
                         or _slot_word(s),
                         "bp-chead-hot" if run else "bp-chead-a"))
        if X["where"]:
            head.append(_lbl("·", "bp-chead-sep"))
            head.append(_lbl(ep(X["where"]), "bp-chead-a"))
        card.append(head)
        grid = Gtk.Grid()
        grid.add_css_class("bp-secs")
        grid.set_column_homogeneous(True)
        grid.set_column_spacing(36 if size == "full" else 20)
        for j, w in enumerate((X["request"], X["context"], X["drafting"],
                               X["experts"])):
            grid.attach(w, j, 0, 1, 1)
        card.append(grid)
        if size != "quarter":
            strip = SlotStrip()
            strip.feed(ser, s.get("accept_hist") or [], mx, running=run)
            card.append(strip)
        return card

    def _sections(self, slot, ser, reqs, size):
        """slotSections: the request, context, drafting and experts
        sections, plus the full card's recent-requests table.  A row
        whose field the server does not send is left out."""
        ml = [r for r in reqs
              if r.get("slot") == slot.get("id")
              or (r.get("slot") is None and slot.get("id") == 0)]
        last = ml[0] if ml else None
        s = _settled(slot, last)
        run = bool(s.get("is_processing"))
        st = busy_stats(ser)
        acc = _accept(s)
        now = time.time()
        C = _slot_parts(s)
        hit = s.get("hit")
        started = s.get("started")
        read_ms = (s.get("prompt_ms") if run
                   else last.get("prompt_ms") if last else None)
        where = s.get("path") if run else last.get("path") if last else None
        reading = run and s.get("state") == "prefill"
        prompt = s.get("prompt_tokens")

        def pct(v):
            return f"{(v or 0) * 100:.1f}%"

        def per(v):
            return (big(v), "/ s") if is_num(v) else "-"

        def kvs(rows):
            rows = [r for r in rows if r]
            # quarter cards keep their first two rows only
            return _kvs(rows[:2] if size == "quarter" else rows)

        # --- the request: the read progress while reading, the rate else
        req = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        req.append(_h4("Current request" if run else "Last request"))
        if reading:
            pfd = s.get("prefill_done")
            fig = (f"{min(100, _js_round(pfd / prompt * 100))}%"
                   if is_num(pfd) and is_num(prompt) and prompt else "-")
            fig_small = "read"
        else:
            if run:
                rate = s.get("tok_s")
            elif last and is_num(last.get("decode_tok_s")):
                rate = last.get("decode_tok_s")
            else:
                rate = st["avg"] if st else None
            fig = fmt(rate, 1) if is_num(rate) else "-"
            fig_small = "tok/s"
        req.append(_fig_row(fig, fig_small, hot=run))
        if run and is_num(s.get("max_tokens")):
            out_v = (fmt(s.get("generated")), f"/ {lim(s['max_tokens'])}")
        elif run:
            out_v = fmt(s.get("generated"))
        elif last:
            out_v = (fmt(last.get("output_tokens")), "tok")
        else:
            out_v = "-"
        rows = [
            ["Output", out_v],
            ["Prompt", (fmt(prompt), "tok")
             if is_num(prompt) and prompt > 0 else "-"],
            ["TTFT", _secs(s.get("ttft_s"))],
        ]
        if run:
            rows.append(["Elapsed", dur((now - started) * 1000)]
                        if is_num(started) else None)
        else:
            rows.append(["Duration",
                         _secs(last.get("duration_s")) if last else "-"])
        req.append(kvs(rows))

        # --- the context: used of n, split cached / read / generated
        ctx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        ctx.append(_h4("Context"))
        ctx.append(_fig_row(kc(C["used"]),
                            f" / {kc(C['n'])} · "
                            f"{_pct_of(C['used'], C['n'])}%", fig=True))
        bar = StackedBar(height=6)
        bar.feed([(C["cached"], P.FG2),
                  (C["read"] + C["other"], P.FG3),
                  (C["gen"], P.ACCENT)], total=C["n"] or 1)
        ctx.append(bar)
        ph = _prefix_hit(s)
        ctx.append(kvs([
            ["Cache hit", f"{ph}%" if ph is not None else "-"],
            ["Cached prefix", kc(_js_round(C["cached"]))],
            ["Prompt read", kc(_js_round(C["read"] + C["other"]))],
            (["Read time", f"{(read_ms / 1000):.2f} s"]
             if is_num(read_ms) else None)]))

        # --- the drafting figures: a prefilling slot keeps the last
        # values it reported, so the section never vanishes mid-run
        drafting = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                           spacing=6)
        drafting.append(_h4("Drafting"))
        drafting.append(_fig_row(f"{acc}%" if acc is not None else "-",
                                 "accepted", fig=True))
        pos = s.get("accept_pos") or []
        if pos:
            pb = VBars(6 if size == "quarter" else 36, P.FG3,
                       gap=4.0, frac=1.0)
            pb.feed(pos, vmax=1.0)
            drafting.append(pb)
        dl, off = s.get("draft_len"), s.get("drafts_offered")
        drafting.append(kvs([
            ["Avg window", f"{dl:.1f}" if is_num(dl) else "-"],
            (["Drafts", (fmt(s.get("drafts_accepted")),
                         f"/ {fmt(off)}")]
             if is_num(off) else ["Drafts", "-"]),
            ["Tokens / step", f"{(1 + dl * acc / 100):.2f}"
             if is_num(dl) and acc is not None else "-"],
            ["Rejected", fmt(off - s.get("drafts_accepted"))
             if is_num(off) else "-"]]))

        # --- the expert lookups: a tier bar on quarter cards, the hex
        # block echoing the hero map on the rest; the last values a
        # prefilling slot stopped reporting, so it never vanishes
        experts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                          spacing=6)
        experts.append(_h4("Expert lookups"))
        if hit:
            experts.append(_fig_row(pct(hit.get("vram")), "in VRAM",
                                    fig=True))
            if size == "quarter":
                seg = StackedBar(height=6)
                seg.feed([(hit.get("vram") or 0, P.TIER[0]),
                          (hit.get("peer") or 0, P.TIER[1]),
                          (hit.get("cpu") or 0, P.TIER[2])], total=1.0)
                experts.append(seg)
            else:
                hexw = HexCells(36)
                hexw.feed([(P.TIER[0], hit.get("vram") or 0),
                           (P.TIER[1], hit.get("peer") or 0),
                           (P.TIER[2], hit.get("cpu") or 0)])
                experts.append(hexw)
            experts.append(kvs([
                (["Peer card", pct(hit.get("peer"))]
                 if hit.get("peer") is not None else None),
                ["Lookups", per(hit.get("lookups_s"))],
                (["Over PCIe", per(hit.get("peer_s"))]
                 if hit.get("peer") is not None else None),
                ["From RAM", per(hit.get("ram_s"))]]))
        else:
            experts.append(_fig_row("-", "", fig=True))

        return {"request": req, "context": ctx, "drafting": drafting,
                "experts": experts, "where": where}


# -------------------------------------------------------------- hardware --

def _r0(v) -> str:
    """A whole reading, or - without it."""
    return str(_js_round(v)) if is_num(v) else "-"


def _mb(v) -> str:
    """PCIe traffic: GB/s from 1000 MB/s up."""
    if not is_num(v):
        return "-"
    return f"{v / 1000:.1f} GB/s" if v >= 1000 else f"{_js_round(v)} MB/s"


def _sb_row(k, v, u="", st="") -> Gtk.Box:
    """sb-row: the key, its min/avg stat, then the number with its unit
    at the right."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    row.add_css_class("bp-sbrow")
    a = _lbl(k, "bp-sb-k")
    a.set_hexpand(True)
    row.append(a)
    if st:
        row.append(_lbl(st, "bp-sb-st"))
    num_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    num_box.set_halign(Gtk.Align.END)
    num_box.append(_lbl(v, "bp-sb-num"))
    if u:
        num_box.append(_lbl(u, "bp-u"))
    row.append(num_box)
    return row


def _sb_met(row_widget, chart) -> Gtk.Box:
    """sb-met: the reading row over its chart."""
    met = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    met.add_css_class("bp-sbmet")
    met.append(row_widget)
    met.append(chart)
    return met


def _sb_chart(vals, lo, hi, accent=False, hline=False) -> SparkChart:
    """sbChart: the fixed-axis line with its gradient tint; the limit's
    dashed BASALT_500 line at the top when given."""
    ch = SparkChart(48, P.ACCENT if accent else P.FG2)
    ch.feed(vals, lo=lo, hi=hi, hline=hline)
    return ch


def _sb_load(h, now, label="Load") -> Gtk.Box:
    st = stats(h)
    row = _sb_row(label, f"{_js_round(now)}%" if is_num(now) else "-", "",
                  f"Min {_js_round(st['min'])} · Avg "
                  f"{_js_round(st['avg'])}%" if st else "")
    return _sb_met(row, _sb_chart(h, 0, 100, accent=True))


def _sb_power(h, now, lim) -> Gtk.Box:
    st = stats(h)
    top = (lim if is_num(lim) and lim > 0
           else max(1, st["max"] if st else 1))
    v = _r0(now) + (f" / {_js_round(lim)}" if is_num(lim) else "")
    row = _sb_row("Power", v, "W",
                  f"Avg {_js_round(st['avg'])} W" if st else "")
    return _sb_met(row, _sb_chart(h, 0, top, hline=is_num(lim)))


def _sb_temp(h, now) -> Gtk.Box:
    st = stats(h)
    lo = min(40, math.floor(st["min"]) - 5) if st else 40
    hi = max(85, math.ceil(st["max"]) + 5) if st else 85
    row = _sb_row("Temp", _r0(now), "°C",
                  f"Min {_js_round(st['min'])} · Max "
                  f"{_js_round(st['max'])} °C" if st else "")
    return _sb_met(row, _sb_chart(h, lo, hi))


def _cells(rows, cols=4) -> Gtk.Grid:
    """The .cells grid: label above value, a cell whose field is missing
    left out.  A (text, unit) value sets the unit apart."""
    g = Gtk.Grid()
    g.add_css_class("bp-cells")
    g.set_column_spacing(20)
    g.set_row_spacing(10)
    j = 0
    for r in rows:
        if not r:
            continue
        cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        cell.append(_lbl(r[0], "bp-cell-k"))
        val = r[1]
        if isinstance(val, tuple):
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            line.append(_lbl(val[0], "bp-cell-v"))
            line.append(_lbl(val[1], "bp-u"))
            cell.append(line)
        else:
            cell.append(_lbl(val, "bp-cell-v"))
        g.attach(cell, j % cols, j // cols, 1, 1)
        j += 1
    return g


class _SegLabels(Gtk.DrawingArea):
    """labelledBar's label row: each visible segment's name over its
    gib value, under the segment's start; the last (Free) label keeps
    its place at the right end when it would not fit after the others.
    Placed at draw time from the real width — the need formula's px is
    the widget's own — so the labels never collide at any window size."""

    def __init__(self, parts, total):
        super().__init__()
        self.set_size_request(-1, 30)
        self.set_hexpand(True)
        self._parts = list(parts)          # [(name, color, value)]
        self._total = total or 1
        self.set_draw_func(self._on_draw)

    def _on_draw(self, _area, cr, W, H):
        if W < 8:
            return
        segs = []
        at = 0.0
        for name, _color, val in self._parts:
            w = (val or 0) / self._total * 100
            segs.append({"name": name, "val": val or 0, "at": at, "w": w})
            at += w
        if not segs:
            return

        def need(i):
            return (max(len(segs[i]["name"]), 4) * 7 + 10) / W * 100

        def place(limit):
            end = -1.0
            for i, c in enumerate(segs):
                n = need(i)
                last = i == len(segs) - 1
                cap = 101.0 if last else limit
                c["x"] = (max(cap - n, end)
                          if c["at"] + n > cap else c["at"])
                c["show"] = (c["at"] >= end and c["x"] + n <= cap
                             and c["at"] - c["x"] <= 2)
                c["right"] = (not c["show"] and last
                              and c["at"] + c["w"] >= 99.9
                              and 100 - n >= end)
                if c["show"]:
                    end = c["x"] + n

        place(101.0)
        tail = segs[-1]
        if (not tail["show"] and not tail["right"]
                and tail["at"] + tail["w"] >= 99.9):
            place(100.0 - need(len(segs) - 1))
        for c in segs:
            if not (c["show"] or c["right"]):
                continue
            val = gib1(c["val"])
            cr.select_font_face("Sans")
            cr.set_font_size(12)
            nw = cr.text_extents(c["name"])[2]
            cr.select_font_face("Monospace")
            cr.set_font_size(12)
            vw = cr.text_extents(val)[2]
            x = W - max(nw, vw) if c["right"] else c["x"] / 100 * W
            cr.set_source_rgb(*P.hex_rgb(P.FG3))
            cr.move_to(x, 11)
            cr.show_text(c["name"])
            cr.set_source_rgb(*P.hex_rgb(P.FG))
            cr.move_to(x, 26)
            cr.show_text(val)


def _labelled_bar(parts, T) -> Gtk.Box:
    """The stacked bar with its labelled row under it; a segment too
    narrow for its label keeps only the bar."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.add_css_class("bp-lbar")
    bar = StackedBar(height=6)
    bar.feed([(val, color) for _name, color, val in parts], total=T)
    box.append(bar)
    box.append(_SegLabels(parts, T))
    return box


def _vram_split(g):
    """VRAM: experts, the KV cache (when the engine says) and the rest
    in use, then the free part; the plain usage bar without the split."""
    v = g.get("vram_parts")
    T = g.get("mem_total") or 1
    if not v:
        return _bar4((g.get("mem_used") or 0) / T)
    parts = [("Experts", P.TIER[0], v.get("experts") or 0),
             ("KV", P.GLASS, v.get("kv") or 0),
             ("Other", P.FG2, v.get("other") or 0)]
    parts = [p for p in parts if p[2] > 0]
    parts.append(("Free", P.BASALT_800,
                  max(0, T - (g.get("mem_used") or 0))))
    return _labelled_bar(parts, T)


def _gpu_head(name, g) -> Gtk.Box:
    """The card's head line: the name, then the temp and the PCIe link
    (gpuMeta)."""
    head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    head.add_css_class("bp-gh")
    nm = _lbl(name, "bp-gn")
    nm.set_hexpand(True)
    nm.set_ellipsize(Pango.EllipsizeMode.END)
    head.append(nm)
    gm = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    gm.add_css_class("bp-gm")
    lk = link(g)
    if is_num(g.get("temp")):
        gm.append(_lbl(str(_js_round(g["temp"])), "bp-gm-b"))
        gm.append(_lbl(" °C", "bp-gm-t"))
        if lk:
            gm.append(_lbl(" · ", "bp-gm-t"))
    if lk:
        gm.append(_lbl(lk, "bp-gm-t"))
    head.append(gm)
    return head


def _gpu_detail(g) -> Gtk.Grid:
    """The stat cells: clocks, link, traffic, experts held, throttling;
    a cell whose field is missing is left out."""
    sm, mem = g.get("sm_clock"), g.get("mem_clock")
    h2d = g.get("h2d_gbps")
    held, thr = g.get("expert_slots"), g.get("throttle")

    def when(v, row):
        return row if v is not None else None

    lk = link(g)
    return _cells([
        when(sm, ["SM clock", (fmt(sm), "MHz")]),
        when(mem, ["Memory clock", (fmt(mem), "MHz")]),
        (["PCIe link", lk] if lk else None),
        ["Traffic in", _mb(g.get("pcie_rx_mb"))],
        ["Traffic out", _mb(g.get("pcie_tx_mb"))],
        when(h2d, ["Host → GPU", (f"{h2d}", "GB/s")]),
        when(held, ["Experts held", fmt(held)]),
        when(thr, ["Throttling", thr or "None"]),
    ], 5)


def _gpu_foot(g) -> str:
    """The compact card's foot line: clock · h2d · experts held."""
    sm, h2d = g.get("sm_clock"), g.get("h2d_gbps")
    held = g.get("expert_slots")
    parts = []
    if is_num(sm):
        parts.append(f"{fmt(sm)} MHz")
    if is_num(h2d):
        parts.append(f"{h2d} GB/s")
    if is_num(held):
        parts.append(big(held))
    return " · ".join(parts)


def _gpu_rich(g, h, name, one) -> Gtk.Box:
    """The rich card (1-2 GPUs): the three charts, the VRAM split and
    the detail cells."""
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    card.add_css_class("bp-gpu")
    card.append(_gpu_head(name, g))
    charts = Gtk.Grid()
    charts.add_css_class("bp-gch3")
    charts.set_column_homogeneous(True)
    charts.set_column_spacing(28)
    charts.attach(_sb_load(tail60(h.get("util")), g.get("util")),
                  0, 0, 1, 1)
    charts.attach(_sb_power(tail60(h.get("power")), g.get("power"),
                            g.get("power_limit")), 1, 0, 1, 1)
    charts.attach(_sb_temp(tail60(h.get("temp")), g.get("temp")),
                  2, 0, 1, 1)
    card.append(charts)
    vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    vb.append(_h4("VRAM", f"{gib1(g.get('mem_used'))} / "
                          f"{gib1(g.get('mem_total'))} GiB"))
    vb.append(_vram_split(g))
    card.append(vb)
    card.append(_gpu_detail(g))
    return card


def _sb_gpu(g, h, name, short, foot) -> Gtk.Box:
    """The compact card (3-4 GPUs): the head, the VRAM reading, the
    three charts and the foot line."""
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    card.add_css_class("bp-gpu")
    card.append(_gpu_head(short or name, g))
    used, total = g.get("mem_used"), g.get("mem_total")
    vram = _sb_row("VRAM",
                   f"{gib1(used)} / {gib1(total)}"
                   if is_num(used) else "-", "GiB")
    met = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    met.add_css_class("bp-sbmet")
    met.append(vram)
    met.append(_bar4(used / total if is_num(total) and total else 0))
    card.append(met)
    charts = Gtk.Grid()
    charts.add_css_class("bp-gch")
    charts.set_column_homogeneous(True)
    charts.set_column_spacing(10)
    charts.attach(_sb_load(tail60(h.get("util")), g.get("util")), 0, 0, 1, 1)
    charts.attach(_sb_power(tail60(h.get("power")), g.get("power"),
                            g.get("power_limit")), 1, 0, 1, 1)
    charts.attach(_sb_temp(tail60(h.get("temp")), g.get("temp")),
                  2, 0, 1, 1)
    card.append(charts)
    if foot:
        fl = _lbl(foot, "bp-gfoot")
        fl.set_ellipsize(Pango.EllipsizeMode.END)
        card.append(fl)
    return card


def _sb_series(H, k):
    """The all-cards series, sample by sample: the mean load over the
    cards with a reading, the total power over all."""
    if not H:
        return []
    base = tail60(H[0].get(k))
    out = []
    for i in range(len(base)):
        vals = [tail60((x or {}).get(k))[i] for x in H]
        vals = [v for v in vals if is_num(v)]
        if not vals:
            out.append(None)
        elif k == "util":
            out.append(sum(vals) / len(vals))
        else:
            out.append(sum(vals))
    return out


def _sb_table(G, H, names) -> Gtk.Box:
    """Past 4 GPUs: the table, then the mean load and total power of
    all cards, sample by sample."""
    wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=28)
    wrap.add_css_class("bp-gtab")
    heads = [("GPU", False), ("Load", True), ("VRAM GiB", True),
             ("Power W", True), ("°C", True), ("Link", True)]
    grid = Gtk.Grid()
    grid.add_css_class("bp-sbtbl")
    grid.set_column_spacing(28)
    for j, (text, right) in enumerate(heads):
        lab = _lbl(text, "bp-th-r" if right else "bp-th-l")
        lab.set_xalign(1 if right else 0)
        grid.attach(lab, j, 0, 1, 1)
    for i, g in enumerate(G, 1):
        lim = g.get("power_limit")
        cells = [
            (names(g), "bp-td-name", False, ""),
            (f"{_js_round(g['util'])}%" if is_num(g.get("util")) else "-",
             "bp-td-r", True, ""),
            (f"{gib1(g.get('mem_used'))}/{gib1(g.get('mem_total'))}",
             "bp-td-r", True, ""),
            (f"{_r0(g.get('power'))}/{_r0(lim)}", "bp-td-r", True, ""),
            (_r0(g.get("temp")), "bp-td-r", True, ""),
            (link(g), "bp-td-r", True, "dim"),
        ]
        for j, (text, base, right, extra) in enumerate(cells):
            classes = [base]
            if extra:
                classes.append(extra)
            lab = _lbl(str(text), *classes)
            lab.set_xalign(1 if right else 0)
            grid.attach(lab, j, i, 1, 1)
    wrap.append(grid)
    # the aggregate: mean load and total power over every card
    load = [g["util"] for g in G if is_num(g.get("util"))]
    mean = sum(load) / len(load) if load else None
    power = sum(g.get("power") or 0 for g in G if is_num(g.get("power")))
    lim_sum = sum(g.get("power_limit") or 0 for g in G
                  if is_num(g.get("power_limit"))) or None
    agg = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    agg.add_css_class("bp-gpu")
    head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    head.add_css_class("bp-gh")
    t = _lbl(f"All {len(G)} GPUs", "bp-gn")
    t.set_hexpand(True)
    head.append(t)
    agg.append(head)
    charts = Gtk.Grid()
    charts.add_css_class("bp-gch")
    charts.set_column_homogeneous(True)
    charts.set_column_spacing(10)
    charts.attach(_sb_load(_sb_series(H, "util"), mean, "Mean load"),
                  0, 0, 1, 1)
    charts.attach(_sb_power(_sb_series(H, "power"), power, lim_sum),
                  1, 0, 1, 1)
    agg.append(charts)
    wrap.append(agg)
    return wrap


class HardwarePage(Gtk.Box):
    """View 4 — HARDWARE (drawHw): 1-2 rich GPU cards, 3-4 compact
    ones, 5+ a table with the all-cards charts — the system column at
    the right."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=56)
        self.add_css_class("bp-page")
        self._gpu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._gpu.set_hexpand(True)
        self._sys = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self._sys.set_size_request(340, -1)
        # the CPU load buffer: the engine sends no cpu history, so the
        # page keeps its own — the last 60 samples, newest at the right.
        self._cpu_hist: deque = deque(maxlen=60)
        self._cpu_t = 0.0
        self.append(self._gpu)
        self.append(self._sys)

    def update(self, _st, _sl, m):
        hw = m.get("hardware") or {}
        static = m.get("hardware_static") or {}
        hist = m.get("history") or {}
        eng = m.get("engine") or {}
        # buffer the CPU load for the spark below the head: time-guarded
        # so a view-switch re-feed of the same metrics never
        # double-samples (the polls themselves are ~500 ms apart).
        now = time.monotonic()
        if is_num(hw.get("cpu")) and now - self._cpu_t >= 0.4:
            self._cpu_hist.append(hw["cpu"])
            self._cpu_t = now
        G = hw.get("gpus") or []
        H = {x.get("index"): x for x in hist.get("gpus") or []}
        named = {g.get("index"): short_gpu(g.get("name"))
                 for g in static.get("gpus") or []}

        def title(g):
            return (f"GPU {g.get('index')} · "
                    f"{named.get(g.get('index')) or 'GPU'}")

        _clear(self._gpu)
        _clear(self._sys)
        if not G:
            self._gpu.append(_lbl("No GPU readings.", "bp-empty"))
        elif len(G) > 4:
            self._gpu.append(_sb_table(G, [H.get(g.get("index")) or {}
                                           for g in G], title))
        elif len(G) <= 2:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=56)
            for g in G:
                w = _gpu_rich(g, H.get(g.get("index")) or {}, title(g),
                              len(G) == 1)
                w.set_hexpand(True)
                row.append(w)
            self._gpu.append(row)
        else:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                          spacing=44 if len(G) == 3 else 32)
            for g in G:
                w = _sb_gpu(g, H.get(g.get("index")) or {}, title(g),
                            named.get(g.get("index")), _gpu_foot(g))
                w.set_hexpand(True)
                row.append(w)
            self._gpu.append(row)
        self._fill_sys(hw, static, eng, m)

    def _fill_sys(self, hw, static, eng, m):
        """The system column: the CPU and its CCDs, the RAM split, the
        disk read, then the cells — four blocks spread over the height,
        so a block without its pending rows leaves no hole."""
        R = hw.get("ram_parts")
        T = hw.get("ram_total") or 1
        dh = hw.get("disk_hist")
        bw = hw.get("ram_bw_gbs")     # a PENDING field: read, never faked
        commit = eng.get("commit")
        # the CPU block
        blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        blk.add_css_class("bp-blk")
        blk.append(_h4(short_cpu(static.get("cpu_name")) or "CPU",
                       f"{_js_round(hw['cpu'])}%"
                       if is_num(hw.get("cpu")) else "", hot=True))
        # the live load graph — app-buffered (the engine sends no cpu
        # history), the GPU load chart's own orange and 0-100 axis.
        ch = SparkChart(48, P.ACCENT)
        ch.feed(tail60(list(self._cpu_hist)), lo=0, hi=100)
        blk.append(ch)
        for i, v in enumerate(hw.get("cpu_ccd") or []):
            row = Gtk.Grid()
            row.add_css_class("bp-ccd")
            row.set_column_spacing(10)
            k = _lbl(f"CCD {i}", "bp-ccd-k")
            k.set_size_request(52, -1)
            row.attach(k, 0, 0, 1, 1)
            row.attach(_bar4(v / 100 if is_num(v) else 0), 1, 0, 1, 1)
            b = _lbl(f"{_js_round(v)}%" if is_num(v) else "-", "bp-ccd-b")
            b.set_xalign(1)
            row.attach(b, 2, 0, 1, 1)
            blk.append(row)
        self._sys.append(blk)
        # the RAM block: experts in RAM, the rest, what is available
        blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        blk.add_css_class("bp-blk")
        blk.append(_h4("RAM", f"{gib1(hw.get('ram_used'))} / "
                              f"{gib1(hw.get('ram_total'))} GiB"))
        if R:
            blk.append(_labelled_bar([
                ("Experts", P.TIER[2], R.get("experts") or 0),
                ("Other", P.RAISED, R.get("other") or 0),
                ("Available", P.BASALT_800, T - (hw.get("ram_used") or 0)),
            ], T))
        else:
            blk.append(_bar4((hw.get("ram_used") or 0) / T))
        self._sys.append(blk)
        # the disk row: the read spark, the rate at the right
        srow = Gtk.Grid()
        srow.add_css_class("bp-srow")
        srow.set_column_spacing(10)
        k = _lbl("Read", "bp-srow-k")
        k.set_size_request(52, -1)
        srow.attach(k, 0, 0, 1, 1)
        if dh:
            ch = SparkChart(26, P.FG2)
            ch.feed(tail60(dh), lo=0,
                    hi=nice(max([10] + [x for x in dh if is_num(x)])))
            ch.set_hexpand(True)
            srow.attach(ch, 1, 0, 1, 1)
        else:
            srow.attach(Gtk.Box(), 1, 0, 1, 1)
        val = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        val.set_halign(Gtk.Align.END)
        val.append(_lbl(f"{hw['disk_read_mb']:.1f}"
                        if is_num(hw.get("disk_read_mb")) else "-",
                        "bp-srow-b"))
        val.append(_lbl("MB/s", "bp-u"))
        srow.attach(val, 2, 0, 1, 1)
        self._sys.append(srow)
        # the cells: two columns in this one
        started = m.get("started")
        up = (dur((time.time() - started) * 1000)
              if is_num(started) and started > 0 else "-")
        es, et = eng.get("expert_slots"), eng.get("expert_total")
        held = ((fmt(min(es, et)), f"of {fmt(et)}")
                if is_num(es) and is_num(et) and et > 0 else None)
        driver = static.get("driver")
        self._sys.append(_cells([
            (["Page cache", (gib1(R.get("page_cache")), "GiB")]
             if R else None),
            (["RAM bandwidth", (f"{bw}", "GB/s")]
             if bw is not None else None),
            (["Experts in VRAM", held] if held else None),
            ["Uptime", up],
            ["Driver", (driver, f"CUDA {static.get('cuda') or '-'}")
             if driver else "-"],
            (["Basalt", (eng["version"], commit) if commit
              else eng["version"]] if eng.get("version") else None),
        ], cols=2))