"""OpenCode service mirror — Basic-auth client + a slow state poller.

A configured mirror pair (the connect dialog's fields → the device
conf) wins; without one, discovery reads
~/.config/opencode/service.json ({hostname, port, password}).  The
username is fixed to "opencode" (measured 2026-12-23: anything else
401s).  Liveness = time.busy > time.idle.  With neither, or while the
service stays unreachable, the poller emits None — the header simply
loses its agent segment.
"""
from __future__ import annotations

import base64
import json
import os
import threading
import urllib.request

SERVICE_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or
                            os.path.expanduser("~/.config"),
                            "opencode", "service.json")

USERNAME = "opencode"
INTERVAL = 2.0          # the mirror is a status line, not a ticker
TITLE_MAX = 40


class OpenCodeError(Exception):
    """The service could not be reached, or answered badly."""


def discover(path: str | None = None):
    """(base_url, password) or None when there is no readable service."""
    try:
        with open(path or SERVICE_FILE) as f:
            d = json.load(f)
        host = d.get("hostname") or "127.0.0.1"
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"          # a wildcard bind, dialled as loopback
        return f"http://{host}:{int(d['port'])}", d["password"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


class OpenCodeClient:
    """Thin synchronous client; Basic auth, one connection per call."""

    def __init__(self, base: str, password: str, timeout: float = 3.0):
        self.base = base.rstrip("/")
        token = base64.b64encode(
            f"{USERNAME}:{password}".encode()).decode()
        self._headers = {"Authorization": "Basic " + token}
        self.timeout = timeout

    def get(self, path: str):
        req = urllib.request.Request(self.base + path,
                                     headers=self._headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            raise OpenCodeError(f"{type(e).__name__}: {e}") from e


def _pick(data: list):
    """The session the host client would show: a busy one if any, else the
    most recently updated."""
    def busy(s):
        t = s.get("time") or {}
        return t.get("busy", 0) > t.get("idle", 0)
    pool = [s for s in data if busy(s)] or data
    pick = max(pool, key=lambda s: (s.get("time") or {}).get("updated", 0),
               default=None)
    if pick is None:
        return None
    title = pick.get("title") or "?"
    if len(title) > TITLE_MAX:
        title = title[:TITLE_MAX - 1] + "…"
    return title, busy(pick)


class AgentPoller:
    """The mirror's loop, off the UI thread — same shape as client.Poller.

    Every ``interval`` it samples the session list and emits
    ``(title, busy)`` — or None to hide the segment — only when it changed.
    A few blips keep the last segment; a sustained outage hides it.
    """

    def __init__(self, on_agent, interval: float = INTERVAL, dispatch=None):
        self.on_agent = on_agent    # (seg,) — (title, busy) or None
        self.interval = interval
        self._dispatch = dispatch   # None → GLib.idle_add (the GTK thread)
        self.client: OpenCodeClient | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self, pair=None):
        """(base_url, password) pair wins; without one (or with a half
        pair), fall back to service.json discovery."""
        if self._thread is not None:
            return                  # already running
        if not pair or not pair[0] or not pair[1]:
            pair = discover()
        if pair is None:
            return                  # no service on this box: stay hidden
        base, password = pair
        self.client = OpenCodeClient(base, password)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="opencode-mirror")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None     # a re-connect may start() again

    def _run(self):
        last = False                # anything emitted counts as a change
        fails = 0
        while not self._stop.is_set():
            self._stop.wait(self.interval)
            try:
                seg = _pick(self.client.get("/api/session").get("data") or [])
                fails = 0
            except OpenCodeError:
                fails += 1
                if fails < 3:       # one blip: the last segment stands
                    continue
                seg = None          # service down: hide the segment
            if seg != last:
                last = seg
                self._emit(self.on_agent, seg)

    def _emit(self, fn, *args):
        if self._dispatch is not None:
            fn(*args)
            return
        from gi.repository import GLib  # late: keeps this importable headless
        GLib.idle_add(fn, *args)
