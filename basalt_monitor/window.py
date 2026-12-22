"""The application window: status on top, the experts map, the bottom block.

Mirrors basalt-monitor.py's layout: header/kv/gpu/host/experts rows, the
grid behind g, the bottom block's four views (1-4) and the key footer.
"""
from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, Gtk  # noqa: E402

from . import palette as P
from . import state
from .client import BasaltClient, Poller
from .config import APP_ID
from .mapview import ExpertMap
from .panels import BottomPanel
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

# the TUI's footer names for the four bottom views
VIEW_NAMES = ("recents", "totals", "slots", "hardware")


class MonitorWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, url: str, key: str):
        super().__init__(application=app, title="Basalt monitor")
        self.set_default_size(1100, 780)
        self.set_icon_name("basalt-monitor")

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

        self.map_area = ExpertMap()
        root.append(self.map_area)

        self.bottom = BottomPanel()
        root.append(self.bottom)

        self.footer = Gtk.Label(xalign=0)
        self.footer.add_css_class("dim")
        root.append(self.footer)

        self.poller = Poller(BasaltClient(url, key),
                             self._on_full, self._on_fast, self._on_error)

        # the TUI's keys and its state file: apply saved toggles, then bind
        saved = state.load()
        self._grid = bool(saved["grid"])
        self._n_recent = saved["recent"] if saved["recent"] in (5, 10, 20) else 5
        self.map_area.set_visible(self._grid)
        self.poller.grid_on = self._grid
        self.bottom.set_recent(self._n_recent)
        self.set_view(saved["view"] if saved["view"] in (0, 1, 2, 3) else 0)

        keyctl = Gtk.EventControllerKey()
        keyctl.connect("key-pressed", self._on_key)
        self.add_controller(keyctl)
        self.connect("close-request", self._on_close_request)

        # reduced motion (GNOME's enable-animations): still frames only
        try:
            self._settings = Gio.Settings.new("org.gnome.desktop.interface")
            self._apply_motion()
            self._settings.connect("changed::enable-animations",
                                   lambda *_: self._apply_motion())
        except Exception:
            self._settings = None

    def _apply_motion(self):
        self.map_area.set_still(
            not self._settings.get_boolean("enable-animations"))

    def set_view(self, n: int):
        """Bottom block 1-4; view 4 takes over the top gpu/host rows (the TUI)."""
        self.bottom.set_view(n)
        self.status.set_detail_visible(n != 3)
        self._update_footer()

    # --- keys (the TUI's: q quit · g grid · r requests · 1-4 view) ---

    def _update_footer(self):
        self.footer.set_text(
            "q quit · g grid " + ("on" if self._grid else "off")
            + f" · r requests {self._n_recent}"
            + f" · view {self.bottom.view + 1}/4"
            + f" {VIEW_NAMES[self.bottom.view]}")

    def _on_key(self, _ctl, keyval, _code, _state) -> bool:
        if keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.close()
        elif keyval == Gdk.KEY_g:
            self._grid = not self._grid
            self.map_area.set_visible(self._grid)
            self.poller.grid_on = self._grid   # cold pace while the grid is off
        elif keyval == Gdk.KEY_r:
            self._n_recent = {5: 10, 10: 20, 20: 5}[self._n_recent]
            self.bottom.set_recent(self._n_recent)
        elif Gdk.KEY_1 <= keyval <= Gdk.KEY_4:
            self.set_view(keyval - Gdk.KEY_1)
        else:
            return False
        self._update_footer()
        return True

    def _on_close_request(self, _win):
        state.save({"view": self.bottom.view, "grid": self._grid,
                    "recent": self._n_recent})
        return False   # not blocked; the window closes

    # --- poller callbacks (already on the GTK thread) ---

    def _on_full(self, st, sl, m):
        self.banner.set_visible(False)
        self.status.update(st, sl, m)
        self.bottom.update(st, sl, m)
        self.map_area.feed(m.get("experts_map"))

    def _on_fast(self, m):
        self.map_area.feed(m.get("experts_map"))   # only the map may move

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