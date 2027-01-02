# Changelog

## 0.1.2 — 2027-01-01

- **Options unified across platforms** — the desktop "Server" pill and
  "Connect" dialog become "Options", matching Android; the dialog shows
  the build's identity ("<version> · built <date>") so each platform's
  running version is visible in one place.
- **Windows caption parity** — dark-grey title bar and window edge
  pinned to the palette, like Linux.
- **Window position persists on Windows** — 0.1.1 saved size only;
  position now survives restarts (kernel32 GetCurrentProcessId fix).
- **Options dialog** — OpenCode mirror fields (url + hidden password),
  visible-entry treatment, caption hardening.
- **Status header shows the model (quant)**, like the web UI.
- **CPU load graph** — live spark under the CPU head, GPU-card style.
- The spike release track is retired; its source stays in `spike-rust/`.
- Android: the same status-header and CPU-graph changes, and its
  Options dialog now carries the connection fields inline like the
  desktop's (fullscreen toggle kept — Android-only).

Assets: Windows portable zip · pacman package · wheel + sdist ·
Android APK.

## 0.1.1 — 2026-12-26

- **Window geometry persists** — the window reopens at the size it was
  left at; on Windows, also at its position (best-effort Win32).
- **Dark caption on Win10-lineage DWM** — both DWM attributes go in
  unconditionally; the bar goes dark whichever the build honours.
- **Android rebuilt as 0.1.1** — OpenCode connection fields and the
  single-scroll-region fix (hero/map/page scroll together).

## 0.1.0 — 2026-12-22

- First release: GTK4 desktop + Android clients for the Basalt engine.
- Assets: Linux (pacman · pip) · Android (apk) · Windows (portable zip).