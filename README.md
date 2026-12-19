# MaoWrt — 猫点饭精选路由器纯净定制固件工程

<p align="center">
  <strong>高颜值仪表盘 · 满血无线驱动 · 内置 Tailscale 网页组网 & iStore 商店 · 同内核 TUN/TPROXY 底层 · 零捆绑超大可用空间</strong><br/>
  <a href="https://mao.fan/rom">🌐 MaoWrt 固件中心 (mao.fan/rom)</a> ·
  <a href="https://github.com/huladabang/MaoWrt/releases/latest">📦 下载最新正式版</a> ·
  <a href="https://github.com/huladabang/luci-theme-maofan">🎨 luci-theme-maofan</a> ·
  <a href="https://github.com/huladabang/luci-app-device-gateway">🔀 luci-app-device-gateway</a> ·
  <a href="https://github.com/huladabang/openlist-quark-lite">☁️ openlist-quark-lite</a>
</p>

---

## 一、适配机型矩阵（共 28 款 Wi-Fi 6 / Wi-Fi 7 热门机型，全链路统一 `maowrt-*` 命名）

> **大内存与大闪存版本策略**：
> - **大内存自适应（如磊科 N60 Pro 512MB vs 2GB 版、硬改 1GB 版）**：DRAM 容量由底层 BL2 + U-Boot 在引导时通过 FDT 动态注入内核，**刷入同一份固件即可自动识别全部物理内存**。
> - **大闪存 / 双存储介质专版（如 Cudy TR3000 128MB vs 256MB 版、移动 RAX3000M 64G eMMC 算力版 vs 128M NAND 版）**：因分区表与文件系统不同，均提供**独立专版固件**，吃满全部闪存容量并严防混刷。

