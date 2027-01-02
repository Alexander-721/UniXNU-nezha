#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Assemble contiguous 168 MiB FAT32 payload.img and Android bootimg v4 boot.img for Xiaomi 17 Ultra (nezha)."""
import argparse
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PAGE = 4096
FD_SIZE = 0x800000
HDR_V4 = 1584
KERNEL_WINDOW = 0x10000000


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_boot_args(board_config: Path, extra_args: list[str]) -> str:
    cfg = tomllib.loads(board_config.read_text(encoding="utf-8"))
    args_list = list(cfg["board"]["boot_args"])
    for item in extra_args:
        for tok in item.split():
            if tok and tok not in args_list:
                args_list.append(tok)
    joined = " ".join(args_list)
    if len(joined.encode("utf-8")) >= 1024:
        raise ValueError(f"boot_args ({len(joined.encode())} B) must be < 1024 B")
    return joined


def render_unixnu_toml(args_str: str, timeout: int = 0, title: str = "iOS 27 (nezha)") -> str:
    return f"""version = 1
[boot]
timeout = {timeout}
default = "env27"
[ui]
title = "UniXNU"
[kits]
autoload = false

[[entry]]
id = "env27"
title = "{title}"
type = "xnu"
path = "Payloads/kernel.macho"
initrd = "Payloads/scratch-data.img"
args = "{args_str}"

[[entry]]
id = "android"
title = "Reboot to Android"
type = "action"
action = "reset"

[[entry]]
id = "off"
title = "Power off"
type = "action"
action = "shutdown"
"""


def build_boot_prefix(shim_path: Path, fd_path: Path, payload_bytes: int) -> bytes:
    shim = bytearray(shim_path.read_bytes())
    if len(shim) > PAGE:
        raise ValueError(f"NezhaBootShim.bin ({len(shim)} B) exceeds 4096 B")
    shim = shim.ljust(PAGE, b"\x00")
    fd = fd_path.read_bytes()
    if len(fd) != FD_SIZE:
        raise ValueError(f"SILICIUM_UEFI.fd must be {FD_SIZE} B, got {len(fd)} B")
    if shim[0x40:0x48] != b"NZSHIM01":
        raise ValueError("NezhaBootShim missing NZSHIM01 parameter block at 0x40")
    kernel_size = PAGE + FD_SIZE + payload_bytes
    struct.pack_into("<Q", shim, 16, kernel_size)
    struct.pack_into("<QQQ", shim, 0x48, PAGE, PAGE + FD_SIZE, payload_bytes)
    if kernel_size > KERNEL_WINDOW:
        raise ValueError(f"Kernel image {kernel_size} B exceeds 256 MiB window")
    hdr = bytearray(PAGE)
    struct.pack_into("<8sIIII", hdr, 0, b"ANDROID!", kernel_size, 0, 0, HDR_V4)
    struct.pack_into("<I", hdr, 40, 4)
    return bytes(hdr) + bytes(shim) + fd


def patch_prefix_payload_size(prefix: bytes, payload_bytes: int) -> bytes:
    if len(prefix) != PAGE + PAGE + FD_SIZE:
        raise ValueError(f"Expected 8,396,800 B boot-prefix, got {len(prefix)} B")
    if prefix[:8] != b"ANDROID!" or prefix[PAGE + 0x40:PAGE + 0x48] != b"NZSHIM01":
        raise ValueError("Invalid boot-prefix header or NZSHIM01 signature")
    buf = bytearray(prefix)
    kernel_size = PAGE + FD_SIZE + payload_bytes
    struct.pack_into("<I", buf, 8, kernel_size)
    struct.pack_into("<Q", buf, PAGE + 16, kernel_size)
    struct.pack_into("<Q", buf, PAGE + 0x58, payload_bytes)
    return bytes(buf)


