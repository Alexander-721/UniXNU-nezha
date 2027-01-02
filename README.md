<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

<p align="center">
  English | <a href="README.zh-CN.md">简体中文</a>
</p>

# YouNiXNU Device Tree — Xiaomi 17 Ultra (`nezha`)

Device tree, platform layer, UEFI firmware, and kernel/userspace drivers for running **iOS 27.0.1 (`24A446`, arm64e, 4 KiB pages)** on the **Xiaomi 17 Ultra** (`nezha`, Qualcomm Snapdragon 8 Elite Gen 5 / **SM8850**, Adreno 840) using [YouNiXNU](https://github.com/YouNiXNU/docs).

Target: `uni_nezha-ios27-reference` (`arm64e`, 4 KiB pages).

> **Scope**: This is a source-only hardware port. Apple OS/SystemOS images and vendor firmware blobs (`proprietary-files.txt`) are supplied locally by the user. Apple ID and App Store account authentication services are out of scope.

## Hardware Support

| Subsystem | Status | Notes |
| --- | --- | --- |
| UEFI & Dual-Boot | Working | EDK2 `uefi/nezhaPkg` with `NezhaPinnedBootDxe` and non-destructive pinned-file dual-boot alongside Android HyperOS |
| CPU & Power Management | Working | All 8 SM8850 cores, native arm64e PAC, PSCI 1.1 core & OSI cluster retention (`0x01000054`), 6+2 WALT governor, 18-level DVFS |
| Memory & Storage | Working | 13 GiB RAM map, isolated SMMU banks, read-only verified UFS root, 128 GiB persistent APFS Data pinned file |
| GPU (Adreno 840) | Working | Native Metal V2 (`AIR -> NIR -> IR3 -> Gen8 PM4`), hardware IRQ 332, `HWCG` + 160 MHz idle DCVS, NEON `YCbCr -> RGBA8`, CoreImage stitched DAG support, Safari WebGL 2.0 |
| Display & Touch | Working | SM8850 DPU zero-copy direct scanout (120.2 Hz PLL), brightness & ALS, multi-touch HID, native kernel Consumer Control (`0x0c/0x01`) volume & power keys |
| Video Codec (Iris VPU 4.0) | Working | Hardware H.264/HEVC decode & HEVC encode (`AVD`/`HEVCH8`), system VideoToolbox HEIC encoder (`H264H7.videoencoder`) |
| Camera | Working | Metal Compute ISP; rear `0.6x` JN5 / `1x` OVX10500U / `3.2x` HPE + front `OV50M`, `AK7316`/`SEM1218S` AF, `PMH0101` flash & 10-step torch |
| Wi-Fi 7 (`WCN7860`) | Working | `ath12k` Peach HW2.0, 2.4/5 GHz 160 MHz 802.11be MCS 13 (2882.3 Mbps PHY), dynamic `STA PS`, `NezhaNetHeal` |
| Cellular & Audio | Working | SM8850 QRTR/QMI/IPA dual-SIM VoLTE voice, SMS, and data; AudioReach DSP + TAS amps (speaker, earpiece, microphone PCM) |
| Bluetooth, GNSS & Sensors | Working | WCN7860 GENI UART Bluetooth (3.2 Mbps), QMI LOC GNSS (`NezhaLocation`), `LSM6DSV` CoreMotion, `TCS3760` proximity, `HAP530` haptics, `SC8585` fast charge |
| System Services | Working | Persistent LaunchServices `.csstore` & `IconsCache`, Home Screen widgets, Dynamic Island, `SoftwareAES`, `AppleKeyStoreState`, `NezhaMiniAcm` |

## Repository Layout

| Path | Description |
| --- | --- |
| `device.toml`, `BoardConfig.toml`, `products.toml` | YouNiXNU device, board, kernel, DTB/ADT, and `uni_nezha` product definitions |
| `local_manifests/` | `repo` local manifests (`nezha.xml` for L1–L3 checks, `nezha-kernel.xml` for full L1–L4 kernel builds) |
| `profiles/os/` | iOS 27.0.1 (`24A446`) OS profile, kconfig fragment, and ABI definitions |
| `soc/` | Qualcomm SM8850 (Kaanapali) platform layer (`sm8850.dtsi`, `Sm8850SpmiV8`, `Sm8850Rpmh.c`, SoC configs and tests) |
| `adt/`, `configs/`, `dts/` | Board DTS (`nezha.dts`), ADT generation pipeline (`adt/ios27.toml`), and kernel defconfig (`nezha_ios27_defconfig`) |
| `package/` | Board kernel drivers (Audio, Baseband, Bluetooth, Camera, CPU/Thermal, GNSS, GPU/DPU, Haptics, Input, Iris VPU 4.0, Power, Sensors, Wi-Fi 7, SourceStorage) |
| `components/` | Standalone kernel components (`AppleKeyStoreState`, `PaganiHaptics`, `QcaBluetooth`, `QcomSscSensors`) |
| `drivers/` | Kernel and userspace driver trees (`NativeMetalA840`, `Adreno840`, `IrisVideoDecoders`, `NezhaCamera27`, `NezhaCameraLS27`, `NezhaIsland27`, `NezhaNetHeal`, `NezhaLocation`, `GopFramebuffer`, `QcomXnuUsbDebug`, `RamBlock`, `ShengUfs`, `SoftwareAES`) |
| `patches/xnu-12377/` | Device-scope XNU kernel integration series (`series.toml`) on YouNiXNU `uck-12377` |
| `uefi/` | Source-only EDK2 firmware (`nezhaPkg`, `NezhaPinnedBootDxe`) and Android slot switcher (`dualboot/nezha_ios_switch.c`) |
| `scripts/`, `tools/`, `tests/` | Build/prelink helpers, host utilities (`pinfile`, `vroot`, `trustcache`), and host unit tests |
| `docs/` | [Architecture](docs/ARCHITECTURE.md), [Dual-Boot](docs/DUALBOOT.md), and [Hardware Verification](docs/HARDWARE-VERIFICATION.md) |

## Quick Start

### 1. Sync Workspace

```sh
repo init -u https://github.com/YouNiXNU/manifest -b main -m default.xml
mkdir -p .repo/local_manifests
curl -fsSL https://raw.githubusercontent.com/ht94911/UniXNU-nezha/main/local_manifests/nezha.xml   -o .repo/local_manifests/nezha.xml
repo sync
```

### 2. Prepare Local Inputs

1. Extract vendor firmware listed in `proprietary-files.txt` from your own Xiaomi 17 Ultra into `.cache/firmware/`.
2. Stage your local iOS 27.0.1 (`24A446`, `iPhone14,4`) IPSW / OS / SystemOS / KernelCache inputs outside the repository.

### 3. Configure and Build

```sh
source build/envsetup.sh
lunch uni_nezha-ios27-reference
m nothing
m dtb
m kernel-prep
m kernel --usb-debug
```

### 4. Host Utilities & Non-Destructive Boot

- **Root policy (`.vroot` + `VROOTB01`)** on Linux/macOS (Python 3.10+ and OpenSSL):

```sh
python3 tools/vroot/make_ios27_vroot_bundle.py --gen-key   --private-key ./owner-priv.pem --public-key ./owner-pub.pem
python3 tools/vroot/make_ios27_vroot_bundle.py   --private-key ./owner-priv.pem --public-key ./owner-pub.pem   --os-image /path/to/OS.dmg --systemos-image /path/to/SystemOS.dmg --out-dir ./vroot-out
```

- **Userland TrustCache v2**:

```sh
python3 tools/trustcache/build_trustcache.py scan --dir /path/to/userland --out-dir ./tc-out
python3 tools/trustcache/build_trustcache.py append   --base /path/to/kernel.macho.trustcache --cdhashes ./tc-out/cdhashes.json --out ./kernel.macho.trustcache.new
```

- **Temporary Boot** (leaves all Android partitions untouched; rebooting returns to Android):

```sh
fastboot boot boot.img
```

See [docs/DUALBOOT.md](docs/DUALBOOT.md) for the pinned-file layout and optional inactive-slot (`boot_b`) loader workflow.

## References & License

- [YouNiXNU Documentation](https://github.com/YouNiXNU/docs) · [YouNiXNU Manifest](https://github.com/YouNiXNU/manifest) · [UniXNU](https://github.com/UniXNU/UniXNU) · [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)
- Licensed under [BSD-2-Clause-Patent](LICENSE). Third-party and upstream components retain their original licenses and copyright notices.
