"""Copy the GTK runtime's DLL closure next to the frozen exe.

GTK's DLLs are dlopened at runtime, so PyInstaller never sees them.
This walks `objdump -p` dependency names from seed DLLs in MSYS2's bin
directory, skips Windows system DLLs, and copies the rest into the
output directory.  Usage:  collect_dlls.py OUTDIR seed.dll [seed.dll ...]
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

PREFIX = os.environ.get("MSYS_WINPREFIX", r"C:/msys64/ucrt64")
BIN = os.path.join(PREFIX, "bin")
SYSTEM = re.compile(
    r"^(api-ms-win-|ucrtbase|kernel32|kernelbase|user32|gdi32|shell32|"
    r"advapi32|ws2_32|msvcrt|secur32|ntdll|crypt32|bcrypt|bcryptprimitives|"
    r"ole32|oleaut32|shlwapi|winmm|imm32|version|setupapi|comdlg32|"
    r"winspool|mswsock|ntdsapi|clbcatq)", re.I)


def deps(path: str) -> list[str]:
    out = subprocess.run(["objdump", "-p", path], capture_output=True,
                         text=True, check=True).stdout
    return re.findall(r"DLL Name:\s*(\S+?\.dll)", out, re.I)


def main(argv: list[str]) -> int:
    outdir, seeds = argv[1], argv[2:]
    seen: set[str] = set()
    queue = list(seeds)
    copied = 0
    while queue:
        name = os.path.basename(queue.pop()).lower()
        if name in seen or SYSTEM.match(name):
            continue
        seen.add(name)
        src = os.path.join(BIN, name)
        if not os.path.isfile(src):
            print(f"  - {name} (not in {BIN})")
            continue          # a Windows system DLL: not ours to ship
        shutil.copy2(src, os.path.join(outdir, name))
        copied += 1
        print(f"  + {name}")
        queue.extend(deps(src))
    print(f"collect_dlls: {copied} dlls -> {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
