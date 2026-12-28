# COMFAST CF-WR632AX（OpenWrt ubootmod 布局）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同 122.5 MiB 非 NMBM FIT UBI 分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权与单槽风险提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。本机型为单槽原地覆盖升级，底层写入中断、空间不足或中途断电后无双槽自动回滚（写入失败后系统仍可能重启，不承诺自动回滚或断电防砖）。升级前请先离机备份关键分区（`BL2`、`u-boot-env`、`Factory`、`FIP`）并确认具备可行恢复手段。**板名、启动根设备、分区名称大小写与起点/大小、非 NMBM 状态、UBI 归属或 `fit` 卷名有一项不符、为空或无法确认时，立即停止；切勿将本 `.itb` 系统内升级包上传到原厂或第三方 Web U-Boot，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`COMFAST CF-WR632AX` **OpenWrt U-Boot（`ubootmod`）布局**（目标板名严格为 **`comfast,cf-wr632ax-ubootmod`** · `MT7981B` AX3000 `160MHz` · `512MB RAM` · `128MB SPI-NAND` · `1×2.5G WAN (PHY@5) + 1×1G LAN + USB 3.0 + PWM 温控风扇`）
- **严格引导链与三种闪存布局隔离提示**：
  - `CF-WR632AX` 在主线中存在三种互不兼容的闪存布局：本包**仅限已刷入 OpenWrt `ubootmod` 引导的 `122.5 MiB` 非 NMBM FIT UBI 布局（`comfast,cf-wr632ax-ubootmod`，`ubi` 起点 `0x580000`、大小 `0x7a80000`）**；
  - **严禁用于原厂 64M NMBM 分卷布局（`comfast,cf-wr632ax`）**，**严禁用于保留原厂引导的 UBI 布局（`comfast,cf-wr632ax-ubi`，`ubi` 起点 `0x100000`）**，严禁用于第三方 `hanwckf` 闭源 NMBM U-Boot 布局或其他 COMFAST 型号。本页不提供原厂首刷、`preloader.bin` 或 `bl31-uboot.fip`。
- **唯一固件文件**：`maowrt-*-comfast-cf-wr632ax-squashfs-sysupgrade.itb`（带 `FWx0` 元数据的 FIT 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（`/proc/mtd` 无起点列，必须核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开完整启动参数或原始校准备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -e /dev/fit0 ] && echo '/dev/fit0 present' || echo '/dev/fit0 absent'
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
   find /sys/firmware/devicetree/base -name 'mediatek,nmbm' -o -name 'mediatek,bmt-v2'
   ```
   - **必须全部满足以下实测值（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`comfast,cf-wr632ax-ubootmod`**（若为 `comfast,cf-wr632ax` 或 `comfast,cf-wr632ax-ubi` 请立即停止）；
     - `boot root` 为 **`root=/dev/fit0`** 且显示 **`/dev/fit0 present`**；
     - 设备树**无** `mediatek,nmbm` 输出（非 NMBM）；
     - MTD 分区精确包含（区分大小写）**`BL2`**（`offset=0x0`、`size=0x100000`）、**`u-boot-env`**（`offset=0x100000`、`size=0x80000`）、**`Factory`**（`offset=0x180000`、`size=0x200000`，含射频校准与 `0xe000` 网口 MAC）、**`FIP`**（`offset=0x380000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x7a80000`** = `122.5 MiB`），且不存在独立的 `kernel`、`rootfs`、`data` 或 `rootfs_1` MTD 分区；
     - 实际 `ubiN -> mtdM` 精确关联到该 `ubi` MTD，且其下存在名为 **`fit`** 的卷（构建报告中的可用空间为估算值，请以本机 `ubinfo -a` 实测为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-comfast-cf-wr632ax-squashfs-sysupgrade.itb` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用主线 `mt76`（`mt7915e` `wed_enable=Y`）与 PWM 温控风扇驱动，全新安装默认启用 MT7981B PPE/WED 硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger`、`fullconenat-sonic` 及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时 `99-maowrt-defaults` 仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会维护防火墙配置；跨闭源 `mt_wifi` 体系切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使断开 `WAN` 口，附近设备仍可连入未加密无线）。请先在受控环境中用网线连接机身千兆 `LAN` 口（`lan`），访问 `http://192.168.6.1` 立即设置 `root` 管理密码与 Wi-Fi 加密密码后，再将 `2.5G WAN` 口（`wan`）接入外网。
- **默认网口与无线**：`lan`（1×1G）为 `LAN`，`wan`（1×2.5G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（`160MHz`，初始开放无密码）。
