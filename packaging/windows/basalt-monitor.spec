# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — Windows onedir build.  Run from the repo root:
python -m PyInstaller packaging/windows/basalt-monitor.spec

console=True for now: the frozen bundle is still proving itself in CI;
flipping it to False is the one-line polish once --selftest is green.
"""

block_cipher = None

a = Analysis(
    ["packaging/windows/win_main.py"],
    pathex=["."],
    binaries=[],
    datas=[
        ("C:/msys64/ucrt64/lib/girepository-1.0", "girepository-1.0"),
    ],
    hiddenimports=[
        "cairo",
        "gi",
        "gi.repository",
        "gi.repository.Gdk",
        "gi.repository.Gio",
        "gi.repository.GLib",
        "gi.repository.Gtk",
        "gi.repository.Pango",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["packaging/windows/rthook_gi.py"],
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
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="basalt-monitor",
)
