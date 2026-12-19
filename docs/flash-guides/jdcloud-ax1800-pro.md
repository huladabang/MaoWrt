# 京东云 无线宝 AX1800 Pro 亚瑟 — MaoWrt 刷机与升级说明

- **适用硬件**：京东云无线宝 AX1800 Pro 亚瑟（`RE-SS-01` · `IPQ6000` · `512MB RAM` · `64G/128G/256G eMMC` · `4×1G + USB 3.0`）
- **固件文件**：
  - `maowrt-*-jdcloud-ax1800-pro-squashfs-factory.bin`（**U-Boot Web 首刷通用包**，`6M` 内核偏移对齐，兼容新老各版本 U-Boot）
  - `maowrt-*-jdcloud-ax1800-pro-squashfs-sysupgrade.bin`（**LuCI 后台在线升级包**，亦支持新版 `uBootKit` 直刷）
- **配套引导与扩容分区表**：`uboot/uboot-ipq60xx-jdcloud_re-ss-01-*.bin`（支持自动分配 DHCP 与 `factory`/`sysupgrade` 双格式识别）+ 可选扩容 GPT 分区表。
- **Linux 6.18 + 高通满血 NSS 硬件加速**：内置 `qca-nss-drv / ecm / dp` 全链路硬件加速、`SONiC FullCone NAT1`、轻 NAS Samba4 与 `usbwan` 随身 Wi-Fi / 手机 USB 共享上网。

## 一、刷入方式

1. **U-Boot Web 刷入**：断电按住机身 `Reset` 或顶部 `Joy (WPS)` 按键通电，待指示灯闪烁后松开，浏览器访问 `http://192.168.1.1` 上传 `squashfs-factory.bin`（若已刷入压缩包内配套新版 `uBootKit`，上传 `factory.bin` 或 `sysupgrade.bin` 均可）。
2. **GPT 分区兼容性**：本固件经过精简控体，内核 `< 6 MiB`、SquashFS 约 `30 MiB`，**既支持不改原厂 60MB `rootfs` 分区表直接刷入启动**，也完美支持 `512MB / 1024MB / 2048MB` 大分区扩容 GPT（自动以 F2FS/EXT4 挂载剩余空间）。
3. **后台在线升级**：在 MaoWrt LuCI 后台「系统 → 备份与升级」上传 `squashfs-sysupgrade.bin` 即可平滑升级。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `服务 → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `SONiC FullCone NAT1`。
