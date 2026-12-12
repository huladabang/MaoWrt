# 贝锐蒲公英 X1 Pro (Oray X1 Pro · 112M 专用 U-Boot) — MaoWrt 刷机说明

- **适用硬件**：贝锐蒲公英 X1 Pro（MT7981B · 512MB RAM · 128MB ESMT SPI-NAND）
- **分区要求**：**必须配合 MaoWrt 专用三布局 U-Boot 的 `default` 布局（`fip@0x380000` + `ubi@0x800000` 112M）使用**，精准读取 `bdinfo@0x9` 原厂硬件 MAC，支持随时通过 `oray-ubi0` 布局无损刷回蒲公英原厂固件。
- **完整图文教程**：<https://mao.fan/Router/ORAY/X1Pro>

## 一、已刷入 X1 Pro 专用 U-Boot 的机器（标准刷法）

1. **U-Boot Web 刷入**：断电按住 `Reset` 插电 5 秒待红灯闪烁松开 → 电脑连 1G LAN 口访问 `http://192.168.1.1` → 确认布局为默认 **`default`** → 上传 `maowrt-*-oray-x1pro-squashfs-sysupgrade.bin` 刷入。
2. **LuCI 在线升级**：已在运行 MaoWrt X1 Pro 正式版（`oray,x1pro-v1-ubootmod`）时，直接在 `系统 → 备份与升级` 上传新版 `maowrt-*-oray-x1pro-squashfs-sysupgrade.bin` 即可平滑升级（固件已内置防误刷白名单，严禁旧分区强刷）。

## 二、此前刷过「旧 TR3000 U-Boot (`mod-112m`)」的机器免拆迁移步骤

若你的 X1 Pro 之前借刷过 Cudy TR3000 的三分区 U-Boot（`ubi@0x5c0000`），请先按以下三步免拆切换至 X1 Pro 专用 U-Boot（配套文件位于本仓库 Releases `uboot-oray-x1pro-sp1`）：

1. 进入旧 TR3000 U-Boot（`http://192.168.1.1`），选择 `112m` 布局刷入过渡固件 `oray_x1pro-migrate-uboot.bin`，开机后登录 `http://192.168.6.1`，通过「文件管理器」或 SCP 将 `maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip` 上传至 `/tmp/`。
2. 在「网页终端（ttyd）」或 SSH 中依次执行：
   ```sh
   # 确认 mtd3 为 "fip" (size 00200000) 且起始魔数为 01 00 64 aa
   cat /proc/mtd
   hexdump -C -n 16 /dev/mtd3

   # 解锁写入 X1 Pro 专用 U-Boot FIP 并重置环境变量
   insmod mtd-rw i_want_a_brick=1
   mtd write /tmp/maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip fip
   mtd erase u-boot-env
   ```
3. 拔电按住 `Reset` 插电 5 秒进入全新 **Oray X1 Pro 专用 U-Boot（`http://192.168.1.1`）**，保持默认 **`default`** 布局刷入 `maowrt-*-oray-x1pro-squashfs-sysupgrade.bin` 正式版固件。

## 三、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`（`root` / 初始密码为空）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）
