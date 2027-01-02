#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Extract required non-redistributable firmware and hardware tables from a rooted
Xiaomi 17 Ultra (nezha / SM8850) running stock HyperOS (Android) via read-only ADB.

Produces a clean vendor-inputs/ directory consumed directly by:
  - tools/package/pack_baseband.py
  - tools/package/pack_camera.py
  - tools/package/pack_sensors.py
  - tools/package/pack_firmware.py
  - tools/package/pack_adt.py
  - tools/package/pack_gpuaddon.py
  - tools/package/build_image.py
"""
import argparse
import io
import subprocess
import tarfile
from pathlib import Path


def adb_base(adb: str, serial: str | None, port: str | None) -> list[str]:
    cmd = [adb]
    if port:
        cmd += ["-P", port]
    if serial:
        cmd += ["-s", serial]
    return cmd


def adb_exec(base: list[str], sh_cmd: str) -> bytes:
    r = subprocess.run(base + ["exec-out", f"su -c '{sh_cmd}'"], capture_output=True)
    if r.returncode != 0 and not r.stdout:
        raise RuntimeError(f"ADB command failed ({r.returncode}): {sh_cmd}\n{r.stderr.decode(errors='replace')}")
    return r.stdout


def pull_tar(base: list[str], label: str, sh_cmd: str, dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    raw = adb_exec(base, sh_cmd)
    if not raw:
        raise RuntimeError(f"Empty tar stream for {label}")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as tf:
        members = tf.getmembers()
        tf.extractall(dest, filter="data")
    print(f"[EXTRACT] {label:16s} -> {dest} ({len(raw):,} B, {len(members)} entries)")
    return len(members)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adb", default="adb", help="Path to adb binary")
    p.add_argument("--serial", help="ADB device serial (-s)")
    p.add_argument("--port", help="ADB server port (-P)")
    p.add_argument("--out-dir", type=Path, required=True, help="Output vendor-inputs directory")
    p.add_argument("--skip-baseband", action="store_true", help="Skip modem firmware and EFS extraction")
    args = p.parse_args()

    base = adb_base(args.adb, args.serial, args.port)
    state = subprocess.run(base + ["get-state"], capture_output=True, text=True)
    if state.stdout.strip() != "device":
        raise SystemExit(f"Target Android device not online: {state.stdout.strip()} {state.stderr.strip()}")

    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)

    # 1. Adreno 840 GPU firmware
    pull_tar(base, "gpu (vendor)", "tar -cf - -C /vendor/firmware gen80200_gmu.bin gen80200_sqe.fw", out / "gpu")
    pull_tar(base, "gpu (odm)", "tar -cf - -C /odm/firmware gen80200_zap.mbn", out / "gpu")

    # 2. Iris VPU4 video codec firmware
    pull_tar(base, "iris vpu4", "tar -cf - -C /odm/firmware vpu40_2v.mbn", out / "iris")

    # 3. Audio ADSP, ACDB, and TAS25xx calibration
    pull_tar(
        base, "audio adsp",
        "tar -cf - -C /vendor/firmware_mnt/image $(cd /vendor/firmware_mnt/image && ls adsp.mdt adsp.b* adsp_dtb.mdt adsp_dtb.b*)",
        out / "audio" / "adsp",
    )
    pull_tar(base, "audio acdb", "tar -cf - -C /odm/etc/acdbdata/Mi Mi_acdb_cal.acdb", out / "audio" / "acdb")
    pull_tar(base, "audio tas", "tar -cf - -C /odm/firmware tismartpa_driver_tuning.bin", out / "audio" / "tas")
    pull_tar(
        base, "audio cal",
        "tar -cf - -C /mnt/vendor/persist/audio ti_calr.bin calib_re calib_re_r amb_temp amb_temp_r",
        out / "audio" / "cal",
    )

    # 4. Wi-Fi 7 (WCN7860 Peach) and Bluetooth (QCA) firmware
    pull_tar(base, "wifi tmel", "tar -cf - -C /vendor/firmware_mnt/image tmel_peach_20.elf", out / "wifi-bt" / "wcn7860")
    pull_tar(
        base, "wifi peach",
        "tar -cf - -C /vendor/firmware_mnt/image/peach "
        "$(cd /vendor/firmware_mnt/image/peach && ls amss20.bin aux_ucode20.elf bd_p1.elf phy_ucode20.elf qdss_trace_config_v2.cfg regdb_xiaomi.bin)",
        out / "wifi-bt" / "wcn7860" / "peach",
    )
    pull_tar(base, "bt tmel", "tar -cf - -C /vendor/firmware_mnt/image tmel_peach_20.elf", out / "wifi-bt" / "qca")
    pull_tar(
        base, "bt qca",
        "tar -cf - -C /vendor/bt_firmware/image "
        "$(cd /vendor/bt_firmware/image && ls gngbtfw20.mbn gngbtnv20.bin gngbtnv20.b* gngperifw20.mbn gngperinv20.bin gngperinv20.b*)",
        out / "wifi-bt" / "qca",
    )

    # 5. Sensors calibration, registry, and Android identity properties
    pull_tar(
        base, "sensors",
        "tar -cf - -C / mnt/vendor/persist/sensors odm/etc/sensors vendor/etc/sensors 2>/dev/null",
        out / "sensors",
    )
    props = adb_exec(
        base,
        "for k in ro.board.platform ro.product.device ro.soc.model "
        "persist.vendor.sensors.enable.property persist.vendor.sensors.enable.property1; do "
        "printf \"%s=%s\\n\" \"$k\" \"$(getprop $k)\"; done",
    )
    (out / "sensors" / "android-props.txt").write_bytes(props)
    print(f"[EXTRACT] {'sensors props':16s} -> {out / 'sensors' / 'android-props.txt'}")

    # 6. Camera kernel module and stock sensor modules
    pull_tar(base, "camera.ko", "tar -cf - -C /vendor_dlkm/lib/modules camera.ko", out / "camera")
    pull_tar(
        base, "camera modules",
        "tar -cf - -C /odm/lib64/camera $(cd /odm/lib64/camera && ls com.qti.sensormodule.nezha_*.bin)",
        out / "camera",
    )

    # 7. Cellular baseband firmware and EFS partitions
    if not args.skip_baseband:
        pull_tar(base, "modem image", "tar -cf - -C /vendor/modem_firmware/image .", out / "baseband" / "modem_image")
        pull_tar(
            base, "ipa + jsn",
            "tar -cf - -C /vendor/firmware_mnt/image "
            "$(cd /vendor/firmware_mnt/image && ls adspr.jsn adsps.jsn adspua.jsn cdspr.jsn fw_ipa_gsi_5.5_p.elf ipa_fws.*)",
            out / "baseband" / "firmware_mnt_image",
        )
        efs_dir = out / "baseband" / "efs"
        efs_dir.mkdir(parents=True, exist_ok=True)
        for part in ("fsc", "fsg", "modemst1", "modemst2"):
            raw = adb_exec(base, f"cat /dev/block/by-name/{part}")
            (efs_dir / part).write_bytes(raw)
            print(f"[EXTRACT] {'efs ' + part:16s} -> {efs_dir / part} ({len(raw):,} B)")

    print(f"\n[DONE] Vendor inputs extracted cleanly to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
