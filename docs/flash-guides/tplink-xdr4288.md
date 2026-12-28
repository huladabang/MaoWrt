# TP-LINK TL-XDR4288 — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`bl2`、`config`、`factory`、`reserved`、`u-boot-env`、`fip`）并确认有可行恢复手段。**同型号存在同名 `board_name` 的不同布局！板名、启动方式、分区起点与大小、非 NMBM 方式、UBI 归属或卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：TP-LINK `TL-XDR4288` 易展 Turbo 版（板名 **`tplink,tl-xdr4288`**，站点键 `xdr4288` · `MT7986A + MT7976C AX4200` · `512MB RAM` · `128MB SPI-NAND` · `2×2.5G + 4×1G + USB 3.0`）
- **重要同名 `board_name` 双布局隔离提示**：
  - **严禁仅凭 `tplink,tl-xdr4288` 板名刷入**：主线 OpenWrt FIT 布局（`ubi @ 0x580000`、`size=0x7800000` = `120 MiB`、带 `/dev/fit0` 与 `fit` 卷、使用 `.itb`）与本包对应的 `hanwckf / Yuzhii0718` 非 NMBM 分卷大分区布局（**`ubi @ 0x500000`、`size=0x7300000` = `115.0 MiB`、带独立 `u-boot-env @ 0x300000`、`kernel`+`rootfs`+`rootfs_data` 卷、无 `/dev/fit0`、使用 `.bin`**）共用同一板名 `tplink,tl-xdr4288`，两者分区起点与引导方式完全不兼容！
  - **严禁跨型号混刷**：严禁与 `TL-XDR6086`（无 USB）或 `TL-XDR6088` 混刷。本页不提供原厂直刷或 U-Boot。
- **唯一固件文件**：`maowrt-*-tplink-xdr4288-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（`/proc/mtd` 无起点列，必须核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开完整启动参数或备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -e /dev/fit0 ] && echo '/dev/fit0 present' || echo '/dev/fit0 absent'
   for m in /sys/class/mtd/mtd[0-9]*; do
     [ -r "$m/name" ] || continue
     printf '%s %s  offset=0x%x  size=0x%x\n' "${m##*/}" "$(cat "$m/name")" "$(cat "$m/offset")" "$(cat "$m/size")"
   done
   for u in /sys/class/ubi/ubi[0-9]*; do
     [ -r "$u/mtd_num" ] || continue
     printf '%s -> mtd%s\n' "${u##*/}" "$(cat "$u/mtd_num")"
     for v in "$u"_*/name; do [ -r "$v" ] && printf '  %s %s\n' "$v" "$(cat "$v")"; done
   done
   find /sys/firmware/devicetree/base -name 'mediatek,nmbm' -o -name 'mediatek,bmt-v2'
   ```
   - **必须全部满足以下实测值（任一项不符或出现 `0x7800000` / `/dev/fit0` 请立即停止）**：
     - `board_name` 严格为 **`tplink,tl-xdr4288`**，显示 **`/dev/fit0 absent`**；
     - 设备树**无** `mediatek,nmbm` 输出（非 NMBM）；
     - MTD 分区精确为：`bl2`（`offset=0x0`、`size=0x100000`）、`config`（`offset=0x100000`、`size=0x60000`）、`factory`（`offset=0x160000`、`size=0xa0000`）、`reserved`（`offset=0x200000`、`size=0x100000`）、`u-boot-env`（`offset=0x300000`、`size=0x80000`）、`fip`（`offset=0x380000`、`size=0x180000`）及唯一 **`ubi`**（**`offset=0x500000`、`size=0x7300000`** = `115.0 MiB`），且不存在独立的 `kernel` MTD 分区；
     - 实际 `ubiN -> mtdM` 精确关联到上述 `ubi` MTD，且其下同时存在 **`kernel`**、**`rootfs`**、**`rootfs_data`** 三个卷（无 `fit` 卷；可结合 `ubinfo -a` 复核）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-tplink-xdr4288-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用 MTK 闭源 `mt_wifi`（`AX4200` `2×2+3×3` 160MHz）+ `turboacc` HNAT 硬件加速与 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时，`99-maowrt-defaults` 仅注册 LuCI 主题项，**但 `etc/uci-defaults/turboacc` 在检测到 `mtkhnat.ko` 时仍会写入 IPv4/IPv6 HNAT 与 `fullcone=2`**，保留配置用户升级后请复查加速设置；跨开源 `mt76` 驱动切勿沿用无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接 `LAN` 口（`lan1 ~ lan4` 千兆口或 `lan5` 2.5G 口），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络（报告可用空间为估算值）。
- **默认网口与参数**：`lan1 ~ lan4`（4×1G）+ `lan5`（1×2.5G）为 `LAN`，`eth1`（1×2.5G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（AX4200 160MHz，初始开放无密码）。
