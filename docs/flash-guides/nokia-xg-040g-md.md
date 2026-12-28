# 诺基亚贝尔 XG-040G-MD — MaoWrt 万兆光猫系统内升级说明 (`nokia-xg-040g-md`)

> **适用范围与风险提示**：本包仅供**已完成 UBI 分区转换、正在运行兼容 OpenWrt / ImmortalWrt / PonWrt 系统（板名严格为 `nokia,xg-040g-md-ubi`）且 UBI 启动卷与校准卷完整**的诺基亚贝尔 `XG-040G-MD` 系统内升级。**严禁在原厂固件后台或非 UBI 版 `nokia,xg-040g-md` 上直刷本 `.itb` 文件**（本仓库仅提供单一 `sysupgrade.itb`，不提供原厂首刷引导）。板名、UBI 卷、可用容量、离机校准备份或恢复方案有任何一项无法确认，或出现校验告警时，**请立即停止，切勿强制升级，也切勿新建空卷凑齐名称**。

- **适用硬件**：诺基亚贝尔 `XG-040G-MD`（达发四核 `AN7581DT` · `512MB RAM` · `256MB SPI-NAND` · `1×2.5G (EN8811H) + 3×1G + USB 3.0 + USB 2.0` · `XG-PON`）
  - ⚠️ **严格型号与布局隔离**：**仅**适用于四核 `AN7581DT` 的 **`nokia,xg-040g-md-ubi`**（**严禁用于非 UBI 版 `nokia,xg-040g-md`、双核 `AN7583DT` 的 `XG-040G-MF` 及无 USB 的 `XG-040G-TF`**）。
- **严格升级板名**：**仅** `nokia,xg-040g-md-ubi`（及同源变体 `nokia,xg-040g-md-ubi-usb-sfp`）
- **唯一固件文件**：`maowrt-*-nokia-xg-040g-md-squashfs-sysupgrade.itb`（FIT `sysupgrade.itb` 系统内升级包，刷前必核完整文件名与 `SHA-256`）
- **站内参考长文**：[40 元的 2.5G 光猫：诺基亚贝尔 XG-040G-MD 刷机与组网指南](https://mao.fan/article/567)

## 一、升级前 UBI 卷与校准备份核验步骤

1. **只读核验板名、`fit` 启动卷与必需 UBI 基础卷**：
   - SSH 登录当前兼容系统，执行 `cat /tmp/sysinfo/board_name` 确认输出为 **`nokia,xg-040g-md-ubi`**；
   - 执行 `cat /proc/mtd` 与 `ubinfo -a`（切勿把 LuCI 允许上传视为分区已经匹配），确认当前系统使用 `ubi0` 的 **`fit`** 启动卷、可用 UBI 容量充足，且 **`fip`（非空引导链）、`ubootenv`、`ubootenv2`、`bosa`（激光校准数据）、`ri`（出厂 `PON SN` / `MAC` 与校验和）** 六个卷均完整存在，并已在电脑本地保留离机全分区与 `bosa`/`ri` 备份。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-nokia-xg-040g-md-squashfs-sysupgrade.itb` 与 `SHA-256` 校验值一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**跨固件首次转入请取消勾选「保留配置」**（后续若保留配置升级，也请复查防火墙、FullCone 与 WAN 伪装设置）。

## 二、协议支持边界与首次登录安全设置

- **开源 xPON 支持边界**：内置 `airoha-en7581-npu-firmware` NPU 流卸载、`bridger`、`kmod-airoha-xpon`（`kmod-airoha-en7572`）、`luci-app-pon`、`luci-app-iptv`、USB 3.0 轻 NAS（Samba4 / `usbwan`）与 `fullconenat-sonic`。上游驱动支持 **10G `XG-PON`** 线路（传统 1G `GPON` 局端暂不支持）。
- **受控初始化与默认后台**：`lan1 ~ lan4`（`lan1` 为 `2.5G`）桥接为 `br-lan`，`pon0` 为 `WAN`；全新安装默认管理地址 **`http://192.168.6.1`**（账号 `root`，初始密码为空），请在受控有线环境下首次登录后**立即设置 `root` 管理密码**。
