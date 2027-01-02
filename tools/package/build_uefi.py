#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Build Xiaomi 17 Ultra (nezha) UEFI FD (SILICIUM_UEFI.fd) and NezhaBootShim.bin
from pure open-source uefi/nezhaPkg + uefi/DarwinBootPkg + Mu-Silicium.

Requires Linux x86_64/arm64 with:
  - gcc-aarch64-linux-gnu, nasm, iasl, uuid-dev, build-essential, python3
  - Project-Silicium/Mu-Silicium checkout (commit 1c24b4b9 or compatible) with submodules initialized
"""
import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UEFI_SRC = REPO_ROOT / "uefi"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_bootshim(out_bin: Path, cc: str = "aarch64-linux-gnu-gcc", objcopy: str = "aarch64-linux-gnu-objcopy") -> Path:
    shim_s = UEFI_SRC / "nezhaPkg" / "BootShim" / "NezhaBootShim.S"
    if not shim_s.is_file():
        raise FileNotFoundError(f"Missing {shim_s}")
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    elf = out_bin.with_suffix(".elf")
    subprocess.run(
        [cc, "-static", "-no-pie", "-nostdlib", f"-I{UEFI_SRC / 'nezhaPkg' / 'Include'}", "-Wl,-Ttext=0x0", "-Wl,--build-id=none", "-o", str(elf), str(shim_s)],
        check=True,
    )
    subprocess.run([objcopy, "-O", "binary", str(elf), str(out_bin)], check=True)
    raw = out_bin.read_bytes()
    if len(raw) > 4096:
        raise ValueError(f"NezhaBootShim.bin ({len(raw)} B) exceeds 4096 B page")
    out_bin.write_bytes(raw.ljust(4096, b"\x00"))
    print(f"[UEFI] Built NezhaBootShim.bin: 4096 B sha={sha256_file(out_bin)[:12]}")
    return out_bin


def stage_packages(silicium_root: Path) -> None:
    nezha_dst = silicium_root / "Platforms" / "Xiaomi" / "nezhaPkg"
    darwin_dst = silicium_root / "DarwinBootPkg"
    nezha_dst.parent.mkdir(parents=True, exist_ok=True)
    if nezha_dst.exists() or nezha_dst.is_symlink():
        if nezha_dst.is_symlink() or nezha_dst.is_file():
            nezha_dst.unlink()
        else:
            shutil.rmtree(nezha_dst)
    shutil.copytree(UEFI_SRC / "nezhaPkg", nezha_dst)

    # Provide non-pinned default PinnedConfig.h if user did not supply a device-specific one
    pinned_cfg = nezha_dst / "Drivers" / "NezhaPinnedBootDxe" / "PinnedConfig.h"
    pinned_example = nezha_dst / "Drivers" / "NezhaPinnedBootDxe" / "PinnedConfig.h.example"
    if not pinned_cfg.is_file() and pinned_example.is_file():
        shutil.copyfile(pinned_example, pinned_cfg)

    if darwin_dst.exists() or darwin_dst.is_symlink():
        if darwin_dst.is_symlink() or darwin_dst.is_file():
            darwin_dst.unlink()
        else:
            shutil.rmtree(darwin_dst)
    shutil.copytree(UEFI_SRC / "DarwinBootPkg", darwin_dst)
    print(f"[UEFI] Staged nezhaPkg & DarwinBootPkg into {silicium_root}")


def build_edk2(silicium_root: Path, out_fd: Path, target: str = "RELEASE", toolchain: str = "GCC5") -> Path:
    stage_packages(silicium_root)
    basecore = silicium_root / "Mu_Basecore"
    if not (basecore / "edksetup.sh").is_file():
        raise FileNotFoundError(
            f"Mu_Basecore submodule not initialized under {silicium_root}. "
            f"Run: git -C {silicium_root} submodule update --init --recursive"
        )
    pkg_path = ":".join([
        str(silicium_root),
        str(silicium_root / "Platforms" / "Xiaomi"),
        str(silicium_root / "Silicon" / "Qualcomm"),
        str(silicium_root / "Silicon" / "Silicium"),
        str(silicium_root / "Common" / "Mu"),
        str(silicium_root / "Common" / "Mu_OEM_Sample"),
        str(basecore),
    ])
    env = dict(os.environ)
    env["WORKSPACE"] = str(silicium_root)
    env["PACKAGES_PATH"] = pkg_path
    env["EDK_TOOLS_PATH"] = str(basecore / "BaseTools")
    env["GCC5_AARCH64_PREFIX"] = env.get("GCC5_AARCH64_PREFIX", "aarch64-linux-gnu-")
    jobs = str(os.cpu_count() or 8)
    cmd = (
        f"set -e; "
        f"make -C '{basecore}/BaseTools' -j{jobs} >/dev/null; "
        f"source '{basecore}/edksetup.sh' >/dev/null; "
        f"build -a AARCH64 -t {toolchain} -b {target} -n {jobs} "
        f"-p Platforms/Xiaomi/nezhaPkg/nezha.dsc"
    )
    print(f"[UEFI] Compiling nezhaPkg + DarwinBootPkg ({target}/{toolchain}, -n {jobs})...")
    subprocess.run(["bash", "-lc", cmd], cwd=str(silicium_root), env=env, check=True)
    built_fd = silicium_root / "Build" / "nezha" / f"{target}_{toolchain}" / "FV" / "SILICIUM_UEFI.fd"
    if not built_fd.is_file():
        cands = list((silicium_root / "Build").rglob("SILICIUM_UEFI.fd"))
        if not cands:
            raise FileNotFoundError(f"SILICIUM_UEFI.fd not found under {silicium_root / 'Build'}")
        built_fd = cands[0]
    out_fd.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(built_fd, out_fd)
    print(f"[UEFI] Built SILICIUM_UEFI.fd: {out_fd.stat().st_size:,} B sha={sha256_file(out_fd)[:12]}")
    return out_fd


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--silicium-root", type=Path, help="Path to Project-Silicium/Mu-Silicium checkout")
    p.add_argument("--out-dir", type=Path, required=True, help="Output directory for NezhaBootShim.bin and SILICIUM_UEFI.fd")
    p.add_argument("--shim-only", action="store_true", help="Only assemble NezhaBootShim.bin")
    p.add_argument("--target", default="RELEASE", choices=("RELEASE", "DEBUG"))
    p.add_argument("--toolchain", default="GCC5")
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    build_bootshim(args.out_dir / "NezhaBootShim.bin")
    if not args.shim_only:
        if not args.silicium_root:
            raise SystemExit("--silicium-root is required unless --shim-only is set")
        build_edk2(args.silicium_root.resolve(), args.out_dir / "SILICIUM_UEFI.fd", args.target, args.toolchain)


if __name__ == "__main__":
    main()
