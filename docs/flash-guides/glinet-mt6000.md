# GL.iNet GL-MT6000 (Flint 2) — MaoWrt 刷机与升级说明

- **适用硬件**：GL.iNet GL-MT6000 (Flint 2)（`MT7986A` · `1GB` · `8GB eMMC` · `2×2.5G + 4×1G + USB 3.0`）
- **固件文件**：`maowrt-*-glinet-mt6000-squashfs-sysupgrade.bin`
- **USB 3.0 精简轻 NAS & 共享上网**：已预装 `Samba4` 文件共享、自动挂载（EXT4/exFAT/NTFS3）以及安卓手机 RNDIS / 随身 Wi-Fi 即插即用上网驱动。

## 一、分区要求与刷入方式

- 原生兼容 **GL-MT6000 原厂自带 U-Boot 免拆直刷**（1GB 内存 + 8GB eMMC 超大空间，双 2.5G + USB 3.0 精简轻 NAS），原厂后台不保留配置或进入原厂 U-Boot（`192.168.1.1`）上传 `sysupgrade.bin` 即可。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
