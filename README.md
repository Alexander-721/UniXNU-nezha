<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

<p align="center">
  English | <a href="README.zh-CN.md">简体中文</a>
</p>

# YouNiXNU Device Tree — Xiaomi 17 Ultra (`nezha`)

Device tree, platform layer, UEFI firmware, kernel/userspace drivers, and host packaging toolchain for running **iOS 27.0.1 (`24A446`, arm64e, 4 KiB pages)** on the **Xiaomi 17 Ultra** (`nezha`, Qualcomm Snapdragon 8 Elite Gen 5 / **SM8850**, Adreno 840) using [YouNiXNU](https://github.com/YouNiXNU/docs).

Target: `uni_nezha-ios27-reference` (`arm64e`, 4 KiB pages).

> **Scope**: This is a source-only hardware port. Apple OS/SystemOS/KernelCache images and Xiaomi 17 Ultra vendor firmware (`proprietary-files.txt`) are supplied locally by the device owner. Apple ID and App Store account authentication services are out of scope.

## Hardware Support

| Subsystem | Status | Notes |
| --- | --- | --- |
| UEFI & Dual-Boot | Working | EDK2 `uefi/nezhaPkg` + `uefi/DarwinBootPkg` (13 GiB RAM window, 5 MiB baseband region) with `NezhaPinnedBootDxe` and non-destructive pinned-file dual-boot alongside Android HyperOS |
| CPU & Power Management | Working | All 8 SM8850 cores, native arm64e PAC, PSCI 1.1 core & OSI cluster retention (`0x01000054`), 6+2 WALT governor, 18-level DVFS |
| Memory & Storage | Working | 13 GiB RAM map, isolated SMMU banks, read-only verified UFS root, 128 GiB persistent APFS Data pinned file |
| GPU (Adreno 840) | Working | Native Metal V2 (`AIR -> NIR -> IR3 -> Gen8 PM4`), hardware IRQ 332, `HWCG` + 160 MHz idle DCVS, NEON `YCbCr -> RGBA8`, CoreImage stitched DAG support, Safari WebGL 2.0 |
| Display & Touch | Working | SM8850 DPU zero-copy direct scanout (120.2 Hz PLL), brightness & ALS, multi-touch HID, native kernel Consumer Control (`0x0c/0x01`) volume & power keys |
| Video Codec (Iris VPU 4.0) | Working | Hardware H.264/HEVC decode & HEVC encode (`AVD`/`HEVCH8`), system VideoToolbox HEIC encoder (`H264H7.videoencoder`) |
| Camera | Working | Metal Compute ISP; rear `0.6x` JN5 / `1x` OVX10500U / `3.2x` HPE + front `OV50M`, `AK7316`/`SEM1218S` AF, `PMH0101` flash & 10-step torch |
| Wi-Fi 7 (`WCN7860`) | Working | `ath12k` Peach HW2.0, 2.4/5 GHz 160 MHz 802.11be MCS 13 (2882.3 Mbps PHY), dynamic `STA PS`, `NezhaNetHeal` |
| Cellular & Audio | Working | SM8850 QRTR/QMI/IPA dual-SIM VoLTE voice, SMS, and data (when baseband image is provided); AudioReach DSP + TAS amps (speaker, earpiece, microphone PCM) |
| Bluetooth, GNSS & Sensors | Working | WCN7860 GENI UART Bluetooth (3.2 Mbps), QMI LOC GNSS (`NezhaLocation`), `LSM6DSV` CoreMotion, `TCS3760` proximity, `HAP530` haptics, `SC8585` fast charge |
| System Services | Working | Persistent LaunchServices `.csstore` & `IconsCache`, Home Screen widgets, Dynamic Island, `AppSync27`, `SoftwareAES`, `AppleKeyStoreState`, `NezhaMiniAcm` |

## Repository Layout

| Path | Description |
| --- | --- |
| `device.toml`, `BoardConfig.toml`, `products.toml` | YouNiXNU device, board, kernel, DTB/ADT, and `uni_nezha` product definitions |
| `local_manifests/` | `repo` local manifests (`nezha-kernel.xml` for full L1–L4 builds, `nezha.xml` for lightweight L1–L3 checks) |
| `profiles/os/` | iOS 27.0.1 (`24A446`) OS profile, kconfig fragment, and ABI definitions |
| `soc/` | Qualcomm SM8850 (Kaanapali) platform layer (`sm8850.dtsi`, `Sm8850SpmiV8`, `Sm8850Rpmh.c`, SoC configs and tests) |
| `adt/`, `configs/`, `dts/` | Board DTS (`nezha.dts`), ADT generation pipeline (`adt/ios27.toml`), and kernel defconfig (`nezha_ios27_defconfig`) |
| `package/` | Board kernel drivers (Audio, Baseband, Bluetooth, Camera, CPU/Thermal, GNSS, GPU/DPU, Haptics, Input, Iris VPU 4.0, Power, Sensors, Wi-Fi 7, SourceStorage) and LaunchDaemon templates (`package/daemons/`) |
| `components/` | Standalone kernel components (`AppleKeyStoreState`, `PaganiHaptics`, `QcaBluetooth`, `QcomSscSensors`) |
| `drivers/` | Kernel and userspace driver trees (`NativeMetalA840`, `Adreno840`, `AppSync27`, `IrisVideoDecoders`, `NezhaCamera27`, `NezhaCameraLS27`, `NezhaIsland27`, `NezhaNetHeal`, `NezhaLocation`, `GopFramebuffer`, `QcomXnuUsbDebug`, `RamBlock`, `ShengUfs`, `SoftwareAES`) |
| `patches/xnu-12377/` | Device-scope XNU kernel integration series (`series.toml`) on YouNiXNU `uck-12377` |
| `uefi/` | Source-only EDK2 firmware (`nezhaPkg`, `DarwinBootPkg`, `NezhaPinnedBootDxe`) and Android slot switcher (`dualboot/nezha_ios_switch.c`) |
| `tools/prelink/` | Compact fileset prelinker with reviewed 24A446 iPhone14,4 symbol fixture (no external reference kernel required) |
| `tools/package/` | End-to-end packaging suite (`build_userland_macos.py`, `build_uefi.py`, `extract_os_files.py`, `pack_adt.py`, `pack_firmware.py`, `pack_gpuaddon.py`, `pack_bootimg.py`, `pack_ramdisk.py`, `build_image.py`, `seal_hmac.py`) |
| `tools/vroot/`, `tools/trustcache/`, `tools/pinfile/` | Standalone host utilities for owner-signed root policies (`VROOTB01`), TrustCache v2, and pinned-file raw storage |
| `scripts/`, `tests/` | Build helpers and host unit tests |
| `docs/` | [Architecture](docs/ARCHITECTURE.md), [Dual-Boot](docs/DUALBOOT.md), and [Hardware Verification](docs/HARDWARE-VERIFICATION.md) |

## Quick Start

### 1. Sync Workspace

```sh
repo init -u https://github.com/YouNiXNU/manifest -b main -m default.xml
mkdir -p .repo/local_manifests
curl -fsSL https://raw.githubusercontent.com/ht94911/UniXNU-nezha/main/local_manifests/nezha-kernel.xml   -o .repo/local_manifests/nezha-kernel.xml
repo sync
```

### 2. Prepare Local Inputs

1. Extract vendor firmware listed in `proprietary-files.txt` from your own Xiaomi 17 Ultra.
2. Obtain and decrypt locally from the official iOS 27.0.1 (`24A446`, `iPhone14,4`) IPSW:
   - `kernelcache.decompressed`
   - Decrypted `OS` (`043-69531-664.dmg`) and `Cryptex1,SystemOS` (`043-70042-713.dmg`) raw APFS images
   - IPSW TrustCaches (`043-69531-664.dmg.aea.trustcache`, `043-70042-713.dmg.aea.trustcache`)

### 3. Generate Owner Root Key, Root Policy (`VROOTB01`), and Data Seed (`DBRDISK1`)

Generate your device-owner RSA-3072 keypair and place the public key at `device/xiaomi/nezha/local/ios27-root-owner-public.pem` **before** building the kernel so the kernel trusts your signed `kernel.macho.vroot`:

```sh
python3 device/xiaomi/nezha/tools/vroot/make_ios27_vroot_bundle.py --gen-key   --private-key ./owner-priv.pem --public-key ./owner-pub.pem
mkdir -p device/xiaomi/nezha/local
cp ./owner-pub.pem device/xiaomi/nezha/local/ios27-root-owner-public.pem

python3 device/xiaomi/nezha/tools/vroot/make_ios27_vroot_bundle.py   --private-key ./owner-priv.pem --public-key ./owner-pub.pem   --os-image /path/to/043-69531-664.dmg --systemos-image /path/to/043-70042-713.dmg   --out-dir ./vroot-out

# Pack a sparse empty APFS Data volume (created via hdiutil on macOS) into DBRDISK1:
python3 device/xiaomi/nezha/tools/package/pack_ramdisk.py pack   --input /path/to/data-seed.dmg --output ./scratch-data.img
```

### 4. Build ADT, Kernel, and All Userspace Modules (macOS, Xcode + iPhoneOS SDK)

```sh
source build/envsetup.sh
lunch uni_nezha-ios27-reference
m nothing
m dtb
m kernel-prep
m kernel --usb-debug

# Compile and 4 KiB ad-hoc sign all arm64e userspace components (including NativeAdrenoMetal.bundle):
python3 device/xiaomi/nezha/tools/package/build_userland_macos.py   --work-dir ./userland-work   --out-dir ./userland-out
```

`build_userland_macos.py` supports `--only <group>` / `--skip <group>` (for example splitting `metal` and the remaining groups across parallel jobs).

### 5. Build UEFI Firmware (Linux)

```sh
python3 device/xiaomi/nezha/tools/package/build_uefi.py   --silicium-root /path/to/Mu-Silicium   --out-dir ./uefi-out
```

### 6. Package Bootable `payload.img` and `boot.img` (Linux)

Requires `python3` (with `capstone` for `tools/prelink/` and `pyfsapfs` for `--os-dmg`), `dosfstools` (`mkfs.vfat`), and `mtools` (`mmd`, `mcopy`, `mshowfat`).

```sh
python3 device/xiaomi/nezha/tools/package/build_image.py   --raw-kernel /path/to/mach.development.bcm2837.unstripped   --base-adt /path/to/device-tree.normalized.adt   --root-extents /path/to/root-extents.json   --data-extents /path/to/data-extents.json   --unique-chip-id <16-hex-nonzero-bytes>   --donor-kernelcache /path/to/kernelcache.decompressed   --vroot ./vroot-out/kernel.macho.vroot   --scratch-data ./scratch-data.img   --ipsw-trustcaches /path/to/043-69531-664.dmg.aea.trustcache /path/to/043-70042-713.dmg.aea.trustcache   --gpu-fw-dir /path/to/gpu-fw   --audio-fw-dir /path/to/audio-fw   --iris-fw /path/to/vpu33_4v.mbn   --userland-dir ./userland-out   --vendor-firmware-dir /path/to/vendor-bt-wifi-fw   --os-dmg /path/to/043-69531-664.dmg   --shim ./uefi-out/NezhaBootShim.bin   --uefi-fd ./uefi-out/SILICIUM_UEFI.fd   --allow-empty-optional   --out-dir ./out-image
```

Notes:
- **`--unique-chip-id`**: 16 hex characters representing 8 nonzero bytes (e.g. `a1b2c3d4e5f60708`). `AppleKeyStoreState` binds the persistent APFS Data keybag to this value; choose any 8 nonzero bytes for a fresh Data volume and reuse the same value on all subsequent boots of that volume.
- **Stock OS files**: Pass `--os-dmg` (extracted automatically via `extract_os_files.py`) or a pre-extracted `--os-root` directory.
- **Cellular baseband (optional)**: By default, `com.apple.CommCenter` is disabled when `/chosen/nezha-baseband` is inactive so Wi-Fi-only builds boot cleanly without a baseband image. Supplying `/chosen/nezha-baseband = 1` and baseband extents via `--chosen-json` enables `QcomBaseband` and automatically re-enables `CommCenter`.
- **Optional userspace overlays**: Pass `--extra-userland <dir>` and repeatable `--patch-dylib OS_REL:ADDON_REL:DYLIB_PATH:weak|required` flags.

### 7. Non-Destructive Boot

```sh
fastboot boot ./out-image/image/boot.img
```

Android partitions are never flashed or modified; rebooting returns directly to Android HyperOS. See [docs/DUALBOOT.md](docs/DUALBOOT.md) for pinned-file storage setup and optional inactive-slot (`boot_b`) booting.

## References & License

- [YouNiXNU Documentation](https://github.com/YouNiXNU/docs) · [YouNiXNU Manifest](https://github.com/YouNiXNU/manifest) · [UniXNU](https://github.com/UniXNU/UniXNU) · [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)
- Licensed under [BSD-2-Clause-Patent](LICENSE); third-party and upstream components retain their original licenses.