| 机型 | Slug (`web_slug`) | 芯片 / 内存 · 闪存 | 上游分支与无线方案 | USB 轻 NAS | 刷机指南 |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **Cudy TR3000 (128MB 标准版)** | `cudy-tr3000` (`tr3000`) | `MT7981B` · 512MB / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/cudy-tr3000.md) |
| **贝锐蒲公英 X1 Pro** | `oray-x1pro` (`oray-x1pro`) | `MT7981B` · 512MB / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/oray-x1pro.md) |
| **磊科 N30 Pro** | `netcore-n30-pro` (`n30pro`) | `MT7981B` · 512MB / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/netcore-n30-pro.md) |
| **磊科 N60 Pro** | `netcore-n60-pro` (`n60pro`) | `MT7986A` · 512MB / 2GB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/netcore-n60-pro.md) |
| **TP-LINK 7DR7299** | `7dr7299` (`7dr7299`) | `MT7988A` · 1GB / 128MB SPI-NAND | 237 `mt798x-mt799x-6.6-mtwifi`（闭源 Wi-Fi 7） | ✅ 启用 | [查看](docs/flash-guides/7dr7299.md) |
| **腾达泰山 BE7200 Ultra** | `tenda-be7200-ultra` (`be7200ultra`) | `MT7987A` · 512MB / 128MB SPI-NAND | 237 `mt798x-mt799x-6.6-mtwifi`（闭源满血 Wi-Fi 7） | 无 USB | [查看](docs/flash-guides/tenda-be7200-ultra.md) |
| **Cudy TR3000 (256MB 大闪存版)** | `cudy-tr3000-256m` (`tr3000-256m`) | `MT7981B` · 512MB / 256MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/cudy-tr3000-256m.md) |
| **小米 AX3000T** | `xiaomi-ax3000t` (`ax3000t`) | `MT7981B` · 256MB / 512MB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/xiaomi-ax3000t.md) |
| **新华三 H3C NX30 Pro** | `h3c-nx30-pro` (`nx30pro`) | `MT7981B` · 256MB / 512MB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/h3c-nx30-pro.md) |
| **中国移动 RAX3000M (64G eMMC 算力版)** | `cmcc-rax3000m-emmc` (`rax3000m-emmc`) | `MT7981B` · 512MB / 1GB 自适应 / 64GB eMMC | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/cmcc-rax3000m-emmc.md) |
| **中国移动 RAX3000M (128M NAND 普通版)** | `cmcc-rax3000m-nand` (`rax3000m-nand`) | `MT7981B` · 512MB / 1GB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/cmcc-rax3000m-nand.md) |
| **GL.iNet GL-MT3000** | `glinet-mt3000` (`gl-mt3000`) | `MT7981B` · 512MB / 256MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/glinet-mt3000.md) |
| **小米 WR30U** | `xiaomi-wr30u` (`wr30u`) | `MT7981B` · 256MB / 512MB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/xiaomi-wr30u.md) |
| **奇虎 360 T7** | `qihoo-360t7` (`360t7`) | `MT7981B` · 256MB / 512MB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/qihoo-360t7.md) |
| **JCG Q30 Pro** | `jcg-q30-pro` (`q30pro`) | `MT7981B` · 256MB / 512MB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/jcg-q30-pro.md) |
| **红米 AX6000** | `redmi-ax6000` (`rax6000`) | `MT7986A` · 512MB / 1GB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/redmi-ax6000.md) |
| **锐捷天蝎 X60 Pro** | `ruijie-x60-pro` (`x60pro`) | `MT7986A` · 512MB / 1GB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/ruijie-x60-pro.md) |
| **GL.iNet GL-MT6000 (Flint 2)** | `glinet-mt6000` (`gl-mt6000`) | `MT7986A` · 1GB / 8GB eMMC | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/glinet-mt6000.md) |
| **TP-LINK TL-XDR6088** | `tplink-xdr6088` (`xdr6088`) | `MT7986A` · 512MB / 1GB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/tplink-xdr6088.md) |
| **TP-LINK TL-XDR6086** | `tplink-xdr6086` (`xdr6086`) | `MT7986A` · 512MB / 1GB 自适应 / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/tplink-xdr6086.md) |
| **京东云 无线宝 AX6000 百里** | `jdcloud-re-cp-03` (`jdcloud-baili`) | `MT7986A` · 1GB / 64GB / 128GB eMMC | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/jdcloud-re-cp-03.md) |
| **华硕 TUF-AX4200 (小旋风)** | `asus-tuf-ax4200` (`tuf-ax4200`) | `MT7986A` · 512MB / 256MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/asus-tuf-ax4200.md) |
| **华硕 TUF-AX6000** | `asus-tuf-ax6000` (`tuf-ax6000`) | `MT7986A` · 512MB / 256MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | ✅ 启用 | [查看](docs/flash-guides/asus-tuf-ax6000.md) |
| **安博通 ABT ASR3000** | `abt-asr3000` (`asr3000`) | `MT7981B` · 256MB / 128MB SPI-NAND | 237 `openwrt-24.10-6.6`（闭源满血 `mtwifi`） | 无 USB | [查看](docs/flash-guides/abt-asr3000.md) |
| **GL.iNet GL-MT3600BE** | `glinet-mt3600be` (`gl-mt3600be`) | `MT7987A` · 512MB / 512MB SPI-NAND | `immortalwrt/master`（开源主线 Wi-Fi 7 + WED） | ✅ 启用 | [查看](docs/flash-guides/glinet-mt3600be.md) |
| **京东云 无线宝 AX1800 Pro 亚瑟** | `jdcloud-ax1800-pro` (`jdcloud-arthur`) | `IPQ6000` · 512MB / 64GB / 128GB eMMC | `VIKINGYFY/immortalwrt`（`ath11k` + NSS 满血硬加速） | ✅ 启用 | [查看](docs/flash-guides/jdcloud-ax1800-pro.md) |
| **京东云 无线宝 AX6600 雅典娜** | `jdcloud-ax6600` (`jdcloud-athena`) | `IPQ6010` · 1GB / 64GB / 128GB eMMC | `VIKINGYFY/immortalwrt`（`ath11k` + NSS 满血硬加速 + 点阵屏） | ✅ 启用 | [查看](docs/flash-guides/jdcloud-ax6600.md) |
| **小米（MI）万兆路由器** | `xiaomi-be10000` (`be10000`) | `IPQ9570` · 2GB / 256MB SPI-NAND | `VIKINGYFY/immortalwrt`（`ath12k` Wi-Fi 7 + PPE 万兆硬加速） | ✅ 启用 | [查看](docs/flash-guides/xiaomi-be10000.md) |

---

## 二、默认登录与开箱配置

- **后台管理地址**：`http://192.168.6.1`
- **管理员账号 / 密码**：`root` / **初始密码为空**
- **默认无线 SSID**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时设置）
- **软件源兼容**：已预置 `default-settings-chn` 智能调度至国内高校开源镜像（北大 / 南大 / 交大等），保持 ImmortalWrt 官方 `opkg` / `apk` 软件源 100% 原生可用。

---

## 三、MaoWrt 标准内置配方与纯净合规红线

1. **猫点饭自研核心生态（每次构建自动拉取最新版）**：
   - `luci-theme-maofan` + `luci-app-maofan` + `maofan-data` + `maofan-stun`（现代极简仪表盘 + 纯 C 原生 STUN NAT 类型探测）
   - `luci-app-device-gateway`（局域网按设备分配固定 IPv4 / 旁路由网关 / DNS）
   - `quark-webdav-lite`（仅 ~2.4MB 极轻量夸克网盘 WebDAV 挂载）
2. **通用刚需组件**：
   - **Web & 商店**：`luci-ssl-openssl`、`luci-app-package-manager`、**`luci-app-store`（iStore 应用商店，支持拖拽离线包一键安装）**
   - **异地组网 & 完整底层内核模块**：`tailscale` + **`luci-app-tailscale-community`（`VPN → Tailscale` 中文网页管理界面）**，**同源同版本编译内置 `kmod-tun`、`kmod-nft-tproxy`、`kmod-inet-diag`、`kmod-nft-fullcone`**，以及 `dnsmasq-full`、`ip-full`、`curl`、`ca-bundle`、`bash`、`unzip`——后续按需扩展任何网络工具均无内核版本报错。
   - **实用运维工具**：`luci-app-nlbwmon`、`luci-app-ttyd`、`luci-app-filemanager`、`luci-app-upnp`（`miniupnpd-nftables`）、`openssh-sftp-server`、`htop`、`jq`、`kmod-mtd-rw`。
