# 小米 AX3000T — MaoWrt 刷机与升级说明

- **适用硬件**：小米 AX3000T（`MT7981B` · `256MB / 512MB 自适应` · `128MB SPI-NAND` · `4×1G Ethernet`）
- **固件文件**：`maowrt-*-xiaomi-ax3000t-squashfs-sysupgrade.bin`
- **无 USB 极简纯净版**：已剥离全部 USB 冗余驱动，最大化释放内存与可用 `overlay` 空间。

## 一、分区要求与刷入方式

- 适配国内主流 **hanwckf 112M NMBM 大分区 U-Boot（`mtkuboot` 布局）**，首次从 U-Boot Web 页面（`192.168.1.1`）可刷入 `factory.bin` 或 `sysupgrade.bin`，后续 LuCI 后台在线升级使用 `sysupgrade.bin`。请勿在官方非 NMBM `.itb` U-Boot 下混刷。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
