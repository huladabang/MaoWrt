# 京东云 无线宝 BE6500 赵云 (JDCloud RE-CS-06) — MaoWrt 刷机与升级说明

- **适用硬件**：京东云无线宝 BE6500 赵云（`RE-CS-06` · `IPQ5322 + QCN9274` · `1GB RAM` · `128GB eMMC` · `4×2.5G (QCA8386) + USB 3.0`）
- **固件文件（纯固件单包）**：
  - `maowrt-*-jdcloud-be6500-squashfs-sysupgrade.bin`（**唯一正式固件包**，本仓库不提供第三方 U-Boot 与分区表）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + `Qualcomm PPE` 硬件流量卸载与硬件 QoS（`luci-app-qca-ppe-qos`）、双频 Wi-Fi 7 `BE6500` (`ath12k` + `MLO` 共享内存池)、`SONiC FullCone NAT1`、双 GPT 分区表自适应（兼容 `ext4` 与扩容 `F2FS` `rootfs`）以及精简 USB 3.0 轻 NAS / 共享上网套餐。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

1. **Web U-Boot 刷入**：若本机已自行刷入支持 `sysupgrade.bin` 格式的 `RE-CS-06` 第三方 Web U-Boot（任何改引导或分区操作前请务必完整备份 `0:ART`、`0:MIBIB`、`0:APPSBL` 等原厂分区），进入 U-Boot Web 恢复页直接上传 `maowrt-*-jdcloud-be6500-squashfs-sysupgrade.bin` 刷入即可。
2. **LuCI 后台在线升级**：已在运行同板名（`jdcloud,re-cs-06`）OpenWrt / ImmortalWrt / MaoWrt 的设备，直接在后台「系统 → 备份与升级」上传 `maowrt-*-jdcloud-be6500-squashfs-sysupgrade.bin`（跨固件首次切换请取消勾选「保留配置」）。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan3` 为 2.5G `LAN`，`wan` 为 2.5G `WAN`
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时设置密码）
