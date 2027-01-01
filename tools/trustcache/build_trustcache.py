#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Standalone TrustCache v2 generator & multi-trustcache merger for iOS 27 (24A446) userland addons.

Zero Apple binaries or hardcoded proprietary hashes included.

Usage:
  1) Scan a userland addon directory -> extract 20-byte Mach-O CDHashes & build a standalone TCv2 module:
     python3 tools/trustcache/build_trustcache.py scan --dir /path/to/userland --out-dir ./tc-out

  2) Append scanned CDHashes (JSON or TXT) into your own multi-module kernel.macho.trustcache (default: last slot):
     python3 tools/trustcache/build_trustcache.py append --base /path/to/kernel.macho.trustcache \
         --cdhashes ./tc-out/cdhashes.json --out ./kernel.macho.trustcache.new

  3) Pack multiple raw TCv2 modules (IPSW Static/System TrustCaches + userland_module.tc2) into kernel.macho.trustcache:
     python3 tools/trustcache/build_trustcache.py pack --modules StaticTC.raw SystemTC.raw ./tc-out/userland_module.tc2 \
         --out ./kernel.macho.trustcache
"""
import argparse
import hashlib
import json
import struct
import uuid
from pathlib import Path

MH_MAGIC_64 = 0xFEEDFACF
LC_CODE_SIGNATURE = 0x1D
CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
CSMAGIC_CODEDIRECTORY = 0xFADE0C02


def extract_macho_cdhash20(raw: bytes) -> bytes:
    """Extract the 20-byte SHA-256 CDHash directly from a 64-bit Mach-O LC_CODE_SIGNATURE."""
    magic, _, _, _, ncmds, _, _, _ = struct.unpack_from("<IIIIIIII", raw, 0)
    if magic != MH_MAGIC_64:
        raise ValueError(f"Unsupported Mach-O magic 0x{magic:08x} (expected 64-bit thin arm64/arm64e)")
    off = 32
    sig_off = sig_sz = 0
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", raw, off)
        if cmd == LC_CODE_SIGNATURE:
            sig_off, sig_sz = struct.unpack_from("<II", raw, off + 8)
            break
        off += cmdsize
    if not sig_off or not sig_sz:
        raise ValueError("Mach-O missing LC_CODE_SIGNATURE")
    blob = raw[sig_off:sig_off + sig_sz]
    sb_magic, _, count = struct.unpack_from(">III", blob, 0)
    if sb_magic != CSMAGIC_EMBEDDED_SIGNATURE:
        raise ValueError(f"Unexpected SuperBlob magic 0x{sb_magic:08x}")
    cd_sha256 = None
    for i in range(count):
        _, boff = struct.unpack_from(">II", blob, 12 + i * 8)
        cmagic, clen = struct.unpack_from(">II", blob, boff)
        if cmagic == CSMAGIC_CODEDIRECTORY:
            cd_bytes = blob[boff:boff + clen]
            hash_type = cd_bytes[37]
            if hash_type == 2:  # CS_HASHTYPE_SHA256
                cd_sha256 = hashlib.sha256(cd_bytes).digest()[:20]
                break
            if cd_sha256 is None:
                cd_sha256 = hashlib.sha256(cd_bytes).digest()[:20]
    if cd_sha256 is None:
        raise ValueError("No CodeDirectory found in LC_CODE_SIGNATURE")
    return cd_sha256


def build_tcv2_module(cdhashes_hex: list[str], namespace_label: str = "org.unixnu.nezha.ios27.userland") -> bytes:
    """Build a single DarwinBoot-valid TrustCache v2 module (strictly ascending 20-byte hashes)."""
    uniq = sorted({bytes.fromhex(h) for h in cdhashes_hex})
    for h in uniq:
        assert len(h) == 20
    ident = uuid.uuid5(uuid.NAMESPACE_URL, namespace_label + ":" + "".join(h.hex() for h in uniq))
    mod = struct.pack("<I16sI", 2, ident.bytes, len(uniq)) + b"".join(h + bytes([2, 0, 0, 0]) for h in uniq)
    assert len(mod) == 24 + 24 * len(uniq)
    return mod


def validate_multi_trustcache(data: bytes) -> int:
    count, = struct.unpack_from("<I", data, 0)
    assert 0 < count <= 128
    for idx in range(count):
        start = struct.unpack_from("<I", data, 4 + 4 * idx)[0]
        end = struct.unpack_from("<I", data, 8 + 4 * idx)[0] if idx + 1 < count else len(data)
        assert start >= 4 + 4 * count and (start & 3) == 0 and end <= len(data) and end - start >= 24
        ver, = struct.unpack_from("<I", data, start)
        assert ver == 2
        nent, = struct.unpack_from("<I", data, start + 20)
        assert end - start == 24 + nent * 24
        for i in range(nent):
            at = start + 24 + i * 24
            assert 1 <= data[at + 20] <= 4
            if i:
                assert data[at - 24:at - 4] < data[at:at + 20]
    return count


def pack_multi_trustcache(modules: list[bytes]) -> bytes:
    count = len(modules)
    cur = 4 * (count + 1)
    offs = []
    for m in modules:
        offs.append(cur)
        cur += len(m)
    out = struct.pack(f"<I{count}I", count, *offs) + b"".join(modules)
    validate_multi_trustcache(out)
    return out


def load_cdhashes(path: Path) -> list[str]:
    text = path.read_text("utf-8").strip()
    if text.startswith("{"):
        j = json.loads(text)
        return [item["cdhash20"] for item in j["binaries"]]
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tok = line.split()[0]
        assert len(tok) == 40
        bytes.fromhex(tok)
        out.append(tok.lower())
    return out


def cmd_scan(args):
    root = args.dir.resolve()
    items = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        raw = p.read_bytes()
        if len(raw) >= 32 and raw[:4] == b"\xcf\xfa\xed\xfe":
            cd20 = extract_macho_cdhash20(raw).hex()
            items.append({
                "path": p.relative_to(root).as_posix(),
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "cdhash20": cd20,
            })
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "cdhashes.json").write_text(json.dumps({"count": len(items), "binaries": items}, indent=2) + "\n")
    (args.out_dir / "cdhashes.txt").write_text(
        "\n".join(f"{it['cdhash20']}  {it['path']}" for it in items) + "\n"
    )
    mod = build_tcv2_module([it["cdhash20"] for it in items])
    mod_path = args.out_dir / "userland_module.tc2"
    mod_path.write_bytes(mod)
    print(f"Scanned {len(items)} Mach-O binaries -> {mod_path} ({len(mod)} B, sha256={hashlib.sha256(mod).hexdigest()[:12]})")


def cmd_append(args):
    data = args.base.read_bytes()
    count = validate_multi_trustcache(data)
    offs = (*struct.unpack_from(f"<{count}I", data, 4), len(data))
    modules = [data[l:r] for l, r in zip(offs, offs[1:])]
    idx = args.slot if args.slot >= 0 else count - 1
    tc = modules[idx]
    ver, uuid_b, nent = struct.unpack_from("<I16sI", tc, 0)
    assert ver == 2
    entries = {tc[24 + i * 24: 24 + i * 24 + 20]: tc[24 + i * 24: 24 + (i + 1) * 24] for i in range(nent)}
    for hex_hash in load_cdhashes(args.cdhashes):
        h20 = bytes.fromhex(hex_hash)
        if h20 not in entries:
            entries[h20] = h20 + bytes([2, 0, 0, 0])
    modules[idx] = struct.pack("<I16sI", 2, uuid_b, len(entries)) + b"".join(entries[k] for k in sorted(entries))
    out = pack_multi_trustcache(modules)
    args.out.write_bytes(out)
    print(f"Updated TC[{idx}]: {nent} -> {len(entries)} entries ({len(out)} B, sha256={hashlib.sha256(out).hexdigest()[:12]})")


def cmd_pack(args):
    mods = [Path(m).read_bytes() for m in args.modules]
    out = pack_multi_trustcache(mods)
    args.out.write_bytes(out)
    print(f"Packed {len(mods)} TCv2 modules -> {args.out} ({len(out)} B, sha256={hashlib.sha256(out).hexdigest()[:12]})")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("scan", help="Scan a userland directory for Mach-O binaries and emit a standalone TCv2 module")
    s1.add_argument("--dir", type=Path, required=True)
    s1.add_argument("--out-dir", type=Path, required=True)
    s1.set_defaults(func=cmd_scan)

    s2 = sub.add_parser("append", help="Append CDHashes (JSON or TXT) into an existing multi-module kernel.macho.trustcache")
    s2.add_argument("--base", type=Path, required=True)
    s2.add_argument("--cdhashes", type=Path, required=True)
    s2.add_argument("--slot", type=int, default=-1, help="Module slot index (default: last slot, e.g. TC[5])")
    s2.add_argument("--out", type=Path, required=True)
    s2.set_defaults(func=cmd_append)

    s3 = sub.add_parser("pack", help="Pack raw TCv2 modules into a multi-module kernel.macho.trustcache")
    s3.add_argument("--modules", nargs="+", required=True)
    s3.add_argument("--out", type=Path, required=True)
    s3.set_defaults(func=cmd_pack)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
