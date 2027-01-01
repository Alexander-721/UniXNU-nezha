# Hardware Verification Summary (`nezha`, SM8850)

Verification results on a stock Xiaomi 17 Ultra (`nezha`, Qualcomm Snapdragon 8 Elite Gen 5 / SM8850, Adreno 840, WCN7860, 1200x2608 120 Hz OLED) running **iOS 27.0.1 (`24A446`, arm64e, 4 KiB pages)** built from the YouNiXNU `uni_nezha-ios27-reference` target.

All verification runs preserved stock Android HyperOS partitions without repartitioning, using pinned files under `/data/unixnu/ios27/` and temporary `fastboot boot` or verified inactive-slot `boot_b` handoff.

## Verified Capabilities

- **YouNiXNU Pipeline (L1–L5)**: `m nothing`, `m dtb`, `m kernel-prep`, `m kernel`, strict 38-component prelink, and full desktop boot verified on hardware.
- **UEFI & Dual-Boot**: Source-only `uefi/nezhaPkg` and `NezhaPinnedBootDxe` verified booting from both RAM (`fastboot boot`) and pinned UFS payload with clean XNU shutdown back to Android.
- **CPU, Power & Idle Thermal**: All 8 SM8850 cores online, PSCI 1.1 core + OSI cluster retention (`0x01000054`), Canoe 6+2 WALT governor, `fast_pri` (`fast_kern=0`), `-90 mA` (`0.36 W`) steady idle current.
- **GPU & Display**: Native Metal V2 (`AIR -> NIR -> IR3 -> Gen8 PM4`), hardware IRQ 332, `HWCG` + 160 MHz idle DCVS, DPU zero-copy direct scanout (120.2 Hz PLL), NEON `YCbCr -> RGBA8`, CoreImage stitched AutoLoop DAG rendering, Safari WebGL 2.0, Dynamic Island, and landscape Liquid Glass rotation.
- **Video Codec (Iris VPU 4.0)**: Hardware H.264/HEVC decode & HEVC encode (`7/7` selftest), multi-round Live Photo Loop playback without stalls, and system VideoToolbox HEIC encoding (`H264H7.videoencoder`).
- **Camera**: Metal Compute ISP with rear `0.6x` (JN5), `1x` (OVX10500U), `3.2x` (HPE), front `OV50M`, autofocus, photo flash, and 10-step torch.
- **Wi-Fi 7 (`WCN7860`)**: 2.4/5 GHz 160 MHz 802.11be MCS 13 (2882.3 Mbps PHY; 827.5 Mbps up / 439.3 Mbps down LAN), adaptive idle polling, dynamic `STA PS`, and `NezhaNetHeal`.
- **Cellular, Audio & Messages**: Dual-SIM VoLTE voice calls, SMS/Messages, cellular data, AudioReach DSP speaker/earpiece/microphone PCM capture, and physical volume/power keys via in-kernel `NativeNezhaButtons`.
- **Bluetooth, GNSS, Sensors & Haptics**: WCN7860 GENI UART Bluetooth (3.2 Mbps), QMI LOC GNSS, `LSM6DSV` CoreMotion (`5 Hz` idle + `50 ms` Gyro FIFO), `TCS3760` proximity, `HAP530` haptics, and `SC8585` 4:1 fast charge.
- **VFS & System Stability**: Non-root `MNT_UNION` traversal across all stacked `bindfs` overlays, complete `bindfs` volume attributes (`ATTR_CMN_FULLPATH`), persistent LaunchServices `.csstore` and `IconsCache`, Home Screen widgets, `SoftwareAES`, `AppleKeyStoreState`, and `NezhaMiniAcm`.

## Known Limitations

- Sustained 120 Hz frame-time lock (`<= 8.33 ms`) across all heavy UI animation scenarios remains an active optimization target.
- Inline Air Quality map preview card in the Weather app stays in loading state (tapping opens the interactive map).
- Apple ID and App Store authentication services are outside the scope of this open-source hardware port.
