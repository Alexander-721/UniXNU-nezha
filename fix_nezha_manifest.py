#!/usr/bin/env python3
"""Make the upstream nezha-kernel.xml fetchable by repo.

Four upstream component pins are PR-head commits whose objects are only
advertised through GitHub's refs/pull/<n>/head.  A plain `repo sync` fetches
the default branch and cannot update to the unadvertised SHA.  Point those
projects at the corresponding pull refs, which contain the exact same commits.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit(f'usage: {sys.argv[0]} path/to/nezha-kernel.xml')
path = Path(sys.argv[1])
text = path.read_text()
replacements = {
    '4bd3230f48121e47a0badb4ea2d1674715ba2197': 'refs/pull/2/head',  # ArmCpu
    'f4dfce679d429aef5487d8c88880ecd2f6573fd4': 'refs/pull/1/head',  # VirtioMmioBlock
    '1811b6d1a398ce0cab4e6143b610610f6ea59067': 'refs/pull/4/head',  # ArmSmmu4K
    'ed368a8d4451f8670228f9025f1b45479509c789': 'refs/pull/1/head',  # VerifiedRoot
}
changed = []
for sha, ref in replacements.items():
    needle = f'revision="{sha}"'
    if needle in text:
        text = text.replace(needle, f'revision="{ref}"')
        changed.append(f'{sha[:8]} -> {ref}')
if changed:
    path.write_text(text)
    print('using PR refs for unreachable component pins: ' + ', '.join(changed))
else:
    print('no PR-head pins needed rewriting')
