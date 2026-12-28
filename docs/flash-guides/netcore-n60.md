# 磊科 Netcore N60 — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`BL2`、`u-boot-env`、`Factory`、`FIP`）并确认有可行恢复手段。**板名、启动根设备、分区起点与大小、非 NMBM 方式、UBI 归属或 `fit` 卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：磊科 `Netcore N60`（板名 **`netcore,n60`** · `MT7986A + MT7975` · `256MB RAM` · `128MB SPI-NAND` · `1×2.5G WAN + 4×1G LAN`）
- **严格机型与布局隔离提示**：
  - **仅限 OpenWrt 非 NMBM `114.5 MiB` FIT UBI 布局（`ubi @ 0x580000`、`size = 0x7280000`）**：要求当前以 `root=/dev/fit0` 启动，唯一 `ubi` MTD 内已挂接名为 **`fit`** 的 UBI 卷；不支持原厂直刷、不支持 `hanwckf` NMBM 分卷（`.bin`）U-Boot 布局，也不提供 `preloader.bin` 或 `bl31-uboot.fip`。
  - **严禁与 `Netcore N60 Pro` 混刷**：`N60`（`netcore,n60`，单 2.5G、无 USB、`.itb`）与 `N60 Pro`（`netcore,n60-pro`，双 2.5G + USB 3.0、`.bin`）完全不兼容，刷前必核完整文件名与 `SHA-256`。
- **唯一固件文件**：`maowrt-*-netcore-n60-squashfs-sysupgrade.itb`（带 `FWx0` 元数据的 FIT 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（`/proc/mtd` 无起点列，必须核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开完整启动参数或备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'compat_version: '; uci -q get 'system.@system[0].compat_version' || echo '1.0/unset'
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
   - **必须全部满足以下实测值（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`netcore,n60`**；
     - `boot root` 为 **`root=/dev/fit0`** 且显示 **`/dev/fit0 present`**；
     - 设备树**无** `mediatek,nmbm` 输出（非 NMBM）；
     - MTD 分区包含 `BL2`（`offset=0x0`、`size=0x100000`）、`u-boot-env`（`offset=0x100000`、`size=0x80000`）、`Factory`（`offset=0x180000`、`size=0x200000`）、`FIP`（`offset=0x380000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x7280000`** = `114.5 MiB`）；
     - 实际 `ubiN -> mtdM` 精确关联到该 `ubi` MTD，且其下存在名为 **`fit`** 的卷（可配合 `ubinfo -a` 复核）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-netcore-n60-squashfs-sysupgrade.itb` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用 MTK 闭源 `mt_wifi`（`MT7975` 8 流驱动）+ `turboacc` HNAT 硬件加速。保留配置升级时，`99-maowrt-defaults` 仅注册 LuCI 主题项，**但 `etc/uci-defaults/turboacc` 在检测到 `mtkhnat.ko` 时仍会写入 IPv4/IPv6 HNAT 与 `fullcone=2`**，保留配置用户升级后请复查加速设置；从主线开源 `mt76` 固件切换时切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan4`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络（报告可用空间为估算值）。
- **默认网口与参数**：`lan1 ~ lan4` 为 4 个千兆 `LAN`，`eth1` 为 2.5G `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（AX6000，初始开放无密码）。
