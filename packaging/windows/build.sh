#!/usr/bin/env bash
# Windows freeze: PyInstaller onedir + GTK runtime DLLs + typelibs,
# smoke test, then a versioned zip for the release.  Runs in the MSYS2
# UCRT64 shell from the repo root (see .github/workflows/windows.yml).
set -euo pipefail

VERSION=$(python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])")
# house-style zip/folder name; the exe inside stays basalt-monitor.exe (spec)
NAME="basalt_monitor-${VERSION}_windows_x64_portable"
BIN="$MSYSTEM_PREFIX/bin"

# the runner's MSYS2 root is not C:/msys64, and spec-relative paths would
# double up: hand the spec Windows-style absolute roots instead
export MSYS_WINPREFIX=$(cygpath -m "$MSYSTEM_PREFIX")
export MON_ROOT=$(cygpath -m "$PWD")
export MON_NAME="$NAME"

echo "[$(date +%T)] stage: pip"
python -m pip install --quiet --timeout 30 --retries 3 pyinstaller \
  || python -m pip install --quiet --timeout 30 --retries 3 --break-system-packages pyinstaller
echo "[$(date +%T)] pip done"
python -m PyInstaller --noconfirm --clean packaging/windows/basalt-monitor.spec
echo "[$(date +%T)] pyinstaller done"

# GTK's DLLs are dlopened at runtime, so PyInstaller's static analysis
# never sees them: walk the dependency closure ourselves, next to the exe.
# MSYS2 names it libgtk-4-1.dll — the glob must tolerate the -1 suffix
SEEDS=$(ls "$BIN"/libgtk-4*.dll "$BIN"/libgirepository*.dll 2>/dev/null || true)
echo "SEEDS: $SEEDS"
[ -n "$SEEDS" ] || { echo "no gtk/girepository dlls in $BIN" >&2; exit 1; }
echo "--- bundled typelibs (gtk?) ---"
ls "dist/$NAME/_internal/girepository-1.0" 2>/dev/null | grep -iE "^gtk|^gdk|^gsk|^graphene|^pango|^cairo" | head -8
# the frozen app pins Gtk 4.0: fail here, by name, if it didn't get bundled
ls "dist/$NAME/_internal/girepository-1.0/Gtk-4.0.typelib" >/dev/null 2>&1 \
  || { echo "Gtk-4.0.typelib missing from the bundle" >&2; exit 1; }
python packaging/windows/collect_dlls.py "dist/$NAME" $SEEDS
echo "[$(date +%T)] dlls collected"

# GTK4 on Windows aborts at startup when the compiled GSettings schema for
# org.gnome.desktop.interface is missing (laptop crash 2026-12-24): ship it
# in the bundle; win_main points GSETTINGS_SCHEMA_DIR at it.
echo "[$(date +%T)] stage: schemas"
mkdir -p "dist/$NAME/_internal/glib-2.0/schemas"
cp packaging/windows/schemas/*.xml "dist/$NAME/_internal/glib-2.0/schemas/"
glib-compile-schemas "dist/$NAME/_internal/glib-2.0/schemas"
ls "dist/$NAME/_internal/glib-2.0/schemas"
echo "[$(date +%T)] schemas compiled"

# health check inside the frozen bundle: gi + Gtk 4 + cairo must import
echo "--- bundle layout ---"
ls "dist/$NAME" | head -5
ls "dist/$NAME/_internal" 2>/dev/null | head -5
ls "dist/$NAME/_internal/girepository-1.0" 2>/dev/null | head -3
echo "--- selftest ---"
# inner cap: a frozen-bundle hang must not eat the whole 15-min step
# timeout — die at 3 min with the logs printed so far
timeout 180 env MON_GI_DEBUG=1 "dist/$NAME/basalt-monitor.exe" --selftest
echo "[$(date +%T)] selftest done"

# GUI smoke: the selftest never launches the app or a window — the class of
# bug that hides there (schema abort, CSS arity) dies here instead of on a
# user's laptop.  Real Application + window + 1 s + clean quit.
echo "--- smoke (gui) ---"
timeout 120 env MON_GI_DEBUG=1 "dist/$NAME/basalt-monitor.exe" --smoke
echo "[$(date +%T)] smoke done"

python - "$NAME" <<'PY'
import shutil, sys
name = sys.argv[1]
shutil.make_archive(f"dist/{name}", "zip", "dist", name)
print(f"zip: dist/{name}.zip")
PY
