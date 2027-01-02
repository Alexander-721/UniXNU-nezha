#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""End-to-end L4b/L5 image packager for Xiaomi 17 Ultra (nezha) on YouNiXNU (iOS 27.0.1 / 24A446)."""
import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
REPO_ROOT = PKG_DIR.parents[1]


def run_step(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--board-config", type=Path, default=REPO_ROOT / "BoardConfig.toml")
    p.add_argument("--extra-boot-args", action="append", default=[])
    p.add_argument("--raw-kernel", type=Path, required=True)
    p.add_argument("--adt", type=Path, help="Pre-finalized bootable kernel.macho.adt")
    p.add_argument("--base-adt", type=Path, help="Normalized ADT from `m dtb` (auto-finalized via pack_adt.py)")
    p.add_argument("--root-extents", type=Path, help="`pinfile extents root.img --json` (used with --base-adt)")
    p.add_argument("--data-extents", type=Path, help="`pinfile extents data.img --json` (used with --base-adt)")
    p.add_argument("--data-volume-uuid", help="APFS Data volume UUID (used with --base-adt)")
    p.add_argument("--unique-chip-id", help="16-hex-char (8 nonzero bytes) unique-chip-id bound to existing Data volume")
    p.add_argument("--chosen-json", type=Path, action="append", default=[], help="Extra /chosen hex JSON (used with --base-adt)")
    p.add_argument("--donor-kernelcache", type=Path, required=True)
    p.add_argument("--vroot", type=Path, required=True)
    p.add_argument("--scratch-data", type=Path, required=True)
    p.add_argument("--ipsw-trustcaches", type=Path, nargs="+", required=True)
    p.add_argument("--gpu-fw-dir", type=Path)
    p.add_argument("--audio-fw-dir", type=Path)
    p.add_argument("--iris-fw", type=Path)
    p.add_argument("--section-bin", action="append", default=[])
    p.add_argument("--allow-empty-optional", action="store_true")
    p.add_argument("--base-addon", type=Path)
    p.add_argument("--userland-dir", type=Path)
    p.add_argument("--vendor-firmware-dir", type=Path)
    p.add_argument("--extra-userland", type=Path, action="append", default=[])
    p.add_argument("--os-root", type=Path)
    p.add_argument("--os-dmg", type=Path, help="Decrypted iOS 27 OS.dmg (auto-extracted via extract_os_files.py)")
    p.add_argument("--extract-python", default=sys.executable, help="Python interpreter with pyfsapfs for --os-dmg")
    p.add_argument("--patch-dylib", action="append", default=[])
    p.add_argument("--boot-prefix", type=Path)
    p.add_argument("--shim", type=Path)
    p.add_argument("--uefi-fd", type=Path)
    p.add_argument("--prelink-python", default=sys.executable)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()

    cfg = tomllib.loads(args.board_config.read_text(encoding="utf-8"))
    boot_args_list = list(cfg["board"]["boot_args"])
    for item in args.extra_boot_args:
        for tok in item.split():
            if tok and tok not in boot_args_list:
                boot_args_list.append(tok)
    boot_args = " ".join(boot_args_list)

    if not args.adt and not args.base_adt:
        raise SystemExit("Pass either --adt or --base-adt")
    fw_out = args.out_dir / "kernel"
    addon_out = args.out_dir / "addon"
    img_out = args.out_dir / "image"

    fw_cmd = [
        sys.executable, str(PKG_DIR / "pack_firmware.py"),
        "--raw-kernel", str(args.raw_kernel),
        "--donor-kernelcache", str(args.donor_kernelcache),
        "--kernel-args", boot_args,
        "--prelink-python", args.prelink_python,
        "--out-dir", str(fw_out),
    ]
    if args.gpu_fw_dir:
        fw_cmd += ["--gpu-fw-dir", str(args.gpu_fw_dir)]
    if args.audio_fw_dir:
        fw_cmd += ["--audio-fw-dir", str(args.audio_fw_dir)]
    if args.iris_fw:
        fw_cmd += ["--iris-fw", str(args.iris_fw)]
    for sb in args.section_bin:
        fw_cmd += ["--section-bin", sb]
    if args.allow_empty_optional:
        fw_cmd += ["--allow-empty-optional"]
    run_step(fw_cmd)

    os_root = args.os_root
    if args.os_dmg and not os_root:
        os_root = args.out_dir / "os-root"
        run_step([
            args.extract_python, str(PKG_DIR / "extract_os_files.py"),
            "--os-dmg", str(args.os_dmg),
            "--out-dir", str(os_root),
        ])

    addon_path = addon_out / "kernel.macho.gpuaddon"
    tc_path = addon_out / "kernel.macho.trustcache"
    addon_cmd = [
        sys.executable, str(PKG_DIR / "pack_gpuaddon.py"),
        "--out-addon", str(addon_path),
        "--out-trustcache", str(tc_path),
        "--ipsw-trustcaches", *[str(x) for x in args.ipsw_trustcaches],
    ]
    if args.base_addon:
        addon_cmd += ["--base-addon", str(args.base_addon)]
    if args.userland_dir:
        addon_cmd += ["--userland-dir", str(args.userland_dir)]
    if args.vendor_firmware_dir:
        addon_cmd += ["--vendor-firmware-dir", str(args.vendor_firmware_dir)]
    for ex in args.extra_userland:
        addon_cmd += ["--extra-userland", str(ex)]
    if os_root:
        addon_cmd += ["--os-root", str(os_root)]
    for pd in args.patch_dylib:
        addon_cmd += ["--patch-dylib", pd]
    run_step(addon_cmd)

    final_adt = args.adt
    if args.base_adt and not final_adt:
        final_adt = args.out_dir / "adt" / "kernel.macho.adt"
        adt_cmd = [
            sys.executable, str(PKG_DIR / "pack_adt.py"),
            "--base-adt", str(args.base_adt),
            "--out", str(final_adt),
        ]
        if args.vendor_firmware_dir:
            adt_cmd += ["--vendor-firmware-dir", str(args.vendor_firmware_dir)]
        if args.root_extents:
            adt_cmd += ["--root-extents", str(args.root_extents)]
        if args.data_extents:
            adt_cmd += ["--data-extents", str(args.data_extents)]
        if args.data_volume_uuid:
            adt_cmd += ["--data-volume-uuid", args.data_volume_uuid]
        if args.unique_chip_id:
            adt_cmd += ["--unique-chip-id", args.unique_chip_id]
        for cj in args.chosen_json:
            adt_cmd += ["--chosen-json", str(cj)]
        run_step(adt_cmd)

    boot_cmd = [
        sys.executable, str(PKG_DIR / "pack_bootimg.py"),
        "--board-config", str(args.board_config),
        "--kernel", str(fw_out / "kernel.macho"),
        "--adt", str(final_adt),
        "--hmac-json", str(fw_out / "kernel.macho.crypto-hmac.json"),
        "--gpuaddon", str(addon_path),
        "--trustcache", str(tc_path),
        "--vroot", str(args.vroot),
        "--scratch-data", str(args.scratch_data),
        "--out-dir", str(img_out),
    ]
    for eba in args.extra_boot_args:
        boot_cmd += ["--extra-boot-args", eba]
    if args.boot_prefix:
        boot_cmd += ["--boot-prefix", str(args.boot_prefix)]
    if args.shim and args.uefi_fd:
        boot_cmd += ["--shim", str(args.shim), "--uefi-fd", str(args.uefi_fd)]
    run_step(boot_cmd)

    print(f"\n[DONE] Bootable images ready:\n  {img_out / 'payload.img'}\n  {img_out / 'boot.img'}")


if __name__ == "__main__":
    main()
