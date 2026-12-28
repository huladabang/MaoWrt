# 小米路由器 AX1800（高通版 RM1800）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同高通硬件方案、同单 `rootfs` 大分区扩容 UBI 布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**。**尚未验证小米原厂固件直刷和第三方 Web U-Boot 首刷**（如 uBootKit 等高通 NAND 引导不支持直接刷入 `sysupgrade.bin`，切勿在 Web U-Boot 中上传本包）。升级前请先离机备份 `0:art`、`bdata`、`0:appsblenv`、`0:mibib`、`0:appsbl` 并确认具备可靠恢复方案。**板名、当前唯一 `ubi0` 所属 `rootfs` 分区（必须为扩容后的单一 `rootfs` MTD ≥ `64 MiB`，且不存在 `rootfs_1` / 独立 `kernel` / `ubi` 分区）或卷名有一项不符或无法确认时，立即停止，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：**小米路由器 AX1800 高通版**（白色立式塔式 · 型号 **`RM1800`** · 板名严格为 **`xiaomi,ax1800`** · `IPQ6000` · `256MB RAM` · `128MB NAND` · `4×1G (QCA8075)`，无 USB 接口）
- **严格机型与分区排除边界**：
  - **严禁用于 `Redmi 红米路由器 AX1800`（联发科 `MT7621A + MT7915E` 机型）或运营商定制 `CR6606 / CR6608 / CR6609`**；
  - **严禁与 `Redmi AX5 (RA67)`、`和目 AX18 (cmiot,ax18)`、`360 V6` 固件互刷**（无线板级校准数据不同，刷前必核完整文件名与 `SHA-256`）；
  - **仅支持扩容后的单一 `rootfs` 大分区 UBI 布局（`size >= 64 MiB`、典型 `~108 MiB`，且无 `rootfs_1` 分区）**：严禁刷入未做大分区扩容的原厂 `32~36 MiB` 双槽布局，也严禁刷入带 `rootfs_1`、独立 `kernel` 或 `ubi` 分区的非标混合布局（报告中的 `108.0 MiB` 仅为估算参数，请以实机 `ubinfo -a` 为准）。
- **唯一固件文件**：`maowrt-*-xiaomi-ax1800-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt / ImmortalWrt 系统中只读核对板名、启动根与单一 `rootfs` 扩容分区容量**（请勿公开序列号或备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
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
   - **必须全部满足以下条件（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`xiaomi,ax1800`**，`boot root` 为 **`root=/dev/ubiblock0_1`**；
     - 存在精确小写的 **`0:art`**（≥ `256 KiB`）与 **`0:appsblenv`**（≥ `128 KiB`），且**不存在** `rootfs_1`、独立 `kernel`、`ubi` 或 `ubi_kernel` MTD 分区；
     - 唯一 `ubi0` 严格关联在 **`rootfs`** MTD 分区上（**`size >= 0x4000000` = `64.0 MiB`**），且**精确满足卷号绑定 `ubi0_0  name=kernel`、`ubi0_1  name=rootfs`** 及非空 **`rootfs_data`** 卷（共 3 个标准 OpenWrt 卷，无原厂 `ubi_rootfs` 或任何其他额外保留卷；若存在额外保留卷占用 `0/1` 号卷或影响容量，请立即停止，切勿手工现场删卷）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-xiaomi-ax1800-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请务必取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **256MB 内存与 NSS 配置迁移说明**：本机已启用 `ath11k Mode-1` 低内存策略与高通满血 NSS（`qca-nss-drv/dp/ecm/ssdk` + 开放无密码 Wi-Fi NSS 授权补丁）。同系保留配置升级时 `90-luci-app-fullconenat-sonic` 仍会关闭 `fw4` 软硬件 flowtable，升级后请复查防火墙并观察 256MB 内存下无线与 DHCP 表现。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入 `WAN` 口网络。
- **默认网口与无线**：`lan1 ~ lan3`（3×1G）为 `LAN`，`wan`（1×1G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）。
