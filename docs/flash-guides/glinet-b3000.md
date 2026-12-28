# GL.iNet GL-B3000（相框路由）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同单 UBI 分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷。请先离机备份关键分区（`0:art`、`0:appsblenv`、`0:mibib`、`0:bootconfig`、`0:appsbl`）并确认有可行恢复手段。**板名、启动根设备、MTD 分区大小或 `kernel`/`rootfs`/`rootfs_data` UBI 卷名有一项不符、为空或无法确认时，立即停止；切勿将本 `sysupgrade.bin` 上传到 GL.iNet 原厂 U-Boot 恢复页（原厂 U-Boot 仅接受特定 `factory.img`），严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`GL.iNet GL-B3000` 相框路由（目标板名严格为 **`glinet,gl-b3000`** · `IPQ5018` 2.4G + `QCN6122` 160MHz 5G · `512MB RAM` · `128MB SPI-NAND` · `1×1G WAN + 2×1G LAN`，无物理 USB 数据口）
- **严格板名与固件形态隔离**：
  - 本包已剥离原厂 QSDK 别名 `b3000`，`supported_devices` 严格仅含 **`glinet,gl-b3000`**，严禁从 GL.iNet 原厂 QSDK 4.x 系统（板名 `b3000`，含 `ubi_rootfs`/`wifi_fw` 原厂卷）未经验证直刷；
  - 严禁用于存在独立 `kernel` / `ubi` / `ubi_kernel` / `rootfs_1` MTD 分区的混合改版布局，严禁用于 `GL-MT3000`、`GL-X2000`、`GL-BE3600` 或其他型号，本页不提供原厂首刷与 U-Boot 恢复教程。
- **唯一固件文件**：`maowrt-*-glinet-b3000-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的主线 OpenWrt / ImmortalWrt 系统中只读核对板名、启动根、MTD 分区与 UBI 卷**（请勿公开序列号或原始分区备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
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
     - `board_name` 严格为 **`glinet,gl-b3000`**（若显示 `b3000` 说明仍在原厂 QSDK 系统，请立即停止），`boot root` 为 **`root=/dev/ubiblock0_1`**；
     - 存在唯一精确小写无线校准分区 **`0:art`**（区分大小写，`size >= 0x80000` = **`512 KiB`**，完整覆盖 `QCN6122` 在 `0x26800..0x46800` 的校准读取范围；若为大写 `0:ART` 或小于 `512 KiB` 请停止）与唯一 **`rootfs`** MTD 分区（`size >= 0x4000000` = `64 MiB`，标准布局为 `0x7800000` = `120.0 MiB`；构建报告中的可用空间为按 `120.0 MiB` 估算值，请以本机 `ubinfo -a` 实测为准），且**不存在**独立的 `kernel`、`ubi`、`ubi_kernel` 或 `rootfs_1` MTD 分区；
     - 当前唯一 `ubi0` 挂载在该 `rootfs` MTD 上，且**精确满足卷号绑定 `ubi0_0  name=kernel`、`ubi0_1  name=rootfs`** 及非空 **`rootfs_data`** 卷（共 3 个标准 OpenWrt 卷，不含原厂 `ubi_rootfs` / `wifi_fw` / `bt_fw` 或任何其他额外保留卷；若存在额外保留卷导致卷号偏移或剩余容量无法确认，请立即停止，切勿手工现场删卷）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-glinet-b3000-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：全新安装默认启用 `fw4` 软件流量分载（`flow_offloading=1` / `flow_offloading_hw=0`）与 `fullconenat-sonic`。保留配置升级时 `99-maowrt-defaults` 仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带脚本仍会维护防火墙配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使断开 `WAN` 外网，附近设备仍可连入未加密无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1` / `lan2`），访问 `http://192.168.6.1` 立即设置 `root` 管理密码与 Wi-Fi 加密密码后，再接入 `WAN` 口网络。
- **默认网口与无线**：`lan1 ~ lan2`（2×1G）为 `LAN`，`wan`（1×1G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码）。
