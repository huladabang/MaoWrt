# 领势 Linksys MX4200 v1 — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同硬件版本（`v1`）、同板名、同双区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权与 A/B 切槽提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本包内置的「先写好备槽并核验目标卷后再切换 `boot_part`」保护仅在刷入本版固件后的下一次升级中生效，无法替旧系统拦截错误首刷。Linksys `MX4200` 采用 **A/B 双区交替升级**（当 `boot_part=1` 时向 `alt_kernel` + `alt_rootfs` 写入并切换 `boot_part=2`；当 `boot_part=2` 时向 `kernel` + `rootfs` 写入并切换 `boot_part=1`，保留 `auto_recovery=yes`）。本包为 `sysupgrade-tar` 格式，**严禁在 Linksys 原厂固件后台首刷（原厂首刷必须使用带 Linksys 签名的 `factory.bin`，本页不提供原厂首刷教程）**。升级前请先离机备份 `0:art`、`devinfo`、`u_env`、`s_env`、`0:mibib`、`0:bootconfig`、`0:appsbl` 并确认具备恢复方案；**任一分区起点/大小或 `boot_part` 异常请立即停止，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：领势 `Linksys MX4200 v1`（板名严格为 **`linksys,mx4200v1`** · `IPQ8174` 三频 Wi-Fi 6 · **`512MB RAM`** · `512MB NAND` · `NXP PCA9633` 状态灯 · `1×1G WAN + 3×1G LAN + USB 3.0`）
- **严格 `v1 / v2` 硬件版本隔离提示**：
  - **`MX4200 v1`（512MB 内存）与 `MX4200 v2`（1GB 内存）无线校准变体与 I2C LED 控制器硬件不同，严禁互刷！** 若 `board_name` 为 `linksys,mx4200v2` 请改用 `linksys-mx4200-v2` 专版固件；
  - 严禁用于 `Linksys MX4300 (LN1301)`、`MX5300`、`MX8500` 或 `IPQ5018` 平台的 `MX2000` / `MX5500` / `MX6200`。
- **要求严格匹配的固定分区布局**：`0:art`（`0xf80000 + 0x80000`）、`u_env`（`0x1000000 + 0x40000`）、`s_env`（`0x1040000 + 0x20000`）、`devinfo`（`0x1060000 + 0x20000`，存储原厂 MAC）、主槽 `kernel`（`0x1080000 + 0x9600000`）+ `rootfs`（`0x1680000 + 0x9000000` = `144.0 MiB`，预留前 `6.0 MiB` 独立内核窗口）、备槽 `alt_kernel`（`0xa680000 + 0x9600000`）+ `alt_rootfs`（`0xac80000 + 0x9000000` = `144.0 MiB`）。
- **唯一固件文件**：`maowrt-*-linksys-mx4200-v1-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt / ImmortalWrt 系统中只读核对板名、`boot_part`、MTD 偏移与当前活动 UBI 卷**（请勿公开 `devinfo` 序列号或原始备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot_part: '; fw_printenv -n boot_part 2>/dev/null || echo 'UNREADABLE'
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
   - **必须全部满足以下实测值（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`linksys,mx4200v1`**，且 `boot_part` 输出严格为 **`1` 或 `2`**；
     - 各 MTD 分区起点与大小与上方布局完全一致（`kernel`/`alt_kernel` 为 `0x9600000`，`rootfs`/`alt_rootfs` 分别向后偏移 `0x600000`、大小为 `0x9000000` = `144.0 MiB`）；
     - 当前承载 `boot root` 的根 UBI 实例（如 `root=/dev/ubiblock0_0` 对应的 `ubi0`）严格关联在活动槽位（`boot_part=1` 对应 `rootfs`，`boot_part=2` 对应 `alt_rootfs`），**0 号卷精确为 `ubi0_0  name=rootfs`** 并含 `rootfs_data` 卷（活动槽不得存在原厂 `squashfs` 或其他额外保留卷）；若备槽已挂载 UBI，仅允许含标准 `rootfs`/`rootfs_data` 或单一原厂 `squashfs` 卷，不得存在任何其他额外保留卷（仅当系统已运行本版升级脚本时，才会在切槽前自动附加核验目标槽、确认原厂卷已清除并先写完备槽再切槽；首次从旧固件迁移时仍由旧系统脚本执行，若备槽未自动挂载请勿手工 `ubiattach`，**任一项不符请立即停止，严禁手工执行 `ubirmvol` 清卷**）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-linksys-mx4200-v1-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级（请使用默认备槽升级，不要选择写入当前槽）；**首次跨固件迁移（尤其是从无 NSS 主线固件转入）请务必取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **NSS 配置迁移说明**：本包启用高通满血 NSS（`qca-nss-drv/dp/ecm/ssdk` + 开放无密码 Wi-Fi NSS 节点授权补丁）与 `fullconenat-sonic`。即使同系保留配置升级，`90-luci-app-fullconenat-sonic` 也会关闭 `fw4` 软硬件 flowtable（`flow_offloading=0` / `flow_offloading_hw=0`）以避免与 NSS ECM 冲突，升级后请复查防火墙设置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始三频无线全部开放无加密**。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与三个频段的 Wi-Fi 加密密码后，再接入 `WAN` 口网络。
- **默认网口与三频无线**：`lan1 ~ lan3`（3×1G）为 `LAN`，`wan`（1×1G）为 `WAN`，内置 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认三频无线 `MaoWrt-2.4G` / `MaoWrt-5G` / `MaoWrt-5.8G`（初始开放无密码）。
