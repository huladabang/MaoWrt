# GL.iNet GL-MT3000 — MaoWrt 刷机与升级说明

- **适用硬件**：GL.iNet GL-MT3000（`MT7981B` · `512MB` · `256MB SPI-NAND` · `1×2.5G WAN + 1×1G LAN + USB 3.0`）
- **固件文件**：`maowrt-*-glinet-mt3000-squashfs-sysupgrade.bin`
- **USB 3.0 精简轻 NAS & 共享上网**：已预装 `Samba4` 文件共享、自动挂载（EXT4/exFAT/NTFS3）以及安卓手机 RNDIS / 随身 Wi-Fi 即插即用上网驱动。

## 一、分区要求与刷入方式

- 原生兼容 **GL-MT3000 原厂自带 U-Boot**（240.5 MiB 大 UBI 分区，无需刷第三方 U-Boot），已内置 PWM 主动散热风扇温控驱动与 USB 3.0 精简轻 NAS，可直接从原厂 U-Boot（`192.168.1.1`）或不保留配置刷入 `sysupgrade.bin`。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
