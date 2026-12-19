# Cudy TR3000 v1 (128MB 标准版 · 112M UBI) — MaoWrt 一站式刷机说明

- **适用硬件**：Cudy TR3000 v1 **128MB 标准版（硬件 ID `R47`）**（MT7981B · 512MB RAM · 128MB SPI-NAND，**全套文件均通吃老批次 `F50L1G41LB` 与 SN `≥2544` 新批次 `F50L1G41LC` 闪存**）
  - ⚠️ **版本区分**：若您购买的是 **Cudy TR3000 官方 256MB 大闪存版（硬件 ID `R103`）**，请下载专属 256MB 套件（`cudy-tr3000-256m`），切勿与 128MB 版混刷。
- **完整图文教程**：<https://mao.fan/article/216>

## 一、压缩包文件清单（按顺序编号，新老闪存全批次通用）

1. `1_transition/cudy_tr3000-v1-sysupgrade_20251112_release.bin`：Cudy 官方 RSA 签名过渡固件（`2025-11` 新版，支持新老闪存，仅原厂系统首次刷机使用）。
2. `2_bridge_64m/maowrt-cudy_tr3000-v1-64m-bridge.bin`：MaoWrt 纯净 64M 过渡解锁中间固件（内置 `kmod-mtd-rw`、`文件管理器` 与 `TTYD 终端`，用于解锁只读 `FIP` 分区刷入 U-Boot）。
3. `3_uboot/`：`weekdaycare/bl-mt798x-dhcpd`（`2025.12.29` 新老闪存通吃版）三分区带 DHCP Web U-Boot：
   - `mt7981_cudy_tr3000-v1_2025-bl2_20251229-225640.bin`
   - `mt7981_cudy_tr3000-v1_2025-fip-dhcpd-Yuzhii-fixed-parts-multi-layout_20251229-225640.bin`
4. `maowrt-*-cudy-tr3000-squashfs-sysupgrade.bin`：**MaoWrt 112M 大分区正式版固件**。

## 二、从原厂系统首次刷机完整四步（全程浏览器完成）

1. **第 1 步（原厂后台刷官方过渡包）**：电脑连路由器 **LAN 口**，访问原厂后台（通常 `http://192.168.10.1`）→ 固件升级，上传 `1_transition/cudy_tr3000-v1-sysupgrade_20251112_release.bin`，重启后后台变为 `http://192.168.1.1`（无密码）。
2. **第 2 步（过渡后台刷 64M 解锁中间包）**：登录 `http://192.168.1.1` → `系统 → 备份与升级`（建议先在页面下方备份保存原厂 `BL2` / `Factory` / `bdinfo` / `FIP`），取消勾选「保留配置」，上传 `2_bridge_64m/maowrt-cudy_tr3000-v1-64m-bridge.bin`，重启后登录 `http://192.168.6.1`（`root` / 密码为空）。
3. **第 3 步（网页上传并刷入三分区 U-Boot）**：在 `http://192.168.6.1` 打开 `系统 → 文件管理器` 将 `3_uboot/` 下的两个 `.bin` 上传到 `/tmp/`，再打开 `系统 → TTYD 终端` 依次执行：
   ```sh
   insmod mtd-rw i_want_a_brick=1
   mtd write /tmp/mt7981_cudy_tr3000-v1_2025-bl2_20251229-225640.bin BL2
   mtd write /tmp/mt7981_cudy_tr3000-v1_2025-fip-dhcpd-Yuzhii-fixed-parts-multi-layout_20251229-225640.bin FIP
   ```
4. **第 4 步（进 U-Boot 选 `112m` 刷入正式版）**：拔掉电源，按住机身 `Reset` 键插电约 5 秒待红灯常亮/闪烁松手，浏览器访问 `http://192.168.1.1` 进入 U-Boot Web 页面，**MTD 分区布局下拉框选择 `112m`**，上传 `maowrt-*-cudy-tr3000-squashfs-sysupgrade.bin` 刷入即可！

## 三、后续升级与默认信息

- **已刷 112M U-Boot 日常升级**：无需再刷 `1_transition` / `2_bridge_64m`，直接在 MaoWrt `系统 → 备份与升级` 或 U-Boot Web 页面（选 `112m` / 旧版 U-Boot 选 `mod-112m`）上传新版 `maowrt-*-cudy-tr3000-squashfs-sysupgrade.bin`。
- **后台管理地址**：`http://192.168.6.1`（`root` / **初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）
