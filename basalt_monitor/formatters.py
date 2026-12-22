"""Formatters and Pango markup helpers — the TUIs' and console-kit's, ported."""
from __future__ import annotations

import time

DASH = "—"


def is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def gib(x) -> float:
    return (x or 0) / 2 ** 30


def uptime(x) -> str:
    s = int(x or 0)
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    return f"{h}h {m:02d}m" if h else (f"{m}m {sec:02d}s" if m else f"{sec}s")


def num(x, fmt="{:.1f}", dash=DASH) -> str:
    return fmt.format(x) if is_num(x) else dash


def pct(x) -> str:
    return f"{x:.0%}" if is_num(x) else DASH


def ktok(n) -> str:
    if not is_num(n):
        return DASH
    return f"{n / 1000:.1f}k" if n >= 1000 else str(int(n))


def clock(t) -> str:
    return time.strftime("%H:%M:%S", time.localtime(t)) if t else DASH


def gpu_line(g: dict) -> str:
    """The gpu row — shared by the top section and the hardware view."""
    vu, vt = gib(g.get("mem_used")), gib(g.get("mem_total"))
    return (f"gpu {num(g.get('util'), '{:.0f}')}% · {num(g.get('temp'), '{:.0f}')} °C · "
            f"{num(g.get('power'), '{:.0f}')}/{num(g.get('power_limit'), '{:.0f}')} W · "
            f"VRAM {vu:.1f}/{vt:.1f} GiB · experts {g.get('expert_slots', '?')} · "
            f"sm {num(g.get('sm_clock'), '{:.0f}')} MHz")


def host_line(h: dict, g: dict) -> str:
    """The host row — shared by the top section and the hardware view."""
    return (f"host cpu {num(h.get('cpu'), '{:.0f}')}% · "
            f"ram {gib(h.get('ram_used')):.1f}/{gib(h.get('ram_total')):.1f} GiB · "
            f"pcie gen{g.get('pcie_gen', '?')} x{g.get('pcie_width', '?')} · "
            f"rx {num(g.get('pcie_rx_mb'), '{:.0f}')} / tx {num(g.get('pcie_tx_mb'), '{:.0f}')} MB")


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def mk(*segments) -> str:
    """Pango markup from (text, color|None, bold) segments."""
    out = []
    for text, color, bold in segments:
        t = _esc(str(text))
        attrs = []
        if color:
            attrs.append(f'foreground="{color}"')
        if bold:
            attrs.append('weight="bold"')
        out.append(f"<span {' '.join(attrs)}>{t}</span>" if attrs else t)
    return "".join(out)