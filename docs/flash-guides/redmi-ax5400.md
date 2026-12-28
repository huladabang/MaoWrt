# Redmi 红米路由器 AX5400（标准版 RA74）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同双 UBI 自动挂载运行环境、同双 UBI 扩容分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权与双 UBI 前置条件提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，新包内置的双阶段保护仅在刷入后生效。**尚未验证小米原厂固件直刷和第三方 Web U-Boot 首刷**（如 uBootKit 等高通 NAND 引导不支持 `sysupgrade.bin`）。由于设备树启动参数仅显式追加 `ubi.mtd=rootfs`，**本包仅支持当前正常启动后已自动挂载双 UBI（`ubi0 -> rootfs` 与 `ubi1 -> ubi_kernel`）且 `/etc/fw_env.config` 可正常读写启动标志的兼容 OpenWrt 系统**；若正常启动后只看到单一 UBI、分区起点/大小不符或环境读写异常，**请立即停止，切勿手工现场挂载、现场改分区或强制升级（`-F`）**。升级前请先离机备份 `0:art`、`bdata`、`0:appsblenv`、`0:mibib`、`0:bootconfig`、`0:appsbl`、`crash` 并确认具备可靠恢复方案。首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：**Redmi 红米路由器 AX5400 标准版**（白色机身 4×千兆口 · 型号 **`RA74`** · 板名严格为 **`xiaomi,redmi-ax5400`** · `IPQ5018` 2.4G + `QCN9074` 4×4 `160MHz` 5G · `512MB RAM` · `128MB SPI-NAND` · `1×1G WAN + 3×1G LAN`）
- **严格机型与布局排除边界**：
  - **严禁用于 `Redmi AX5400 电竞版`（型号 `RA71`，黑色机身带 2.5G 网口与 RGB 灯效）** —— 两款机型网口交换/PHY 拓扑完全不同；
  - **严禁用于** `小米路由器 AX6000`（`xiaomi,ax6000`）、`中兴 AX5400 / AX5400 Pro`、小米原厂双槽分区（含 `rootfs_1`）或其他非标改版 U-Boot 分区。
- **要求严格匹配的分区布局**：OpenWrt 标准双 UBI 单槽扩容布局 —— `0:appsblenv`（`0x480000 + 0x80000`）、`0:art`（`0x780000 + 0x100000`）、`bdata`（`0x900000 + 0x80000`）、**`ubi_kernel`（起点 `0xa80000`、大小 `0x2400000` = `36.0 MiB`）** + **`rootfs`（起点 `0x2e80000`、大小 `0x5180000` = `81.5 MiB`）**，且无 `rootfs_1` / `kernel` / `ubi` 冲突分区。
- **唯一固件文件**：`maowrt-*-redmi-ax5400-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前正常启动（未经手工 `ubiattach` 干预）的兼容 OpenWrt 系统中只读核对板名、启动根、MTD 起点/大小与双 UBI 归属**（请勿公开序列号或备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -s /etc/fw_env.config ] && echo 'fw_env.config present' || echo 'fw_env.config MISSING'
   for m in /sys/class/mtd/mtd[0-9]*; do
     case "${m##*/}" in mtd*[!0-9]*) continue ;; esac
     [ -r "$m/name" ] || continue
     printf '%s %s  offset=0x%x  size=0x%x\n' "${m##*/}" "$(cat "$m/name")" "$(cat "$m/offset")" "$(cat "$m/size")"
   done
   for u in /sys/class/ubi/ubi[0-9]*; do
     case "${u##*/}" in ubi*[!0-9]*) continue ;; esac
     [ -r "$u/mtd_num" ] || continue
     printf '%s -> mtd%s\n' "${u##*/}" "$(cat "$u/mtd_num")"
     for v in "${u}"_[0-9]*; do
       [ -r "$v/name" ] && printf '  %s  name=%s  ebs=%s\n' "${v##*/}" "$(cat "$v/name")" "$(cat "$v/reserved_ebs")"
     done
   done
   ```
   - **必须全部满足以下实测值（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`xiaomi,redmi-ax5400`**，`boot root` 为 **`root=/dev/ubiblock0_0`**，且显示 `fw_env.config present`；
     - MTD 列表中**不存在 `rootfs_1`、`kernel`、`ubi`**，且精确存在小写 `0:appsblenv`（`offset=0x480000`、`size=0x80000`）、小写 `0:art`（`offset=0x780000`、`size=0x100000`）、`bdata`（`offset=0x900000`、`size=0x80000`）、**`ubi_kernel`（`offset=0xa80000`、`size=0x2400000`）**、**`rootfs`（`offset=0x2e80000`、`size=0x5180000`）**；
     - 正常冷启动后已自动挂载两个 UBI 实例，且**严格满足 `ubi0` 关联 `rootfs`（内含 `rootfs` 与 `rootfs_data` 卷）、`ubi1` 关联 `ubi_kernel`（内含 `kernel` 卷）**。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-redmi-ax5400-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级（升级脚本写入并回读核验单槽启动标志成功后才执行闪存写入）；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**。请先在受控环境断开外网，用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入 `WAN` 口网络。
- **默认网口与无线**：`lan1 ~ lan3`（3×1G）为 `LAN`，`wan`（1×1G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（4×4 `160MHz`，初始开放无密码）。