def build_contiguous_fat32(stage_files: dict[str, Path], payload_path: Path, payload_mib: int = 168) -> dict:
    payload_bytes = payload_mib * 1024 * 1024
    if payload_path.exists():
        payload_path.unlink()
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    with payload_path.open("xb") as f:
        f.truncate(payload_bytes)
    subprocess.run(["mkfs.vfat", "-F", "32", "-n", "UNIXNU", str(payload_path)], check=True)
    subprocess.run(["mmd", "-i", str(payload_path), "::/EFI", "::/EFI/UniXNU", "::/EFI/UniXNU/Payloads"], check=True)

    hdr = payload_path.read_bytes()[:512]
    cluster_bytes = int.from_bytes(hdr[11:13], "little") * hdr[13]
    geometry, members = {}, {}
    with tempfile.TemporaryDirectory(prefix="nezha-fat-rb-") as rb_tmp:
        rb_dir = Path(rb_tmp)
        for rel, src in stage_files.items():
            if not src.is_file():
                raise FileNotFoundError(f"Missing payload file {rel}: {src}")
            dst = rb_dir / rel.replace("/", "__")
            subprocess.run(["mcopy", "-i", str(payload_path), str(src), "::/" + rel], check=True)
            subprocess.run(["mcopy", "-i", str(payload_path), "::/" + rel, str(dst)], check=True)
            if dst.read_bytes() != src.read_bytes():
                raise RuntimeError(f"FAT32 readback mismatch on {rel}")
            alloc = subprocess.check_output(["mshowfat", "-i", str(payload_path), "::/" + rel], text=True)
            runs = re.findall(r"<(\d+)(?:-(\d+))?>", alloc)
            if len(runs) != 1:
                raise RuntimeError(f"File {rel} is not contiguous in FAT32: {runs}")
            first = int(runs[0][0])
            last = int(runs[0][1] or runs[0][0])
            expected_clusters = max(1, math.ceil(src.stat().st_size / cluster_bytes))
            if last - first + 1 != expected_clusters:
                raise RuntimeError(f"Cluster count mismatch on {rel}: {last - first + 1} != {expected_clusters}")
            members[rel] = sha256_file(src)
            geometry[rel] = {"first_cluster": first, "last_cluster": last, "continuous": True, "bytes": src.stat().st_size}
    return {
        "payload_bytes": payload_bytes,
        "payload_sha256": sha256_file(payload_path),
        "cluster_bytes": cluster_bytes,
        "all_continuous": True,
        "members": members,
        "geometry": geometry,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--board-config", type=Path, default=REPO_ROOT / "BoardConfig.toml")
    p.add_argument("--extra-boot-args", action="append", default=[])
    p.add_argument("--menu-timeout", type=int, default=0)
    p.add_argument("--payload-mib", type=int, default=168)
    p.add_argument("--kernel", type=Path, required=True)
    p.add_argument("--adt", type=Path, required=True)
    p.add_argument("--hmac-json", type=Path, required=True)
    p.add_argument("--gpuaddon", type=Path, required=True)
    p.add_argument("--trustcache", type=Path, required=True)
    p.add_argument("--vroot", type=Path, required=True)
    p.add_argument("--scratch-data", type=Path, required=True)
    p.add_argument("--boot-prefix", type=Path)
    p.add_argument("--shim", type=Path)
    p.add_argument("--uefi-fd", type=Path)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    boot_args = load_boot_args(args.board_config, args.extra_boot_args)
    toml_path = args.out_dir / "unixnu.toml"
    toml_path.write_text(render_unixnu_toml(boot_args, timeout=args.menu_timeout), encoding="utf-8")

    stage_files = {
        "EFI/UniXNU/unixnu.toml": toml_path,
        "EFI/UniXNU/Payloads/kernel.macho": args.kernel,
        "EFI/UniXNU/Payloads/kernel.macho.adt": args.adt,
        "EFI/UniXNU/Payloads/kernel.macho.crypto-hmac.json": args.hmac_json,
        "EFI/UniXNU/Payloads/kernel.macho.gpuaddon": args.gpuaddon,
        "EFI/UniXNU/Payloads/kernel.macho.trustcache": args.trustcache,
        "EFI/UniXNU/Payloads/kernel.macho.vroot": args.vroot,
        "EFI/UniXNU/Payloads/scratch-data.img": args.scratch_data,
    }
    payload_path = args.out_dir / "payload.img"
    fat_info = build_contiguous_fat32(stage_files, payload_path, payload_mib=args.payload_mib)

    if args.boot_prefix:
        prefix = patch_prefix_payload_size(args.boot_prefix.read_bytes(), fat_info["payload_bytes"])
    elif args.shim and args.uefi_fd:
        prefix = build_boot_prefix(args.shim, args.uefi_fd, fat_info["payload_bytes"])
    else:
        raise SystemExit("Provide either --boot-prefix OR both --shim and --uefi-fd")

    boot_path = args.out_dir / "boot.img"
    with boot_path.open("wb") as out_f:
        out_f.write(prefix)
        with payload_path.open("rb") as pay_f:
            shutil.copyfileobj(pay_f, out_f, 1 << 20)

    report = {
        "boot_img": str(boot_path),
        "boot_bytes": boot_path.stat().st_size,
        "boot_sha256": sha256_file(boot_path),
        "payload_img": str(payload_path),
        "boot_args_bytes": len(boot_args.encode("utf-8")),
        **fat_info,
    }
    (args.out_dir / "bootimg-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
