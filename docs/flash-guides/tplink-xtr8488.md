# TP-LINK TL-XTR8488 易展 Turbo 版 — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`bl2`、`config`、`factory`、`reserved`、`fip`）并确认有可行恢复手段。**板名、启动根设备、分区起点与大小、`config`/`factory`/`fip`、UBI 归属或 `fit` 卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`TP-LINK TL-XTR8488` 易展 Turbo 版（板名 **`tplink,tl-xtr8488`** · `MT7986A + MT7915E` AX8400 三频 · `1GB RAM` · `128MB SPI-NAND` · `2×2.5G (RTL8221B) + 4×1G + USB 3.0`）
- **严格引导链与分区布局隔离提示**：
  - **仅限主线 OpenWrt 非 NMBM `120.0 MiB` FIT UBI 布局（`tplink,tl-xtr8488`）**：必须确认 `root=/dev/fit0`、非 NMBM、存在 `config`（`0x100000`、`0x40000`，存储全接口 MAC）、`factory`（`0x140000`、`0x40000`，同时包含 `MT7986` `0x0` 与 `MT7915E` `0x1000` 双芯片射频校准数据）、`fip`（`0x380000`、`0x200000`）以及唯一 **`ubi`**（**`offset=0x580000`、`size=0x7800000`** = `120.0 MiB`）且内含 **`fit`** 卷。
  - **严禁跨 U-Boot 布局/跨机型混刷**：**严禁用于第三方 `hanwckf`/`Yuzhii` `0x500000` 分卷（`.bin`）U-Boot 布局**，严禁用于原厂分区或 `TL-XDR4288` / `TL-XDR6086` / `TL-XDR6088`。本页不提供原厂首刷、`preloader.bin` 或 `bl31-uboot.fip`。
- **唯一固件文件**：`maowrt-*-tplink-xtr8488-squashfs-sysupgrade.itb`（带 `FWx0` 元数据的 FIT 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（`/proc/mtd` 无起点列，必须核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开完整启动参数或原始校准备份）：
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
   - **必须全部满足以下实测值（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`tplink,tl-xtr8488`**；
     - `boot root` 为 **`root=/dev/fit0`** 且显示 **`/dev/fit0 present`**；
     - 设备树**无** `mediatek,nmbm` 输出（非 NMBM）；
     - MTD 分区包含 `bl2`（`offset=0x0`、`size=0x100000`）、**`config`**（`offset=0x100000`、`size=0x40000`）、**`factory`**（`offset=0x140000`、`size=0x40000`）、`reserved`（`offset=0x180000`、`size=0x200000`）、**`fip`**（`offset=0x380000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x7800000`** = `120.0 MiB`）；
     - 实际 `ubiN -> mtdM` 精确关联到该 `ubi` MTD，且其下存在名为 **`fit`** 的卷（可配合 `ubinfo -a` 复核）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-tplink-xtr8488-squashfs-sysupgrade.itb` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用主线 `mt76`（`mt7915e` `wed_enable=Y` 驱动 `MT7986A 2.4G/5.2G + MT7915E 5.8G` 三频射频），全新安装默认启用硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger`、`fullconenat-sonic` 及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时主脚本仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会执行；跨闭源 `mt_wifi` 体系切勿沿用无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始三频无线均开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接 `LAN` 口（`lan1 ~ lan4` 千兆口或 `lan5` 2.5G 口），访问 `http://192.168.6.1` 立即设置 `root` 密码与三个频段的 Wi-Fi 加密密码后，再接入其他网络（报告可用空间为估算值）。
- **默认网口与参数**：`lan1 ~ lan4`（4×1G）+ `lan5`（1×2.5G）为 `LAN`，`eth1`（1×2.5G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认三频无线 `MaoWrt-2.4G` / `MaoWrt-5G` / `MaoWrt-5.8G`（初始开放无密码）。
