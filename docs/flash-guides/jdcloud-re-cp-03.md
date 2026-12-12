# 京东云 无线宝 AX6000 百里 — MaoWrt 刷机与升级说明

- **适用硬件**：京东云 无线宝 AX6000 百里（`MT7986A` · `1GB` · `64GB / 128GB eMMC` · `1×2.5G + 4×1G`）
- **固件文件**：`maowrt-*-jdcloud-re-cp-03-squashfs-sysupgrade.bin`
- **无 USB 极简纯净版**：已剥离全部 USB 冗余驱动，最大化释放内存与可用 `overlay` 空间。

## 一、分区要求与刷入方式

- 适配 **京东云百里 (RE-CP-03) MTK/hanwckf eMMC U-Boot**（1GB 内存 + 64G/128G eMMC，`SquashFS + F2FS` 自动挂载读写分区），U-Boot Web 页面或 LuCI 后台直接刷入 `sysupgrade.bin`。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
