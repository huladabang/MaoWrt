# Zyxel EX5700 (Telenor) — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`BL2`、`u-boot-env`、`Factory`、`FIP`）并确认有可行恢复手段。**板名、存储介质、启动方式、分区起点与大小、NMBM 坏块映射、UBI 归属或卷名有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`Zyxel EX5700 (Telenor)`（板名 **`zyxel,ex5700-telenor`** · `MT7986A (5G) + MT7916 (2.4G)` AX6000 · `1GB RAM` · `512MB SPI-NAND` · `2×2.5G (MaxLinear) + 3×1G + USB 3.0`）
- **严格机型与布局隔离提示**：
  - **仅限 `zyxel,ex5700-telenor` 512MB SPI-NAND NMBM `474.5 MiB` 分卷布局**：要求启用 `mediatek,nmbm`、存在 `u-boot-env`（`0x100000`、`0x80000`，配合 `kmod-ubootenv-nvram` 与 `bootcount` 清零 `uboot_bootcount`）、`Factory`（`0x180000`、`0x200000`，含 `0x0` `MT7986` 与 `0xa0000` `MT7916` 双射频校准数据）、`FIP`（`0x380000`、`0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x1da80000`** = `474.5 MiB`），且其下存在 `kernel`、`rootfs`、`rootfs_data` 卷（无 `/dev/fit0`、无 `fit` 卷）。
  - **严禁跨机型/跨布局混刷**：严禁用于 `Zyxel EX5601-T0`（`zyxel,ex5601-t0-stock` / `zyxel,ex5601-t0-ubootmod`）、`Zyxel WX5600-T0` 或任何非 Telenor 不同闪存布局变体。本页不提供原厂串口首刷或 U-Boot 教程。
- **唯一固件文件**：`maowrt-*-zyxel-ex5700-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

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
   - **必须全部满足以下实测值（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`zyxel,ex5700-telenor`**，显示 **`/dev/fit0 absent`**；
     - 设备树命中 **`mediatek,nmbm`**；
     - MTD 分区完整包含 `BL2`（`offset=0x0`、`size=0x100000`）、**`u-boot-env`**（`offset=0x100000`、`size=0x80000`）、**`Factory`**（`offset=0x180000`、`size=0x200000`）、**`FIP`**（`offset=0x380000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x580000`、`size=0x1da80000`** = `474.5 MiB`），且不存在独立 `kernel` MTD 分区；
     - 实际 `ubiN -> mtdM` 精确关联到上述 `ubi` MTD，且其下同时存在 **`kernel`**、**`rootfs`**、**`rootfs_data`** 三个卷（无 `fit` 卷；可结合 `ubinfo -a` 复核）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-zyxel-ex5700-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用主线 `mt76`（`mt7915e` `wed_enable=Y` 驱动 `MT7986A 5G + MT7916 2.4G` 双射频），全新安装默认启用硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger`、`fullconenat-sonic` 及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时主脚本仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会执行；跨不同无线驱动体系切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接 `LAN` 口（`lan1 ~ lan3` 千兆口或 `lan4` 2.5G 口），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入 `2.5G WAN`（`wan`）或其他网络（报告可用空间为估算值）。
- **默认网口与参数**：`lan1 ~ lan3`（3×1G）+ `lan4`（1×2.5G）为 `LAN`，`wan`（1×2.5G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（160MHz，初始开放无密码）。
