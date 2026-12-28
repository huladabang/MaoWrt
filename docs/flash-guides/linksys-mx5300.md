# 领势 Linksys MX5300 — MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同 SMEM 双区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权与 A/B 切槽提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本包内置的「先写好备槽并核验目标卷后再切换 `boot_part`」保护仅在刷入本版固件后的下一次升级中生效，无法替旧系统拦截错误首刷。Linksys `MX5300` 通过 `SMEM` 提供主备双区（`boot_part=1` ↔ `boot_part=2` 交替向另一槽位 `alt_kernel`/`alt_rootfs` 或 `kernel`/`rootfs` 写入，保留 `auto_recovery=yes`）。本包为 `sysupgrade-tar` 格式，**严禁在 Linksys 原厂固件后台首刷（原厂首刷须使用带签名的 `factory.bin`，本页不提供原厂首刷教程）**。升级前请先离机备份 `0:art`（含 `QCA9984` 射频校准）、`devinfo`、`u_env`、`s_env`、`0:mibib`、`0:bootconfig`、`0:appsbl` 并确认具备恢复方案；**任一分区关系或 `boot_part` 异常请立即停止，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：领势 `Linksys MX5300`（板名严格为 **`linksys,mx5300`** · `IPQ8072A` 4×4 `2.4G/5G` + `QCA9984` 4×4 `5.8G` 三频十二流 · `1GB RAM` · `512MB NAND` · `1×1G WAN + 4×1G LAN + USB 3.0`）
- **严格机型与 SMEM 分区说明**：
  - **严禁用于** `Linksys MX4200 v1/v2`、`MX4300`、`MX8500` 或 `MX5500`；
  - `MX5300` 由引导 `SMEM` 动态提供分区（典型原厂双槽每槽 `kernel`/`alt_kernel` 为 `85.0 MiB`，其后偏移 `0x600000` 处为 `79.0 MiB` 的 `rootfs`/`alt_rootfs` UBI；构建报告中的 `79.0 MiB` 仅为估算基准，升级前必须以实机 `/sys/class/mtd/mtd*/size` 与 `ubinfo -a` 核实可用空间）。
- **唯一固件文件**：`maowrt-*-linksys-mx5300-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt / ImmortalWrt 系统中只读核对板名、`boot_part`、SMEM 双区偏移与活动 UBI 卷**（请勿公开 `devinfo` 序列号或原始备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot_part: '; fw_printenv -n boot_part 2>/dev/null || echo 'UNREADABLE'
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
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
   - **必须全部满足以下条件（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`linksys,mx5300`**，且 `boot_part` 输出严格为 **`1` 或 `2`**；
     - 完整存在 `0:art`（≥ `512 KiB`）、`u_env`（≥ `256 KiB`）、`s_env`（≥ `128 KiB`）、`devinfo`（≥ `128 KiB`），且主备两槽物理区间互不重叠、`kernel`/`alt_kernel`（≥ `72 MiB`）与各自对应的 `rootfs`/`alt_rootfs`（≥ `66 MiB`）精确满足 **`rootfs.offset = kernel.offset + 0x600000`**、**`rootfs.offset + rootfs.size <= kernel.offset + kernel.size`**（备槽 `alt_*` 同理）；
     - 当前承载 `boot root`（`root=/dev/ubiblock0_0`）的 `ubi0` 严格关联在活动槽位（`boot_part=1` 对应 `rootfs`，`boot_part=2` 对应 `alt_rootfs`），**0 号卷精确为 `ubi0_0  name=rootfs`** 并含 `rootfs_data` 卷（活动槽不得存在原厂 `ubifs` 或其他额外保留卷）；若备槽已挂载 UBI，仅允许含标准 `rootfs`/`rootfs_data` 或单一原厂 `ubifs` 卷，不得存在任何其他额外保留卷（仅当系统已运行本版升级脚本时，才会在切槽前自动附加核验目标槽、确认原厂卷已清除并先写完备槽再切槽，确保重建后根卷固定为 `0` 号；首次从旧固件迁移时仍由旧系统脚本执行，若备槽未自动挂载请勿手工 `ubiattach`，**任一项不符请立即停止，严禁手工执行 `ubirmvol` 清卷**）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-linksys-mx5300-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级（请使用默认备槽升级，不要选择写入当前槽）；**首次跨固件迁移请务必取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **NSS 配置迁移说明**：本包启用高通满血 NSS（`qca-nss-drv/dp/ecm/ssdk` + 开放无密码 Wi-Fi NSS 节点授权补丁）与 `fullconenat-sonic`。即使同系保留配置升级，`90-luci-app-fullconenat-sonic` 也会关闭 `fw4` 软硬件 flowtable（`flow_offloading=0` / `flow_offloading_hw=0`），升级后请复查防火墙设置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始三频无线（含 `QCA9984` 第三频段）全部开放无加密**。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan4`），访问 `http://192.168.6.1` 立即设置 `root` 密码与三个频段的 Wi-Fi 加密密码后，再接入 `WAN` 口网络。
- **默认网口与三频无线**：`lan1 ~ lan4`（4×1G）为 `LAN`，`wan`（1×1G）为 `WAN`，内置 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认三频无线 `MaoWrt-2.4G` / `MaoWrt-5G` / `MaoWrt-5.8G`（全部默认启用且初始开放无密码）。
