# Cudy TR3600 v1（BE3600 Wi-Fi 7 双 2.5G 旅行路由）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名（`cudy,tr3600-v1`）、同 256MB SPI-NAND 存储介质、同 232.25 MiB NMBM 分卷布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权与单槽风险提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。本机型为单槽原地覆盖升级，底层写入中断、空间不足或中途断电后无双槽自动回滚（写入失败后系统仍可能重启，不承诺自动回滚或断电防砖）。升级前请先离机完整备份关键分区（`BL2`、`backup`、`Factory`、`bdinfo`、`FIP`）并确认具备可行恢复手段。**板名、分区名称大小写与起点/大小、NMBM 状态、UBI 归属或 `kernel`/`rootfs`/`rootfs_data` 卷名有一项不符、为空或无法确认时，立即停止；切勿在原厂固件（板名 `R126`）直刷，也切勿将本 `sysupgrade.bin` 作为 Cudy U-Boot TFTP 恢复包刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`Cudy TR3600` **v1** 旅行路由（目标板名严格为 **`cudy,tr3600-v1`** · `MT7987B + MT7990` BE3600 双频 `160MHz` Wi-Fi 7 · `512MB RAM` · `256MB SPI-NAND` · `1×2.5G WAN (eth0, Realtek RTL8221B PHY@1) + 1×2.5G LAN (eth1, 内置 2.5G PHY) + USB 3.0 + PWM0 四档温控风扇`）
- **严格板名与固件形态隔离提示**：
  - 本机型适配基于上游 OpenWrt `PR #24596` 及社区实机验证的指示灯、`PWM0` 四档温控风扇与 `bdinfo` 原厂 MAC 偏移修正；已剥离原厂 SDK 代号 `R126`，`supported_devices` **严格仅含 `cudy,tr3600-v1`**；
  - **严禁从 Cudy 原厂系统（`board_name` 为 `R126`，带原厂签名校验）直接刷入本包**，仅限已在运行 `board_name` 为 **`cudy,tr3600-v1`** 且采用同款 `232.25 MiB` NMBM UBI 分卷布局的主线 OpenWrt / ImmortalWrt 系统中升级；
  - **严禁与 `Cudy TR3000 v1`（`MT7981B` Wi-Fi 6 旅行路由）、`Cudy WR3600` 或后续非 NMBM `ubootmod` 改版布局混刷**。本页不提供原厂签名过渡包首刷或 U-Boot TFTP 教程。
- **唯一固件文件**：`maowrt-*-cudy-tr3600-v1-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt 系统中执行只读布局采集并逐项核对**（`/proc/mtd` 无起点列，必须核对 `/sys/class/mtd/mtd*/offset` 与实际 `ubiN -> mtdM` 关联；请勿公开序列号或原始分区备份）：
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
     - `board_name` 严格为 **`cudy,tr3600-v1`**（若显示 `R126` 说明仍在原厂固件，请立即停止），且显示 **`/dev/fit0 absent`**；
     - 设备树命中 **`mediatek,nmbm`**；
     - MTD 分区精确包含（区分大小写）**`BL2`**（`offset=0x0`、`size=0x100000`）、**`backup`**（`offset=0x100000`、`size=0x80000`）、**`Factory`**（`offset=0x180000`、`size=0x400000`，存储 `MT7990` Wi-Fi 7 射频校准数据）、**`bdinfo`**（`offset=0x580000`、`size=0x40000`，存储有线与无线原厂 MAC 地址）、**`FIP`**（`offset=0x5c0000`、`size=0x200000`）及唯一 **`ubi`**（**`offset=0x7c0000`、`size=0xe840000`** = `232.25 MiB`），且不存在独立的 `kernel`、`rootfs`、`data` 或 `fit` MTD 分区；
     - 实际 `ubiN -> mtdM` 精确关联到上述 `ubi` MTD，且其下同时存在 **`kernel`**、**`rootfs`**、**`rootfs_data`** 三个卷（无 `fit` 卷；构建报告中的可用空间为估算值，请以本机 `ubinfo -a` 实测为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-cudy-tr3600-v1-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件内置 `MT7987` 内置 2.5G PHY 与 `RTL8221B` 2.5G PHY 驱动、主线 `mt76`（`mt7996e` + `mt7990-firmware` 驱动 BE3600 双频 Wi-Fi 7 射频）及 `PWM0` 四档温控风扇策略，全新安装默认启用 MT7987B PPE 硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger`、`fullconenat-sonic` 及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时 `99-maowrt-defaults` 仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会维护防火墙配置；跨闭源 `mt_wifi` 体系切勿保留无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使断开 `WAN` 口，附近设备仍可连入未加密无线）。请先在受控环境中用网线连接机身 `2.5G LAN` 口（`eth1`），访问 `http://192.168.6.1` 立即设置 `root` 管理密码与 Wi-Fi 加密密码后，再将 `2.5G WAN` 口（`eth0`）接入外网。
- **默认网口与无线**：`eth1`（1×2.5G 内置 PHY）为 `LAN`，`eth0`（1×2.5G `RTL8221B`）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（`802.11be` `EHT160`，初始开放无密码）。
