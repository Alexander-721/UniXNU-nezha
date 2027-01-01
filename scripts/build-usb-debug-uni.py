#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""YouNiXNU [usb_debug].archive_script wrapper invoking nezha's audited build-qcom-usb-debug.py."""
import argparse, subprocess, sys
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", required=True)
    p.add_argument("--compile-record", default="")
    p.add_argument("--output", required=True)
    p.add_argument("--glue", default="")
    args = p.parse_args()
    root = Path.cwd().resolve()
    script = root / "scripts" / "build-qcom-usb-debug.py"
    cmd = [
        sys.executable, str(script),
        "--component", args.src,
        "--soc", "soc/Sm8850.h",
        "--profile", "darwin25-xnu12377-unixnu",
    ]
    subprocess.run(cmd, cwd=str(root), check=True)

if __name__ == "__main__":
    main()
