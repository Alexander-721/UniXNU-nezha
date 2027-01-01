<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

<p align="center">
  <a href="README.md">English</a> | 简体中文
</p>

# 小米 17 Ultra（`nezha`）YouNiXNU 设备仓库

面向 **小米 17 Ultra**（`nezha`，高通骁龙 8 至尊版 Gen 5 / **SM8850**，Adreno 840）的 [YouNiXNU](https://github.com/YouNiXNU/docs) 设备树、SoC 公共层、UEFI 固件以及内核/用户态驱动源码，目标系统为 **iOS 27.0.1（`24A446`，arm64e，4 KiB 页）**。

构建目标：`uni_nezha-ios27-reference`（`arm64e`，4 KiB 页）。

> **范围说明**：本仓库仅提供开源硬件移植源码。苹果系统镜像与厂商固件（见 `proprietary-files.txt`）需由使用者从自有设备或官方渠道本地准备；Apple ID 与 App Store 账号认证服务不在本仓库范围内。

## 硬件适配状态

| 子系统 | 状态 | 说明 |
| --- | --- | --- |
| UEFI 与双系统 | 可用 | 纯源码 EDK2 `uefi/nezhaPkg`（含 `NezhaPinnedBootDxe`），与安卓 HyperOS 零分区改动共存 |
| CPU 与电源管理 | 可用 | SM8850 全 8 核、原生 arm64e PAC、PSCI 1.1 单核与 OSI 簇休眠（`0x01000054`）、6+2 WALT 调频与 18 档 DVFS |
| 内存与存储 | 可用 | 13 GiB 内存映射、SMMU 上下文隔离、只读验签 UFS 根卷、128 GiB 持久 APFS Data 钉住文件 |
| GPU（Adreno 840） | 可用 | 原生 Metal V2（`AIR -> NIR -> IR3 -> Gen8 PM4`）、硬件 IRQ 332、`HWCG` + 160 MHz 空闲降频、NEON `YCbCr -> RGBA8`、CoreImage DAG 拼接与 Safari WebGL 2.0 |
| 显示与输入 | 可用 | SM8850 DPU 零拷贝直通（120.2 Hz PLL）、亮度与 ALS、多点触控 HID、内核原生 Consumer Control（`0x0c/0x01`）音量键与电源键 |
| 视频编解码（Iris VPU 4.0） | 可用 | H.264/HEVC 硬件解码与 HEVC 硬件编码（`AVD`/`HEVCH8`）、系统级 VideoToolbox HEIC 编码插件（`H264H7.videoencoder`） |
| 相机 | 可用 | Metal Compute ISP；后置 `0.6×` JN5 / `1×` OVX10500U / `3.2×` HPE + 前置 `OV50M`、`AK7316`/`SEM1218S` 对焦、`PMH0101` 闪光灯与 10 档手电筒 |
| Wi-Fi 7（`WCN7860`） | 可用 | `ath12k` Peach HW2.0，2.4/5 GHz 160 MHz 802.11be MCS 13（2882.3 Mbps PHY）、动态 `STA PS`、`NezhaNetHeal` |
| 蜂窝与音频 | 可用 | SM8850 QRTR/QMI/IPA 双卡 VoLTE 语音、短信与蜂窝数据；AudioReach DSP + TAS 功放（外放、听筒、麦克风 PCM） |
| 蓝牙、定位与传感器 | 可用 | WCN7860 GENI UART 蓝牙（3.2 Mbps）、QMI LOC GNSS（`NezhaLocation`）、`LSM6DSV` CoreMotion、`TCS3760` 距离、`HAP530` 震动、`SC8585` 快充 |
| 系统集成 | 可用 | 持久 LaunchServices `.csstore` 与 `IconsCache`、桌面小组件、灵动岛、`SoftwareAES`、`AppleKeyStoreState`、`NezhaMiniAcm` |

## 仓库目录结构

| 路径 | 说明 |
| --- | --- |
| `device.toml`、`BoardConfig.toml`、`products.toml` | YouNiXNU 设备、板级、内核、DTB/ADT 与 `uni_nezha` 产品定义 |
| `local_manifests/nezha.xml` | `repo` 本地清单片段，自动映射 `device/xiaomi/nezha`、`hardware/qcom/sm8850` 与 `profiles/os` |
| `profiles/os/` | iOS 27.0.1（`24A446`）OS Profile、内核配置片段与 ABI 定义 |
| `soc/` | 高通 SM8850（Kaanapali）SoC 公共层（`sm8850.dtsi`、`Sm8850SpmiV8`、`Sm8850Rpmh.c`、配置与测试） |
| `adt/`、`configs/`、`dts/` | 板级设备树（`nezha.dts`）、ADT 生成管线（`adt/ios27.toml`）与内核配置（`nezha_ios27_defconfig`） |
| `package/` | 板级内核驱动（音频、基带、蓝牙、相机、CPU/温控、GNSS、GPU/DPU、震动、输入、Iris VPU 4.0、电源、传感器、Wi-Fi 7、SourceStorage） |
| `components/` | 独立内核组件（`AppleKeyStoreState`、`PaganiHaptics`、`QcaBluetooth`、`QcomSscSensors`） |
| `drivers/` | 内核与用户态驱动源码（`NativeMetalA840`、`Adreno840`、`IrisVideoDecoders`、`NezhaCamera27`、`NezhaCameraLS27`、`NezhaIsland27`、`NezhaNetHeal`、`NezhaLocation`、`GopFramebuffer`、`QcomXnuUsbDebug`、`RamBlock`、`ShengUfs`、`SoftwareAES`） |
| `patches/xnu-12377/` | 基于 YouNiXNU `uck-12377` 的设备级 XNU 内核适配序列（`series.toml`） |
| `uefi/` | 纯源码 EDK2 固件（`nezhaPkg`、`NezhaPinnedBootDxe`）与安卓端切槽工具（`dualboot/nezha_ios_switch.c`） |
| `scripts/`、`tools/`、`tests/` | 构建/预链接脚本、宿主机工具（`pinfile`、`vroot`、`trustcache`）与单元测试 |
| `docs/` | [系统架构](docs/ARCHITECTURE.md)、[双系统方案](docs/DUALBOOT.md)、[硬件验证记录](docs/HARDWARE-VERIFICATION.md) |

## 快速开始

### 1. 同步工作区

```sh
repo init -u https://github.com/YouNiXNU/manifest -b main -m default.xml
mkdir -p .repo/local_manifests
curl -fsSL https://raw.githubusercontent.com/ht94911/UniXNU-nezha/main/local_manifests/nezha.xml   -o .repo/local_manifests/nezha.xml
repo sync
```

### 2. 准备本地输入

1. 从自有小米 17 Ultra 提取 `proprietary-files.txt` 列出的厂商固件到 `.cache/firmware/`。
2. 在仓库外准备好本地 iOS 27.0.1（`24A446`，`iPhone14,4`）IPSW / OS / SystemOS / KernelCache 输入文件。

### 3. 配置与构建

```sh
source build/envsetup.sh
lunch uni_nezha-ios27-reference
m nothing
m dtb
m kernel-prep
m kernel
```

### 4. 宿主机工具与零刷写启动

- **Linux / macOS 独立根策略（`.vroot` + `VROOTB01`）生成**（Python 3.10+ 与 OpenSSL）：

```sh
python3 tools/vroot/make_ios27_vroot_bundle.py --gen-key   --private-key ./owner-priv.pem --public-key ./owner-pub.pem
python3 tools/vroot/make_ios27_vroot_bundle.py   --private-key ./owner-priv.pem --public-key ./owner-pub.pem   --os-image /path/to/OS.dmg --systemos-image /path/to/SystemOS.dmg --out-dir ./vroot-out
```

- **用户态 TrustCache v2 扫描与合并**：

```sh
python3 tools/trustcache/build_trustcache.py scan --dir /path/to/userland --out-dir ./tc-out
python3 tools/trustcache/build_trustcache.py append   --base /path/to/kernel.macho.trustcache --cdhashes ./tc-out/cdhashes.json --out ./kernel.macho.trustcache.new
```

- **临时启动**（不刷写任何安卓分区，重启自动回到安卓 HyperOS）：

```sh
fastboot boot boot.img
```

关于钉住文件存储与可选非活动槽位（`boot_b`）引导流程，请参考 [docs/DUALBOOT.md](docs/DUALBOOT.md)。

## 参考与许可

- [YouNiXNU 文档](https://github.com/YouNiXNU/docs/blob/main/zh/README.md) · [YouNiXNU 清单](https://github.com/YouNiXNU/manifest) · [UniXNU](https://github.com/UniXNU/UniXNU) · [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)
- 本仓库采用 [BSD-2-Clause-Patent](LICENSE) 许可，第三方及上游组件保留各自原始许可与版权声明。
