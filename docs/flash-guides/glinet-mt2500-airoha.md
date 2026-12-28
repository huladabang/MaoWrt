# GL.iNet GL-MT2500 / MT2500A（Airoha EN8811H PHY 版）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同 2.5G PHY 版本、同 eMMC 分区布局的系统内升级｜未经本批实机验证**
>
> **升级前先确认恢复条件。** 首次从其他系统升级时，执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）。新包的保护仅在刷入后生效。eMMC 写入中断可能导致设备无法启动。请先离机备份 `mmcblk0boot0`、`mmcblk0boot1` 和 `u-boot-env`，并确认当前硬件批次和引导版本有可行的恢复办法。参考 [GL.iNet 批次公告](https://docs.gl-inet.com/router/en/4/faq/problem_notification_for_mt2500_x3000_xe3000/) 和 [原厂恢复说明](https://docs.gl-inet.com/router/en/4/faq/debrick/)。切勿把本页的系统内升级包上传到 U-Boot。板名、芯片、启动盘、分区或恢复条件不符或无法确认，立即停止。严禁强制升级（`-F`）。首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`GL.iNet GL-MT2500` / `GL-MT2500A` **Airoha EN8811H 2.5G PHY 版**（板名 **`glinet,gl-mt2500-airoha`** · `MT7981BA` 纯有线无 Wi-Fi · `1GB RAM` · `8GB eMMC` · `1×2.5G WAN (EN8811H PHY@13) + 1×1G LAN + USB 3.0`）
- **严格 2.5G PHY 硬件批次与布局隔离提示**：
  - **`GL-MT2500 / MT2500A` 存在两种外观相同但 2.5G PHY 芯片不同的硬件批次**：本包**仅限 `glinet,gl-mt2500-airoha`（MDIO 地址 `0x0d` Airoha EN8811H PHY）**，已剥离原厂通用别名 `glinet,mt2500-emmc`；**严禁刷入 MaxLinear GPY211C PHY 批次（`glinet,gl-mt2500`，MDIO 地址 `0x05`，请改用 `glinet-mt2500` 固件）**，严禁从 GL.iNet 原厂系统未经核验盲刷。本页不提供原厂首刷或 U-Boot 教程。
- **唯一固件文件**：`maowrt-*-glinet-mt2500-airoha-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` eMMC 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行 OpenWrt 系统中只读核对板名、MDIO 2.5G PHY 地址、`mmcblk*boot1` 与 GPT 分区容量**（`sectors` 按每扇区 `512` 字节换算；请勿公开序列号或原始备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -e /dev/fit0 ] && echo '/dev/fit0 present' || echo '/dev/fit0 absent'
   for d in /sys/bus/mdio_bus/devices/*; do
       [ -d "$d" ] || continue
       printf '\nMDIO %s\n' "${d##*/}"
       for f in "$d"/phy_id "$d"/c45_phy_ids/mmd*_device_id; do
           [ -r "$f" ] || continue
           printf '  %s = %s\n' "${f##*/}" "$(cat "$f")"
       done
       if [ -L "$d/driver" ]; then
           printf '  driver = %s\n' "$(readlink "$d/driver")"
       else
           printf '  driver = unknown\n'
       fi
   done
   for b in /sys/block/mmcblk*boot1; do
     [ -r "$b/size" ] && printf '%s  sectors=%s\n' "${b##*/}" "$(cat "$b/size")"
   done
   for p in /sys/class/block/mmcblk*p[0-9]*; do
     [ -r "$p/uevent" ] || continue
     printf '%s  start=%s  sectors=%s  ' "${p##*/}" "$(cat "$p/start")" "$(cat "$p/size")"
     grep -E '^PARTNAME=' "$p/uevent" || echo 'PARTNAME=unknown'
   done
   ```
   - **必须全部满足以下实测条件（任一项不符或无法确认请立即停止）**：
     - `board_name` 必须严格为 **`glinet,gl-mt2500-airoha`**。核对 WAN 口所接 2.5G PHY，要求 MDIO 地址以 **`:0d`** 结尾，并由驱动信息或可靠硬件记录确认是 **Airoha EN8811H**。若对应的是 `:05`、证据冲突或无法确认，立即停止。板名和地址可能来自当前设备树，不能单独证明芯片批次。
     - Clause 45 芯片的普通 `phy_id` 可能显示 `0x00000000`。如系统支持，请同时查看同一设备下的 `c45_phy_ids/mmd*_device_id` 和 `driver`。`0x03a2a411` 可作为 EN8811H 的识别线索。仅看到零值、没有输出或缺少可核验的芯片信息时，不能据此选包。不要跳过任何一项分区检查。
     - `boot root` 为 **`root=PARTLABEL=rootfs`**（或对应同盘 `rootfs` 分区设备），显示 **`/dev/fit0 absent`**，无 `PARTNAME=production` 分区；
     - 启动 eMMC 存在硬件分区 **`mmcblk0boot1`**（≥ `1024` 扇区 = `512 KiB`，存储原厂网口 MAC），且同一块启动 eMMC 上唯一存在精确命名的 **`PARTNAME=u-boot-env`**（≥ `1024` 扇区 = `512 KiB`）、**`PARTNAME=kernel`**（≥ `16384` 扇区 = `8 MiB`）、**`PARTNAME=rootfs`**（≥ `262144` 扇区 = `128 MiB`；构建报告中的 `512 MiB` 仅为估算基准，请以本机实测扇区数为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-glinet-mt2500-airoha-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本机为纯有线网关（无 Wi-Fi 硬件，已精简无线软件包，内置 `kmod-phy-airoha-en8811h` 与 `airoha-en8811h-firmware`），全新安装默认启用 MT7981B PPE 硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger`、`fullconenat-sonic` 及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。保留配置升级时主脚本仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会执行。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**。请先在暂不接入外网/上级不可信网络的受控环境中，用网线连接机身千兆 `LAN` 口（`eth1`），访问 `http://192.168.6.1` 立即设置高强度 `root` 管理密码后，再将 `2.5G WAN` 口（`eth0`）接入上级网络。
- **默认网口与参数**：`eth1`（1×1G）为 `LAN`，`eth0`（1×2.5G Airoha EN8811H PHY）为 `WAN`，无无线射频；默认后台 `http://192.168.6.1`（`root` / 初始空密码）。
