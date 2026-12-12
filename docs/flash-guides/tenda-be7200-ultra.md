# 腾达泰山 BE7200 Ultra / BE12 Pro (MT7987A · Wi-Fi 7) — MaoWrt 刷机说明

- **适用硬件**：腾达泰山 BE7200 Ultra（海外/设备代号 `tenda_be12-pro`，MT7987A + MT7992E · 512MB RAM · 128MB SPI-NAND · 1×2.5G + 3×千兆）
- **分区说明**：独立 `6 MiB` Kernel 分区 + `90 MiB` UBI 分区（主线 Linux 6.18 + `mt76` Wi-Fi 7 + Firewall4 硬件流卸载 & WED）
- **前置条件**：已按教程备份原厂分区并刷入 `tenda_be12-pro` 适配 U-Boot。
- **完整图文教程**：<https://mao.fan/article/495>

## 一、刷入步骤

1. **U-Boot Web 恢复页面直刷**：
   - 断电按住 `Reset` 键插电进入 U-Boot Web 页面（`http://192.168.1.1`），上传 `maowrt-*-tenda-be7200-ultra-squashfs-sysupgrade.bin` 刷入。
2. **LuCI 在线升级**：
   - 已在运行 ImmortalWrt `master`（`tenda_be12-pro`）或 MaoWrt 时，进入 `系统 → 备份与升级` 直接上传 `maowrt-*-tenda-be7200-ultra-squashfs-sysupgrade.bin` 升级（首次跨固件切换建议取消勾选「保留配置」）。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（`root` / 初始密码为空）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）
- **软件包管理**：基于 ImmortalWrt 新一代 `apk` 包管理器，已预置国内高速智能镜像源。
