#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Pack Xiaomi 17 Ultra Android sensor calibration/registry files and device properties
into the 8 MiB __DATA_CONST,__nezsensor ustar archive read by NezhaSensorBundle.c.
"""
import argparse
import hashlib
import io
import tarfile
from pathlib import Path, PurePosixPath

CAPACITY = 8 * 1024 * 1024
MAX_ENTRIES = 512

DEFAULT_PROPS = {
    "ro.board.platform": "canoe",
    "ro.product.device": "nezha",
    "ro.soc.model": "SM8850",
    "persist.vendor.sensors.enable.property": "",
    "persist.vendor.sensors.enable.property1": "",
}


class NativeTarInfo(tarfile.TarInfo):
    def create_ustar_header(self, info, encoding, errors):
        if len(info["name"].encode(encoding, errors)) >= 100:
            parts = info["name"].split("/")
            for i in range(1, len(parts)):
                prefix, name = "/".join(parts[:i]), "/".join(parts[i:])
                if len(prefix.encode(encoding, errors)) < 155 and len(name.encode(encoding, errors)) < 100:
                    info["prefix"], info["name"] = prefix, name
                    break
            else:
                raise ValueError(f"Sensor path exceeds native ustar field limits: {info['name']}")
        return super().create_ustar_header(info, encoding, errors)


def parse_props_file(path: Path | None) -> dict[str, str]:
    props = dict(DEFAULT_PROPS)
    if path and path.is_file():
        for line in path.read_text(encoding="utf-8", errors="strict").splitlines():
            line = line.strip()
            if not line or "=" not in line:
                continue
            if line.startswith("PROPERTY "):
                line = line[9:]
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()
    return props


def build_sensor_section(sensors_dir: Path, props_file: Path | None = None) -> bytes:
    files: dict[str, bytes] = {}
    for root_rel in ("mnt/vendor/persist/sensors", "odm/etc/sensors", "vendor/etc/sensors"):
        base = sensors_dir / root_rel
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(sensors_dir).as_posix()
            # Skip transient runtime/debug logs if present
            if rel.endswith((".log", ".txt")) and "/registry/" not in rel:
                continue
            files[rel] = p.read_bytes()

    props = parse_props_file(props_file or (sensors_dir / "android-props.txt"))
    for k, v in props.items():
        files[f"properties/{k}"] = v.encode("utf-8") + b"\x00"

    required = (
        "vendor/etc/sensors/sns_reg_config",
        "mnt/vendor/persist/sensors/registry/parsed_file_list.csv",
    )
    missing = [r for r in required if r not in files]
    if missing:
        raise ValueError(f"Sensors directory missing required files: {missing}")
    if not any(k.startswith("mnt/vendor/persist/sensors/registry/registry/sm8850_tcs3760_als.json") for k in files):
        raise ValueError("Missing TCS3760 ALS registry files under mnt/vendor/persist/sensors/registry/registry/")

    dirs: set[str] = set()
    for name in files:
        if len(name) >= 256:
            raise ValueError(f"Sensor path exceeds 255 B: {name}")
        for parent in PurePosixPath(name).parents:
            if str(parent) != ".":
                dirs.add(str(parent))

    if len(files) + len(dirs) > MAX_ENTRIES:
        raise ValueError(
            f"Sensor bundle entry count {len(files) + len(dirs)} exceeds MAX_ENTRIES={MAX_ENTRIES} "
            f"({len(files)} files, {len(dirs)} dirs)"
        )

    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:", format=tarfile.USTAR_FORMAT) as tar:
        for d in sorted(dirs):
            info = NativeTarInfo(d + "/")
            info.type = tarfile.DIRTYPE
            info.mode = 0o555
            tar.addfile(info)
        for name, raw in sorted(files.items()):
            info = NativeTarInfo(name)
            info.mode = 0o444
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))

    packed = stream.getvalue()
    if len(packed) > CAPACITY or (len(packed) % 512) != 0:
        raise ValueError(f"Packed sensor ustar ({len(packed)} B) exceeds {CAPACITY} B slot")
    return packed.ljust(CAPACITY, b"\x00")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sensors-dir", type=Path, required=True, help="Directory containing mnt/vendor/persist/sensors, odm/etc/sensors, vendor/etc/sensors")
    p.add_argument("--props-file", type=Path, help="Optional android-props.txt (defaults to <sensors-dir>/android-props.txt)")
    p.add_argument("--out", type=Path, required=True, help="Output 8 MiB __nezsensor.bin path")
    args = p.parse_args()

    blob = build_sensor_section(args.sensors_dir, args.props_file)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(blob)
    print(f"[SENSORS] Wrote {args.out}: {len(blob):,} B, sha256={hashlib.sha256(blob).hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
