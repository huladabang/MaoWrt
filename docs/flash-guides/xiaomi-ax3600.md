# 小米 AIoT 路由器 AX3600 — MaoWrt 刷机与升级说明

- **适用硬件**：小米 AIoT 路由器 AX3600（`IPQ8071A + QCA9887 AIoT` · `512MB RAM` · `256MB NAND` · `4×1G`）
- **分区布局**：**OpenWrt 标准单大分区扩容布局 (`xiaomi_ax3600`)** —— `35.75MB ubi_kernel` 独立内核分区 + **`210.25MB rootfs` 超大 UBI 分区**（剩余可用 `overlay` 高达 `~174MB`，非第三方改版 U-Boot 或 `-stock` 布局）。
- **固件文件（纯固件单包）**：
  - `maowrt-*-xiaomi-ax3600-squashfs-sysupgrade.bin`（**唯一正式升级固件包**，不附带 U-Boot 或过渡镜像）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + **高通满血 NSS 硬件加速**（内置开放 Wi-Fi NSS 授权修复补丁）+ `SONiC FullCone NAT1` + 独立 `QCA9887` AIoT 射频驱动（默认设为 `MaoWrt-IoT` 关闭待命，避免手机误连 1×1 Wi-Fi 5 降速，可在后台随时一键开启）。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

1. **已处于 OpenWrt / ImmortalWrt 标准扩容布局 (`xiaomi,ax3600`)**：直接在后台「系统 → 备份与升级」上传 **`maowrt-*-xiaomi-ax3600-squashfs-sysupgrade.bin`**（跨固件首次切换请取消勾选「保留配置」）。
2. **已刷支持同布局 `sysupgrade.bin` 的引导 / 临时系统**：在完整备份 `0:ART`、`bdata`、`0:MIBIB` 前提下，于标准 `xiaomi_ax3600` 临时系统或兼容引导环境中刷入本 **`maowrt-*-xiaomi-ax3600-squashfs-sysupgrade.bin`**。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan3` 为千兆 `LAN`，`wan` 为千兆 `WAN`
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：主 Wi-Fi 6 射频为 `MaoWrt-2.4G` / `MaoWrt-5G`（默认开启、无密码）；独立 AIoT 射频为 `MaoWrt-IoT`（默认关闭，按需启用）
