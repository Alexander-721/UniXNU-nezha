#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Pack Xiaomi 17 Ultra (nezha) firmware sections, inject into raw XNU kernel,
run strict 38-component fileset prelink (no reference kernel required), and seal HMAC.

All inputs are local owner-extracted Xiaomi 17 Ultra firmware files and Apple iOS 27.0.1
(24A446) decompressed kernelcache. Zero proprietary blobs are stored in this repository.
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PRELINK_DIR = REPO_ROOT / "tools" / "prelink"
SEAL_HMAC_PY = Path(__file__).resolve().with_name("seal_hmac.py")

PRELINK_ROOTS = [
    "com.apple.security.AppleImage4",
    "com.apple.driver.AppleMobileFileIntegrity",
    "com.apple.filesystems.apfs",
    "com.apple.iokit.IOStorageFamily",
    "com.apple.AppleFSCompression.AppleFSCompressionTypeZlib",
    "com.apple.security.sandbox",
    "com.apple.iokit.IOMobileGraphicsFamily",
    "com.apple.iokit.IOSurface",
    "com.apple.iokit.IOHIDFamily",
    "com.apple.iokit.IOGPUFamily",
    "com.apple.iokit.IOAudio2Family",
]

SECTION_SPECS = [
    ("__nezgfw", 262144),
    ("__nezaudio", 35651584),
    ("__nezsensor", 8388608),
    ("__nezcam", 131072),
    ("__neziris", 2621440),
    ("__nezaux", 196608),
]

