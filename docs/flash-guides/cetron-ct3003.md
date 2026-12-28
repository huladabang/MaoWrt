# 思创 Cetron CT3003 — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`BL2`、`u-boot-env`、`art`、`Factory`、`FIP`）并确认有可行恢复手段。**板名、兼容版本（`1.2`）、启动根设备、分区起点与大小、独立 `art`/`Factory`、UBI 归属或 `fit` 卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：思创 `Cetron CT3003`（板名 **`cetron,ct3003-ubootmod`** · `MT7981B` · `256MB RAM` · `128MB SPI-NAND` · `3×1G LAN + 1×1G WAN`）
- **严格布局与变体隔离提示**：
  - **仅认 `cetron,ct3003-ubootmod`（`compat_version = 1.2`）非 NMBM `122.5 MiB` FIT 布局**：必须确认存在独立 `art`（`0x180000`）与 `Factory`（`0x280000`）分区、唯一 `ubi`（`offset=0x580000`、`size=0x7a80000`）且挂载 `/dev/fit0`；严禁刷入原厂双 32M 分区（`cetron,ct3003-stock` / `cetron,ct3003`）、早期 `1.0/1.1` 旧布局或 `hanwckf` NMBM 分卷（`.bin`）布局。本页不提供原厂直刷、`preloader.bin` 或 `bl31-uboot.fip`。
- **唯一固件文件**：`maowrt-*-cetron-ct3003-squashfs-sysupgrade.itb`（带 `FWx0` 元数据的 FIT 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（`/proc/mtd` 无起点列，必须核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开完整启动参数或备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'compat_version: '; uci -q get 'system.@system[0].compat_version' || echo 'unknown'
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
     - `board_name` 严格为 **`cetron,ct3003-ubootmod`**，`compat_version` 严格为 **`1.2`**；
     - `boot root` 为 **`root=/dev/fit0`** 且显示 **`/dev/fit0 present`**；
     - 设备树**无** `mediatek,nmbm` 输出（非 NMBM）；
     - MTD 分区包含 `BL2`（`offset=0x0`、`size=0x100000`）、`u-boot-env`（`offset=0x100000`、`size=0x80000`）、独立 **`art`**（`offset=0x180000`、`size=0x100000`）、独立 **`Factory`**（`offset=0x280000`、`size=0x100000`）、`FIP`（`offset=0x380000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x7a80000`** = `122.5 MiB`）；
     - 实际 `ubiN -> mtdM` 精确关联到该 `ubi` MTD，且其下存在名为 **`fit`** 的卷（可配合 `ubinfo -a` 复核）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-cetron-ct3003-squashfs-sysupgrade.itb` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用 MTK 闭源 `mt_wifi` 驱动 + `turboacc` HNAT 硬件加速。保留配置升级时，`99-maowrt-defaults` 仅注册 LuCI 主题项，**但 `etc/uci-defaults/turboacc` 在检测到 `mtkhnat.ko` 时仍会写入 IPv4/IPv6 HNAT 与 `fullcone=2`**，保留配置用户升级后请复查加速设置；从主线开源 `mt76` 固件切换时切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络（报告可用空间为估算值）。
- **默认网口与参数**：`lan1 ~ lan3` 为千兆 `LAN`，`wan` 为千兆 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（160MHz，初始开放无密码）。
