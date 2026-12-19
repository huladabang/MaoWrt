# GL.iNet GL-MT3600BE (Beryl 7) — MaoWrt 刷机与升级说明

- **适用硬件**：GL.iNet GL-MT3600BE / Beryl 7（`MT7987A + MT7990` · `512MB RAM` · `512MB SPI-NAND` · `2×2.5G + USB 3.0 + PWM 温控风扇`）
- **固件文件**：`maowrt-*-glinet-mt3600be-squashfs-sysupgrade.bin`
- **无需更换第三方 U-Boot**：完美兼容 GL.iNet 原厂 Web U-Boot（`ubi@0x800000`，`472 MiB` UBI 分区）。
- **Linux 6.18 主线开源 Wi-Fi 7 + WED 硬件加速**：原生支持双 2.5G 网口、MT7990 双频 Wi-Fi 7（5G 默认满血 `EHT160`）、`mt7996e wed_enable=Y` 无线硬件卸载、PWM 智能风扇温控，以及精简轻 NAS / USB 随身 Wi-Fi 共享上网套餐。

## 一、刷入方式

1. **原厂 Web U-Boot 直刷（推荐）**：断电按住机身 Reset 键插电，待指示灯闪烁后松开，电脑网线连接 LAN 口（固定 IP `192.168.1.2`），浏览器访问 `http://192.168.1.1` 上传 `maowrt-*-glinet-mt3600be-squashfs-sysupgrade.bin` 刷入。
2. **后台在线升级**：已在运行 OpenWrt / ImmortalWrt / GL 原厂系统的机器，可在后台升级页面上传 `sysupgrade.bin`（跨固件首次刷入请**取消勾选「保留配置」**）。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `服务 → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1` 及 `usbwan` 即插即用 USB 共享上网。