GPU_FW_FILES = (
    "gen80200_gmu.bin",
    "gen80200_sqe.fw",
    "gen80200_zap.mbn",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pack_gpu_section(gpu_fw_dir: Path) -> bytes:
    """Build 256 KiB __DATA_CONST,__nezgfw (PANDFW01 + NGFW001 SHA-256 table)."""
    cap = 262144
    pack = bytearray(cap)
    struct.pack_into("<8sII", pack, 0, b"PANDFW01", len(GPU_FW_FILES), 0)
    struct.pack_into("<8sII", pack, 512, b"NGFW001\0", 1, 0)
    offset = 4096
    for i, name in enumerate(GPU_FW_FILES):
        p = gpu_fw_dir / name
        if not p.is_file():
            raise FileNotFoundError(f"Missing Adreno 840 firmware file: {p}")
        data = p.read_bytes()
        if offset + len(data) > cap:
            raise ValueError(f"GPU firmware exceeds {cap} B slot at {name}")
        struct.pack_into("<48sQQ", pack, 16 + i * 64, name.encode(), offset, len(data))
        pack[544 + i * 32:576 + i * 32] = hashlib.sha256(data).digest()
        pack[offset:offset + len(data)] = data
        offset += (len(data) + 4095) & ~4095
    struct.pack_into("<Q", pack, 528, offset)
    return bytes(pack)


def pack_audio_section(audio_dir: Path) -> bytes:
    """Build 34 MiB __DATA_CONST,__nezaudio (PANDFW01, 4 KiB-aligned entries)."""
    cap = 35651584
    files = sorted(p for p in audio_dir.iterdir() if p.is_file())
    if not files or len(files) > 63:
        raise ValueError(f"Expected 1..63 audio firmware files in {audio_dir}, got {len(files)}")
    pack = bytearray(cap)
    struct.pack_into("<8sII", pack, 0, b"PANDFW01", len(files), 0)
    offset = 4096
    for i, p in enumerate(files):
        name_b = p.name.encode("utf-8")
        if len(name_b) >= 48:
            raise ValueError(f"Audio filename too long (>=48 B): {p.name}")
        data = p.read_bytes()
        if offset + len(data) > cap:
            raise ValueError(f"Audio firmware exceeds {cap} B slot at {p.name}")
        struct.pack_into("<48sQQ", pack, 16 + i * 64, name_b, offset, len(data))
        pack[offset:offset + len(data)] = data
        offset += (len(data) + 4095) & ~4095
    return bytes(pack)


def pack_iris_section(iris_fw_path: Path) -> bytes:
    """Build 2.5 MiB __DATA_CONST,__neziris (NSNZIR40 4 KiB header + vpu33_4v.mbn)."""
    cap = 2621440
    if not iris_fw_path.is_file():
        raise FileNotFoundError(f"Missing Iris VPU firmware file: {iris_fw_path}")
    fw = iris_fw_path.read_bytes()
    if 4096 + len(fw) > cap:
        raise ValueError(f"Iris VPU firmware ({len(fw)} B) exceeds {cap - 4096} B slot")
    pack = bytearray(cap)
    struct.pack_into("<8sIIII32s", pack, 0, b"NSNZIR40", 1, len(fw), 0, 0, hashlib.sha256(fw).digest())
    pack[4096:4096 + len(fw)] = fw
    return bytes(pack)


def inject_sections(raw_kernel: Path, sections_data: dict[str, bytes], out_kernel: Path) -> dict:
    sys.path.insert(0, str(PRELINK_DIR))
    from kc_image import Image

    raw = bytearray(raw_kernel.read_bytes())
    magic, cpu, subtype, kind = struct.unpack_from("<4I", raw)
    if (magic, cpu, subtype & 0xFFFFFF, kind) != (0xFEEDFACF, 0x100000C, 2, 2):
        raise ValueError("Expected standalone arm64e MH_EXECUTE native kernel before prelink")
    img = Image(bytes(raw))
    report = {"native_input_sha256": sha256_bytes(bytes(raw)), "sections": {}}

    for sec_name, cap in SECTION_SPECS:
        payload = sections_data.get(sec_name)
        if payload is None:
            continue
        if len(payload) != cap:
            raise ValueError(f"Section {sec_name} size {len(payload)} != expected {cap}")
        slots = [s for s in img.sections if s["segment"] == "__DATA_CONST" and s["name"] == sec_name]
        if len(slots) != 1 or slots[0]["size"] != cap or (slots[0]["va"] % 4096) != 0:
            raise ValueError(f"Kernel missing or mismatched __DATA_CONST,{sec_name} slot: {slots}")
        off = img.offset(slots[0]["va"], cap)
        if raw[off:off + cap] != bytes(cap):
            raise ValueError(f"Kernel section __DATA_CONST,{sec_name} is not zero-initialized")
        raw[off:off + cap] = payload
        report["sections"][sec_name] = {
            "va": hex(slots[0]["va"]),
            "offset": hex(off),
            "bytes": cap,
            "sha256": sha256_bytes(payload),
        }
        print(f"[FW] Injected __DATA_CONST,{sec_name}: {cap:,} B @ {hex(off)} sha={report['sections'][sec_name]['sha256'][:12]}")

    out_kernel.parent.mkdir(parents=True, exist_ok=True)
    out_kernel.write_bytes(bytes(raw))
    report["output_sha256"] = sha256_bytes(bytes(raw))
    return report


def seal_hmac(kernel_path: Path, kernel_args: str) -> Path:
    env = dict(os.environ, UNIXNU_XNU_ARCH="arm64e", UNIXNU_IOS_VERSION="27.0")
    subprocess.run(
        [sys.executable, str(SEAL_HMAC_PY), str(kernel_path), "--kernel-args", kernel_args],
        env=env,
        check=True,
    )
    hmac_json = kernel_path.with_name(kernel_path.name + ".crypto-hmac.json")
    if not hmac_json.is_file():
        raise FileNotFoundError(f"Expected HMAC receipt at {hmac_json}")
    return hmac_json


def run_strict_prelink(kernel_with_fw: Path, donor_kc: Path, out_kernel: Path, prelink_python: str) -> dict:
    out_kernel.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        prelink_python,
        str(PRELINK_DIR / "emit_prelink.py"),
        "--compact-fileset",
        "--kernel", str(kernel_with_fw),
        "--prelinked", str(donor_kc),
        "--early-security-init", "com.apple.driver.AppleMobileFileIntegrity=0xfffffff008e98cac",
        "--slide=-0x1000000",
        "--output", str(out_kernel),
    ]
    for root in PRELINK_ROOTS:
        cmd.extend(["--root", root])
    log_path = out_kernel.parent / "prelink.log"
    print(f"[PRELINK] Running strict 38-component prelink (no reference kernel) -> {out_kernel}")
    with log_path.open("w", encoding="utf-8") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        print(log_path.read_text(encoding="utf-8", errors="replace")[-4000:], file=sys.stderr)
        raise SystemExit(f"Strict prelink failed (rc={rc}); see {log_path}")
    meta = json.loads(out_kernel.with_suffix(".json").read_text(encoding="utf-8"))
    if meta.get("missing") or meta.get("stubbed") or not meta.get("mapping_complete") or not meta.get("candidate_written"):
        raise SystemExit(f"Prelink incomplete: missing={meta.get('missing')} stubbed={meta.get('stubbed')}")
    if len(meta.get("closure", [])) != 38:
        raise SystemExit(f"Expected 38 prelink closure entries, got {len(meta.get('closure', []))}")
    print(f"[PRELINK] PASS: closure={len(meta['closure'])}, bytes={out_kernel.stat().st_size:,}, sha={sha256_file(out_kernel)[:12]}")
    return meta


