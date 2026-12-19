# 磊科 N30 Pro (MT7981B · 512MB/128MB) — MaoWrt 刷机说明

- **适用硬件**：磊科 Netcore N30 Pro（MT7981B · 512MB RAM · 128MB SPI-NAND · 4×千兆网口）
- **配套引导**：`uboot/fip-mt7981_netcore_n30-pro_SP2-Yuzhii-dhcpd-fixed-parts-multi-layout_*.bin`（默认 `default` 布局：`ubi@0x580000` `114.5 MiB`，采用 `mtkboardboot` 双卷引导，与本包 `sysupgrade-tar` 完全匹配；若之前刷过仅支持 `.itb` 单 `fit` 卷的旧版 U-Boot，请先更新为随包 FIP）
- **前置条件**：刷入随包 `114.5 MiB` `mtkboardboot` U-Boot，并务必提前备份原厂 `Factory` 无线校准分区。
- **完整图文教程**：<https://mao.fan/article/510>

## 一、刷入步骤

1. **U-Boot Web 恢复页面直刷**：
   - 断电按住 `Reset` 键插电约 5~8 秒松开，电脑连 LAN 口访问 U-Boot Web 页面（通常为 `http://192.168.1.1`）；
   - 选择上传 `maowrt-*-netcore-n30-pro-squashfs-sysupgrade.bin`，等待刷写完成自动重启。
2. **LuCI 在线升级**：
   - 已在运行同分区 237 闭源分支或 MaoWrt 时，在 `系统 → 备份与升级` 直接上传 `maowrt-*-netcore-n30-pro-squashfs-sysupgrade.bin` 升级即可（从其他分支切换首次请取消勾选「保留配置」）。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（`root` / 初始密码为空）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）
