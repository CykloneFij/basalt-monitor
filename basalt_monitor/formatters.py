"""Formatters and Pango markup helpers — the TUIs' and console-kit's, ported."""
from __future__ import annotations

import math
import re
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


# --- console-kit.js ports: the bottom views' short formatters and stats ---

def _js_num(n) -> str:
    """JS String(n): no trailing .0 on whole floats."""
    return str(int(n)) if float(n) == int(n) else str(n)


def _trim1(x) -> str:
    """+(x).toFixed(1): one decimal, the trailing .0 dropped."""
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def fmt(v, d=0) -> str:
    """BTI18N.num: grouped thousands, d decimals; DASH for non-numbers."""
    return f"{v:,.{d}f}" if is_num(v) else DASH


def kt(n) -> str:
    """41.2k, 262k, 1M — console-kit's kt."""
    if not is_num(n):
        return DASH
    if n >= 1e6:
        return _trim1(n / 1e6) + "M"
    if n >= 100000:
        return f"{math.floor(n / 1000 + 0.5)}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return _js_num(n)


def kc(n) -> str:
    """console-panes' kc: M is Mi-style (1048576), the k stays kt's, K capital."""
    if not is_num(n):
        return DASH
    if n >= 1e6:
        q = n / 1048576
        return (str(math.floor(q + 0.5)) if q >= 10 else _trim1(q)) + "M"
    return kt(n).replace("k", "K")


def kn(n) -> str:
    """A slot's context: 262k, 1M from a million up."""
    return kc(n) if is_num(n) and n >= 1e6 else kt(n)


def lim(n) -> str:
    """Token limit: 8,192, 41.2k, 262k."""
    return kt(n) if is_num(n) and n >= 10000 else fmt(n)


def tick(n) -> str:
    """Chart ticks: 1.2M, 41.2k, 12k, 842."""
    if not is_num(n):
        return DASH
    if n >= 1e6:
        return _trim1(n / 1e6) + "M"
    if n >= 1000:
        return _trim1(n / 1000) + "k"
    return str(math.floor(n + 0.5))


def big(n) -> str:
    if not is_num(n):
        return DASH
    return _trim1(n / 1e6) + "M" if n >= 1e6 else kt(n)


def stats(a):
    """console-kit's stats over the numeric samples: min/max/avg/last, or None."""
    v = [x for x in a if is_num(x)]
    if not v:
        return None
    return {"min": min(v), "max": max(v),
            "avg": sum(v) / len(v), "last": v[-1]}


def busy_stats(a):
    """Over the samples that ran (x > 0)."""
    return stats([x if is_num(x) and x > 0 else None for x in a])


STEPS = [10, 20, 50, 100, 120, 150, 160, 200, 250, 300, 400, 500, 600, 800,
         1000, 1200, 1500, 2000, 3000, 4000, 5000, 8000, 10000, 16000, 20000,
         32000, 50000]


def nice(v) -> int:
    """console-kit's nice: the first step at least 1.15x the value."""
    return next((s for s in STEPS if s >= v * 1.15),
                math.ceil(v * 1.15 / 10000) * 10000)


def dur(ms) -> str:
    """console-kit's dur: 42 s, 7 min, 1.3 h."""
    if not is_num(ms) or ms <= 0:
        return DASH
    if ms < 60000:
        return f"{math.floor(ms / 1000 + 0.5)} s"
    if ms < 3600000:
        return f"{math.floor(ms / 60000 + 0.5)} min"
    return f"{ms / 3600000:.1f} h"


def gib1(n) -> str:
    """console-kit's gib: one decimal, DASH for non-numbers."""
    return f"{n / 2 ** 30:.1f}" if is_num(n) else DASH


def tail60(a) -> list:
    """console-kit's tail: the last 60 samples, non-numbers None, leading
    nulls padded so the newest sample sits at the right edge."""
    v = [x if is_num(x) else None for x in (a or [])][-60:]
    while len(v) < 60:
        v.insert(0, None)
    return v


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


# --- console-panes.js / topbar.js ports: API names, slot rows, prompt reads ---

API = {"openai": "OpenAI", "anthropic": "Anthropic"}
MIN_READ = 512   # a request that read at least this many new tokens has a read rate worth showing


def p2(n) -> str:
    """String(n).padStart(2, "0")."""
    return f"{int(n):02d}"


def mss(s) -> str:
    """83 → 1:23."""
    s = int(s or 0)
    return f"{s // 60}:{p2(s % 60)}"


def ep(p) -> str:
    """The endpoint short form: /v1/chat/completions → chat."""
    return str(p or "-").replace("/v1/", "").replace("chat/completions", "chat")


def link(g: dict) -> str:
    """Gen4 x16, from pcie_gen_max when the server sends it."""
    gen = g.get("pcie_gen_max")
    if not is_num(gen):
        gen = g.get("pcie_gen")
    if not is_num(gen):
        return ""
    w = g.get("pcie_width")
    return f"Gen{int(gen)}" + (f" x{int(w)}" if is_num(w) else "")


def short_gpu(s) -> str:
    """topbar's shortGpu: NVIDIA / GeForce prefixes off."""
    s = re.sub(r"^NVIDIA\s+", "", str(s or ""), flags=re.I)
    return re.sub(r"^GeForce\s+", "", s, flags=re.I)


def short_cpu(s) -> str:
    """topbar's shortCpu: (R)/(TM), core counts, @ speeds and Processor off."""
    s = re.sub(r"\((R|TM)\)", "", str(s or ""), flags=re.I)
    s = re.sub(r"\s+\d+-Core Processor$", "", s, flags=re.I)
    s = re.sub(r"\s+CPU\s+@.*$", "", s, flags=re.I)
    s = re.sub(r"\s+Processor$", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def read_of(x: dict):
    """The uncached part of a request's prompt."""
    return (x.get("prompt_tokens") or 0) - (x.get("reused") or 0)


def real_read(x: dict) -> bool:
    """A request with a read rate worth showing."""
    ms = x.get("prompt_ms")
    return is_num(ms) and ms > 0 and read_of(x) >= MIN_READ


def read_rate(x: dict):
    """Tokens per second the request read its prompt at."""
    return read_of(x) / (x["prompt_ms"] / 1000)


def best_read(best, reqs):
    """The server's best prefill; without one, the fastest real read among
    the listed requests (tagged recent)."""
    pref = (best or {}).get("prefill")
    if pref is not None:
        return pref
    cands = [r for r in reqs if real_read(r)]
    if not cands:
        return None
    top = max(cands, key=read_rate)
    return {"tok_s": read_rate(top), "id": top.get("id"),
            "read_tokens": read_of(top), "time": top.get("time"),
            "recent": True}


def cached(conv, live) -> bool:
    """The conversation cache, only when something is cached and a model is up."""
    if conv is None:
        return False
    if (live or {}).get("state") in ("unloaded", "asleep", "loading"):
        return False
    return is_num(conv.get("parked")) and conv["parked"] > 0