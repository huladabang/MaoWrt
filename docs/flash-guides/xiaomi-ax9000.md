# 小米路由器 AX9000 — MaoWrt 刷机与升级说明

- **适用硬件**：小米路由器 AX9000（`IPQ8072A + QCN9074 4×4 160MHz 5.8G + QCA9887 AIoT` · `1GB RAM` · `256MB NAND` · `1×2.5G + 4×1G + USB 3.0 + 主动散热风扇`）
- **分区布局**：**OpenWrt 标准单大分区扩容布局 (`xiaomi_ax9000`)** —— `56.0MB ubi_kernel` 独立内核分区 + **`182.5MB rootfs` 超大 UBI 分区**（剩余可用 `overlay` 约 `~137.7MB`，非第三方改版 U-Boot 或 `-stock` 布局）。
- **固件文件（纯固件单包）**：
  - `maowrt-*-xiaomi-ax9000-squashfs-sysupgrade.bin`（**唯一正式升级固件包**，不附带 U-Boot 或过渡镜像）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + **高通满血 NSS 硬件加速**（内置开放 Wi-Fi NSS 授权修复补丁）+ 三频电竞 Wi-Fi 6（`2.4G` + `5.2G` + `QCN9074 5.8G 4804Mbps`）+ `EMC2305` 智能温控风扇 + `QCA8081` 2.5G 网口 + `SONiC FullCone NAT1` + 精简 USB 3.0 轻 NAS / 共享上网套餐。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

1. **已处于 OpenWrt / ImmortalWrt 标准扩容布局 (`xiaomi,ax9000`)**：直接在后台「系统 → 备份与升级」上传 **`maowrt-*-xiaomi-ax9000-squashfs-sysupgrade.bin`**（跨固件首次切换请取消勾选「保留配置」）。
2. **已刷支持同布局 `sysupgrade.bin` 的引导 / 临时系统**：在完整备份 `0:ART`、`bdata`、`0:MIBIB` 前提下，于标准 `xiaomi_ax9000` 临时系统或兼容引导环境中刷入本 **`maowrt-*-xiaomi-ax9000-squashfs-sysupgrade.bin`**。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan4` 为 4×1G `LAN`，`wan` 为 1×2.5G `WAN`（可在后台自由互换）
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G` (5.2G) / `MaoWrt-5.8G` (5.8G 电竞频段)，初始开放无密码；独立 `QCA9887` AIoT 射频为 `MaoWrt-IoT`（默认关闭，防止终端误连降速，可按需开启）
