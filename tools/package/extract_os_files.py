#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Extract only the stock iOS 27 (24A446) OS files needed by pack_gpuaddon.py from raw OS.dmg.

Works on both Linux (requires `pip install libfsapfs-python`) and macOS (`hdiutil attach`).
Only reads the owner's local decrypted OS.dmg (e.g. 043-69531-664.dmg) and writes the minimal
directory tree expected by `pack_gpuaddon.py --os-root <out-dir>`.
"""
import argparse
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_DIRS = [
    "System/Library/CoreServices/SpringBoard.app",
    "System/Library/PrivateFrameworks/MobileInstallation.framework/XPCServices/com.apple.MobileInstallationHelperService.xpc",
]

REQUIRED_FILES = [
    "usr/libexec/installd",
    "usr/sbin/bluetoothd",
    "System/Library/PrivateFrameworks/ApplePushService.framework/apsd",
    "System/Library/xpc/launchd.plist",
    "System/Library/xpc/launchd.plist.sig",
]

OPTIONAL_FILES = [
    "System/Library/Frameworks/VideoToolbox.framework/default.metallib",
]


def find_apfs_offset(dmg_path: Path) -> int:
    with dmg_path.open("rb") as f:
        head = f.read(65536)
    if len(head) >= 36 and head[32:36] == b"NXSB":
        return 0
    for bs in (4096, 512):
        if len(head) >= bs + 92 and head[bs:bs + 8] == b"EFI PART":
            part_lba, num_parts, entry_sz = struct.unpack_from("<QII", head, bs + 72)
            base = part_lba * bs
            for i in range(min(num_parts, 32)):
                off = base + i * entry_sz
                if off + 48 > len(head):
                    break
                first_lba, _ = struct.unpack_from("<QQ", head, off + 32)
                if first_lba:
                    return first_lba * bs
    return 0


class _SliceFile:
    def __init__(self, path: Path, offset: int):
        self._f = path.open("rb")
        self._off = offset
        self._f.seek(0, os.SEEK_END)
        self._size = self._f.tell() - offset
        self._f.seek(offset)

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        if whence == os.SEEK_SET:
            target = self._off + offset
        elif whence == os.SEEK_CUR:
            target = self._f.tell() + offset
        elif whence == os.SEEK_END:
            target = self._off + self._size + offset
        else:
            raise ValueError(f"Unsupported whence: {whence}")
        self._f.seek(target)
        return self._f.tell() - self._off

    def read(self, size: int = -1) -> bytes:
        return self._f.read(size)

    def get_offset(self) -> int:
        return self._f.tell() - self._off

    def get_size(self) -> int:
        return self._size

    def close(self) -> None:
        self._f.close()


def _copy_entry_pyfsapfs(entry, dst: Path) -> int:
    if getattr(entry, 'symbolic_link_target', None):
        return 0
    mode = getattr(entry, 'file_mode', 0) or 0
    is_dir = ((mode & 0o170000) == 0o040000) or (entry.number_of_sub_file_entries > 0)
    if is_dir:
        dst.mkdir(parents=True, exist_ok=True)
        count = 0
        for sub in entry.sub_file_entries:
            count += _copy_entry_pyfsapfs(sub, dst / sub.name)
        return count
    dst.parent.mkdir(parents=True, exist_ok=True)
    size = entry.size
    entry.seek_offset(0, os.SEEK_SET)
    with dst.open("wb") as out:
        rem = size
        while rem > 0:
            chunk = entry.read_buffer(min(rem, 4 * 1024 * 1024))
            if not chunk:
                break
            out.write(chunk)
            rem -= len(chunk)
    return 1


def extract_via_pyfsapfs(dmg_path: Path, out_dir: Path) -> int:
    try:
        import pyfsapfs  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "pyfsapfs not installed. Install with: pip install libfsapfs-python"
        ) from exc

    apfs_off = find_apfs_offset(dmg_path)
    sf = _SliceFile(dmg_path, apfs_off)
    container = pyfsapfs.container()
    container.open_file_object(sf)
    try:
        if container.number_of_volumes < 1:
            raise SystemExit(f"No APFS volumes found in {dmg_path}")
        vol = container.get_volume(0)
        print(f"[OS-EXTRACT] Opened APFS volume '{vol.name}' at offset {apfs_off:#x}")
        copied = 0
        for rel in REQUIRED_DIRS + REQUIRED_FILES:
            entry = vol.get_file_entry_by_path("/" + rel)
            if entry is None:
                raise SystemExit(f"Required path missing in OS.dmg: /{rel}")
            copied += _copy_entry_pyfsapfs(entry, out_dir / rel)
        for rel in OPTIONAL_FILES:
            entry = vol.get_file_entry_by_path("/" + rel)
            if entry is not None:
                copied += _copy_entry_pyfsapfs(entry, out_dir / rel)
        return copied
    finally:
        container.close()
        sf.close()


def extract_via_hdiutil(dmg_path: Path, out_dir: Path) -> int:
    mnt = Path(tempfile.mkdtemp(prefix="nezha-os-mnt-"))
    try:
        subprocess.run(
            ["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", str(mnt), str(dmg_path)],
            check=True,
        )
        copied = 0
        for rel in REQUIRED_DIRS:
            src = mnt / rel
            if not src.is_dir():
                raise SystemExit(f"Required directory missing in OS.dmg: /{rel}")
            dst = out_dir / rel
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst, symlinks=False)
            copied += sum(1 for p in dst.rglob("*") if p.is_file())
        for rel in REQUIRED_FILES:
            src = mnt / rel
            if not src.is_file():
                raise SystemExit(f"Required file missing in OS.dmg: /{rel}")
            dst = out_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1
        for rel in OPTIONAL_FILES:
            src = mnt / rel
            if src.is_file():
                dst = out_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                copied += 1
        return copied
    finally:
        subprocess.run(["hdiutil", "detach", str(mnt)], check=False)
        shutil.rmtree(mnt, ignore_errors=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--os-dmg", type=Path, required=True, help="Decrypted iOS 27 OS.dmg (e.g. 043-69531-664.dmg)")
    p.add_argument("--out-dir", type=Path, required=True, help="Output --os-root directory")
    args = p.parse_args()

    if not args.os_dmg.is_file():
        raise SystemExit(f"OS.dmg not found: {args.os_dmg}")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if platform.system() == "Darwin":
        try:
            import pyfsapfs  # noqa: F401
            n = extract_via_pyfsapfs(args.os_dmg, args.out_dir)
        except ImportError:
            n = extract_via_hdiutil(args.os_dmg, args.out_dir)
    else:
        n = extract_via_pyfsapfs(args.os_dmg, args.out_dir)
    print(f"[OS-EXTRACT] Extracted {n} stock files into {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
