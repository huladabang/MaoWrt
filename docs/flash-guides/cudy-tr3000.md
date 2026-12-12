# Cudy TR3000 v1 (128MB · 112M UBI) — MaoWrt 刷机说明

- **适用硬件**：Cudy TR3000 v1 **128MB 标准版（硬件 ID `R47`）**（MT7981B · 512MB RAM · 128MB SPI-NAND，兼容 SN 2544 新批次闪存）
  - ⚠️ **版本区分**：若您购买的是 **Cudy TR3000 官方 256MB 大闪存版（硬件 ID `R103`）**，请下载专属大闪存版固件 `maowrt-*-cudy-tr3000-256m-squashfs-sysupgrade.bin`（`230 MiB` 完整 UBI 大分区），切勿与 128MB 版混刷。
- **前置条件**：已刷入支持 **112M UBI (`0x5c0000` / `114688k`)** 的第三方 U-Boot（如 `bl-mt798x-dhcpd` 三布局 U-Boot）
- **完整图文教程**：<https://mao.fan/article/216>

## 一、刷入步骤

1. **通过 U-Boot Web 恢复页面刷入（首次刷入推荐）**：
   - 拔掉电源，按住机身 `Reset` 键插电约 5 秒，待红色指示灯闪烁后松开；
   - 电脑网线连接路由器 **1G LAN 口**（自动获取 IP 或手动设为 `192.168.1.2`），浏览器访问 `http://192.168.1.1`；
   - 分区布局（MTD Layout）确认选择 **`112m`**，上传 `maowrt-*-cudy-tr3000-squashfs-sysupgrade.bin` 点击刷写，等待约 2 分钟自动重启。
2. **通过 LuCI 后台在线升级**：
   - 若已在运行 MaoWrt（或同 112M 分区 237 固件），进入 `系统 → 备份与升级` 直接上传 `maowrt-*-cudy-tr3000-squashfs-sysupgrade.bin` 升级（跨其他固件切换首次请取消勾选「保留配置」）。

## 二、默认登录与无线信息

- **后台管理地址**：`http://192.168.6.1`
- **默认用户名 / 密码**：`root` / **密码为空**（首次登录后请及时设置管理员密码）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）
- **USB 即插即用**：已默认开启 USB 3.0 供电，插 U 盘自动 Samba4 共享，插安卓手机开启「USB 网络共享」或插随身 Wi-Fi 自动通过 `usbwan` 联网。
