# 中国移动 CMCC XR30（eMMC 算力版）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷（eMMC 升级脚本会先使旧内核开头 4096 字节失效再写入新镜像，空间不足或跨盘无法依赖旧内核启动）。请先离机备份关键 eMMC 分区（特别是 `factory` 无线校准区、`bl2`、`u-boot-env`、`fip`）并确认有可行恢复手段。**板名、启动盘、精确分区名、分区起点与实际扇区容量有一项为空、出现 `unknown` 或无法确认时，立即停止；即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：中国移动 `CMCC XR30` **eMMC 算力版**（板名 **`cmcc,xr30-emmc`** · `MT7981B` · `512MB RAM` · `eMMC` · `3×1G LAN + 1×1G WAN + USB 3.0`）
- **严格闪存介质与分区隔离提示**：
  - **仅限 eMMC 算力版 MTK GPT 布局（`cmcc,xr30-emmc`）**：要求当前从目标 eMMC 启动，同一块 eMMC 上唯一存在精确命名的 `u-boot-env`、`factory`（供 `90_extract_caldata` 读取射频校准数据）、`kernel`、`rootfs` 分区且无 `/dev/fit0` / `production` FIT 分区。
  - **严禁跨介质/跨机型混刷**：**严禁用于 `CMCC XR30 128MB SPI-NAND 版`**（NAND 版请使用 `cmcc-xr30-nand`），严禁用于 `CMCC RAX3000M eMMC` 或单 `production` FIT 布局；切勿以 eMMC 总标称容量代替实际 `rootfs` 分区容量。本页不提供原厂直刷、U-Boot 或 GPT 分区表。
- **唯一固件文件**：`maowrt-*-cmcc-xr30-emmc-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` eMMC 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中逐盘只读核对板名、启动根设备与精确 GPT 分区容量**（`sectors` 按每扇区 `512` 字节换算；请勿公开完整启动参数或原始校准备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -e /dev/fit0 ] && echo '/dev/fit0 present' || echo '/dev/fit0 absent'
   for p in /sys/class/block/mmcblk*p[0-9]*; do
     [ -r "$p/uevent" ] || continue
     printf '%s  start=%s  sectors=%s  ' "${p##*/}" "$(cat "$p/start")" "$(cat "$p/size")"
     grep -E '^PARTNAME=' "$p/uevent" || echo 'PARTNAME=unknown'
   done
   ```
   - **必须全部满足以下实测条件（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`cmcc,xr30-emmc`**；
     - `boot root` 为 **`root=PARTLABEL=rootfs`**（或对应同盘 `rootfs` 分区设备），显示 **`/dev/fit0 absent`**，且不存在 `PARTNAME=production` 分区；
     - 精确匹配 `PARTNAME=u-boot-env`、`PARTNAME=factory`、`PARTNAME=kernel`、`PARTNAME=rootfs`（非 `kernel_b`、`rootfs_data` 等带后缀名），**四者均唯一且位于同一块启动 eMMC 盘（如均为 `mmcblk0p*`）**；
     - 容量换算核实（`字节数 = sectors × 512`）：本批包 `kernel` 成员约 `4.27 MiB`、`root` 成员约 `31.79 MiB`，要求实际 `u-boot-env` ≥ `1024` 扇区（`512 KiB` = `0x80000`）、`factory` ≥ `1024` 扇区（`512 KiB`）、`kernel` ≥ `16384` 扇区（`8 MiB`）、`rootfs` ≥ `262144` 扇区（`128 MiB`，为 SquashFS 之外的可写 F2FS 数据层预留充足余量；构建报告中的 `512 MiB` 仅为估算基准，请以本机实测扇区数为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-cmcc-xr30-emmc-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用 MTK 闭源 `mt_wifi` 驱动 + `turboacc` HNAT 硬件加速与 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时，`99-maowrt-defaults` 仅注册 LuCI 主题项，**但 `etc/uci-defaults/turboacc` 在检测到 `mtkhnat.ko` 时仍会写入 IPv4/IPv6 HNAT 与 `fullcone=2`**，保留配置用户升级后请复查加速设置；跨开源 `mt76` 驱动切勿沿用无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`lan1 ~ lan3`），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络。
- **默认网口与参数**：`lan1 ~ lan3` 为千兆 `LAN`，`eth1` 为千兆 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（160MHz，初始开放无密码）。
