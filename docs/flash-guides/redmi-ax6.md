# Redmi 红米路由器 AX6 — MaoWrt 刷机与升级说明

- **适用硬件**：Redmi 红米路由器 AX6（`IPQ8071A` · `512MB RAM` · `128MB NAND` · `4×1G` · `2×2 2.4G + 4×4 160MHz 5G`）
- **分区布局**：**OpenWrt 标准单大分区扩容布局 (`redmi_ax6`)** —— `35.75MB ubi_kernel` 独立内核分区 + **`82.125MB rootfs` 大容量 UBI 分区**（非第三方改版 U-Boot 布局，亦非 `-stock` 小分区布局）。
- **固件文件（纯固件单包）**：
  - `maowrt-*-redmi-ax6-squashfs-sysupgrade.bin`（**唯一正式升级固件包**，不附带 U-Boot 或过渡镜像）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + **高通满血 NSS 硬件加速**（已内置开放 Wi-Fi `STA_AUTHORIZED` NSS 节点授权修复补丁）+ `SONiC FullCone NAT1`。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

1. **已处于 OpenWrt / ImmortalWrt 标准扩容布局 (`redmi,ax6`)**：直接在 LuCI 后台「系统 → 备份与升级」上传 **`maowrt-*-redmi-ax6-squashfs-sysupgrade.bin`**（跨固件首次切换请取消勾选「保留配置」）。
2. **已刷支持同布局 `sysupgrade.bin` 的引导 / 临时系统**：在完整备份 `0:ART`、`bdata`、`0:MIBIB` 前提下，于标准 `redmi_ax6` 临时系统或兼容引导环境中刷入本 **`maowrt-*-redmi-ax6-squashfs-sysupgrade.bin`**。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan3` 为千兆 `LAN`，`wan` 为千兆 `WAN`
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时设置密码）
