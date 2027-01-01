#!/usr/bin/env python3
"""Linux standalone root policy (.vroot + VROOTB01 header bundle) generator for iOS 27.0.1 / 24A446 (iPhone14,4).

Requirements: Python 3.10+, openssl CLI (Linux or macOS).
Generates YOUR OWN RSA-3072 owner keypair and signs YOUR OWN OS + SystemOS raw APFS images extracted from
iPhone14,4_27.0.1_24A446_Restore.ipsw. Never uses or ships anyone else's private key or Apple images.
"""
import argparse
import hashlib
import json
import struct
import subprocess
import uuid
from pathlib import Path

import manifest

DEFAULT_OS_UUID = "28E4CF35-9C12-417E-B8FF-906618C6FD22"
DEFAULT_SYSTEMOS_UUID = "FFADDA0D-7102-4121-8AB8-48818B912D06"


def gen_rsa3072(priv: Path, pub: Path):
    priv.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072",
                    "-pkeyopt", "rsa_keygen_pubexp:65537", "-out", str(priv)], check=True)
    subprocess.run(["openssl", "rsa", "-in", str(priv), "-pubout", "-out", str(pub)], check=True)
    print(f"Generated owner RSA-3072 keypair:\n  private (KEEP SECRET): {priv}\n  public  (for kernel):  {pub}")


def build_vrootb01_bundle(headers: list[bytes], out_path: Path):
    """Pack 544-byte signed VROOT01 headers (160B header + 384B RSA-3072 sig) into VROOTB01 boot bundle."""
    for h in headers:
        assert len(h) == 544 and h[:8] == b"VROOT01\0", f"Invalid VROOT01 header ({len(h)} B)"
    cursor = 32 + 16 * len(headers)
    table = bytearray()
    for h in headers:
        table += struct.pack("<QQ", cursor, len(h))
        cursor += len(h)
    bundle = struct.pack("<8sQQQ", b"VROOTB01", 1, len(headers), cursor) + bytes(table) + b"".join(headers)
    out_path.write_bytes(bundle)
    return hashlib.sha256(bundle).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gen-key", action="store_true", help="Generate a fresh RSA-3072 owner keypair at --private-key / --public-key")
    p.add_argument("--private-key", type=Path, required=True)
    p.add_argument("--public-key", type=Path, required=True)
    p.add_argument("--os-image", type=Path, help="Raw APFS OS image extracted from iPhone14,4 24A446 IPSW")
    p.add_argument("--systemos-image", type=Path, help="Raw APFS Cryptex1,SystemOS image extracted from iPhone14,4 24A446 IPSW")
    p.add_argument("--os-uuid", default=DEFAULT_OS_UUID)
    p.add_argument("--systemos-uuid", default=DEFAULT_SYSTEMOS_UUID)
    p.add_argument("--generation", type=int, default=1)
    p.add_argument("--out-dir", type=Path, default=Path("./vroot-out"))
    args = p.parse_args()

    if args.gen_key:
        gen_rsa3072(args.private_key, args.public_key)
        if not args.os_image and not args.systemos_image:
            return

    if not args.os_image or not args.systemos_image:
        p.error("Provide both --os-image and --systemos-image (or use --gen-key alone first)")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    headers = []
    summary = {"build": "24A446", "device": "iPhone14,4", "policies": {}}
    for name, img_path, vol_uuid in [
        ("OS", args.os_image, args.os_uuid),
        ("SystemOS", args.systemos_image, args.systemos_uuid),
    ]:
        sub = args.out_dir / name
        with img_path.open("rb") as stream:
            rec = manifest.make(
                stream, img_path.stat().st_size,
                args.private_key, args.public_key,
                uuid.UUID(vol_uuid), args.generation, sub,
            )
        mbytes = (sub / "manifest.bin").read_bytes()
        # Full manifest goes on userdata as <name>.vroot; 544-byte signed header goes into boot FAT32 kernel.macho.vroot
        (args.out_dir / f"{name}.vroot").write_bytes(mbytes)
        headers.append(mbytes[:544])
        summary["policies"][name] = rec
        print(f"Signed {name}: image_sha256={rec['image_sha256'][:12]} blocks={rec['block_count']} -> {args.out_dir / (name + '.vroot')}")

    bundle_path = args.out_dir / "kernel.macho.vroot"
    bsha = build_vrootb01_bundle(headers, bundle_path)
    summary["kernel_macho_vroot_sha256"] = bsha
    summary["kernel_macho_vroot_bytes"] = bundle_path.stat().st_size
    (args.out_dir / "vroot-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Built VROOTB01 boot bundle: {bundle_path} ({bundle_path.stat().st_size} B, sha256={bsha})")
    print(f"Compile kernel with: CONFIG_XNU_SOURCE_STORAGE_OWNER_PUBLIC_KEY=\"{args.public_key.resolve()}\"")


if __name__ == "__main__":
    main()
