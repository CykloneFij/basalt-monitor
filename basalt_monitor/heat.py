"""Heat state for the expert map — the web page's XA (app.js), ported.

The server's map arrives once a second (a /metrics fast tick while the grid
is hot): it sets each cell's rate (lookups a second) and the scale.  The
scale runs from the quieter cells (the 30th percentile) to the busy end (the
97th), so a cell glows for being busier than most, not for being looked up
at all.  Between frames each cell's heat rises fast (tau .25 s) and cools
slowly (tau 1.4 s); cells spark at their own rate (Poisson, scaled to ~90 a
second at most) and the busiest send out a hex ripple.
"""
from __future__ import annotations

import math
import random


class HeatField:
    def __init__(self, n: int, rng=random.Random()):
        self.n = n
        self.rng = rng
        self.heat = [0.0] * n
        self.spark = [0.0] * n
        self.rate: list[float] | None = None
        self.base = 0.0
        self.scale = 1.0
        self.spr = 0.0            # the busy cells' summed rate: scales the sparks
        self.rip: list[dict] = []  # ripples: {"i": cell, "a": 0..1 over .9 s}
        self.still = False        # reduced motion: heat only, no sparks/ripples

    def feed(self, rates):
        """One server map: the cells' rates, and the scale from their spread."""
        if not rates or len(rates) != self.n:
            self.rate = None
            self.rip.clear()
            return
        self.rate = [v if v > 0 else 0.0 for v in rates]
        allr = sorted(self.rate)
        m = len(allr)
        self.base = allr[int(m * .3)] if m else 0.0
        top = allr[min(m - 1, int(m * .97))] if m else 0.0
        self.scale = max(1.0, top - self.base)
        self.spr = sum(v for v in allr if v > 0)
        if self.still:
            for i in range(self.n):
                self.heat[i] = self.target(i)
            self.spark = [0.0] * self.n

    def target(self, i: int) -> float:
        """A cell's heat for its rate: 0 at the quieter cells, 1 at the busy end."""
        if not self.rate:
            return 0.0
        return min(1.0, max(0.0, (self.rate[i] - self.base) / self.scale))

    def step(self, dt: float) -> bool:
        """One frame, dt seconds after the last.  True while anything is left
        to draw: heat in flight, a spark alive, a rate still feeding."""
        up = 1 - math.exp(-dt / .25)
        down = 1 - math.exp(-dt / 1.4)
        fade = math.exp(-dt / .28)
        rnd = self.rng.random
        # sparks: Poisson at each cell's own rate, scaled to ~90 a second at most
        k = min(1.0, 70 / self.spr) if (self.rate and self.spr > 0) else 0.0
        busy = False
        for i in range(self.n):
            t = self.target(i)
            h = self.heat[i]
            h += (t - h) * (up if t > h else down)
            self.heat[i] = h
            s = self.spark[i] * fade
            if k and self.rate[i] > 0 and rnd() < self.rate[i] * k * dt:
                s = 1.0
                if t > .6 and len(self.rip) < 10 and rnd() < .12:
                    self.rip.append({"i": i, "a": 0.0})
            self.spark[i] = s
            if max(h, s * .9) > .01:
                busy = True
        keep = []
        for r in self.rip:
            r["a"] += dt / .9
            if r["a"] < 1:
                keep.append(r)
        self.rip = keep
        return busy or bool(self.rip) or (self.rate is not None and self.spr > 0)