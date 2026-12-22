"""The bottom block: the webui's four tabs — recent, totals, slots, hardware.

Port of basalt-monitor.py's view rendering (its lines 226-309).  The recents
table keeps the TUI's exact column formats; 1-4 switch views (the keys land
in the next milestone — set_view() is the hook).
"""
from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .formatters import DASH, clock, gpu_line, host_line, is_num, ktok, num, uptime

ROW_CSS = ("dim", "mono", "hdr")


def _sync(box: Gtk.Box, items) -> None:
    """Match box's label children to items: (markup, css classes), reusing."""
    child = box.get_first_child()
    for markup, classes in items:
        if child is None:
            child = Gtk.Label(xalign=0, wrap=True)
            box.append(child)
        child.set_markup(markup)
        have = set(child.get_css_classes())
        for c in ROW_CSS:
            if c in classes and c not in have:
                child.add_css_class(c)
            elif c not in classes and c in have:
                child.remove_css_class(c)
        child = child.get_next_sibling()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


class BottomPanel(Gtk.Box):
    """A stack of the four bottom views; update() feeds it from full ticks."""

    VIEWS = ("recent", "totals", "slots", "hardware")

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.view = 0
        self.n_recent = 5
        self._last = None
        self._pages = {}
        stack = Gtk.Stack()
        stack.set_transition_type(Gtk.StackTransitionType.NONE)
        for name in self.VIEWS:
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            head = Gtk.Label(xalign=0, label=name)
            head.add_css_class("hdr")
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            page.append(head)
            page.append(body)
            self._pages[name] = body
            stack.add_named(page, name)
        self.append(stack)
        self._stack = stack

    def set_view(self, n: int):
        self.view = n if n in (0, 1, 2, 3) else 0
        self._stack.set_visible_child_name(self.VIEWS[self.view])

    def set_recent(self, n: int):
        self.n_recent = n
        if self._last is not None:          # re-render at once, like the TUI's r
            self.update(*self._last)

    def update(self, st, sl, m):
        self._last = (st, sl, m)
        self._render_recent(m)
        self._render_totals(m)
        self._render_slots(sl)
        self._render_hardware(m)

    # --- view 1: the recents table ---

    def _render_recent(self, m):
        reqs = (m.get("requests") or [])[: self.n_recent]
        items = []
        if reqs:
            items.append((f" {'Time':>8} {'ID':>7} {'Duration':>8} {'Prompt':>6}"
                          f" {'Cache':>5} {'Prefill':>7} {'TTFT':>6} {'Output':>6}"
                          f" {'Rate':>6} {'Draft':>5} {'Experts':>7}", ("dim", "mono")))
        for r in reqs:
            items.append((self._req_row(r), ("mono",)))
        _sync(self._pages["recent"], items)

    @staticmethod
    def _req_row(r: dict) -> str:
        # the webui's rules: cache hit in %, prefill only when the read passed
        # 512 new tokens, draft % only past 20 offered, experts to one decimal
        fin = r.get("finish")
        idd = str(r.get("id", "?")) + (f" · {fin}" if fin and fin != "stop" else "")
        pt, reused = r.get("prompt_tokens"), r.get("reused")
        cache = f"{round(reused / pt * 100)}%" if is_num(reused) and pt else DASH
        pms = r.get("prompt_ms")
        read = (pt or 0) - (reused or 0)
        pre = ktok(read / pms * 1000) if pms and read >= 512 else DASH
        off, accn = r.get("drafts_offered"), r.get("drafts_accepted")
        acc = f"{accn / off:.0%}" if off and off > 20 and is_num(accn) else DASH
        hit = r.get("hit_rate")
        exp = f"{hit * 100:.1f}%" if is_num(hit) else DASH
        return (f" {clock(r.get('time')):>8} {idd:>7} {num(r.get('duration_s')):>7}s"
                f" {ktok(pt):>6} {cache:>5} {pre:>7}"
                f" {num(r.get('ttft_s'), '{:.2f}'):>5}s {ktok(r.get('output_tokens')):>6}"
                f" {num(r.get('decode_tok_s')):>6} {acc:>5} {exp:>7}")

    # --- view 2: totals ---

    def _render_totals(self, m):
        t = m.get("totals") or {}
        served, prompt = t.get("requests"), t.get("prompt")
        reused, written = t.get("reused"), t.get("written")
        pms, dms = t.get("prompt_ms"), t.get("decode_ms")
        share = f"{reused / prompt:.1%}" if is_num(reused) and prompt else DASH
        avg_read = ((prompt - reused) / pms * 1000
                    if is_num(prompt) and is_num(reused) and pms else None)
        avg_dec = written / (dms / 1000) if is_num(written) and dms else None
        _sync(self._pages["totals"], [
            (f"served {num(served, '{:,}')} · prompt {ktok(prompt)} tok"
             f" ({share} from cache) · written {ktok(written)} tok", ("dim",)),
            (f"read {uptime(pms / 1000) if pms else DASH}"
             f" · generate {uptime(dms / 1000) if dms else DASH}"
             f" · avg read {ktok(avg_read)} tok/s"
             f" · avg decode {num(avg_dec)} tok/s", ("dim",)),
            ("counting since " + clock(t.get("since")), ("dim",)),
        ])

    # --- view 3: slots ---

    def _render_slots(self, sl):
        items = []
        for s in sl or []:
            off, accn = s.get("drafts_offered"), s.get("drafts_accepted")
            acc = (f" · draft {accn / off:.0%}"
                   if off and off > 20 and is_num(accn) else "")
            busy = (f" · gen {s.get('generated') or 0} · {num(s.get('tok_s'))} tok/s"
                    if s.get("is_processing") else "")
            items.append((f"slot {s.get('id', '?')} · {s.get('state', '?')}"
                          f" · ctx {s.get('ctx_used') or 0:,}/{s.get('n_ctx') or 0:,}"
                          f" tok{busy}{acc}", ("dim",)))
        if not items:
            items.append(("no slots", ("dim",)))
        _sync(self._pages["slots"], items)

    # --- view 4: hardware ---

    def _render_hardware(self, m):
        hs = m.get("hardware_static") or {}
        hw = m.get("hardware") or {}
        sg = (hs.get("gpus") or [{}])[0]
        gpus = hw.get("gpus") or []
        g = gpus[0] if gpus else {}
        items = [
            (f"gpu {sg.get('index', 0)}  {sg.get('name', DASH)} · bus {sg.get('bus', DASH)}"
             f" · driver {hs.get('driver', DASH)} · cuda {hs.get('cuda', DASH)}", ("dim",)),
            (f"cpu   {hs.get('cpu_name', DASH)} · {hs.get('cores', '?')} cores"
             f" / {hs.get('threads', '?')} threads", ("dim",)),
        ]
        if g:
            items.append((gpu_line(g), ("dim",)))
        items.append((host_line(hw, g), ("dim",)))
        _sync(self._pages["hardware"], items)
