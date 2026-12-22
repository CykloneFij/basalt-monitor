"""HTTP client for the Basalt engine — stdlib urllib, Bearer auth.

Same endpoints and pace as the TUIs: a base tick collects
/v1/status + /slots + /metrics together; while the map is hot a fast tick
fetches /metrics alone.  On failure the pace never tightens: retries keep the
base interval.
"""
from __future__ import annotations

import json
import threading
import urllib.request

from .config import BASE_TICK, FAST_TICK


class BasaltError(Exception):
    """The engine could not be reached, or answered badly."""


class BasaltClient:
    """Thin synchronous client; one connection per call, safe from threads."""

    def __init__(self, base: str, key: str, timeout: float = 3.0):
        self.base = base.rstrip("/")
        self.key = key
        self.timeout = timeout

    def get(self, path: str):
        req = urllib.request.Request(self.base + path,
                                     headers={"Authorization": "Bearer " + self.key})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except OSError as e:
            raise BasaltError(f"{type(e).__name__}: {e}") from e
        except ValueError as e:
            raise BasaltError(f"bad JSON from {path}: {e}") from e

    def collect(self):
        """The base tick's three endpoints, in the TUIs' order."""
        return self.get("/v1/status"), self.get("/slots"), self.get("/metrics")


class Poller:
    """The TUIs' loop, off the UI thread.

    A worker thread paces itself: base tick while cold, fast tick while the
    map is hot (grid on, data in hand, link healthy), one full collect every
    ``every`` fast ticks.  Results land on the GTK main thread via
    GLib.idle_add; ``grid_on`` is the UI's flag for the hot condition.
    """

    def __init__(self, client: BasaltClient, on_full, on_fast, on_error,
                 base: float = BASE_TICK, fast: float = FAST_TICK,
                 dispatch=None):
        self.client = client
        self.on_full = on_full      # (status, slots, metrics)
        self.on_fast = on_fast      # (metrics,)
        self.on_error = on_error    # (message,)
        self.base = base
        self.fast = fast
        self.every = max(1, round(base / fast))
        self.grid_on = False        # set by the UI
        self._dispatch = dispatch   # None → GLib.idle_add (the GTK thread)
        self._has_data = False
        self._failed = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="basalt-poller")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def _run(self):
        tick = 0
        while not self._stop.is_set():
            tick += 1
            hot = self.grid_on and self._has_data and not self._failed
            # the TUI's cadence: a full collect when (tick-1) % every == 0,
            # metrics-only fast ticks in between
            is_fast = hot and (tick - 1) % self.every != 0
            self._stop.wait(self.fast if hot else self.base)
            try:
                if is_fast:
                    m = self.client.get("/metrics")   # grid on: only the map may move
                else:
                    st, sl, m = self.client.collect()
                self._failed = False
                if is_fast:
                    self._emit(self.on_fast, m)
                else:
                    self._has_data = True
                    self._emit(self.on_full, st, sl, m)
            except BasaltError as e:
                self._failed = True
                self._emit(self.on_error, str(e))

    def _emit(self, fn, *args):
        if self._dispatch is not None:
            self._dispatch(fn, *args)
            return
        from gi.repository import GLib  # imported late: keeps client importable headless
        GLib.idle_add(fn, *args)