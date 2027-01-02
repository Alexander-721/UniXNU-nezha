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
| Cellular & Audio | Working | SM8850 QRTR/QMI/IPA dual-SIM VoLTE voice, SMS, and data; AudioReach DSP + TAS amps (speaker, earpiece, microphone PCM) |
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
| `tools/package/` | End-to-end L4b/L5 image packaging suite (`build_image.py`, `pack_firmware.py`, `pack_gpuaddon.py`, `pack_bootimg.py`, `pack_ramdisk.py`, `build_uefi.py`, `seal_hmac.py`) |
| `tools/vroot/`, `tools/trustcache/`, `tools/pinfile/` | Standalone host utilities for owner-signed root policies (`VROOTB01`), TrustCache v2, and pinned-file raw storage |
| `scripts/`, `tests/` | Build helpers and host unit tests |
| `docs/` | [Architecture](docs/ARCHITECTURE.md), [Dual-Boot](docs/DUALBOOT.md), and [Hardware Verification](docs/HARDWARE-VERIFICATION.md) |

## Quick Start

### 1. Sync Workspace

```sh
repo init -u https://github.com/YouNiXNU/manifest -b main -m default.xml
mkdir -p .repo/local_manifests
curl -fsSL https://raw.githubusercontent.com/ht94911/UniXNU-nezha/main/local_manifests/nezha-kernel.xml \
  -o .repo/local_manifests/nezha-kernel.xml
repo sync
```

### 2. Prepare Local Inputs

1. Extract vendor firmware listed in `proprietary-files.txt` from your own Xiaomi 17 Ultra.
2. Obtain and decrypt locally from the official iOS 27.0.1 (`24A446`, `iPhone14,4`) IPSW:
   - `kernelcache.decompressed`
   - Decrypted `OS` (`043-69531-664.dmg`) and `Cryptex1,SystemOS` (`043-70042-713.dmg`) raw APFS images
   - IPSW TrustCaches (`043-69531-664.dmg.aea.trustcache`, `043-70042-713.dmg.aea.trustcache`)

### 3. Build ADT and Raw Kernel (macOS, Xcode + iPhoneOS SDK)

```sh
source build/envsetup.sh
lunch uni_nezha-ios27-reference
m nothing
m dtb
m kernel-prep
m kernel --usb-debug
```

### 4. Generate Owner Root Policy (`VROOTB01`) and Data Seed (`DBRDISK1`)

```sh
python3 device/xiaomi/nezha/tools/vroot/make_ios27_vroot_bundle.py --gen-key \
  --private-key ./owner-priv.pem --public-key ./owner-pub.pem
python3 device/xiaomi/nezha/tools/vroot/make_ios27_vroot_bundle.py \
  --private-key ./owner-priv.pem --public-key ./owner-pub.pem \
  --os-image /path/to/OS.dmg --systemos-image /path/to/SystemOS.dmg \
  --out-dir ./vroot-out

# Pack a sparse empty APFS Data volume (created via hdiutil on macOS) into DBRDISK1:
python3 device/xiaomi/nezha/tools/package/pack_ramdisk.py pack \
  --input /path/to/data-seed.dmg --output ./scratch-data.img
```

### 5. Build UEFI Firmware (Linux)

```sh
python3 device/xiaomi/nezha/tools/package/build_uefi.py \
  --silicium-root /path/to/Mu-Silicium \
  --out-dir ./uefi-out
```

### 6. Package Bootable `payload.img` and `boot.img` (Linux)

Requires `python3` (with `capstone` for `tools/prelink/`), `dosfstools` (`mkfs.vfat`), and `mtools` (`mmd`, `mcopy`, `mshowfat`).

```sh
python3 device/xiaomi/nezha/tools/package/build_image.py \
  --raw-kernel /path/to/mach.development.bcm2837.unstripped \
  --adt /path/to/device-tree.adt \
  --donor-kernelcache /path/to/kernelcache.decompressed \
  --vroot ./vroot-out/kernel.macho.vroot \
  --scratch-data ./scratch-data.img \
  --ipsw-trustcaches /path/to/043-69531-664.dmg.aea.trustcache /path/to/043-70042-713.dmg.aea.trustcache \
  --gpu-fw-dir /path/to/gpu-fw \
  --audio-fw-dir /path/to/audio-fw \
  --iris-fw /path/to/vpu33_4v.mbn \
  --section-bin __nezsensor=/path/to/__nezsensor.bin \
  --section-bin __nezcam=/path/to/__nezcam.bin \
  --section-bin __nezaux=/path/to/__nezaux.bin \
  --userland-dir /path/to/compiled-userland \
  --vendor-firmware-dir /path/to/vendor-bt-wifi-fw \
  --os-root /path/to/extracted-24A446-os-root \
  --shim ./uefi-out/NezhaBootShim.bin \
  --uefi-fd ./uefi-out/SILICIUM_UEFI.fd \
  --out-dir ./out-image
```

For minimal bring-up without optional audio/sensor/camera sections, pass `--allow-empty-optional`. To overlay additional userspace modules, pass `--extra-userland <dir>` (and optional `--patch-dylib OS_REL:ADDON_REL:DYLIB_PATH:weak|required`).

### 7. Non-Destructive Boot

```sh
fastboot boot ./out-image/image/boot.img
```

Android partitions are never flashed or modified; rebooting returns directly to Android HyperOS. See [docs/DUALBOOT.md](docs/DUALBOOT.md) for pinned-file storage setup and optional inactive-slot (`boot_b`) booting.

## References & License

- [YouNiXNU Documentation](https://github.com/YouNiXNU/docs) · [YouNiXNU Manifest](https://github.com/YouNiXNU/manifest) · [UniXNU](https://github.com/UniXNU/UniXNU) · [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)
- Licensed under [BSD-2-Clause-Patent](LICENSE); third-party and upstream components retain their original licenses.
