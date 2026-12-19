# TP-LINK TL-XDR6088 — MaoWrt 刷机与升级说明

- **适用硬件**：TP-LINK TL-XDR6088（`MT7986A` · `512MB / 1GB 自适应` · `128MB SPI-NAND` · `2×2.5G + 4×1G + USB 3.0`）
- **固件文件**：`maowrt-*-tplink-xdr6088-squashfs-sysupgrade.bin`
- **配套引导**：`uboot/fip-mt7986_tplink_tl-xdr608x_SP2-Yuzhii-dhcpd_*.bin`（兼容主流 `hanwckf / Yuzhii0718` 115M 大分区 Web U-Boot）
- **USB 3.0 精简轻 NAS & 共享上网**：已预装 `Samba4` 文件共享、自动挂载（EXT4/exFAT/NTFS3）以及安卓手机 RNDIS / 随身 Wi-Fi 即插即用上网驱动。

## 一、分区要求与刷入方式

- 严格对齐 **`hanwckf / Yuzhii0718` TL-XDR608x 通用 115M 大分区 U-Boot**（`spi-nand0:1024k(bl2),384k(config),640k(factory),1024k(reserved),512k(u-boot-env),1536k(fip),117760k(ubi)`，`ubi@0x500000` 115 MiB），完整支持双 2.5G 口 HNAT 硬件加速与 USB 3.0 精简轻 NAS 套餐。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
