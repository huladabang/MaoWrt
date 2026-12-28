# CLX S20P（SuperGateway S20P）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同存储介质、同分区布局的系统内升级｜未经本批实机验证**
>
> **首次升级控制权提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，本固件包内置的双阶段保护脚本主要保护刷入后的下一次升级，无法代替旧系统拦截错误首刷（eMMC 升级脚本会先擦除旧内核起始 4096 字节，选错盘或空间不足无法回退旧内核）。请先离机备份关键 eMMC 分区（`factory`、`bl2`、`u-boot-env`、`fip`）并确认有可行恢复手段。**遇到旧板名（如 `clx,s20p`）、非指定分区、跨盘/重复标签或无法确认布局时请立即停止，即使上传界面允许继续也不要刷入，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`CLX S20P` / `SuperGateway S20P`（板名 **`supergateway,s20p`** · `MT7986A + MT7976C` · `2GB RAM` · `128GB eMMC` · `2×2.5G (RTL8221B) + 5×1G + USB 3.0 + M.2 NVMe`）
- **严格机型与分区隔离提示**：
  - **仅限板名 `supergateway,s20p` 且从同一 eMMC GPT `kernel` + `rootfs` 启动的系统**：严禁用于 `SuperGateway S20L`、`S20M`、旧版非标准板名 `clx,s20p` 或单 `production` FIT（`/dev/fit0`）启动布局；切勿用 `128GB eMMC` 总标称容量代替 `kernel`/`rootfs` 实际分区容量。本页不提供原厂直刷、U-Boot 或 GPT 分区表。
- **唯一固件文件**：`maowrt-*-clx-s20p-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` eMMC 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行系统中逐盘只读核对板名、启动根参数与精确 GPT 分区容量**（`sectors` 按每扇区 `512` 字节换算；请勿公开完整启动参数或原始备份）：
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
   - **必须全部满足以下实测条件（任一项为空、`unknown` 或不符请立即停止）**：
     - `board_name` 严格为 **`supergateway,s20p`**；
     - `boot root` 为 **`root=PARTLABEL=rootfs`**（或对应同盘 `rootfs` 分区设备），显示 **`/dev/fit0 absent`**，且不存在 `PARTNAME=production` 分区；
     - 精确匹配 `PARTNAME=factory`、`PARTNAME=kernel`、`PARTNAME=rootfs`（非 `kernel_b`、`rootfs_data` 等带后缀标签），**三者均唯一且位于同一块启动 eMMC（如均为 `mmcblk0p*`）**；
     - 容量换算核实（`字节数 = sectors × 512`）：本批包 `kernel` 成员约 `4.49 MiB`、`root` 成员约 `31.37 MiB`，要求实际 `factory` ≥ `1024` 扇区（`512 KiB`）、`kernel` ≥ `16384` 扇区（`8 MiB`）、`rootfs` ≥ `262144` 扇区（`128 MiB`，为 SquashFS 之外的可写 F2FS 数据层预留充足余量；构建报告中的 `512 MiB` 仅为估算基准，请以本机实测扇区数为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-clx-s20p-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用主线 `mt76`（`mt7915e` `wed_enable=Y`）驱动，全新安装默认启用 `flow_offloading=1` / `flow_offloading_hw=1`、`bridger`、`fullconenat-sonic`、`kmod-nvme` 及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时主脚本仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会执行；跨闭源 `mt_wifi` 体系切勿沿用无线配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使拔掉 `WAN` 口，附近设备仍可能接入开放无线）。请先在受控环境中用网线连接 `LAN` 口（`lan1 ~ lan5` 千兆口或 `lan6` 2.5G 口），访问 `http://192.168.6.1` 立即设置 `root` 密码与 Wi-Fi 加密密码后，再接入其他网络。
- **默认网口与参数**：`lan1 ~ lan5`（5×1G）+ `lan6`（1×2.5G）为 `LAN`，`eth1`（1×2.5G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（160MHz，初始开放无密码）。
