"""The application window: header, Strata's hero row, the bottom.

Layout: the header strip, the hero (decode, prefill, the experts' map),
the bottom block's four views (1-4) and the key footer.  The hero's
charts read the engine's own history; the fast tick moves the map alone.
"""
from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

import os
import sys
import time
import traceback

from . import conf
from . import laststate
from . import palette as P
from . import state
from . import __build_date__, __version__
from .client import BasaltClient, BasaltError, Poller
from .config import APP_ID, CACHE_EVERY, DEF_URL
from .opencode import AgentPoller
from .panels import BottomPanel
from .status import HeroRow, StatusSection

# Windows has no system colour-scheme backend (the bundled GSettings
# schema cannot read one): pin the interface dark so theme-drawn
# widgets (entries, buttons, checks) match the app palette on every
# platform (2026-12-24 laptop: the connect dialog rendered white).
# gtk-interface-color-scheme is 4.24's; the deprecated preference is
# the fallback for older GTK (setting it warns on 4.24, so it stays
# in the except path only).
_settings = Gtk.Settings.get_default()
if _settings is not None:
    try:
        _settings.set_property("gtk-interface-color-scheme", "dark")
    except Exception:
        _settings.set_property("gtk-application-prefer-dark-theme", True)

CSS = f"""
window, .root {{ background: {P.BG}; }}
label {{ color: {P.FG}; }}
.dim {{ color: {P.FG3}; }}
.hdr {{ font-weight: bold; }}
.mono {{ font-family: monospace; }}
.err {{ color: {P.ERR}; font-weight: bold; }}
.card {{
  background: {P.SURFACE};
  border: 1px solid {P.LINE};
  border-radius: 12px;
  padding: 10px 12px;
}}
.card-title {{ font-weight: bold; font-size: 11px; }}
.t-cyan {{ color: {P.PANEL_CYAN}; }}
.t-violet {{ color: {P.PANEL_VIOLET}; }}
.t-amber {{ color: {P.PANEL_AMBER}; }}
.t-green {{ color: {P.CHART_GREEN}; }}
.big {{ font-size: 40px; font-weight: bold; }}
.spark {{ font-family: monospace; font-size: 13px; }}
/* .meter overrides the GTK theme (Breeze draws borders + gradient images
   on progressbar parts; equal-or-higher specificity + APPLICATION priority
   wins the cascade and kills them) */
progressbar.meter {{ padding: 0; min-height: 8px; }}
progressbar.meter trough {{
  min-height: 8px; border: none; border-radius: 4px;
  background-color: {P.RAISED}; background-image: none;
}}
progressbar.meter progress {{
  min-height: 8px; margin: 0; border: none; border-radius: 4px;
  background-image: none; box-shadow: none;
}}
progressbar.m-cyan progress {{ background-color: {P.PANEL_CYAN}; }}
progressbar.m-amber progress {{ background-color: {P.PANEL_AMBER}; }}
progressbar.m-green progress {{ background-color: {P.CHART_GREEN}; }}
progressbar.m-dim progress {{ background-color: {P.FG3}; }}
.host-sep {{ background-color: {P.LINE}; min-height: 1px; }}

/* --- the hero row (app.css .hero rules) --- */
.bp-hero-k {{
  font-family: monospace; font-size: 11px; font-weight: 500;
  color: {P.FG2}; letter-spacing: 1.3px;
}}
.bp-hero-kq {{ font-size: 12px; color: {P.FG3}; }}
.bp-hero-v {{
  font-family: monospace; font-size: 56px; font-weight: 500;
  color: {P.FG};
}}
.bp-hero-u {{ font-family: monospace; font-size: 14px; color: {P.FG3}; }}
.bp-hero-un {{ font-size: 14px; color: {P.FG3}; }}
.bp-hero-s {{ font-size: 12px; color: {P.FG3}; }}
.bp-hero-tk {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
.bp-hero-key {{ font-size: 12px; color: {P.FG3}; }}
.bp-leg-k {{ font-size: 12px; color: {P.FG3}; }}
.bp-leg-b {{ font-family: monospace; font-size: 12px; color: {P.FG2}; }}

/* --- the bottom block: Strata's four views (app.css bottom rules) --- */
.bp-page {{ padding: 10px 2px 18px; }}
.bp-h3, .bp-h4 {{
  font-family: monospace; font-size: 11px; font-weight: 500;
  color: {P.FG2}; letter-spacing: 1.3px;
}}
.bp-h3-s, .bp-h4-s {{ font-size: 12px; color: {P.FG3}; }}
/* tables (app.css th/td) */
.bp-th {{
  font-size: 12px; color: {P.FG3}; padding: 6px 12px 8px 0;
}}
.bp-th-r {{
  font-size: 12px; color: {P.FG3}; padding: 6px 0 8px 12px;
}}
.bp-th-l {{ font-size: 12px; color: {P.FG3}; padding-bottom: 8px; }}
.bp-td {{
  font-family: monospace; font-size: 13px; color: {P.FG};
  padding: 9px 12px 9px 0; border-top: 1px solid {P.LINE_SOFT};
}}
.bp-td-r {{ padding: 9px 0 9px 12px; }}
.bp-td-name {{
  font-size: 13px; color: {P.FG};
  padding: 10px 0; border-top: 1px solid {P.LINE_SOFT};
}}
.bp-live {{ color: {P.ACCENT}; }}
.bp-warn {{ color: {P.WARN}; }}
.bp-err {{ color: {P.ERR}; }}
.bp-qnone {{ font-size: 12px; color: {P.FG3}; padding: 2px 0; }}
.bp-qsum {{ font-family: monospace; font-size: 12px; color: {P.FG2}; }}
.bp-empty {{ padding: 20px 0; color: {P.FG3}; }}
/* key/value rows (.kv): tight in the slot sections, looser in stats */
.bp-kvs .bp-kv {{ padding: 1px 0; min-height: 17px; }}
.bp-stats-col .bp-kv {{ padding: 3px 0; min-height: 18px; }}
.bp-kv-k {{ font-size: 13px; color: {P.FG3}; }}
.bp-kv-v {{ font-family: monospace; font-size: 13px; color: {P.FG}; }}
.bp-u {{ font-size: 12px; margin-left: 6px; }}
/* stats: the tokens chart's legend and ticks */
.bp-lg {{ font-size: 12px; color: {P.FG3}; }}
.bp-sw {{ min-width: 8px; min-height: 8px; border-radius: 2px; }}
.bp-sw-read {{ background-color: {P.GREY_60}; }}
.bp-sw-gen {{ background-color: {P.ACCENT}; }}
.bp-tick {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
/* slots: card heads, sections, figures */
.bp-chead {{
  font-family: monospace; font-size: 12px; color: {P.FG3};
  padding-bottom: 10px; border-bottom: 1px solid {P.LINE_SOFT};
}}
.bp-chead-b {{ font-size: 14px; font-weight: 500; color: {P.FG}; }}
.bp-chead-hot {{ color: {P.ACCENT}; }}
.bp-secs {{ padding-top: 10px; }}
.bp-quarter .bp-secs {{ padding-top: 8px; }}
.bp-big-b {{
  font-family: monospace; font-size: 13px; font-weight: 500;
  color: {P.FG};
}}
.bp-xl {{
  font-family: monospace; font-size: 64px; font-weight: 500;
  letter-spacing: -2.9px; color: {P.FG};
}}
.bp-half .bp-xl {{ font-size: 24px; letter-spacing: -0.5px; }}
.bp-quarter .bp-xl {{ font-size: 13px; letter-spacing: 0; }}
.bp-xl-hot {{ color: {P.ACCENT}; }}
.bp-small {{ font-family: monospace; font-size: 14px; color: {P.FG3}; margin-left: 8px; }}
.bp-quarter .bp-small {{ font-size: 12px; margin-left: 4px; }}
.bp-idle .bp-xl, .bp-idle .bp-big-b, .bp-idle .bp-kv-v {{ color: {P.FG2}; }}
.bp-sdown .bp-xl {{ font-size: 13px; letter-spacing: 0; color: {P.FG3}; }}
.bp-sdown .bp-small {{ font-size: 12px; margin-left: 4px; }}
.bp-sdown .bp-big-b {{ color: {P.FG3}; }}
.bp-sidle-b {{ font-weight: bold; color: {P.FG}; }}
/* dense slot rows (.rw) */
.bp-rw {{ min-height: 40px; border-top: 1px solid {P.LINE_SOFT}; }}
.bp-rw-h {{ min-height: 26px; border-top: 0; }}
.bp-rw-nm, .bp-rw-api {{
  font-size: 13px; font-weight: 500; color: {P.FG};
}}
.bp-rw-u {{ font-size: 13px; color: {P.FG3}; }}
.bp-rw-hot {{ font-size: 13px; font-weight: 500; color: {P.ACCENT}; }}
.bp-rw-rate {{
  font-family: monospace; font-size: 13px; font-weight: 500;
  color: {P.ACCENT};
}}
.bp-idle .bp-rw-nm, .bp-idle .bp-rw-api, .bp-idle .bp-rw-u,
.bp-idle .bp-rw-rate {{ color: {P.FG3}; }}
/* hardware: GPU cards, the table, the system column */
.bp-gn {{ font-size: 14px; font-weight: 500; color: {P.FG}; }}
.bp-gm {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
.bp-gm-b {{
  font-family: monospace; font-size: 13px; font-weight: 500;
  color: {P.FG};
}}
.bp-gfoot {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
.bp-sb-k {{ font-size: 12px; color: {P.FG2}; }}
.bp-sb-st {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
.bp-sb-num {{
  font-family: monospace; font-size: 13px; font-weight: 500;
  color: {P.FG};
}}
.bp-cell-k {{ font-size: 12px; color: {P.FG3}; }}
.bp-cell-v {{
  font-family: monospace; font-size: 13px; font-weight: 500;
  color: {P.FG};
}}
.bp-ccd, .bp-ccd-k {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
.bp-ccd-b {{
  font-family: monospace; font-size: 12px; font-weight: 500;
  color: {P.FG};
}}
.bp-srow, .bp-srow-k {{ font-family: monospace; font-size: 12px; color: {P.FG3}; }}
.bp-srow-b {{
  font-family: monospace; font-size: 12px; font-weight: 500;
  color: {P.FG};
}}

/* --- bottom view tabs: webui .tabs font mix in Android pill borders --- */
.vtabs {{ padding-top: 2px; }}
button.vtab {{
  background-color: transparent; background-image: none; box-shadow: none;
  border: 1px solid {P.LINE}; border-radius: 8px;
  padding: 5px 14px; min-height: 0;
}}
button.vtab:hover .vt-lab {{ color: {P.FG}; }}
button.vtab.on {{ border-color: {P.ACCENT}; }}
.vt-lab {{ font-size: 13px; font-weight: 500; color: {P.FG2}; }}
button.vtab.on .vt-lab {{ color: {P.FG}; }}
.vt-count {{
  font-family: monospace; font-size: 11px; color: {P.FG3};
}}
.vt-count.hot {{ color: {P.ACCENT}; }}

/* --- theme-drawn widgets pinned to the palette (connect dialog) --- */
/* the spike lap's treatment (67a522b/70e0689, 2026-12-26): a raised
   fill + grey frame read as fields on the near-black window; the
   SURFACE fill + dim LINE frame read as bare window.  min-height is
   content-box (gtk 4.24 gtksizerequest.c): 20 + 12 padding + 2 border
   = the spike's fixed 34 px field. */
entry {{
  background-color: {P.RAISED}; color: {P.FG};
  border: 1px solid {P.GREY_50}; border-radius: 8px;
  box-shadow: none; padding: 6px 10px; min-height: 20px;
}}
entry:focus-within {{ border-color: {P.ACCENT}; }}
button {{
  background-image: none; box-shadow: none; border-radius: 8px;
  background-color: {P.RAISED}; border: 1px solid {P.LINE};
  color: {P.FG}; padding: 6px 14px; min-height: 0;
}}
button:hover {{ background-color: {P.LINE}; }}
button.suggested-action {{
  background-color: {P.ACCENT}; border-color: {P.ACCENT}; color: {P.BG};
}}
check {{
  background-color: {P.SURFACE}; border: 1px solid {P.LINE};
  border-radius: 4px;
}}
check:checked {{ background-color: {P.ACCENT}; border-color: {P.ACCENT}; }}
/* --- the GTK-drawn title bar + window edge ---
   win32 draws its own: gtk_window_realize builds a HeaderBar with
   .titlebar.default-decoration inside window.csd, and CSD is
   unconditional there.  The theme is light on win32 (no system
   colour-scheme backend to read), so the bar gets pinned like every
   other widget (2026-12-27 laptop: light 46px bar, unreadable title,
   dark-square caption buttons).  32px = the spike-era caption height.
   The title text needs no rule: `label {{ color: FG }}` above already
   reaches it.  Lap 3 (user): bar + a 1px window edge in dark grey
   (RAISED), so each window reads as an identifiable object; the
   hover rides GREY_50 because LINE would now be darker than the bar. */
window.csd {{ border: 1px solid {P.RAISED}; }}
window.csd headerbar.titlebar {{
  background-color: {P.RAISED}; background-image: none;
  box-shadow: none; border: none;
  min-height: 32px; padding: 0 6px;
}}
window.csd headerbar.titlebar windowcontrols button {{
  background-color: transparent; background-image: none;
  border: none; box-shadow: none; color: {P.FG2};
  min-width: 28px; min-height: 28px; border-radius: 6px;
}}
window.csd headerbar.titlebar windowcontrols button:hover {{
  background-color: {P.GREY_50}; color: {P.FG};
}}
"""

