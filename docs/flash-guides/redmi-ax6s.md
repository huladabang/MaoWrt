# 红米 Redmi AX6S（小米 AX3200）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`Preloader`、`ATF`、`u-boot`、`u-boot-env`、`bdata`、`factory`）并确认具备可行恢复方法。**板名、兼容版本（`2.0`）、启动根设备、分区起点与大小、`ubi-loader`、UBI 归属或卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：红米 `Redmi AX6S`（`RB03`）/ 国际版 `Xiaomi Router AX3200`（`RB01`）（板名 **`xiaomi,redmi-router-ax6s`** · `MT7622B + MT7915E` · `256MB RAM` · `128MB SPI-NAND` · `3×1G LAN + 1×1G WAN`）
- **严格机型与布局隔离提示**：
  - **仅限已迁移完成的 OpenWrt UBI 2.0 FIT 布局**：必须同时满足 `compat_version = 2.0`、`root=/dev/fit0`、启用 `mediatek,bmt-v2`、存在 `ubi-loader` 分区（起点 `0x2c0000`、长度 `0x80000`；注：仅分区名存在不能单独证明加载器内容完好，严禁从旧 `1.0` 双卷布局、原厂双固件或未知第三方引导链直接刷入）以及 `ubi` 分区（起点 `0x340000`、长度 `0x7280000` = `114.5 MiB`）内含 **`fit`** 卷。本页不提供 `factory.bin`、`ubi-loader` 迁移包或 U-Boot 首刷教程。
  - **严禁跨机型混刷**：严禁用于高通版 `Redmi AX6`（`IPQ8071A`）或 `Redmi AX6000`（`MT7986A`），刷前必核完整文件名与 `SHA-256`。
- **唯一固件文件**：`maowrt-*-redmi-ax6s-squashfs-sysupgrade.itb`（带 `FWx0` 元数据的 FIT 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（仅展示本机实测数据，请勿公开完整启动参数或原始备份）：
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
     - `board_name` 严格为 **`xiaomi,redmi-router-ax6s`**，`compat_version` 严格为 **`2.0`**；
     - `boot root` 为 **`root=/dev/fit0`** 且显示 **`/dev/fit0 present`**；
     - 设备树命中 **`mediatek,bmt-v2`**（且无 `mediatek,nmbm`）；
     - 存在 `bdata`、`factory` 校准分区，存在 **`ubi-loader`**（`offset=0x2c0000`、`size=0x80000`），且唯一 **`ubi`** MTD 分区满足 **`offset=0x340000`、`size=0x7280000`**（`114.5 MiB`），无额外独立 `kernel` MTD；
     - 实际 `ubiN -> mtdM` 精确指向该 `ubi` 分区，且其下存在名为 **`fit`** 的卷（也可配合 `ubinfo -a` 复核卷健康度）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-redmi-ax6s-squashfs-sysupgrade.itb` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，遇到任何版本或布局不兼容提示严禁使用 `sysupgrade -F` 强刷。
   - **配置迁移说明**：本固件采用主线 `mt76`（`mt7615e` + `mt7915e` `wed_enable=Y`）驱动，全新安装默认启用硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger` 与 `fullconenat-sonic`。同源 MaoWrt 升级勾选「保留配置」时，主初始化脚本仅注册 LuCI 主题项而不重置网络/密码，但 `90-fullconenat-sonic` 等软件包自带 `uci-defaults` 仍会执行；跨不同无线驱动体系切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 管理密码与 Wi-Fi 加密密码后，再接入外网或其他网络（报告中的可用空间均为按目标分区估算值）。
- **默认网口与参数**：`lan1 ~ lan3` 为千兆 `LAN`，`wan` 为千兆 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）。
