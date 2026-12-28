# 华硕（ASUS）RT-AX89X 帝王蟹 — MaoWrt 系统内升级说明

> **适用范围与风险提示**：本包**仅限已运行兼容 OpenWrt / ImmortalWrt 系统（`qualcommax/ipq807x`）、板名严格为 `asus,rt-ax89x` 且 `UBI_DEV` 分区及卷编号布局一致**的设备系统内升级测试。**不支持华硕原厂固件直刷、救援模式（Firmware Restoration）或未经验证的 U-Boot 首刷**。若 `board_name` 含 `-b1` 或 `-b2`（如 `asus,rt-ax89x-b1` / `asus,rt-ax89x-b2`）、分区/卷序不明或出现任何校验告警，**请立即停止，严禁强制升级（不要强刷）**。

- **适用硬件**：华硕 `RT-AX89X`（升级板名严格为 **`asus,rt-ax89x`** · `IPQ8074` · `1GB RAM` · `256MB NAND` · `1×10G SFP+ + 1×10G RJ45 + 1×1G WAN + 8×1G LAN + 2×USB 3.1 + 温控风扇`）
  - ⚠️ **10G 电口与实测边界说明**：静态设备树中万兆电口 `10g-copper` 引用的 PHY 节点（`/soc@0/mdio1/ethernet-phy@5`，地址 `8`）初始状态为 `disabled`，依赖特定硬件版本与原厂引导程序在启动时动态启用 PHY；硬件版本与引导差异可能影响 `10G` 电口起链路，本构建的双万兆口、无线与 NSS 加速性能尚未实机逐项实测。
- **唯一固件文件**：`maowrt-*-asus-rt-ax89x-squashfs-sysupgrade.bin`（面向 `UBI_DEV` 内 `linux` / `jffs2` 卷的 `sysupgrade-tar` 系统内升级包，不附带 `initramfs` 或 `.trx`，刷前必核完整文件名与 `SHA-256`）

## 一、升级前分区与根卷编号核验步骤

1. **只读核验板名、`UBI_DEV` 分区与 `ubi0_4` 根卷编号**：
   - SSH 登录当前兼容系统，执行 `cat /tmp/sysinfo/board_name` 确认输出严格为 **`asus,rt-ax89x`**（含 `-b1` / `-b2` 请停止）；
   - 执行 `cat /proc/mtd` 与 `ubinfo -a`（不要把 LuCI 允许上传视为分区已经匹配）：
     - 核对 `UBI_DEV` 分区（设备树定义起始 `0x400000`、大小 **`252 MiB`**；构建报告中的 `240 MiB` 仅为编译空间核算参数，勿当作实机分区大小）及剩余可用空间；
     - 核对大写 **`Factory` 校准卷**（含无线射频校准与 MAC 地址）完好且已在电脑本地留有可恢复的离机备份；
     - 核对 **`linux`** 与 **`jffs2`** 卷正常存在，且**根卷 `jffs2` 的卷编号严格对应 `ubi0_4`**（本镜像内核启动参数固定追加 `ubi.block=0,jffs2 root=/dev/ubiblock0_4`，若同名卷分配在不同卷编号则不兼容，请勿刷入）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-asus-rt-ax89x-squashfs-sysupgrade.bin` 与 `SHA-256` 校验值一致；
   - 通过当前兼容系统正常的 LuCI「系统 → 备份与升级」上传升级；**首次跨固件请取消勾选「保留配置」**。
   - **配置迁移提示**：即使在同系固件间保留配置升级，高通 NSS 版包内的 `90-luci-app-fullconenat-sonic` / `99-qca-nss-ecm` 也会关闭系统的软、硬流量分载选项（`flow_offloading=0` / `flow_offloading_hw=0`）并维护 NSS 防火墙规则；升级后请复查防火墙、FullCone 和 WAN 伪装设置，需维持自定义规则的用户请提前备份。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新配置默认采用**空管理密码**和**开放无线**（即便断开 `WAN` 外网，附近无线终端仍可能连入未加密的初始无线）。请在受控环境下**使用千兆电口 `lan1 ~ lan8` 有线连接**（**首次登录请勿依赖 `10g-copper` 万兆电口**），访问 `http://192.168.6.1` 第一时间设置管理员 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络。
- **默认网口与无线**：`lan1 ~ lan8`、`10g-sfp`、`10g-copper` 默认桥接在 `br-lan`，`wan` 为独立千兆 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）。