# webui tab labels (i18n-en.js "tabs.*"); counts ride alongside, webui-style
TAB_LABELS = ("Requests", "Stats", "Slots", "Hardware")


def _bgr(hex_color: str) -> int:
    """COLORREF for a #RRGGBB palette colour — DWM wants BGR order."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return r | (g << 8) | (b << 16)


def _caption_log(line: str):
    """BASALT_CAPTION_DEBUG=1 also writes here: the frozen exe is a
    windowed build, its stderr goes nowhere a shell can read (the
    2026-12-27 SSH capture came back empty), so the report needs a
    file — %TEMP%\\basalt-caption.log."""
    try:
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "basalt-caption.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _geo_log(line: str):
    """Geometry report — same switch and file as the caption debug."""
    if os.environ.get("BASALT_CAPTION_DEBUG"):
        _caption_log(line)


def _dark_caption(win):
    """Ask DWM for a dark caption — best-effort.  The bar the user sees
    on win32 is GTK's own CSD (CSS-pinned in this file); these
    attributes only paint a native frame if the backend ever draws one
    again.  Any failure leaves the window exactly as it was."""
    if sys.platform != "win32":
        return
    debug = bool(os.environ.get("BASALT_CAPTION_DEBUG"))
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        dwm = ctypes.windll.dwmapi
        # GetCurrentProcessId is kernel32's, not user32's — asking
        # user32 raised AttributeError and silently killed this whole
        # path since lap 1 (laptop log, 2026-12-27).
        pid = ctypes.windll.kernel32.GetCurrentProcessId()
        proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        hits = []

        def cb(hwnd, _l):
            if not u32.IsWindowVisible(hwnd):
                return True
            n = u32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(hwnd, buf, n + 1)
                p = wintypes.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
                if p.value == pid and buf.value == win.get_title():
                    hits.append(hwnd)
            return True

        u32.EnumWindows(proc(cb), 0)
        if debug:
            msg = f"caption: '{win.get_title()}' debug on, hits={len(hits)}"
            # File first: in a windowed build stderr is None, and the
            # print below would raise and eat this line (2026-12-27 log).
            _caption_log(msg)
            try:
                print(msg, file=sys.stderr)
            except Exception:
                pass
        # All three go in unconditionally: 20 (immediate dark mode) is a
        # Win11 feature that can succeed as a no-op on Win10-lineage DWM —
        # an error-only fallback never fires there (laptop, build 26300,
        # 2026-12-24) — so 35 (caption colour) and 36 (caption text
        # colour, so the title stays readable under a light system theme)
        # ride beside it whichever the build honours.  The colours come
        # from the palette, never hardcoded, so the bar tracks it.
        bg = ctypes.c_uint(_bgr(P.BG))
        fg = ctypes.c_uint(_bgr(P.FG))
        for hwnd in hits:
            one = ctypes.c_int(1)
            r20 = dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(one),
                                            ctypes.sizeof(one))
            r35 = dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(bg),
                                            ctypes.sizeof(bg))
            r36 = dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(fg),
                                            ctypes.sizeof(fg))
            if debug:
                msg = (f"caption: hwnd={hwnd} attr20={r20} attr35={r35} "
                       f"attr36={r36}")
                _caption_log(msg)
                try:
                    print(msg, file=sys.stderr)
                except Exception:
                    pass
    except Exception:
        if debug:
            _caption_log("caption: FAILED " + traceback.format_exc())


def _caption_hook(win):
    """Re-push the title, then DWM caption attributes now and twice
    more shortly after: at realize the Win32 window may not be
    enumerable yet, hence the retries.  (The visible bar on win32 is
    GTK's CSD, not a DWM caption — see the CSS pin above.)"""
    # The title was set before realize, and gtk_window_set_title only
    # forwards it to the surface when already realized (gtkwindow.c:2417)
    # — realize itself never does — so the Win32 window text stayed
    # empty: taskbar/Alt-Tab blank, and the hwnd enumeration (geometry
    # position) found no window, so position was never saved.
    # Re-setting here pushes it: RUN_FIRST runs the window's realize
    # vfunc (surface created, realized=TRUE) before this handler.
    _geo_log(f"hook: enter '{win.get_title()}'")
    try:
        win.set_title(win.get_title())
    except Exception:
        _geo_log("hook: set_title FAILED " + traceback.format_exc())
    _dark_caption(win)
    GLib.timeout_add(400, lambda: _dark_caption(win))
    GLib.timeout_add(1500, lambda: _dark_caption(win))


def _win_hwnd(win):
    """The Win32 hwnd of this window's toplevel, or None — best-effort,
    the same enumeration _dark_caption uses."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        pid = ctypes.windll.kernel32.GetCurrentProcessId()
        proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        hits = []

        def cb(hwnd, _l):
            if not u32.IsWindowVisible(hwnd):
                return True
            n = u32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(hwnd, buf, n + 1)
                p = wintypes.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
                if p.value == pid and buf.value == win.get_title():
                    hits.append(hwnd)
            return True

        u32.EnumWindows(proc(cb), 0)
        _geo_log(f"win_hwnd: '{win.get_title()}' hits={len(hits)}")
        if not hits and os.environ.get("BASALT_CAPTION_DEBUG"):
            # Nothing matched — what does this process actually own?
            dump = []

            def cb2(h, _l):
                p = wintypes.DWORD()
                u32.GetWindowThreadProcessId(h, ctypes.byref(p))
                if p.value == pid:
                    n = u32.GetWindowTextLengthW(h)
                    b = ctypes.create_unicode_buffer(n + 1)
                    if n:
                        u32.GetWindowTextW(h, b, n + 1)
                    dump.append((bool(u32.IsWindowVisible(h)), b.value))
                return True

            try:
                u32.EnumWindows(proc(cb2), 0)
                _geo_log(f"win_hwnd: pid windows {dump}")
            except Exception:
                _geo_log("win_hwnd: dump failed "
                         + traceback.format_exc())
        return hits[0] if hits else None
    except Exception:
        _geo_log("win_hwnd FAILED " + traceback.format_exc())
        return None


def _win_rect(win):
    """(x, y) of the window's outer frame on win32, else None.  A
    maximised window reports its zoomed rect, which is not worth
    persisting, so that reads as None too."""
    hwnd = _win_hwnd(win)
    if hwnd is None:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        if u32.IsZoomed(hwnd):
            _geo_log("win_rect: zoomed")
            return None

        class RECT(ctypes.Structure):
            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                        ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

        r = RECT()
        if not u32.GetWindowRect(hwnd, ctypes.byref(r)):
            _geo_log("win_rect: GetWindowRect failed")
            return None
        _geo_log(f"win_rect: hwnd={hwnd} rect=({r.left},{r.top},"
                 f"{r.right},{r.bottom})")
        return (r.left, r.top)
    except Exception:
        _geo_log("win_rect FAILED " + traceback.format_exc())
        return None


def _win_place(win, x, y):
    """Move the window so its outer frame sits at (x, y); True on
    success.  Best-effort — silent on any failure."""
    hwnd = _win_hwnd(win)
    if hwnd is None:
        return False
    try:
        import ctypes
        u32 = ctypes.windll.user32
        # SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
        ok = bool(u32.SetWindowPos(hwnd, 0, x, y, 0, 0,
                                   0x0001 | 0x0004 | 0x0010))
        _geo_log(f"win_place: hwnd={hwnd} xy=({x},{y}) ok={ok}")
        return ok
    except Exception:
        _geo_log("win_place FAILED " + traceback.format_exc())
        return False


class ViewTabs(Gtk.Box):
    """Bottom row: the four view pills — webui labels with their counts
    (sans label, mono count, hot tints) inside Android-style outlined
    pills — plus the options switch.  Keys 1-4 still switch views."""

    def __init__(self, on_view, on_server):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.add_css_class("vtabs")
        self._pills = []
        for i, label in enumerate(TAB_LABELS):
            btn = Gtk.Button()
            btn.add_css_class("vtab")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lab = Gtk.Label(xalign=0)
            lab.add_css_class("vt-lab")
            lab.set_text(label)
            cnt = Gtk.Label(xalign=0)
            cnt.add_css_class("vt-count")
            row.append(lab)
            row.append(cnt)
            btn.set_child(row)
            btn.connect("clicked", lambda _b, i=i: on_view(i))
            self.append(btn)
            self._pills.append((btn, cnt))
        srv = Gtk.Button(label="Options")
        srv.add_css_class("vtab")
        srv.connect("clicked", lambda _b: on_server())
        self.append(srv)
        self.set_active(0)

    def set_active(self, n):
        for i, (btn, _c) in enumerate(self._pills):
            btn.remove_css_class("on")
            if i == n:
                btn.add_css_class("on")

    def update_counts(self, st, sl, m):
        """The webui's drawTabs counts, from the base tick's own data."""
        live = m.get("live") or {}
        reqs = m.get("requests") or []
        queued = live.get("queued") or 0
        total = (live.get("slots") or {}).get("total") or 1
        active = sum(1 for s in sl or [] if s.get("is_processing"))
        gpus = (m.get("hardware") or {}).get("gpus") or []
        if queued:
            req_txt, req_hot = f"{queued} queued", True
        elif reqs:
            req_txt, req_hot = str(len(reqs)), False
        else:
            req_txt, req_hot = "", False
        if active:
            slot_txt = f"{active} of {total}" if total > 1 else "1 active"
        else:
            slot_txt = "" if total > 1 else "1 slot"
        if len(gpus) == 1:
            hw_txt = "1 GPU"
        elif len(gpus) > 1:
            hw_txt = f"{len(gpus)} GPUs"
        else:
            hw_txt = ""
        for (_btn, cnt), (txt, hot) in zip(
                self._pills, ((req_txt, req_hot), ("", False),
                              (slot_txt, bool(active)), (hw_txt, False))):
            cnt.set_text(txt)
            cnt.set_visible(bool(txt))
            if hot:
                cnt.add_css_class("hot")
            else:
                cnt.remove_css_class("hot")


class ConnectDialog(Gtk.Dialog):
    """Modal url + key entry.  Connect dials the engine before the pair
    is kept, so a typo never becomes the saved connection.  first=True
    marks the startup dialog — cancelling it ends the run."""

    def __init__(self, win: "MonitorWindow", first: bool):
        super().__init__(transient_for=win, modal=True, title="Options")
        self._win = win
        self._first = first
        self.set_default_size(460, -1)
        self.set_icon_name("basalt-monitor")   # the main window's icon
        self.connect("realize", lambda *_: _caption_hook(self))

        box = self.get_content_area()
        box.set_orientation(Gtk.Orientation.VERTICAL)
        box.set_spacing(8)
        box.set_margin_top(14)
        box.set_margin_bottom(10)
        box.set_margin_start(14)
        box.set_margin_end(14)

        box.append(Gtk.Label(xalign=0, label="Engine URL"))
        self._url = Gtk.Entry()
        self._url.set_text(win.conn_url or DEF_URL)
        self._url.set_activates_default(True)
        box.append(self._url)

        box.append(Gtk.Label(xalign=0, label="API key"))
        self._key = Gtk.Entry()
        self._key.set_text(win.conn_key)   # hidden; "show key" reveals it
        self._key.set_visibility(False)
        self._key.set_activates_default(True)
        box.append(self._key)

        show = Gtk.CheckButton(label="show key")
        show.connect("toggled",
                     lambda b: self._key.set_visibility(b.get_active()))
        box.append(show)

        # the spike's optional mirror pair (70e0689): same fields, same
        # both-or-neither rule, the pass hidden like the API key's
        mirror = Gtk.Label(xalign=0, label="OpenCode mirror (optional)")
        mirror.add_css_class("dim")
        box.append(mirror)
        box.append(Gtk.Label(xalign=0, label="Service URL"))
        self._agent_url = Gtk.Entry()
        self._agent_url.set_text(win.agent_url)
        box.append(self._agent_url)
        box.append(Gtk.Label(xalign=0, label="Service password"))
        self._agent_pass = Gtk.Entry()
        self._agent_pass.set_text(win.agent_pass)
        self._agent_pass.set_visibility(False)
        box.append(self._agent_pass)
        # the mirror secret gets its own toggle, like the API key's
        # (Options-dialog parity, 2027-01-01)
        show_pass = Gtk.CheckButton(label="show password")
        show_pass.connect("toggled",
                          lambda b: self._agent_pass.set_visibility(b.get_active()))
        box.append(show_pass)

        self._err = Gtk.Label(xalign=0, wrap=True)
        self._err.add_css_class("err")
        self._err.set_visible(False)
        box.append(self._err)

        # the build's identity — which version runs on this device (the
        # user tracks versions per platform, 2027-01-01)
        ver = Gtk.Label(xalign=0,
                        label=f"{__version__} · built {__build_date__}")
        ver.add_css_class("dim")
        box.append(ver)

        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        connect_btn = self.add_button("Connect", Gtk.ResponseType.OK)
        connect_btn.add_css_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.connect("close-request", self._on_wm_close)
        self._space_action_buttons()

    def _on_wm_close(self, _dlg):
        """The window manager (or Escape) closed it: same as cancelling."""
        self._win._dlg = None
        if self._first:
            self._win.close()
        return False            # the default handler destroys it

    def _on_response(self, dlg, resp):
        if resp != Gtk.ResponseType.OK:
            self._close(dlg)
            if self._first:
                self._win.close()   # nothing to dial: the run is over
            return
        url = self._url.get_text().strip()
        key = self._key.get_text().strip()
        a_url = self._agent_url.get_text().strip()
        a_pass = self._agent_pass.get_text().strip()
        if not url or not key:
            self._fail("Enter the server url and the API key.")
            return
        if bool(a_url) != bool(a_pass):
            self._fail("Mirror needs both the URL and the password.")
            return
        try:
            BasaltClient(url, key).get("/v1/status")
        except BasaltError as e:
            self._fail(f"Engine not reachable: {e}")
            return
        conf.save(url, key, a_url, a_pass)
        self._win._connected(url, key, a_url, a_pass)
        self._close(dlg)

    def _close(self, dlg):
        """Gone for good: forget it on the window first — GTK4 emits the
        widget's destroy signal only at disposal, too late to matter."""
        self._win._dlg = None
        dlg.destroy()

    def _space_action_buttons(self, gap: int = 10, edge: int = 14):
        """Gtk.Dialog keeps its action area private; walk the vbox
        for the 'dialog-action-box' node (a stable CSS name — themes
        style it too).  The pair shipped flush to the window's
        bottom-right edge; give it edge margins and a gap between
        the buttons (the user's nit pick, 2027-01-01)."""
        vbox = self.get_content_area().get_parent()
        if vbox is None:
            return
        child = vbox.get_first_child()
        while child is not None:
            if "dialog-action-box" in child.get_css_classes():
                child.set_margin_top(gap)
                child.set_margin_end(edge)
                child.set_margin_bottom(edge)
                inner = child.get_first_child()
                if inner is not None:
                    inner.set_spacing(gap)
                return
            child = child.get_next_sibling()

    def _fail(self, msg):
        self._err.set_text(msg)
        self._err.set_visible(True)


class MonitorWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, url: str, key: str,
                 agent_url: str = "", agent_pass: str = ""):
        super().__init__(application=app, title="Basalt monitor")
        self.set_default_size(1100, 1000)
        self.set_icon_name("basalt-monitor")

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.add_css_class("root")
        root.set_margin_top(12)
        root.set_margin_bottom(10)
        root.set_margin_start(16)
        root.set_margin_end(16)
        self.set_child(root)

        self.banner = Gtk.Label(xalign=0, wrap=True)
        self.banner.add_css_class("err")
        self.banner.set_visible(False)
        root.append(self.banner)

        self.status = StatusSection()
        root.append(self.status)
        self.agent = AgentPoller(self._on_agent)   # OpenCode mirror, if any

        self.hero = HeroRow()
        root.append(self.hero)
        self.map_area = self.hero.map   # g hides it, reduced motion stills it

        self.bottom = BottomPanel()
        self.bottom.set_vexpand(True)   # the views claim their share too
        root.append(self.bottom)

        self.footer = Gtk.Label(xalign=0)
        self.footer.add_css_class("dim")
        root.append(self.footer)

        self.tabs = ViewTabs(self.set_view, self._open_connect)
        root.append(self.tabs)

        self.conn_url, self.conn_key = url, key
        self.agent_url, self.agent_pass = agent_url, agent_pass
        self.poller: Poller | None = None
        self._dlg: ConnectDialog | None = None
        # offline last-stats cache (M12): replay once per run, save throttled
        self._replayed = False
        self._replaying = False
        self._cache_at = 0.0
        self._cache_ts = None         # ts of a replayed cache — banner note
        self._last_full = None

        # the TUI's keys and its state file: apply saved toggles, then bind
        saved = state.load()
        self._grid = bool(saved["grid"])
        self._n_recent = saved["recent"] if saved["recent"] in (5, 10, 20) else 5
        self.map_area.set_visible(self._grid)
        self.bottom.set_recent(self._n_recent)
        self.set_view(saved["view"] if saved["view"] in (0, 1, 2, 3) else 0)
        # window geometry: size everywhere; position win32-only (Wayland's
        # compositor owns placement there).  0/0 means "never saved".
        if saved["width"] > 0 and saved["height"] > 0:
            self.set_default_size(saved["width"], saved["height"])
        self._geo = (saved["x"], saved["y"])
        self._geo_mid = None
        if sys.platform == "win32" and saved["pos"]:
            self._geo_mid = self.connect("map", self._on_first_map)
        if url and key:
            self.poller = self._new_poller()   # a seeded pair dials at once

        keyctl = Gtk.EventControllerKey()
        keyctl.connect("key-pressed", self._on_key)
        self.add_controller(keyctl)
        self.connect("close-request", self._on_close_request)
        self.connect("realize", lambda *_: _caption_hook(self))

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

    def _new_poller(self) -> Poller:
        p = Poller(BasaltClient(self.conn_url, self.conn_key),
                   self._on_full, self._on_fast, self._on_error)
        p.grid_on = self._grid
        return p

    def _connected(self, url: str, key: str,
                   agent_url: str = "", agent_pass: str = ""):
        """The dialog's Connect succeeded: keep the pair, (re)start polling."""
        self.conn_url, self.conn_key = url, key
        self.agent_url, self.agent_pass = agent_url, agent_pass
        if self.poller is not None:
            self.poller.stop()
        self.poller = self._new_poller()
        self.poller.start()
        self.agent.stop()
        self.agent.start((agent_url, agent_pass))
        self.banner.set_visible(False)

    def _open_connect(self):
        """Open (or raise) the connect dialog, prefilled with the last
        pair — or the built-in default url when there never was one."""
        if self._dlg is not None:
            self._dlg.present()
            return
        self._dlg = ConnectDialog(self, first=self.poller is None)
        self._dlg.present()

    def set_view(self, n: int):
        """Bottom block 1-4; view 4 (hardware) carries the gpu rows."""
        self.bottom.set_view(n)
        self.tabs.set_active(n)
        self._update_footer()

    # --- keys (the TUI's q/g/r/1-4, plus c options for this device's conf) ---

    def _update_footer(self):
        # the tabs carry the view name now; the footer keeps the keys
        self.footer.set_text(
            "q quit · c options · g grid " + ("on" if self._grid else "off")
            + f" · r requests {self._n_recent}")

    def _on_key(self, _ctl, keyval, _code, _state) -> bool:
        if keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.close()
        elif keyval in (Gdk.KEY_c, Gdk.KEY_C):
            self._open_connect()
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

    def _on_first_map(self, _win):
        """One-shot: place the window where it was left on first map;
        retry once shortly after if the hwnd wasn't enumerable yet."""
        if self._geo_mid is not None:
            self.disconnect(self._geo_mid)
            self._geo_mid = None
        x, y = self._geo
        ok = _win_place(self, x, y)
        _geo_log(f"geo restore: xy=({x},{y}) placed={ok}")
        if not ok:
            GLib.timeout_add(400, lambda: _win_place(self, x, y))

    def _on_close_request(self, _win):
        st = {"view": self.bottom.view, "grid": self._grid,
              "recent": self._n_recent}
        # start from what's saved; a maximised window reports screen-sized
        # geometry, so for it (and for a lost win32 hwnd) the old values
        # stand rather than a bogus snapshot
        cur = state.load()
        st["width"], st["height"] = cur["width"], cur["height"]
        st["x"], st["y"] = cur["x"], cur["y"]
        st["pos"] = cur["pos"]
        if not self.is_maximized():
            # get_default_size(), NOT the allocation: set_default_size's
            # docs name it as the size to re-save — the allocation carries
            # the client shadow and feeds back into a growing/shrinking
            # window (gtkwindow.c, 2026-12-27 lap)
            dw, dh = self.get_default_size()
            if dw > 0 and dh > 0:
                st["width"], st["height"] = dw, dh
            if sys.platform == "win32":
                pos = _win_rect(self)   # None when zoomed or unfindable
                if pos:
                    st["x"], st["y"] = pos
                    st["pos"] = True
        _geo_log(f"geo save: max={self.is_maximized()} "
                 f"default=({st['width']},{st['height']}) "
                 f"pos={st['pos']} xy=({st['x']},{st['y']})")
        state.save(st)
        if self._last_full is not None:
            laststate.save(self._last_full)
        return False   # not blocked; the window closes

    # --- poller callbacks (already on the GTK thread) ---

    def _on_full(self, st, sl, m):
        self.banner.set_visible(False)
        self.status.update(st, sl, m)
        self.hero.update(st, sl, m)          # feeds the map too
        self.bottom.update(st, sl, m)
        self.tabs.update_counts(st, sl, m)
        if not self._replaying:             # cached data never re-caches
            self._cache_ts = None           # live data is on screen now
            self._last_full = (st, sl, m)
            now = time.time()
            if now - self._cache_at >= CACHE_EVERY:
                self._cache_at = now
                laststate.save((st, sl, m))

    def _on_fast(self, m):
        self.map_area.feed(m.get("experts_map"))   # only the map may move

    def _on_error(self, message):
        if not self._replayed:
            self._replayed = True
            cached = laststate.load()
            if cached is not None:
                self._cache_ts = cached[0]
                self._replaying = True
                self._on_full(*cached[1])    # the live path, cached data
                self._replaying = False
        # the note rides EVERY error, not just the first: retry ticks come
        # every 0.5 s and a bare set_text would wipe the suffix in half a
        # second (the visual pass caught exactly that).
        note = ""
        if self._cache_ts is not None:
            hhmm = time.strftime("%H:%M", time.localtime(self._cache_ts))
            note = f" · last stats from {hhmm} ({laststate.age(self._cache_ts)})"
        self.banner.set_text(f"! {message} — retrying{note}")
        self.banner.set_visible(True)

    def _on_agent(self, seg):
        """The mirror's word: (title, busy) or None to hide the segment.
        Format B (user's call 2026-12-23): program + state only — the
        session title overflowed phone widths, so it stays unrendered."""
        if seg is None:
            self.status.set_agent(None)
            return
        _, busy = seg
        word, col = ("working", P.OK) if busy else ("idle", P.FG2)
        self.status.set_agent([("opencode", P.FG, True),
                               ("  ·  ", P.FG3, False), (word, col, False)])

    # --- lifecycle ---

    def present(self):
        super().present()
        self.agent.start((self.agent_url, self.agent_pass))
        if self.poller is not None:
            self.poller.start()
        elif self._dlg is None:
            self._open_connect()   # nothing seeded: ask for the pair

    def hide(self):
        self.agent.stop()
        if self.poller is not None:
            self.poller.stop()
        super().hide()


def load_css(provider, css: str) -> None:
    """Tolerant across GI stacks — shapes measured 2026-12-23/24:
    CachyOS pygobject takes (bytes); the MSYS2 bundle's takes (str,
    length) — 1-arg calls raise an arity TypeError, bytes raise
    "Must be string, not bytes".  Try each; first that sticks wins."""
    data = css.encode()
    for args in ((data,), (css, len(data)), (css,)):
        try:
            provider.load_from_data(*args)
            return
        except TypeError:
            continue
    raise TypeError("load_from_data accepted no (data[, length]) shape")


def run_app(url: str, key: str, agent_url: str = "", agent_pass: str = "") -> int:
    app = Gtk.Application(application_id=APP_ID)
    provider = Gtk.CssProvider()
    load_css(provider, CSS)
    win: MonitorWindow | None = None

    def on_activate(a):
        nonlocal win
        if win is None:
            win = MonitorWindow(a, url, key, agent_url, agent_pass)
            Gtk.StyleContext.add_provider_for_display(
                win.get_display(), provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win.present()

    app.connect("activate", on_activate)
    return app.run([])
