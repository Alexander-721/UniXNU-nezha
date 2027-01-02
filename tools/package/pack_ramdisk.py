#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Pack, unpack, or verify DarwinBoot DBRDISK1 sparse ramdisk images (scratch-data.img).

Format (little-endian, matches uefi/DarwinBootPkg/Driver/PackedRamdisk.h):
  Header (32 B): magic "DBRDISK1", u32 version=1, u32 page_size=4096,
                 u64 expanded_bytes, u64 extent_count
  Extent table:  extent_count * (u64 offset, u64 length) — sorted, 4 KiB-aligned
  Payload:       concatenated non-zero pages in extent order

To create a fresh empty APFS Data volume on macOS before packing:
  hdiutil create -size 512m -fs APFS -volname Data -layout NONE -format UDRW data-seed.dmg
  python3 tools/package/pack_ramdisk.py pack --input data-seed.dmg --output scratch-data.img
"""
import argparse
import hashlib
import struct
from pathlib import Path

MAGIC = b"DBRDISK1"
PAGE = 4096


def pack_ramdisk(src: Path, dst: Path) -> dict:
    size = src.stat().st_size
    if size == 0 or (size % PAGE) != 0:
        raise ValueError(f"Input size {size} must be a non-zero multiple of {PAGE}")
    zero_page = bytes(PAGE)
    extents: list[tuple[int, bytearray]] = []
    with src.open("rb") as f:
        offset = 0
        while offset < size:
            page = f.read(PAGE)
            if page != zero_page:
                if extents and extents[-1][0] + len(extents[-1][1]) == offset:
                    extents[-1][1].extend(page)
                else:
                    extents.append((offset, bytearray(page)))
            offset += PAGE

    table = b"".join(struct.pack("<QQ", off, len(buf)) for off, buf in extents)
    hdr = struct.pack("<8sIIQQ", MAGIC, 1, PAGE, size, len(extents))
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("wb") as out:
        out.write(hdr)
        out.write(table)
        for _, buf in extents:
            out.write(buf)

    h = hashlib.sha256(dst.read_bytes()).hexdigest()
    return {
        "expanded_bytes": size,
        "packed_bytes": dst.stat().st_size,
        "extents": len(extents),
        "sha256": h,
    }


def verify_ramdisk(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 32:
        raise ValueError("Truncated DBRDISK1 header")
    magic, ver, page_sz, logical, count = struct.unpack_from("<8sIIQQ", data, 0)
    if magic != MAGIC or ver != 1 or page_sz != PAGE:
        raise ValueError(f"Invalid DBRDISK1 header: magic={magic!r} ver={ver} page={page_sz}")
    if logical == 0 or (logical % PAGE) != 0 or count > 65536:
        raise ValueError(f"Invalid logical size {logical} or count {count}")
    cursor = 32 + count * 16
    end = 0
    for i in range(count):
        off, length = struct.unpack_from("<QQ", data, 32 + i * 16)
        if not length or ((off | length) & (PAGE - 1)) or off < end or off + length > logical:
            raise ValueError(f"Invalid extent[{i}]: off={off} len={length}")
        end = off + length
        cursor += length
    if cursor != len(data):
        raise ValueError(f"Trailing or missing bytes: expected {cursor}, got {len(data)}")
    return {
        "valid": True,
        "expanded_bytes": logical,
        "packed_bytes": len(data),
        "extents": count,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def unpack_ramdisk(src: Path, dst: Path) -> dict:
    info = verify_ramdisk(src)
    data = src.read_bytes()
    count = info["extents"]
    cursor = 32 + count * 16
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("wb") as out:
        out.truncate(info["expanded_bytes"])
        for i in range(count):
            off, length = struct.unpack_from("<QQ", data, 32 + i * 16)
            out.seek(off)
            out.write(data[cursor:cursor + length])
            cursor += length
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("pack", "unpack"):
        sp = sub.add_parser(name)
        sp.add_argument("--input", type=Path, required=True)
        sp.add_argument("--output", type=Path, required=True)
    vp = sub.add_parser("verify")
    vp.add_argument("--input", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "pack":
        print(pack_ramdisk(args.input, args.output))
    elif args.cmd == "unpack":
        print(unpack_ramdisk(args.input, args.output))
    else:
        print(verify_ramdisk(args.input))


if __name__ == "__main__":
    main()
