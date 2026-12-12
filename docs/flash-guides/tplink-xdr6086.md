# TP-LINK TL-XDR6086 — MaoWrt 刷机与升级说明

- **适用硬件**：TP-LINK TL-XDR6086（`MT7986A` · `512MB / 1GB 自适应` · `128MB SPI-NAND` · `2×2.5G + 3×1G`）
- **固件文件**：`maowrt-*-tplink-xdr6086-squashfs-sysupgrade.bin`
- **无 USB 极简纯净版**：已剥离全部 USB 冗余驱动，最大化释放内存与可用 `overlay` 空间。

## 一、分区要求与刷入方式

- 适配 **TL-XDR6086 120M 单大分区 U-Boot**（`ubi@0x580000` 120 MiB），已针对无物理 USB 接口剥离 USB 冗余组件，剩余可用空间超 `80 MiB`。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
