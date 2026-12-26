# Basalt monitor

![Basalt monitor](docs/screenshot.png)

A native monitor for the Basalt inference engine — a proper GUI app, not
a terminal script. The desktop (GTK4 / Python) and Android (Kotlin /
Compose) clients connect with an API key and poll the same endpoints the
engine's web UI and TUI scripts use.

## What it shows

- Live decode / prefill rates plus the engine strip (model, uptime, slots)
- Expert map: the engine's 576-cell routed-token heat field, animated
- Recent requests, slot cards and hardware (GPU / VRAM / RAM) panels
- Poller cadence from the reference scripts: 500 ms base tick, 100 ms
  fast ticks while the map is hot, interval-paced retries

## How it was built

- Started by scoping the engine's bundled web UI (strata): its
  `app.js` expert-map canvas, `console-kit.js` heat scale and
  formatters, plus `app.css` and the two reference TUI scripts.
- That scoping fixed the design to stay faithful to: the p30-p97 heat
  scale, the 576-cell hex map and tier colours, the poller cadence, the
  recent-request columns, the keybindings.
- Rebuilt natively in milestones, each verified against the live engine
  before the next: GTK4 desktop first (6 milestones), then the Android
  port (8) — pixel-level and cadence checks, not guesswork.
- Packaging followed: pacman package, wheel + sdist and a signed Android
  APK — every OS artifact published together under v0.1.0.

## Install

Every artifact lives on the [v0.1.1 releases page](https://github.com/CykloneFij/basalt-monitor/releases/tag/v0.1.1).
First run asks for the engine URL and API key; both persist per device.

### Windows — portable, x64

Nothing to install — extract the zip and run the exe inside:

```powershell
Invoke-WebRequest "https://github.com/CykloneFij/basalt-monitor/releases/download/v0.1.1/basalt_monitor-0.1.1_windows_x64_portable.zip" -OutFile basalt-monitor.zip
Expand-Archive .\basalt-monitor.zip
.\basalt_monitor-0.1.1_windows_x64_portable\basalt-monitor.exe
```

### Linux — pacman or pip

Arch / CachyOS (GTK4 + pycairo come from the system):

```bash
sudo pacman -U "https://github.com/CykloneFij/basalt-monitor/releases/download/v0.1.1/basalt-monitor-0.1.1-1-x86_64.pkg.tar.zst"
basalt-monitor
```

Anywhere with Python ≥ 3.12 + GTK4 + pycairo:

```bash
pip install "https://github.com/CykloneFij/basalt-monitor/releases/download/v0.1.1/basalt_monitor-0.1.1-py3-none-any.whl"
basalt-monitor
```

### Android — arm64-v8a, Android 11+

Signed APK, over USB or wireless adb:

```bash
adb install basalt_monitor-0.1.1_arm64-v8a.apk
```

## Requirements

- A running Basalt engine and its API key — clients poll the same
  local HTTP API the engine's web UI uses.
- Windows 10/11 x64 (portable, nothing else) · Linux with Python
  ≥ 3.12, GTK4 (tested on 4.24), pycairo · Android 11+ arm64-v8a.

## Desktop keys

`q` quit · `g` toggle the expert map · `r` cycle recent 5/10/20 ·
`1`-`4` switch panel.

## Code signing

Windows releases are code-signed through the SignPath Foundation —
free code signing for open source.  The policy:

- Signed: the Windows portable zip's exe, and the installer once it
  exists (M13).  Linux / Android artifacts are unsigned by design.
- Publisher: the SignPath Foundation, signing on behalf of the
  project's maintainer.
- Requests go through CI (GitHub Actions) with the maintainer as the
  sole approver; every request lands in the SignPath audit trail.
- Assets on the releases page without a signature are pre-signing
  builds.

## License

MIT — see `LICENSE`.

## Repository layout

- `basalt_monitor/` — desktop app source: client, poller, heat model,
  map view, panels, state
- `packaging/` — `.desktop` entry and launcher icon
- `pyproject.toml` — wheel metadata; the Android client builds in a
  separate repo and ships through the releases page
