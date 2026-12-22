"""The top section: header, kv/speed, GPU, host and the experts hero line.

Port of basalt-monitor.py's rows 118-178: idle keeps the last request's
figures, greyed; the hero splits the last request's lookups by tier.
"""
from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from . import palette as P
from .formatters import DASH, gpu_line, host_line, is_num, mk, num, uptime

FG, DIM, FG2 = P.FG, P.FG3, P.FG2


class StatusSection(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._labels = {}
        for name, css in (("header", "hdr"), ("speed", ""), ("gpu", "dim"),
                          ("host", "dim"), ("experts", "")):
            lab = Gtk.Label(xalign=0, wrap=True)
            lab.set_markup("")
            if css:
                lab.add_css_class(css)
            self._labels[name] = lab
            self.append(lab)
        self._last_key = None

    def _set(self, name: str, markup: str):
        if self._last_key != (name, markup):
            self._labels[name].set_markup(markup)

    def set_detail_visible(self, visible: bool):
        """View 4 (hardware) takes over the top gpu/host rows, as in the TUI."""
        self._labels["gpu"].set_visible(visible)
        self._labels["host"].set_visible(visible)

    def update(self, st: dict, sl: list, m: dict):
        lv = m.get("live") or {}
        h = m.get("hardware") or {}
        gpus = h.get("gpus") or []
        g = gpus[0] if gpus else {}
        slots = lv.get("slots") or {}
        kv = lv.get("kv") or {}
        reqs = m.get("requests") or []
        req0 = reqs[0] if reqs else {}
        phase = lv.get("phase") or ""

        state = "asleep" if st.get("asleep") else ("loaded" if st.get("loaded") else "off")
        self._set("header", mk(
            (f"basalt {st.get('model', '?')} · engine {st.get('engine', '?')} · "
             f"up {uptime(st.get('uptime_s'))} · {state} · {lv.get('state', '?')} · "
             f"slots {slots.get('active', '?')}/{slots.get('total', '?')} · "
             f"queued {lv.get('queued', '?')}" + (f" · {phase}" if phase else ""), FG, True)))

        # idle: the last request's figures, greyed (the web page's behaviour)
        out_v, out_c = lv.get("tok_s"), P.WARN
        if not is_num(out_v):
            out_v, out_c = req0.get("decode_tok_s"), FG2
        pre_v, pre_c = lv.get("prefill_tok_s_mean"), P.WARN
        if not is_num(pre_v):
            pt, pms = req0.get("prompt_tokens"), req0.get("prompt_ms")
            pre_v = (pt - (req0.get("reused") or 0)) / pms * 1000 if pt and pms else None
            pre_c = FG2
        used = kv.get("used_tokens") or 0
        cap = num(kv.get("capacity_tokens"), "{:,.0f}")
        if not used and is_num(req0.get("prompt_tokens")):
            foot = req0["prompt_tokens"] + (req0.get("output_tokens") or 0)
            kv_head = f"kv {foot:,}/{cap} tok (last) · idle "
        else:
            kv_head = f"kv {used:,}/{cap} tok · live "
        segs = [(kv_head, DIM, False), (num(out_v, "{:,.0f}"), out_c, False),
                (" tok/s · prefill ", DIM, False), (num(pre_v, "{:,.0f}"), pre_c, False),
                (" tok/s", DIM, False)]
        if phase:
            segs.append((f" · {phase}", DIM, False))
        self._set("speed", mk(*segs))

        if g:
            self._set("gpu", mk((gpu_line(g), DIM, False)))
        self._set("host", mk((host_line(h, g), DIM, False)))

        # the experts hero: last request's lookups by tier served
        hit = req0.get("hit_rate")
        if is_num(hit):
            peer = req0.get("pcie_share")
            peer = peer if is_num(peer) else None
            ssd = req0.get("ssd_share")
            ssd = ssd if is_num(ssd) else None
            segs = [("experts  last request:  ", DIM, False),
                    (f"{hit * (1 - (peer or 0)) * 100:.1f}%", FG, True), (" VRAM", P.TIER[0], False)]
            if peer is not None:
                segs.append((f" · over PCIe {peer * 100:.1f}%", P.TIER[1], False))
            segs.append((f" · CPU {max(0.0, (1 - hit) * (1 - (peer or 0)) - (ssd or 0)) * 100:.1f}%",
                         P.TIER[2], False))
            if ssd is not None:
                segs.append((f" · SSD {ssd * 100:.1f}%", P.TIER[3], False))
            self._set("experts", mk(*segs))
        else:
            self._set("experts", mk(("experts  last request:  " + DASH, DIM, False)))