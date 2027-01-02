#!/usr/bin/env python3
"""Fix nezha.fdf to include the FDF fragment that exists in Mu-Silicium.

Mu-Silicium provides SiliciumPkg/Rules.fdf.inc; older nezha.fdf references
SiliciumPkg/Common.fdf.inc, which does not exist and aborts the EDK2 build.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit(f'usage: {sys.argv[0]} path/to/nezha.fdf')
path = Path(sys.argv[1])
text = path.read_text()
old = '!include SiliciumPkg/Common.fdf.inc'
new = '!include SiliciumPkg/Rules.fdf.inc'
if old in text:
    path.write_text(text.replace(old, new))
    print('nezha.fdf: SiliciumPkg/Common.fdf.inc -> SiliciumPkg/Rules.fdf.inc')
elif new in text:
    print('nezha.fdf: already uses SiliciumPkg/Rules.fdf.inc')
else:
    print('nezha.fdf: no SiliciumPkg FDF include found; leaving unchanged')
