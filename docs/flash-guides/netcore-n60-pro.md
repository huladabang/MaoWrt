# 磊科 N60 Pro (MT7986A 大功率版 · 双 2.5G + USB 3.0) — MaoWrt 刷机说明

- **适用硬件**：磊科 Netcore N60 Pro（MT7986A + MT7975 独立前端大功率版 · 512MB RAM · 128MB SPI-NAND · 双 2.5G + 3×千兆 + USB 3.0）
  - ⚠️ **注意**：仅适用于 **N60 Pro（双 2.5G + USB 3.0）**，请勿与标准版 N60（单 2.5G 无 USB）混刷！
- **前置条件**：已刷入适配 `netcore_n60-pro`（`114.5 MiB` UBI）的不死 U-Boot，并已备份原厂 `Factory` 无线校准分区。
- **完整图文教程**：<https://mao.fan/article/333>

## 一、刷入步骤

1. **U-Boot Web 恢复页面直刷**：
   - 断电按住 `Reset` 键插电约 5~8 秒进入 U-Boot Web 页面（`http://192.168.1.1`），上传 `maowrt-*-netcore-n60-pro-squashfs-sysupgrade.bin` 刷入。
2. **LuCI 在线升级**：
   - 已在运行 MaoWrt 或 237 闭源分支时，进入 `系统 → 备份与升级` 上传 `maowrt-*-netcore-n60-pro-squashfs-sysupgrade.bin` 即可（若从开源 `mt76` 分支切换过来，首次请务必取消勾选「保留配置」）。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（`root` / 初始密码为空）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，内置 237 MT7975 大功率驱动配置）
- **USB 3.0 轻 NAS 与共享上网**：已内置极简 Samba4 自动共享与安卓 RNDIS / 随身 Wi-Fi `usbwan` 即插即用联网。
