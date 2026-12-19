# 京东云 无线宝 AX6600 雅典娜 — MaoWrt 刷机与升级说明

- **适用硬件**：京东云无线宝 AX6600 雅典娜（`RE-CS-02` · `IPQ6010 + QCN9074` · `1GB RAM` · `64G/128G eMMC` · `1×2.5G + 4×1G + USB 3.0 + LED 点阵屏`）
- **固件文件**：
  - `maowrt-*-jdcloud-ax6600-squashfs-factory.bin`（**U-Boot Web 首刷通用包**，`6M` 内核偏移对齐，兼容新老各版本 U-Boot）
  - `maowrt-*-jdcloud-ax6600-squashfs-sysupgrade.bin`（**LuCI 后台在线升级包**，亦支持新版 `uBootKit` 直刷）
- **配套引导与扩容分区表**：`uboot/uboot-ipq60xx-jdcloud_re-cs-02-*.bin`（支持自动分配 DHCP、`Reset / Joy / Screen` 按键进入 Web 及双格式固件识别）+ 可选扩容 GPT 分区表。
- **Linux 6.18 + 高通满血 NSS + 三频 Wi-Fi 6 + 点阵屏驱动**：原生集成 `luci-app-athena-led`（雅典娜点阵屏时间/网速/温度/自定义文字控制）、`QCN9074 4×4 160MHz 5.8G` 校准、`qca-nss` 硬件加速、`SONiC FullCone NAT1` 及精简 USB 轻 NAS / 共享上网套餐。

## 一、刷入方式

1. **U-Boot Web 刷入**：断电按住机身 `Reset`、`Joy` 或 `Screen` 键通电，待指示灯闪烁后松开，浏览器访问 `http://192.168.1.1` 上传 `squashfs-factory.bin`（配套新版 `uBootKit` 亦支持直接上传 `sysupgrade.bin`）。
2. **GPT 分区兼容性**：同时兼容原厂 60MB `rootfs` 分区表与 `512MB / 1024MB / 2048MB` 扩容 GPT 分区表。
3. **后台在线升级**：在 MaoWrt LuCI 后台「系统 → 备份与升级」上传 `squashfs-sysupgrade.bin`。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（三频自动初始化，初始开放无密码，首次登录后请及时修改）
- **点阵屏与核心组件**：内置 `雅典娜 LED 屏幕控制`、`iStore` 商店与 `Tailscale` 中文网页界面，预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `SONiC FullCone NAT1`。
