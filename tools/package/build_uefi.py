#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Build Xiaomi 17 Ultra (nezha) UEFI FD (SILICIUM_UEFI.fd) and NezhaBootShim.bin
from pure open-source uefi/{nezhaPkg,DarwinBootPkg,UniXNUPkg} + Mu-Silicium.

Requires Linux with:
  - gcc-aarch64-linux-gnu, nasm, iasl, uuid-dev, build-essential, python3
  - Project-Silicium/Mu-Silicium checkout with Mu_Basecore/Common submodules initialized
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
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
        [
            cc, "-static", "-no-pie", "-nostdlib",
            f"-I{UEFI_SRC / 'nezhaPkg' / 'Include'}",
            "-Wl,-Ttext=0x0", "-Wl,--build-id=none",
            "-o", str(elf), str(shim_s),
        ],
        check=True,
    )
    subprocess.run([objcopy, "-O", "binary", str(elf), str(out_bin)], check=True)
    raw = out_bin.read_bytes()
    if len(raw) > 4096:
        raise ValueError(f"NezhaBootShim.bin ({len(raw)} B) exceeds 4096 B page")
    out_bin.write_bytes(raw.ljust(4096, b"\x00"))
    print(f"[UEFI] Built NezhaBootShim.bin: 4096 B sha={sha256_file(out_bin)[:12]}")
    return out_bin


def build_edk2(silicium_root: Path, out_fd: Path, target: str = "DEBUG", toolchain: str = "CLANGPDB") -> Path:
    basecore = silicium_root / "Mu_Basecore"
    basetools = basecore / "BaseTools"
    if not (basetools / "Conf" / "tools_def.template").is_file():
        raise FileNotFoundError(
            f"Mu_Basecore submodule not initialized under {silicium_root}. "
            f"Run: git -C {silicium_root} submodule update --init --recursive"
        )
    jobs = str(os.cpu_count() or 8)
    if not (basetools / "Source" / "C" / "bin" / "GenFv").is_file():
        print(f"[UEFI] Building EDK2 BaseTools C utilities (-j{jobs})...")
        subprocess.run(["make", "-C", str(basetools / "Source" / "C"), f"-j{jobs}"], check=True)

    with tempfile.TemporaryDirectory(prefix="nezha-uefi-ws-") as ws_tmp:
        ws = Path(ws_tmp)
        stage_uefi = ws / "uefi"
        shutil.copytree(UEFI_SRC, stage_uefi)
        pinned_cfg = stage_uefi / "nezhaPkg" / "Drivers" / "NezhaPinnedBootDxe" / "PinnedConfig.h"
        pinned_example = stage_uefi / "nezhaPkg" / "Drivers" / "NezhaPinnedBootDxe" / "PinnedConfig.h.example"
        if not pinned_cfg.is_file() and pinned_example.is_file():
            shutil.copyfile(pinned_example, pinned_cfg)

        conf = ws / "Conf"
        conf.mkdir(parents=True, exist_ok=True)
        for name in ("build_rule", "target", "tools_def"):
            shutil.copyfile(basetools / "Conf" / f"{name}.template", conf / f"{name}.txt")

        pkg_dirs = [
            stage_uefi,
            silicium_root,
            silicium_root / "Silicon" / "Qualcomm",
            silicium_root / "Silicon" / "Silicium",
            silicium_root / "Common" / "Mu",
            silicium_root / "Common" / "Mu_OEM_Sample",
            basecore,
        ]
        env = dict(os.environ)
        env["WORKSPACE"] = str(ws)
        env["CONF_PATH"] = str(conf)
        env["EDK_TOOLS_PATH"] = str(basetools)
        env["PACKAGES_PATH"] = ":".join(str(p) for p in pkg_dirs if p.is_dir())
        env["PATH"] = f"{basetools / 'BinWrappers' / 'PosixLike'}:{basetools / 'Source' / 'C' / 'bin'}:{env.get('PATH', '')}"
        env["PYTHONPATH"] = f"{basetools / 'Source' / 'Python'}:{env.get('PYTHONPATH', '')}"
        env["PYTHON_COMMAND"] = sys.executable
        env["GCC_AARCH64_PREFIX"] = env.get("GCC_AARCH64_PREFIX", "aarch64-linux-gnu-")
        env["GCC5_AARCH64_PREFIX"] = env["GCC_AARCH64_PREFIX"]
        if toolchain == "CLANGPDB" and shutil.which("clang"):
            env.setdefault("CLANG_BIN", str(Path(shutil.which("clang")).parent) + "/")

        cmd = [
            str(basetools / "BinWrappers" / "PosixLike" / "build"),
            "-a", "AARCH64",
            "-t", toolchain,
            "-b", target,
            "-n", jobs,
            "-p", "nezhaPkg/nezha.dsc",
        ]
        print(f"[UEFI] Compiling nezhaPkg + DarwinBootPkg + UniXNUPkg ({target}/{toolchain}, -n {jobs})...")
        subprocess.run(cmd, cwd=str(ws), env=env, check=True)

        cands = list((ws / "Build").rglob("*.fd"))
        if not cands:
            raise FileNotFoundError(f"No .fd image produced under {ws / 'Build'}")
        built_fd = next((c for c in cands if c.name == "SILICIUM_UEFI.fd"), cands[0])
        out_fd.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(built_fd, out_fd)
    print(f"[UEFI] Built {out_fd.name}: {out_fd.stat().st_size:,} B sha={sha256_file(out_fd)[:12]}")
    return out_fd


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--silicium-root", type=Path, help="Path to Project-Silicium/Mu-Silicium checkout")
    p.add_argument("--out-dir", type=Path, required=True, help="Output directory for NezhaBootShim.bin and SILICIUM_UEFI.fd")
    p.add_argument("--shim-only", action="store_true", help="Only assemble NezhaBootShim.bin")
    p.add_argument("--target", default="DEBUG", choices=("RELEASE", "DEBUG"))
    default_tc = "CLANGPDB" if (shutil.which("clang") and shutil.which("lld-link")) else "GCC"
    p.add_argument("--toolchain", default=default_tc)
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    build_bootshim(args.out_dir / "NezhaBootShim.bin")
    if not args.shim_only:
        if not args.silicium_root:
            raise SystemExit("--silicium-root is required unless --shim-only is set")
        build_edk2(args.silicium_root.resolve(), args.out_dir / "SILICIUM_UEFI.fd", args.target, args.toolchain)


if __name__ == "__main__":
    main()
