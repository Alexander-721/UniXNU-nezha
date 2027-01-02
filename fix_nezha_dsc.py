#!/usr/bin/env python3
"""Drop the nezha.dsc PCD that Mu-Silicium's SiliciumPkg.dec no longer declares.

Mu-Silicium's SiliciumPkg.dec has PcdFrameBufferWidth/Height/ColorDepth but not
PcdFrameBufferDelay; EDK2 rejects the stale DSC line with error F001.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit(f'usage: {sys.argv[0]} path/to/nezha.dsc')
path = Path(sys.argv[1])
lines = path.read_text().splitlines(keepends=True)
kept = [line for line in lines if 'gSiliciumPkgTokenSpaceGuid.PcdFrameBufferDelay' not in line]
if len(kept) != len(lines):
    path.write_text(''.join(kept))
    print('nezha.dsc: removed undeclared PcdFrameBufferDelay line')
else:
    print('nezha.dsc: PcdFrameBufferDelay not present')
