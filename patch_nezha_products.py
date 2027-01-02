#!/usr/bin/env python3
"""Add the source-storage archive to the nezha kernel archive order.

The current device defconfig force-loads build/sheng-source-storage/
libShengSourceStorage.a, but products.toml does not list its builder.  Insert
the step immediately after component:ShengUfs, which supplies the headers it
compiles against.  Idempotent.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit(f'usage: {sys.argv[0]} path/to/products.toml')
path = Path(sys.argv[1])
text = path.read_text()
if '"build-sheng-source-storage.py"' in text:
    print('source-storage archive step already present')
    raise SystemExit(0)
anchor = '    "component:ShengUfs",\n'
if anchor not in text:
    raise SystemExit('component:ShengUfs archive anchor not found')
path.write_text(text.replace(anchor, anchor + '    "build-sheng-source-storage.py",\n', 1))
print('added build-sheng-source-storage.py after component:ShengUfs')
