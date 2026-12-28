# 小米路由器 BE6500 (RN02) — MaoWrt 刷机与升级说明

- **适用硬件**：小米路由器 BE6500（型号 `RN02` / 板型 `AP-MI01.2` · `IPQ5312 + QCN9274` · `512MB RAM` · `128MB SPI-NAND` · `4×2.5G (QCA8386)` · **注意非 BE6500 Pro**）
- **固件文件（纯固件单包）**：
  - `maowrt-*-xiaomi-be6500-squashfs-sysupgrade.bin`（**唯一正式固件包**，本仓库不提供第三方 U-Boot 与 `MIBIB` 分区表）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + `Qualcomm PPE` 硬件流量卸载与硬件 QoS（`luci-app-qca-ppe-qos`）、双频 Wi-Fi 7 `BE6500` (`ath12k` + `cma=0` 独立 MLO 内存池优化，512MB 内存充裕稳定)、`SONiC FullCone NAT1`。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

> **前提说明**：小米 BE6500 原厂 32 位引导无法直接启动 64 位开源 `FIT` 系统，首次刷机前需先自行完成原厂全分区完整备份（含 `0:ART`、`bdata`、`0:MIBIB`、`0:APPSBL`）并刷入适配本机闪存颗粒的扩容 `MIBIB` + 第三方 Web U-Boot（本包不附带引导文件）。

1. **Web U-Boot 刷入**：在支持 `sysupgrade.bin`（`sysupgrade-tar`）格式的第三方 Web U-Boot 恢复界面（`http://192.168.1.1`）上传 **`maowrt-*-xiaomi-be6500-squashfs-sysupgrade.bin`** 刷写。
2. **LuCI 后台在线升级**：已在运行同板名（`xiaomi,be6500`）开源 `qualcommbe/ipq53xx` 系统的机器，直接在后台「系统 → 备份与升级」上传 **`maowrt-*-xiaomi-be6500-squashfs-sysupgrade.bin`** 即可（跨固件首次切换请取消勾选「保留配置」）。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan3` 为 2.5G `LAN`，`wan` 为 2.5G `WAN`
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时设置密码）
