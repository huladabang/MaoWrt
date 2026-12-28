# GL.iNet GL-AXT1800 (Slate AX) — MaoWrt 系统内升级说明

> **适用范围与风险提示**：本包仅供**已运行兼容 OpenWrt / ImmortalWrt 系统（`qualcommax/ipq60xx`）、板名为 `glinet,gl-axt1800`（或兼容历史板名 `glinet,axt1800`）且 SMEM 分区与 UBI 根卷布局一致**的 `GL-AXT1800` 系统内升级测试。**不支持原厂固件直刷及未经验证的原厂/第三方 Web U-Boot 首刷**（请勿在 U-Boot 网页中上传本包）。升级前请确认已离机保存可恢复的关键分区备份（`0:art`、`0:MIBIB`、`0:APPSBL` 等）；遇到**板名不符、旧系统拒绝校验、分区/卷序不明或任何校验告警**时请立即停止，切勿强制升级。

- **适用硬件**：GL.iNet `GL-AXT1800`（Slate AX 便携路由 · `IPQ6000` · `512MB RAM` · `128MB NAND` · `2×1G LAN + 1×1G WAN + USB 3.0 + MicroSD/TF + PWM 温控风扇`）
  - ⚠️ **历史板名与型号隔离说明**：镜像元数据收录了 `glinet,gl-axt1800` 与历史旧板名 `glinet,axt1800`（新包刷入运行后的板名统一为 **`glinet,gl-axt1800`**），但旧系统仍须具备一致的 UBI 分区布局且由旧系统正常校验接受；**严禁用于桌面款 `GL-AX1800 (Flint)`、`和目 AX18`、`Redmi AX5` 或 `360 V6`**！
- **唯一固件文件**：`maowrt-*-glinet-axt1800-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包，不附带 U-Boot，刷前必核完整文件名与 `SHA-256`）

## 一、升级前同布局核验与系统内升级步骤

1. **在当前兼容系统中只读核对板名、活动 UBI 槽位、`ubi0_1` 根卷与真实剩余空间**：
   - SSH 执行 `cat /tmp/sysinfo/board_name` 确认输出严格为 **`glinet,gl-axt1800`** 或 **`glinet,axt1800`**；
   - 本镜像从 `SMEM` 获取分区，内核固定挂载 **`root=/dev/ubiblock0_1`**，升级脚本会参考当前 `ubi0` 对应的活动 MTD 分区（`rootfs` 或 `rootfs_1`）。请执行 `cat /proc/mtd` 与 `ubinfo -a`（切勿把 LuCI 允许上传视为分区已经匹配，也不要仅凭总闪存 `128 MB` 或构建报告估算值 `108 MiB` 判定兼容）：核实 `0:art` 存在、当前根卷对应 **`ubi0_1`**、引导路径匹配且活动 UBI 分区真实可用空间充足（旧小分区、非标准卷序或分区不明请停止）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-glinet-axt1800-squashfs-sysupgrade.bin` 与 `SHA-256` 校验值一致；
   - 只使用当前兼容系统正常的 LuCI「系统 → 备份与升级」入口上传升级；**首次跨固件请取消勾选「保留配置」**。
   - **配置迁移提示**：即使在同系固件间保留配置升级，高通 NSS 版包内的 `90-luci-app-fullconenat-sonic` / `99-qca-nss-ecm` 也会关闭系统的软、硬流量分载选项（`flow_offloading=0` / `flow_offloading_hw=0`）并维护 NSS 防火墙规则；升级后请复查防火墙、FullCone 与 WAN 伪装设置，需维持自定义规则的用户请提前备份。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新配置默认采用**空管理密码**和**开放无线**（即便断开 `WAN` 口，附近无线终端仍可能接入未加密的初始无线）。请在受控环境下通过有线连接千兆 `LAN` 口（`lan1` / `lan2`），访问 `http://192.168.6.1` 第一时间设置管理员 `root` 密码和 Wi-Fi 加密密码后，再接入其他网络。
- **默认网口与外设**：`lan1`、`lan2` 为千兆 `LAN`，`wan` 为千兆 `WAN`；内置 PWM 温控风扇、USB 3.0 / MicroSD 存储挂载（Samba4 轻 NAS）与 `usbwan`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）。