def parse_section_overrides(items: list[str]) -> dict[str, Path]:
    out = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Expected --section-bin NAME=PATH, got: {item}")
        k, v = item.split("=", 1)
        out[k.strip()] = Path(v.strip())
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw-kernel", type=Path, required=True, help="Unstripped raw native kernel from `m kernel --usb-debug`")
    p.add_argument("--donor-kernelcache", type=Path, required=True, help="Decompressed iPhone14,4 24A446 kernelcache")
    p.add_argument("--out-dir", type=Path, required=True, help="Output directory for kernel.macho + kernel.macho.crypto-hmac.json")
    p.add_argument("--gpu-fw-dir", type=Path, help="Directory with gen80200_gmu.bin, gen80200_sqe.fw, gen80200_zap.mbn")
    p.add_argument("--audio-fw-dir", type=Path, help="Directory with ADSP/AudioReach files to pack into __nezaudio (PANDFW01)")
    p.add_argument("--iris-fw", type=Path, help="Path to Iris VPU4 firmware (vpu33_4v.mbn) to pack into __neziris (NSNZIR40)")
    p.add_argument("--section-bin", action="append", default=[], help="Pre-packed section override NAME=PATH (e.g. __nezsensor=/path/to/__nezsensor.bin)")
    p.add_argument("--allow-empty-optional", action="store_true", help="Allow omitting optional sections (leave zeroed) for minimal bring-up")
    p.add_argument("--kernel-args", default="", help="Final boot_args string for static_if/HMAC sealing")
    p.add_argument("--prelink-python", default=sys.executable, help="Python interpreter for XnuPrelink (needs capstone)")
    args = p.parse_args()

    overrides = parse_section_overrides(args.section_bin)
    sections_data: dict[str, bytes] = {}

    if "__nezgfw" in overrides:
        sections_data["__nezgfw"] = overrides["__nezgfw"].read_bytes()
    elif args.gpu_fw_dir:
        sections_data["__nezgfw"] = pack_gpu_section(args.gpu_fw_dir)

    if "__nezaudio" in overrides:
        sections_data["__nezaudio"] = overrides["__nezaudio"].read_bytes()
    elif args.audio_fw_dir:
        sections_data["__nezaudio"] = pack_audio_section(args.audio_fw_dir)

    if "__neziris" in overrides:
        sections_data["__neziris"] = overrides["__neziris"].read_bytes()
    elif args.iris_fw:
        sections_data["__neziris"] = pack_iris_section(args.iris_fw)

    for opt_name in ("__nezsensor", "__nezcam", "__nezaux"):
        if opt_name in overrides:
            sections_data[opt_name] = overrides[opt_name].read_bytes()

    missing = [name for name, _ in SECTION_SPECS if name not in sections_data]
    if missing and not args.allow_empty_optional:
        raise SystemExit(
            f"Missing firmware sections: {missing}. Provide raw firmware flags / --section-bin NAME=PATH, "
            f"or pass --allow-empty-optional for minimal bring-up."
        )
    if missing:
        print(f"[FW] Proceeding with empty optional slots: {missing}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    with_fw = args.out_dir / "kernel-with-firmware.macho"
    fw_report = inject_sections(args.raw_kernel, sections_data, with_fw)
    (args.out_dir / "firmware-inject.json").write_text(json.dumps(fw_report, indent=2) + "\n", encoding="utf-8")

    # Pre-prelink HMAC seal patches static_if sites in place before fileset emission
    seal_hmac(with_fw, args.kernel_args)

    strict_kernel = args.out_dir / "kernel.macho"
    prelink_meta = run_strict_prelink(with_fw, args.donor_kernelcache, strict_kernel, args.prelink_python)
    hmac_json = seal_hmac(strict_kernel, args.kernel_args)

    summary = {
        "kernel_macho": str(strict_kernel),
        "kernel_sha256": sha256_file(strict_kernel),
        "kernel_bytes": strict_kernel.stat().st_size,
        "hmac_json": str(hmac_json),
        "closure_count": len(prelink_meta["closure"]),
        "injected_sections": sorted(sections_data.keys()),
        "empty_optional_sections": missing,
    }
    (args.out_dir / "pack-firmware-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
