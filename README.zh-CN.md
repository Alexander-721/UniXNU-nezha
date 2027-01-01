# 小米 17 Ultra（`nezha`）UniXNU 设备仓库

[English](README.md)

本仓库遵循 [UniXNU](https://unixnu.com/) **格式 2（Format 2）** 设备仓库规范，用于在 **小米 17 Ultra**（`nezha`，骁龙 8 至尊版 Gen 5 / **SM8850**，Adreno 840）上原生运行 **iOS 27.0.1（`24A446`，arm64e，4 KiB 页）**（并保留 **iPadOS 17.7.11 / `21H461`** 配置）。

本仓库仅保留**最新已验证源码**。**严格不包含任何苹果二进制文件、不包含厂商专有固件 Blob、不包含任何 Apple ID / App Store 账号登录相关源码**。

## 实机适配状态（`ios27-main-heic-enc-005` + `loader028`）

| 子系统 | 状态 | 说明 |
| --- | --- | --- |
| UEFI 与双系统 | `device-verified` | 纯源码 `uefi/nezhaPkg` + `NezhaPinnedBootDxe`（`PinnedUsbBringup.h` 冷启动 USB3 QMP/eUSB2 初始化）；钉住文件方案不改动任何安卓分区 |
| CPU 与温控 | `device-verified` | SM8850 全 8 核在线、原生 arm64e PAC、PSCI 1.1 OSI 簇休眠（`0x01000054`）、Canoe 6+2 WALT 调频、`fast_pri`（`fast_kern=0`）、静置功耗 `-90 mA`（`0.36 W`） |
| 内存与存储 | `device-verified` | 13 GiB 可用内存映射、独立 SMMU 上下文隔离、只读验签 UFS 根卷、128 GiB 持久 APFS Data 钉住文件 |
| GPU（Adreno 840） | `device-verified` | 纯原生 Metal V2（`AIR -> NIR -> IR3 -> Gen8 PM4`，零 Turnip/Vulkan）、硬件 GPU IRQ 332、`HWCG` + `160 MHz` 空闲降频、ARM64 NEON 真彩色 `YCbCr -> RGBA8`、不限长 `MTLB` 函数名（`full_name`）与 iOS `super-XPC` DAG 拼接（相册实况循环真彩无绿屏）、Safari WebGL 2.0、天气着色器与交互地图 |
| 触控与实体按键 | `device-verified` | 多点触控 HID + 独立内核 `NativeNezhaButtons` Consumer Control（`0x0c/0x01`）实体音量加/减与电源键，系统音量条与音频调节正常 |
| 显示与灵动岛 | `device-verified` | SM8850 DPU 零拷贝硬件直通（`120.2 Hz` 扫描线 PLL）、横屏控制中心液态玻璃方向修复、亮度与 ALS、`iPhone19,3`（`ZP/A`）真灵动岛动态展开/横屏自动隐藏/截屏排除 |
| 桌面小组件与图标缓存 | `device-verified` | `.csstore` 与 `IconsCache` 跨重启自愈持久（`0` 缺失单元、`0` 图标重渲、损坏 `.app/` 插件 `301 -> 0`）、桌面小组件与天气交互空气质量地图可用 |
| 硬件编解码（Iris VPU 4.0） | `device-verified` | H.264/HEVC 硬件解码（`AVD`/`HEVCH8`，drain 期持续补给 `PORT_RAW` 根治实况循环第 2 轮卡死）+ HEVC 硬件编码（`7/7` 自检、零拷贝编码 D-cache 刷新）+ 系统级 HEIC 编码插件（`H264H7.videoencoder`，微信存图正常） |
| 相机（`Camera 186`） | `device-verified` | Metal Compute ISP（零 CPU 回退）、后置三摄 `0.6×` JN5 / `1×` OVX10500U / `3.2×` HPE + 前摄 `OV50M`、`AK7316`/`SEM1218S` 对焦、`PMH0101` 闪光灯与 10 档手电筒 |
| Wi-Fi 7（`WCN7860`）与应用联网 | `device-verified` | Linux v7.0.14 `ath12k` Peach HW2.0，2.4/5 GHz 160 MHz 802.11be MCS 13（`2882.3 Mbps` PHY，局域网上行 `827.5` / 下行 `439.3 Mbps`）、`8 ms` 空闲轮询 + `STA PS`、`NezhaNetHeal`（`ZP/A` 与 `CommCenter` 解禁） |
| 蜂窝基带 | `device-verified` | SM8850 QRTR/QMI/IPA 桥接：双卡双向 VoLTE 语音、短信与蜂窝数据 |
| 音频 | `device-verified` | AudioReach DSP + TAS 功放：外放、听筒、麦克风真实 PCM 采集、静音快路径（`slot_zero_clean`）与 `8 ms` 空闲退避 |
| 蓝牙与定位 | `device-verified` | WCN7860 GENI UART 蓝牙（`3.2 Mbps`）与 QMI LOC GNSS（`NezhaLocation`） |
| 传感器、震动与电源 | `device-verified` | `LSM6DSV` CoreMotion（`5 Hz` 空闲降频 + `50 ms` 陀螺仪 FIFO）+ `TCS3760` 距离（测试 App 仅手动启动）、`HAP530` 震动、`SC8585` 4:1 快充 + `10 s` `IOPMPowerSource` 去重 |
| 安全与 VPN | `device-verified` | `SoftwareAES` `0x8a4` 选择器（根治开机后 `AppleImage4` panic）、`AppleKeyStoreState`、`NezhaMiniAcm`（支持第三方 VPN 配置保存与连接） |


## 关于苹果账号登录与 App Store 兼容（仅大致介绍，不含任何源码）

根据仓库规范，**本仓库严格不包含任何与 Apple ID 登录、App Store 认证/下载、GSA/ADI/Anisette、Mescal 签名、SINF 校验或 FairPlay 解密相关的源码、补丁、守护进程、密钥或二进制文件**。

大致原理说明：非苹果 ARM64 硬件缺少苹果安全隔区（SEP）、硬件 FairPlay 密钥体系与出厂设备证书，因此系统原生认证服务（如 `akd`、`appstored`、`installd`、`fairplayd` 等）在无额外适配时无法完成硬件背书握手。相关实验性兼容方案涉及账号认证与版权保护流程，不随本开源硬件移植仓库分发；本仓库专注于 UEFI 引导、SM8850 硬件驱动、XNU 内核适配、图形/多媒体与系统稳定性。更多架构说明见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 仓库目录结构

严格遵循 [UniXNU 格式 2 设备仓库规范](https://unixnu.com/zh/porting/device-repository)：

- `board.toml`、`porting.toml`、`feeds.toml`、`unixnu.lock`、`local.toml.example`、`proprietary-files.txt`
- `configs/`、`dts/`、`soc/`、`patches/`、`package/`、`components/`
- `drivers/` — `Adreno840`、`NativeMetalA840`、`IrisVideoDecoders`、`NezhaCamera27`、`NezhaCameraLS27`、`NezhaIsland27`、`NezhaNetHeal`、`NezhaLocation`、`GopFramebuffer`、`RamBlock`、`ShengUfs`、`QcomXnuUsbDebug`、`SoftwareAES`
- `uefi/` — 纯源码 `nezhaPkg`（含 `NezhaPinnedBootDxe` 与 `PinnedUsbBringup.h`）及安卓端 `dualboot/nezha_ios_switch.c`
- `scripts/`（含 `scripts/package.sh`）、`tests/`、`tools/`（含 `tools/pinfile/`）、`docs/`（[ARCHITECTURE.md](docs/ARCHITECTURE.md)、[DUALBOOT.md](docs/DUALBOOT.md)、[HARDWARE-VERIFICATION.md](docs/HARDWARE-VERIFICATION.md)）

## 构建与启动

1. 先阅读 [UniXNU 构建指南](https://unixnu.com/zh/building) 与 [设备仓库文档](https://unixnu.com/zh/porting/device-repository)。
2. 从你自己的小米 17 Ultra 提取 `proprietary-files.txt` 列出的厂商固件至本地 `.cache/firmware/`（已加入 `.gitignore`），并在本地准备好苹果 IPSW 输入。
3. 复制 `local.toml.example` 为 `local.toml`，按需配置本地源码覆盖路径。
4. 在同级 `UniXNU` 主仓库目录中执行解析与记录校验：

```sh
./unixnu defconfig nezha_ios27_defconfig -D ../UniXNU-nezha
./unixnu fetch -D ../UniXNU-nezha
./unixnu status --json -D ../UniXNU-nezha
./unixnu tree -D ../UniXNU-nezha
python3 scripts/porting-record.py check --device ../UniXNU-nezha
```

或在本仓库根目录执行打包脚本：

```sh
./scripts/package.sh --os 27 --unixnu ../UniXNU --check-only
./scripts/package.sh --os 27 --unixnu ../UniXNU
```

使用零刷写临时方式启动（重启自动回到安卓 HyperOS）：

```sh
fastboot boot boot.img
```

关于钉住文件双系统与可选非活动槽位（`boot_b`）引导，请参阅 [docs/DUALBOOT.md](docs/DUALBOOT.md)。

### iOS 27（24A446）框架补丁、Linux 根策略与用户态 TrustCache 工具

1. **旧架构 Format 2 精确基线与框架补丁**：见 [patches/framework/EXACT_BASE_REVISIONS.txt](patches/framework/EXACT_BASE_REVISIONS.txt)，列明 `UniXNU/UniXNU@88604d01` 基线、全部子模块精确 commit 与 `patches/framework/framework.patch` / `native017-userlog.patch` 应用顺序。
2. **纯 Linux 独立 iOS 27（`iPhone14,4` / `24A446`）根策略（`.vroot` + `VROOTB01`）生成工具**（`tools/vroot/`，仅需 Python 3.10+ 与 OpenSSL，无需 macOS）：

```sh
python3 tools/vroot/make_ios27_vroot_bundle.py --gen-key \
  --private-key ./owner-priv.pem --public-key ./owner-pub.pem
python3 tools/vroot/make_ios27_vroot_bundle.py \
  --private-key ./owner-priv.pem --public-key ./owner-pub.pem \
  --os-image /path/to/OS.dmg --systemos-image /path/to/SystemOS.dmg --out-dir ./vroot-out
```

3. **独立用户态 TrustCache v2 扫描与合并工具**（`tools/trustcache/build_trustcache.py`，支持 `scan` / `append` / `pack`）：

```sh
python3 tools/trustcache/build_trustcache.py scan --dir /path/to/userland --out-dir ./tc-out
python3 tools/trustcache/build_trustcache.py append \
  --base /path/to/kernel.macho.trustcache --cdhashes ./tc-out/cdhashes.json --out ./kernel.macho.trustcache.new
```

## 致谢与许可

- [UniXNU 文档站](https://unixnu.com/zh/) · [设备仓库规范](https://unixnu.com/zh/porting/device-repository) · [设备适配记录](https://unixnu.com/zh/porting/records)
- 致谢 [UniXNU](https://github.com/UniXNU/UniXNU)、[UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng)、[Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)、SM8850 社区项目（`pandora`、`myron`）以及 Linux `ath12k` / Mesa Freedreno。
- 本仓库采用 [BSD-2-Clause-Patent](LICENSE) 许可，复用上游源码保留其原始许可声明。
