# 华硕 TUF-AX4200 (小旋风) — MaoWrt 刷机与升级说明

- **适用硬件**：华硕 TUF-AX4200 (小旋风)（`MT7986A` · `512MB` · `256MB SPI-NAND` · `1×2.5G WAN + 4×1G LAN + USB 3.0`）
- **固件文件**：
  - `1_initramfs/maowrt-*-asus-tuf-ax4200-initramfs-kernel.bin`（**首次从华硕原厂固件刷入 / 救援引导镜像**）
  - `maowrt-*-asus-tuf-ax4200-squashfs-sysupgrade.bin`（**MaoWrt 正式版持久化固件**）
- **USB 3.0 精简轻 NAS & 共享上网**：已预装 `Samba4` 文件共享、自动挂载（EXT4/exFAT/NTFS3）以及安卓手机 RNDIS / 随身 Wi-Fi 即插即用上网驱动。

## 一、分区要求与刷入方式

- 适配 **华硕 TUF-AX4200 原厂 `UBI_DEV` 分区布局**（免刷第三方 U-Boot，256MB 大闪存 + 2.5G 网口 + USB 3.0 精简轻 NAS，专用 `AX4200` 射频参数）。
- **首次从华硕原厂切换步骤**：先通过 TFTP / 华硕官方救援工具引导随包附带的 `1_initramfs/maowrt-*-asus-tuf-ax4200-initramfs-kernel.bin` 进入内存临时系统，再登录 `http://192.168.6.1` → `系统 → 备份与升级` 上传 `maowrt-*-asus-tuf-ax4200-squashfs-sysupgrade.bin` 完成自动分区初始化与写入。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，建议在升级页面**取消勾选「保留配置」**，以避免旧无线或防火墙残留冲突。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `VPN → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
