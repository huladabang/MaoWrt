# GL.iNet GL-BE6500 — MaoWrt 刷机与升级说明

- **适用硬件**：GL.iNet GL-BE6500（`IPQ5322 + QCN9274` · `1GB RAM` · `512MB SPI-NAND` · `5×2.5G (RTL8372N + RTL8221B)` + `USB 3.0` + 温控 PWM 风扇）
- **固件文件（纯固件单包）**：
  - `maowrt-*-glinet-be6500-squashfs-sysupgrade.bin`（**唯一正式升级固件包**，本仓库不提供引导文件）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + `Qualcomm PPE` 硬件流量卸载与硬件 QoS（`luci-app-qca-ppe-qos`）、`RTL8372N` 5×2.5G DSA 驱动、主动 PWM 温控风扇驱动、双频 Wi-Fi 7 `BE6500` (`ath12k`)、`SONiC FullCone NAT1` 及精简 USB 3.0 轻 NAS / 共享上网套餐。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

1. **U-Boot / 系统后台升级**：支持 `sysupgrade.bin` 的 U-Boot 恢复环境，或已在运行同板名（`gl.inet,gl-be6500` / `glinet,gl-be6500`）开源 OpenWrt / ImmortalWrt / MaoWrt 的设备，可直接在「系统 → 备份与升级」上传 **`maowrt-*-glinet-be6500-squashfs-sysupgrade.bin`** 刷入（首次跨固件切换请取消勾选「保留配置」，升级脚本会自动清理遗留 `ubi_rootfs` 卷）。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan4` 为 4×2.5G `LAN`，`wan` 为 1×2.5G `WAN`
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时设置密码）
