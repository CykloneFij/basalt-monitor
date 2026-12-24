# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — Windows onedir build.  Run from the repo root:
python -m PyInstaller packaging/windows/basalt-monitor.spec

build.sh exports MON_ROOT (the repo root) and MSYS_WINPREFIX (the MSYS2
prefix, e.g. D:/a/_temp/msys64/ucrt64) so nothing here is hardcoded:
spec-relative paths would double up, and the runner's MSYS2 root is not
C:/msys64.

console=False since run 7's green selftest (2026-12-23): the frozen
bundle launches windowless.  Flip back to True only if CI evidence
demands it.
"""
import os

ROOT = os.environ.get("MON_ROOT", os.getcwd()).replace("\\", "/")
PREFIX = os.environ.get("MSYS_WINPREFIX", "C:/msys64/ucrt64").replace("\\", "/")
HERE = os.path.join(ROOT, "packaging", "windows")
# build.sh exports the versioned bundle folder name (MON_NAME)
NAME = os.environ.get("MON_NAME", "basalt-monitor")

block_cipher = None

a = Analysis(
    [os.path.join(HERE, "win_main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(PREFIX, "lib", "girepository-1.0"), "girepository-1.0"),
    ],
    hiddenimports=[
        "cairo",
        "gi",
        "gi._gi_cairo",
        "gi.repository",
        "gi.repository.Gdk",
        "gi.repository.Gio",
        "gi.repository.GLib",
        "gi.repository.Gtk",
        "gi.repository.Pango",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[os.path.join(HERE, "rthook_gi.py")],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="basalt-monitor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    # the house icon, reused from the ScrcpyGUI set (user's word)
    icon=os.path.join(HERE, "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name=NAME,
)