3. **带 USB 机型极简套餐（`configs/usb-lite.config`）**：
   - **轻 NAS 文件共享**：`kmod-usb3`、`uas`、`ext4`、`exfat`、`ntfs3`、`automount`、`autosamba`、`luci-app-samba4`（剔除 `e2fsprogs`、`lsblk`、`usbutils` 等大体积非必需工具）。
   - **即插即用 USB 共享上网**：`kmod-usb-net-rndis` + `cdc-ether` + `cdc-ncm`，内置 `usbwan` 自动故障切换/即插即用热插拔支持，插安卓手机开 USB 共享或插 4G/5G 随身 Wi-Fi 即可直接上网。
4. **CI 合规与体积门禁（`scripts/verify_build.py`）**：
   - 严禁预装任何代理/翻墙插件（`openclash` / `passwall` / `homeproxy` / `ssr-plus` / `daed` / `nikki` 等）及 `ruby` 运行时；CI 自动扫描 `.manifest` 与 `unsquashfs` RootFS，违规或 `overlay` 低于安全阈值直接阻断构建。

---

## 四、分层工程架构与新机型 3 步接入指南

```text
MaoWrt/
├── devices.json                    # 全机型元数据矩阵与构建参数唯一真相源
├── configs/
│   ├── common.config               # 全机型通用核心生态与防臃肿黑名单
│   ├── usb-lite.config             # 带 USB 机型轻 NAS + USB 共享上网精简包
│   ├── no-usb.config               # 无 USB 机型剥离项
│   ├── platforms/*.config          # 平台无线驱动与硬件加速层 (237 mtwifi / mtwifi7 / mainline mt76)
│   └── devices/<slug>.config       # 单机型 Target Profile 与射频前端配置
├── files/                          # 统一 uci-defaults (99-maowrt-defaults) 与 USB WAN 热插拔脚本
├── patches/                        # 分支级设备树与驱动热修复补丁 (X1 Pro 分区/MAC、高通 ath11k 开放 Wi-Fi NSS 授权等)
├── docs/
│   ├── PITFALLS.md                 # 跨平台底层驱动与构建避坑规范 (新增机型/新上游分支必读)
│   └── flash-guides/               # 按机型归档的刷机说明
└── scripts/
    ├── build.sh                    # 本地容器 / GitHub Actions 统一编译脚本
    ├── verify_build.py             # 合规红线、RootFS 文件与 128MB 闪存 Overlay 空间门禁
    └── package_release.py          # 规范重命名、SHA256SUMS 与 mao.fan/rom 结构化 manifest.json 打包器
```

**新增一款新机型只需 3 步**：
1. 在 `configs/devices/<new-slug>.config` 写入对应的 `CONFIG_TARGET_..._DEVICE_<profile>=y`；
2. 在 `devices.json` 新增一条机型配置（指定 `source_group`、`platform_config`、`usb_lite: true/false` 与 `ubi_size_mib`）；
3. 新增 `docs/flash-guides/<new-slug>.md` 刷机说明并推送——GitHub Actions 矩阵会自动读取 `devices.json` 并纳入并行编译与 `manifest.json` 发布！

---

## 五、自动构建与 `mao.fan/rom` 对接说明

- **定期自动构建**：每北京时间 **每月 1 日与 15 日凌晨 03:00** 自动拉取上游源码及猫点饭主题/插件最新提交，矩阵并行编译全部机型并通过门禁后发布 GitHub Release。
- **手动按需触发**：支持在 GitHub Actions `Build & Release MaoWrt` 页面通过 `workflow_dispatch` 选择编译 **`all`（全量机型）** 或 **任意单款机型**，并可自由开关是否发布到 Releases。
- **`mao.fan/rom` 永久清单直链**：
  `https://github.com/huladabang/MaoWrt/releases/latest/download/manifest.json`

---

## 六、开源致谢

- [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) & [OpenWrt](https://github.com/openwrt/openwrt)
- [padavanonly/immortalwrt-mt798x-6.6](https://github.com/padavanonly/immortalwrt-mt798x-6.6) (237 大佬联发科闭源无线与大功率仓库)
- [VIKINGYFY/immortalwrt](https://github.com/VIKINGYFY/immortalwrt) (高通 IPQ60xx NSS / IPQ95xx PPE 硬件加速仓库)
- [Yuzhii0718/bl-mt798x-dhcpd](https://github.com/Yuzhii0718/bl-mt798x-dhcpd) & [hanwckf/bl-mt798x](https://github.com/hanwckf/bl-mt798x) (MT798x 多布局 Web + DHCP U-Boot)
- [linkease/istore](https://github.com/linkease/istore) & [Tokisaki-Galaxy/luci-app-tailscale-community](https://github.com/Tokisaki-Galaxy/luci-app-tailscale-community)
