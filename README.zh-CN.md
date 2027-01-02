<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

<p align="center">
  <a href="README.md">English</a> | 简体中文
</p>

# YouNiXNU 设备仓库 — 小米 17 Ultra（`nezha`）

基于 [YouNiXNU](https://github.com/YouNiXNU/docs/blob/main/zh/README.md) 架构，为 **小米 17 Ultra**（`nezha`，高通骁龙 8 至尊版 Gen 5 / **SM8850**，Adreno 840）提供 **iOS 27.0.1（`24A446`，`arm64e`，4 KiB 页）** 设备树、SoC 平台层、UEFI 固件、内核/用户态驱动及完整宿主机封包工具链。

目标产品：`uni_nezha-ios27-reference`（`arm64e`，4 KiB 页）。

> **范围说明**：本仓库仅提供开源硬件移植代码与宿主机工具。苹果系统镜像（OS/SystemOS/KernelCache）与小米 17 Ultra 厂商固件（`proprietary-files.txt`）须由设备持有者在本地自行提取准备；Apple ID 与 App Store 账号鉴权服务不在本仓库范围内。

## 硬件支持概览

| 子系统 | 状态 | 说明 |
| --- | --- | --- |
| UEFI 与双系统 | 可用 | EDK2 `uefi/nezhaPkg` + `uefi/DarwinBootPkg`（13 GiB 内存窗口、5 MiB 基带区）与 `NezhaPinnedBootDxe`，与安卓 HyperOS 零分区改动钉住文件双系统共存 |
| CPU 与电源管理 | 可用 | SM8850 全 8 核、原生 arm64e PAC、PSCI 1.1 单核与 OSI 簇级保持（`0x01000054`）、6+2 WALT 调度、18 档 DVFS |
| 内存与存储 | 可用 | 13 GiB 内存映射、SMMU 隔离页表、只读校验 UFS 根卷、128 GiB 持久化 APFS Data 钉住文件 |
| GPU（Adreno 840） | 可用 | 原生 Metal V2（`AIR -> NIR -> IR3 -> Gen8 PM4`）、硬件中断 332、`HWCG` + 160 MHz 空闲降频、NEON `YCbCr -> RGBA8`、CoreImage 拼接 DAG、Safari WebGL 2.0 |
| 显示与触控 | 可用 | SM8850 DPU 零拷贝直出（120.2 Hz PLL）、背光与环境光、多点触控 HID、内核原生 Consumer Control（`0x0c/0x01`）音量与电源键 |
| 视频编解码（Iris VPU 4.0） | 可用 | H.264/HEVC 硬件解码与 HEVC 硬件编码（`AVD`/`HEVCH8`）、系统级 VideoToolbox HEIC 编码插件（`H264H7.videoencoder`） |
| 相机 | 可用 | Metal Compute ISP；后置 `0.6×` JN5 / `1×` OVX10500U / `3.2×` HPE + 前置 `OV50M`、`AK7316`/`SEM1218S` 对焦、`PMH0101` 闪光灯与 10 档手电筒 |
| Wi-Fi 7（`WCN7860`） | 可用 | `ath12k` Peach HW2.0，2.4/5 GHz 160 MHz 802.11be MCS 13（2882.3 Mbps PHY）、动态 `STA PS`、`NezhaNetHeal` |
| 蜂窝与音频 | 可用 | SM8850 QRTR/QMI/IPA 双卡 VoLTE 语音、短信与蜂窝数据（提供基带镜像时启用）；AudioReach DSP + TAS 功放（外放、听筒、麦克风 PCM） |
| 蓝牙、定位与传感器 | 可用 | WCN7860 GENI UART 蓝牙（3.2 Mbps）、QMI LOC GNSS（`NezhaLocation`）、`LSM6DSV` CoreMotion、`TCS3760` 距离、`HAP530` 震动、`SC8585` 快充 |
| 系统集成 | 可用 | 持久 LaunchServices `.csstore` 与 `IconsCache`、桌面小组件、灵动岛、`AppSync27`、`SoftwareAES`、`AppleKeyStoreState`、`NezhaMiniAcm` |

## 仓库目录结构

| 路径 | 说明 |
| --- | --- |
| `device.toml`、`BoardConfig.toml`、`products.toml` | YouNiXNU 设备、板级、内核、DTB/ADT 与 `uni_nezha` 产品定义 |
| `local_manifests/` | `repo` 本地清单（`nezha-kernel.xml` 用于完整 L1–L4 构建，`nezha.xml` 用于轻量 L1–L3 校验） |
| `profiles/os/` | iOS 27.0.1（`24A446`）OS Profile、内核配置片段与 ABI 定义 |
| `soc/` | 高通 SM8850（Kaanapali）SoC 公共层（`sm8850.dtsi`、`Sm8850SpmiV8`、`Sm8850Rpmh.c`、配置与测试） |
| `adt/`、`configs/`、`dts/` | 板级设备树（`nezha.dts`）、ADT 生成管线（`adt/ios27.toml`）与内核配置（`nezha_ios27_defconfig`） |
| `package/` | 板级内核驱动（音频、基带、蓝牙、相机、CPU/温控、GNSS、GPU/DPU、震动、输入、Iris VPU 4.0、电源、传感器、Wi-Fi 7、SourceStorage）与 LaunchDaemon 模板（`package/daemons/`） |
| `components/` | 独立内核组件（`AppleKeyStoreState`、`PaganiHaptics`、`QcaBluetooth`、`QcomSscSensors`） |
| `drivers/` | 内核与用户态驱动源码（`NativeMetalA840`、`Adreno840`、`AppSync27`、`IrisVideoDecoders`、`NezhaCamera27`、`NezhaCameraLS27`、`NezhaIsland27`、`NezhaNetHeal`、`NezhaLocation`、`GopFramebuffer`、`QcomXnuUsbDebug`、`RamBlock`、`ShengUfs`、`SoftwareAES`） |
| `patches/xnu-12377/` | 基于 YouNiXNU `uck-12377` 的设备级 XNU 内核适配序列（`series.toml`） |
| `uefi/` | 纯源码 EDK2 固件（`nezhaPkg`、`DarwinBootPkg`、`NezhaPinnedBootDxe`）与安卓端切槽工具（`dualboot/nezha_ios_switch.c`） |
| `tools/prelink/` | 紧凑 Fileset 预链接工具与经审核的 24A446 iPhone14,4 符号表（无需外部参考内核） |
| `tools/package/` | 端到端封包与构建工具链（`build_userland_macos.py`、`build_uefi.py`、`extract_os_files.py`、`pack_adt.py`、`pack_firmware.py`、`pack_gpuaddon.py`、`pack_bootimg.py`、`pack_ramdisk.py`、`build_image.py`、`seal_hmac.py`） |
| `tools/vroot/`、`tools/trustcache/`、`tools/pinfile/` | 独立宿主机工具：自有根策略签发（`VROOTB01`）、TrustCache v2 与钉住文件块读写 |
| `scripts/`、`tests/` | 构建辅助脚本与宿主机单元测试 |
| `docs/` | [系统架构](docs/ARCHITECTURE.md)、[双系统方案](docs/DUALBOOT.md)、[硬件验证记录](docs/HARDWARE-VERIFICATION.md) |

## 快速开始

### 1. 同步工作区

```sh
repo init -u https://github.com/YouNiXNU/manifest -b main -m default.xml
mkdir -p .repo/local_manifests
curl -fsSL https://raw.githubusercontent.com/ht94911/UniXNU-nezha/main/local_manifests/nezha-kernel.xml   -o .repo/local_manifests/nezha-kernel.xml
repo sync
```

### 2. 准备本地输入

1. 从自有小米 17 Ultra 提取 `proprietary-files.txt` 列出的厂商固件。
2. 从官方 iOS 27.0.1（`24A446`，`iPhone14,4`）IPSW 本地解包并解密：
   - `kernelcache.decompressed`
   - 已解密的 `OS`（`043-69531-664.dmg`）与 `Cryptex1,SystemOS`（`043-70042-713.dmg`）原始 APFS 镜像
   - IPSW TrustCache（`043-69531-664.dmg.aea.trustcache`、`043-70042-713.dmg.aea.trustcache`）

### 3. 生成自有根密钥、根策略（`VROOTB01`）与 Data Seed（`DBRDISK1`）

先生成设备持有者 RSA-3072 密钥对，并**在编译内核前**将公钥放到 `device/xiaomi/nezha/local/ios27-root-owner-public.pem`，使内核信任你签发的 `kernel.macho.vroot`：

```sh
python3 device/xiaomi/nezha/tools/vroot/make_ios27_vroot_bundle.py --gen-key   --private-key ./owner-priv.pem --public-key ./owner-pub.pem
mkdir -p device/xiaomi/nezha/local
cp ./owner-pub.pem device/xiaomi/nezha/local/ios27-root-owner-public.pem

python3 device/xiaomi/nezha/tools/vroot/make_ios27_vroot_bundle.py   --private-key ./owner-priv.pem --public-key ./owner-pub.pem   --os-image /path/to/043-69531-664.dmg --systemos-image /path/to/043-70042-713.dmg   --out-dir ./vroot-out

# 将空稀疏 APFS Data 卷（在 macOS 上用 hdiutil 创建）打包为 DBRDISK1：
python3 device/xiaomi/nezha/tools/package/pack_ramdisk.py pack   --input /path/to/data-seed.dmg --output ./scratch-data.img
```

### 4. 构建 ADT、内核与全部用户态模块（macOS，Xcode + iPhoneOS SDK）

```sh
source build/envsetup.sh
lunch uni_nezha-ios27-reference
m nothing
m dtb
m kernel-prep
m kernel --usb-debug

# 编译并 4 KiB ad-hoc 签名全部 arm64e 用户态组件（含 NativeAdrenoMetal.bundle）：
python3 device/xiaomi/nezha/tools/package/build_userland_macos.py   --work-dir ./userland-work   --out-dir ./userland-out
```

`build_userland_macos.py` 支持 `--only <group>` / `--skip <group>`（可将 `metal` 与其余用户态分组并行构建）。

### 5. 构建 UEFI 固件（Linux）

```sh
python3 device/xiaomi/nezha/tools/package/build_uefi.py   --silicium-root /path/to/Mu-Silicium   --out-dir ./uefi-out
```

### 6. 封包可启动 `payload.img` 与 `boot.img`（Linux）

依赖 `python3`（`tools/prelink/` 需 `capstone`，`--os-dmg` 需 `pyfsapfs`）、`dosfstools`（`mkfs.vfat`）与 `mtools`（`mmd`、`mcopy`、`mshowfat`）。

```sh
python3 device/xiaomi/nezha/tools/package/build_image.py   --raw-kernel /path/to/mach.development.bcm2837.unstripped   --base-adt /path/to/device-tree.normalized.adt   --root-extents /path/to/root-extents.json   --data-extents /path/to/data-extents.json   --unique-chip-id <16位十六进制非零字节>   --donor-kernelcache /path/to/kernelcache.decompressed   --vroot ./vroot-out/kernel.macho.vroot   --scratch-data ./scratch-data.img   --ipsw-trustcaches /path/to/043-69531-664.dmg.aea.trustcache /path/to/043-70042-713.dmg.aea.trustcache   --gpu-fw-dir /path/to/gpu-fw   --audio-fw-dir /path/to/audio-fw   --iris-fw /path/to/vpu33_4v.mbn   --userland-dir ./userland-out   --vendor-firmware-dir /path/to/vendor-bt-wifi-fw   --os-dmg /path/to/043-69531-664.dmg   --shim ./uefi-out/NezhaBootShim.bin   --uefi-fd ./uefi-out/SILICIUM_UEFI.fd   --allow-empty-optional   --out-dir ./out-image
```

说明：
- **`--unique-chip-id`**：16 位十六进制（8 个非零字节，例如 `a1b2c3d4e5f60708`）。`AppleKeyStoreState` 会将该值与持久 APFS Data 卷密钥袋绑定；全新 Data 卷可任选 8 个非零字节，后续每次启动同一 Data 卷须保持同一值。
- **原版 OS 文件**：可直接传 `--os-dmg`（由 `extract_os_files.py` 自动提取所需文件），或传已提取的 `--os-root` 目录。
- **蜂窝基带（可选）**：未通过 `--chosen-json` 启用 `/chosen/nezha-baseband = 1` 时，默认会禁用 `com.apple.CommCenter` 且不声明 `/baseband`，确保纯 Wi-Fi 构建顺畅启动；启用 `/chosen/nezha-baseband = 1` 并提供基带 extent 后，内核会自动放行 `CommCenter` 并启用蜂窝功能。
- **扩展用户态覆盖**：可通过 `--extra-userland <dir>` 与可重复的 `--patch-dylib OS_REL:ADDON_REL:DYLIB_PATH:weak|required` 叠加额外用户态模块。

### 7. 零刷写临时启动

```sh
fastboot boot ./out-image/image/boot.img
```

整个流程不刷写、不修改任何安卓分区，重启即可直接回到安卓 HyperOS。钉住文件部署及可选非活动槽（`boot_b`）启动说明见 [docs/DUALBOOT.md](docs/DUALBOOT.md)。

## 参考与许可

- [YouNiXNU 文档](https://github.com/YouNiXNU/docs/blob/main/zh/README.md) · [YouNiXNU Manifest](https://github.com/YouNiXNU/manifest) · [UniXNU](https://github.com/UniXNU/UniXNU) · [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)
- 本仓库采用 [BSD-2-Clause-Patent](LICENSE) 协议，第三方及上游组件保留其原有许可协议。
