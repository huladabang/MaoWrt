# 中国移动 CMCC XR30（128MB SPI-NAND 版）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`bl2`、`u-boot-env`、`factory`、`fip`）并确认有可行恢复手段。**板名、存储介质、启动方式、分区起点和大小、NMBM 坏块映射、UBI 归属或卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：中国移动 `CMCC XR30` **128MB SPI-NAND 版**（板名 **`cmcc,xr30-nand`** · `MT7981B` · `512MB RAM` · `128MB SPI-NAND` · `3×1G LAN + 1×1G WAN + USB 3.0`）
- **严格闪存介质与布局隔离提示**：
  - **仅限 128MB SPI-NAND NMBM 分卷布局（`cmcc,xr30-nand`）**：要求启用 `mediatek,nmbm`、唯一 `ubi` MTD 分区位于 **`offset=0x580000`、`size=0x7200000`（`114.0 MiB`）**，且已挂接 UBI 包含 `kernel`、`rootfs`、`rootfs_data` 卷（无 `/dev/fit0`、无 `fit` 卷、无独立 `kernel` MTD）。
  - **严禁跨介质/跨布局混刷**：**严禁用于 `CMCC XR30 eMMC 算力版`**（eMMC 版请单独下载核对 `cmcc-xr30-emmc`），严禁用于原厂 `H` 布局（`cmcc,xr30`）、非 NMBM FIT（`.itb`）布局或 `CMCC RAX3000M`。本页不提供原厂直刷、`factory.bin` 或 U-Boot。
- **唯一固件文件**：`maowrt-*-cmcc-xr30-nand-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中执行只读布局采集并逐项核对**（`/proc/mtd` 不含起点偏移列，必须同时核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开完整启动参数或备份）：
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
     - `board_name` 严格为 **`cmcc,xr30-nand`**，显示 **`/dev/fit0 absent`**；
     - 设备树命中 **`mediatek,nmbm`**；
     - MTD 分区完整包含 `bl2`（`offset=0x0`、`size=0x100000`）、`u-boot-env`（`offset=0x100000`、`size=0x80000`）、`factory`（`offset=0x180000`、`size=0x200000`）、`fip`（`offset=0x380000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x7200000`** = `114.0 MiB`），且不存在独立的 `kernel` MTD 分区；
     - 实际 `ubiN -> mtdM` 精确关联到上述 `ubi` MTD，且其下同时存在 **`kernel`**、**`rootfs`**、**`rootfs_data`** 三个卷（无 `fit` 卷；可结合 `ubinfo -a` 复核）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-cmcc-xr30-nand-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用 MTK 闭源 `mt_wifi` 驱动 + `turboacc` HNAT 硬件加速与 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时，`99-maowrt-defaults` 仅注册 LuCI 主题项，**但 `etc/uci-defaults/turboacc` 在检测到 `mtkhnat.ko` 时仍会写入 IPv4/IPv6 HNAT 与 `fullcone=2`**，保留配置用户升级后请复查加速设置；跨开源 `mt76` 驱动切勿沿用无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络（报告可用空间为估算值）。
- **默认网口与参数**：`lan1 ~ lan3` 为千兆 `LAN`，`eth1` 为千兆 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（160MHz，初始开放无密码）。
