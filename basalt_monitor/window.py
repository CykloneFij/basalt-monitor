"""The application window: status on top, the experts map, the bottom block.

Mirrors basalt-monitor.py's layout: header/kv/gpu/host/experts rows, the
grid behind g, the bottom block's four views (1-4) and the key footer.
"""
from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from . import palette as P
from .client import BasaltClient, Poller
from .config import APP_ID
from .status import StatusSection

CSS = f"""
window, .root {{ background: {P.BG}; }}
label {{ color: {P.FG}; }}
.dim {{ color: {P.FG3}; }}
.hdr {{ font-weight: bold; }}
.mono {{ font-family: monospace; }}
.err {{ color: {P.ERR}; font-weight: bold; }}
banner {{ margin: 0; }}
"""


class MonitorWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, url: str, key: str):
        super().__init__(application=app, title="Basalt monitor")
        self.set_default_size(1100, 780)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        root.add_css_class("root")
        root.set_margin_top(10)
        root.set_margin_bottom(8)
        root.set_margin_start(14)
        root.set_margin_end(14)
        self.set_child(root)

        self.banner = Gtk.Label(xalign=0, wrap=True)
        self.banner.add_css_class("err")
        self.banner.set_visible(False)
        root.append(self.banner)

        self.status = StatusSection()
        root.append(self.status)

        # placeholders until their milestones land
        self.map_area = Gtk.Label(label="experts map — next milestone", wrap=True)
        self.map_area.add_css_class("dim")
        self.map_area.set_vexpand(True)
        root.append(self.map_area)

        self.bottom = Gtk.Label(label="bottom block — next milestone")
        self.bottom.add_css_class("dim")
        root.append(self.bottom)

        self.footer = Gtk.Label(xalign=0, label="q quit · g grid · r requests · 1–4 view")
        self.footer.add_css_class("dim")
        root.append(self.footer)

        self.poller = Poller(BasaltClient(url, key),
                             self._on_full, self._on_fast, self._on_error)

    # --- poller callbacks (already on the GTK thread) ---

    def _on_full(self, st, sl, m):
        self.banner.set_visible(False)
        self.status.update(st, sl, m)

    def _on_fast(self, m):
        pass  # only the map may move — milestone 3

    def _on_error(self, message):
        self.banner.set_text(f"! {message} — retrying")
        self.banner.set_visible(True)

    # --- lifecycle ---

    def present(self):
        super().present()
        self.poller.start()

    def hide(self):
        self.poller.stop()
        super().hide()


def run_app(url: str, key: str) -> int:
    app = Gtk.Application(application_id=APP_ID)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS.encode())
    win: MonitorWindow | None = None

    def on_activate(a):
        nonlocal win
        if win is None:
            win = MonitorWindow(a, url, key)
            Gtk.StyleContext.add_provider_for_display(
                win.get_display(), provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win.present()

    app.connect("activate", on_activate)
    return app.run([])