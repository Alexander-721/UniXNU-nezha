# Xiaomi 17 Ultra (`nezha`, SM8850) Architecture

## YouNiXNU Workspace Integration

This repository integrates into a standard [YouNiXNU](https://github.com/YouNiXNU/docs) workspace via `local_manifests/nezha.xml`:

- `device/xiaomi/nezha` — board configuration (`device.toml`, `BoardConfig.toml`, `products.toml`), DTS/ADT pipeline, board kernel drivers, userspace drivers, UEFI firmware, and host tools.
- `hardware/qcom/sm8850` — linked to `soc/` (Qualcomm SM8850 / Kaanapali shared platform layer).
- `profiles/os` — linked to `profiles/os/` (iOS 27.0.1 / `24A446` OS profile).
- `kernel/common` — upstream YouNiXNU Common Kernel (`uck-12377`), prepared per target with SoC, OS, and device-scope integration layers (`patches/xnu-12377/series.toml`).

## Core Subsystems

### Boot & Storage
- **UEFI (`uefi/nezhaPkg/`)**: EDK2 platform package targeting SM8850 with GOP framebuffer bring-up, key handling, and `NezhaPinnedBootDxe` for chunk-verified UFS payload loading.
- **Pinned UFS Storage (`drivers/ShengUfs/`, `tools/pinfile/`)**: Reads exact physical `userdata` extents via `FS_IOC_FIEMAP` and enforces strict extent-table bounds for read-only OS/SystemOS and persistent APFS Data volumes.
- **Verified Root (`tools/vroot/`, `package/SourceRoot*.cpp`)**: RSA-3072 signed `VROOT01`/`VROOTB01` manifest verification with stacked `bindfs` `MNT_UNION` overlays supporting full non-root directory traversal and `ATTR_CMN_FULLPATH` volume attributes.

### CPU, Thermal & Power
- **SM8850 6+2 Topology (`package/cpu/`)**: 18-level DVFS, Canoe 6+2 WALT governor, `fast_pri` scheduling (`fast_kern=0`), PSCI 1.1 core (`0x4`) and OS-Initiated cluster retention (`0x01000054`), and range TLBI.
- **Power & Charging (`package/power27/`)**: PMIC/ADC/SPMIv8 telemetry and SC8585 4:1 fast-charge control with deduplicated `IOPMPowerSource` updates.

### Graphics, Display & Media
- **Adreno 840 (`drivers/Adreno840/`, `drivers/NativeMetalA840/`, `package/gpu/`)**: Pure-native Metal V2 pipeline (`AIR -> NIR -> IR3 -> Gen8 PM4`), hardware GPU IRQ 332, `HWCG` + 160 MHz idle DCVS, NEON `YCbCr -> RGBA8` conversion, unlimited `MTLB` function name table (`full_name`), and iOS `super-XPC` stitched DAG fallback.
- **Display (`package/gpu/`, `drivers/GopFramebuffer/`)**: SM8850 DPU zero-copy direct scanout locked to 120.2 Hz scanline PLL, backlight and ALS (`package/als/`, `package/backlight/`), and Dynamic Island (`drivers/NezhaIsland27/`).
- **Iris VPU 4.0 (`package/iris_vpu4/`, `drivers/IrisVideoDecoders/`)**: Hardware H.264/HEVC decode with continuous `PORT_RAW` drain replenishment, hardware HEVC encode with zero-copy D-cache flush, and system VideoToolbox HEIC encoder plugin (`H264H7.videoencoder`).
- **Camera (`package/camera/`, `drivers/NezhaCamera27/`, `drivers/NezhaCameraLS27/`)**: Metal Compute ISP supporting rear `0.6x` (JN5), `1x` (OVX10500U), `3.2x` (HPE), front `OV50M`, `AK7316`/`SEM1218S` autofocus, and `PMH0101` flash/torch.

### Connectivity, Audio & Peripherals
- **Wi-Fi 7 (`package/NezhaAth12k/`, `package/NezhaWcn7860/`, `drivers/NezhaNetHeal/`)**: `ath12k` Peach HW2.0 supporting 2.4/5 GHz 160 MHz 802.11be (MCS 13), adaptive idle polling, dynamic `STA PS`, and `CommCenter` policy repair.
- **Baseband & Audio (`package/baseband27/`, `package/audio27/`)**: SM8850 QRTR/QMI/IPA cellular bridge (dual-SIM VoLTE, SMS, data) paired with AudioReach DSP and TAS speaker/earpiece/microphone drivers.
- **Input, Bluetooth, GNSS, Sensors & Haptics**: Multi-touch HID and dedicated in-kernel `NativeNezhaButtons` Consumer Control (`0x0c/0x01`) keys (`package/nezha27-input/`), WCN7860 UART Bluetooth (`components/QcaBluetooth/`), QMI LOC GNSS (`package/gnss27/`, `drivers/NezhaLocation/`), `LSM6DSV`/`TCS3760` sensors (`components/QcomSscSensors/`, `package/sensors/`), and `HAP530` haptics (`components/PaganiHaptics/`, `package/haptics27/`).
- **Security Helpers**: `SoftwareAES` (`drivers/SoftwareAES/`), `AppleKeyStoreState` (`components/AppleKeyStoreState/`), and `NezhaMiniAcm` (`package/NezhaMiniAcm.cpp`).
