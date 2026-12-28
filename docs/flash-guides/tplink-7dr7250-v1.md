# TP-LINK TL-7DR7250 v1（双 2.5G 版）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同双 2.5G 硬件版本、同 112.5 MiB 非 NMBM FIT UBI 分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权与单槽风险提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。本机型为单槽原地覆盖升级，底层写入中断、空间不足或中途断电后无双槽自动回滚（写入失败后系统仍可能重启，不承诺自动回滚或断电防砖）。升级前请先离机备份关键分区（`bl2`、`u-boot-env`、`factory`、`fip`）并确认具备可行恢复手段。**板名、2.5G PHY、启动根设备、分区起点与大小、非 NMBM 状态、UBI 归属或 `fit` 卷名有一项不符、为空或无法确认时，立即停止；切勿将本系统内升级包上传到 U-Boot Web/TFTP 恢复界面，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`TP-LINK TL-7DR7250` **v1（双 2.5G 版）**（目标板名严格为 **`tplink,tl-7dr7250-v1`** · `MT7988D + MT7992` BE7200 双频 4×4 `160MHz` Wi-Fi 7 · `512MB DDR4` · `128MB SPI-NAND` · `1×2.5G WAN (Airoha EN8811H PHY@13) + 1×2.5G LAN3 (内置 PHY) + 2×1G LAN (lan1~lan2)`，无物理 USB 口）
- **严格机型与布局隔离提示**：
  - **严禁刷入 `TL-7DR7230 v1 / v2`（单 2.5G + 四千兆机型）** 或 `TL-7DR7260 / 7270 / 7290 / 7299`；
  - **仅限主线 OpenWrt 非 NMBM `112.5 MiB` FIT UBI 布局（`tplink,tl-7dr7250-v1`）**：严禁从 TP-LINK 原厂固件直刷，严禁用于启用 `mediatek,nmbm` 或分卷（`.bin` `kernel`/`rootfs`）的第三方改版 U-Boot 布局。本页不提供原厂首刷、`preloader.bin` 或 `bl31-uboot.fip`。
- **唯一固件文件**：`maowrt-*-tplink-7dr7250-v1-squashfs-sysupgrade.itb`（带 `FWx0` 元数据的 FIT 系统内升级包）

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
     - 机身铭牌确认为 **`TL-7DR7250` `V1.0`**，且 `board_name` 严格为 **`tplink,tl-7dr7250-v1`**；
     - `boot root` 为 **`root=/dev/fit0`** 且显示 **`/dev/fit0 present`**；
     - 设备树**无** `mediatek,nmbm` 输出（非 NMBM）；
     - MTD 分区精确包含小写 **`bl2`**（`offset=0x0`、`size=0x100000`）、**`u-boot-env`**（`offset=0x100000`、`size=0x80000`）、**`factory`**（`offset=0x180000`、`size=0x400000`，存储网口 MAC 与 `MT7992` Wi-Fi 7 射频校准数据）、**`fip`**（`offset=0x580000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x780000`、`size=0x7080000`** = `112.5 MiB`），且不存在独立的 `kernel`、`rootfs`、`data` 或 `rootfs_1` MTD 分区；
     - 实际 `ubiN -> mtdM` 精确关联到该 `ubi` MTD，且其下存在名为 **`fit`** 的卷（构建报告中的可用空间为估算值，请以本机 `ubinfo -a` 实测为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-tplink-7dr7250-v1-squashfs-sysupgrade.itb` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件内置 `EN8811H` 与 `MT7988D` 双 2.5G PHY 固件及主线 `mt76`（`mt7996e` `wed_enable=Y` 驱动 `MT7992` BE7200 双频 Wi-Fi 7 射频），全新安装默认启用 MT7988D PPE/WED 硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger` 与 `fullconenat-sonic`。保留配置升级时 `99-maowrt-defaults` 仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会维护防火墙配置；跨闭源 `mt_wifi` 体系切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使断开 `WAN` 口，附近设备仍可连入未加密无线）。请先在受控环境中用网线连接 `LAN` 口（千兆 `lan1 ~ lan2` 或 2.5G `lan3`），访问 `http://192.168.6.1` 立即设置 `root` 管理密码与 Wi-Fi 加密密码后，再将 `2.5G WAN` 口（`wan`）接入外网。
- **默认网口与无线**：`lan1 ~ lan2`（2×1G）+ `lan3`（1×2.5G 内置 PHY）为 `LAN`，`wan`（1×2.5G Airoha `EN8811H`）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（`802.11be` `EHT160`，初始开放无密码）。
