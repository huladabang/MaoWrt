# 中国移动 CMCC MR3000D-CI（高通 IPQ5018 版）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同高通硬件方案、同 SMEM 双槽索引与物理顺序一致的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**。**尚未验证运营商原厂固件直刷和第三方 Web U-Boot 首刷**。升级前请先离机备份 `0:art`、`0:bootconfig`、`0:bootconfig1`、`0:appsblenv`、`0:mibib`、`0:appsbl` 并确认具备可靠恢复方案。**板名、`0:bootconfig` 槽位索引（`0` 或 `1`）与 `rootfs`/`rootfs_1` 物理起点顺序、双槽大小（≥ `58 MiB`）或活动 UBI 卷名任一项无法读取、出现矛盾或不符时，请立即停止，切勿自行猜测槽位索引，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：中国移动 `CMCC MR3000D-CI` 高通版（板名严格为 **`cmcc,mr3000d-ci`** · `IPQ5018` 2.4G + `QCN6102` `160MHz` 5G · `512MB RAM` · `128MB SPI-NAND` · `1×1G WAN + 3×1G LAN`，无 USB 接口）
- **严格硬件方案与 SMEM 槽位一致性说明**：
  - **严禁用于任何联发科 `MT7981B` 方案同名/近似型号路由器**，严禁用于 `CMCC RAX3000Q`、`CMCC PZ-L8`、`CMCC RAX3000M` 或单大分区改版 U-Boot（无 `rootfs_1` 或无 `0:bootconfig`）；
  - 高通 `SMEM` 引导将当前活动槽固定命名为 `rootfs`、备槽命名为 `rootfs_1`（单槽 `IMAGE_SIZE = 58.0 MiB`；当从第 2 槽启动时引导会交换两者的物理起点映射）。构建报告中的可用 `overlay` 空间为估算值，升级前务必以本机 `ubinfo -a` 实测为准。
- **唯一固件文件**：`maowrt-*-cmcc-mr3000d-ci-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt 系统中只读核对板名、`0:bootconfig` 槽位索引、SMEM 分区物理偏移与活动 UBI 卷**（请勿公开序列号或备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -s /etc/fw_env.config ] && echo 'fw_env.config present' || echo 'fw_env.config MISSING'
   printf 'bootconfig rootfs index: '
   if command -v bootconfig_rw_index >/dev/null 2>&1; then
     idx="$(bootconfig_rw_index "0:bootconfig" rootfs 2>/dev/null)" && [ -n "$idx" ] && printf '%s\n' "$idx" || echo 'UNREADABLE'
   elif [ -r /lib/functions.sh ] && [ -r /lib/upgrade/api-elecom.sh ]; then
     ( . /lib/functions.sh; . /lib/upgrade/api-elecom.sh; idx="$(bootconfig_rw_index "0:bootconfig" rootfs 2>/dev/null)" && [ -n "$idx" ] && printf '%s\n' "$idx" || echo 'UNREADABLE' )
   else
     echo 'UNREADABLE'
   fi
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
   ```
   - **必须全部满足以下条件（任一项不符、输出 `UNREADABLE` 或出现矛盾请立即停止）**：
     - `board_name` 严格为 **`cmcc,mr3000d-ci`**，`boot root` 为 **`root=/dev/ubiblock0_1`**，且显示 `fw_env.config present`；
     - 完整存在精确小写 `0:bootconfig`（≥ `128 KiB`）、`0:appsblenv`（≥ `256 KiB`）、`0:art`（≥ `512 KiB`），**`rootfs` 与 `rootfs_1` 两个互不重叠的 MTD 分区（各自 `size >= 0x3a00000` = `58.0 MiB`）**，且不存在独立的 `kernel` / `ubi` / `ubi_kernel` 冲突分区；
     - **`bootconfig rootfs index` 与物理起点顺序必须严格自洽**（切勿自行猜测）：
       - 若输出 **`0`**：`rootfs` 的 `offset` 必须**小于** `rootfs_1` 的 `offset`；
       - 若输出 **`1`**：`rootfs` 的 `offset` 必须**大于** `rootfs_1` 的 `offset`（对应高通 SMEM 引导已交换第 2 槽名称）；
       - 若输出 `UNREADABLE`、其他数值，或索引与上述物理偏移顺序矛盾，**请立即停止**；
     - 当前唯一 `ubi0` 关联在活动 `rootfs` MTD 上，**精确满足卷号绑定 `ubi0_0  name=kernel`、`ubi0_1  name=rootfs`** 及非空 **`rootfs_data`** 卷（共 3 个标准 OpenWrt 卷，不含原厂 `ubi_rootfs`、`wifi_fw`、`bt_fw` 或任何其他额外保留卷；若存在额外保留卷导致卷号偏移或剩余容量无法确认，请立即停止，切勿手工现场删卷）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-cmcc-mr3000d-ci-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入 `WAN` 口网络。
- **默认网口与无线**：`lan1 ~ lan3`（3×1G）为 `LAN`，`wan`（1×1G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）。
