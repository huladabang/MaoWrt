# 安博通 ABT ASR3000 — MaoWrt 刷机与升级说明

- **适用硬件**：安博通 ABT ASR3000（`MT7981B` · `256MB RAM` · `128MB SPI-NAND` · `4×1G Ethernet`）
- **固件文件**：`maowrt-*-abt-asr3000-squashfs-sysupgrade.bin`
- **配套引导**：`uboot/bl2-mt7981_abt_asr3000_SP2_*.img` + `uboot/fip-mt7981_abt_asr3000_SP2-Yuzhii-dhcpd-fixed-parts_*.bin`
- **无 USB 极简闭源版**：采用 237 闭源 `mt_wifi` + 硬件 HNAT/WARP 加速，剥离全部 USB 冗余驱动，为 256MB 内存机型最大化留足可用内存与 `overlay` 空间。

## 一、分区要求与刷入方式

- 严格对齐 **`hanwckf / Yuzhii0718` 110.5M NMBM 大分区 U-Boot**（`ubi@0x580000`，长度 `113152k = 110.5 MiB`）。
- 刷入压缩包内配套的 `FIP`（必要时含 `BL2`）后，按住 Reset 上电进入 U-Boot Web 页面（默认 `http://192.168.1.1`）直接上传 `sysupgrade.bin` 即可；后续在 MaoWrt LuCI 后台可直接在线升级同一格式 `sysupgrade.bin`。
- **重要提示**：从原厂固件或其他第三方固件首次切换至 MaoWrt 时，请在升级页面**取消勾选「保留配置」**。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请及时修改）
- **异地组网与商店**：左侧菜单内置 `iStore` 商店与 `服务 → Tailscale` 中文网页管理界面，并预置同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`。
