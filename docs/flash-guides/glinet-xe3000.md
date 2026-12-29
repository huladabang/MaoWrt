# GL.iNet GL-XE3000（Puli AX 便携电池 5G 蜂窝路由）— MaoWrt 系统内升级说明

> **社区测试版｜仅限已确认同板名、同 2.5G PHY 硬件批次、同 eMMC GPT 分区布局的系统内升级｜未经本批实机验证**
>
> **升级前恢复条件与单槽风险提示**：首次从其他系统升级时，**执行校验和写入的是你当前正在运行的旧系统（`/sbin/sysupgrade`）**，新包内置的双阶段保护仅在刷入后生效。本机型为单槽 eMMC 原地覆盖升级，写入过程中会先使旧内核头部失效再写入新 `rootfs` 与 `kernel`，底层写入中断、空间不足或断电后无双槽自动回滚（写入失败后系统仍可能重启，不承诺自动回滚或断电防砖；升级期间请保持外接电源稳定供电）。升级前请先离机备份 `mmcblk0boot0`、`mmcblk0boot1`、`u-boot-env` 与 **`factory`**（含射频校准及 `0xa` 起始网口 MAC），并核对当前批次引导是否具备可靠恢复手段（参考 [GL.iNet 批次公告](https://docs.gl-inet.com/router/en/4/faq/problem_notification_for_mt2500_x3000_xe3000/) 与 [原厂恢复说明](https://docs.gl-inet.com/router/en/4/faq/debrick/)）。**切勿将本 `sysupgrade.bin` 上传到 GL.iNet U-Boot 恢复页；板名、2.5G PHY 地址、启动盘或 GPT 分区有一项不符或无法确认，立即停止，严禁强制升级（`-F`）。** 首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`GL.iNet GL-XE3000`（Puli AX 内置电池款 · 目标板名严格为 **`glinet,gl-xe3000`** · `MT7981B/A` AX3000 `160MHz` · `512MB RAM` · `8GB eMMC` · `1×2.5G WAN (eth0, MDIO PHY@5) + 1×1G LAN (eth1) + USB 2.0 + 内置电池/M.2 5G 蜂窝模组接口 + PWM 温控风扇`）
- **严格机型、PHY 批次与原厂私有功能边界说明**：
  - **严禁与无电池桌面款 `GL-X3000`（`glinet,gl-x3000`）混刷**，严禁用于其他 GL.iNet 型号，严禁从未经核验分区布局与引导兼容性的 GL.iNet 原厂闭源 SDK 系统盲刷（本页不提供原厂首刷或 U-Boot 教程）；
  - 本固件面向主线 `mt7981a-glinet-gl-xe3000` 设备树定义的 **MDIO `:05` Clause 45 2.5G PHY** 批次，若本机实测 2.5G PHY 位于其他 MDIO 地址（如 `:0d`）或无法确认芯片批次，请立即停止；
  - **5G 蜂窝与电池管理说明**：已内置开源主线 `kmod-usb-net-qmi-wwan`、`kmod-usb-net-cdc-mbim`、`kmod-usb-serial-option`、`uqmi` 与 `usbwan` 驱动并启用设备树 `uart1` 电池 MCU 串口，但**不包含** GL.iNet 原厂闭源蜂窝管理面板、双 SIM 自动切换及原厂电池电量展示守护进程。
  - **插卡上网前请确认模组模式。** 本版提供 QMI 命令行工具和网络协议脚本，需自行配置模组、SIM 卡与运营商 APN。MBIM 仅含内核驱动，未预装 `umbim`。LuCI 未预装 QMI 或 MBIM 专用配置页面。需要图形化拨号或 MBIM 的用户，请先确认有匹配的软件包和可用的备用上网方式。`usbwan` 的 DHCP 功能不能代替蜂窝拨号。
- **唯一固件文件**：`maowrt-*-glinet-xe3000-squashfs-sysupgrade.bin`（带 `FWx0` 元数据的 `sysupgrade-tar` eMMC 系统内升级包）

## 一、升级前只读核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt 系统中只读核对板名、MDIO 2.5G PHY 地址与启动 eMMC GPT 分区**（`sectors` 按每扇区 `512` 字节换算；请勿公开序列号、IMEI 或原始分区备份）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name
   printf 'boot root: '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown'
   [ -e /dev/fit0 ] && echo '/dev/fit0 present' || echo '/dev/fit0 absent'
   if [ -r /proc/mtd ]; then
     grep -E '"(kernel|rootfs|ubi|firmware)"' /proc/mtd
     case "$?" in
       0) echo 'MTD conflict - STOP' ;;
       1) echo 'No conflicting MTD labels' ;;
       *) echo 'MTD unreadable - STOP' ;;
     esac
   else
     echo 'MTD list unavailable - verify before proceeding'
   fi
   for u in /sys/class/block/*/uevent; do
     [ -r "$u" ] || continue
     if grep -q '^PARTNAME=production$' "$u"; then
       echo 'PARTNAME=production - STOP'
     fi
   done
   for d in /sys/bus/mdio_bus/devices/*; do
     [ -d "$d" ] || continue
     printf '\nMDIO %s\n' "${d##*/}"
     for f in "$d"/phy_id "$d"/c45_phy_ids/mmd*_device_id; do
       [ -r "$f" ] && printf '  %s = %s\n' "${f##*/}" "$(cat "$f")"
     done
     [ -L "$d/driver" ] && printf '  driver = %s\n' "$(readlink "$d/driver")" || echo '  driver = unknown'
   done
   for p in /sys/class/block/mmcblk*p[0-9]*; do
     [ -r "$p/uevent" ] || continue
     printf '%s  start=%s  sectors=%s  ' "${p##*/}" "$(cat "$p/start")" "$(cat "$p/size")"
     grep -E '^PARTNAME=' "$p/uevent" || echo 'PARTNAME=unknown'
   done
   ```
   - **必须全部满足以下实测条件（任一项不符或无法确认请立即停止）**：
     - `board_name` 严格为 **`glinet,gl-xe3000`**；
     - `WAN` 口（`eth0`）所接 2.5G PHY 的 MDIO 设备地址以 **`:05`** 结尾且驱动正常绑定（若出现 `:0d`、无有效驱动信息或与设备树冲突，请立即停止）；
     - 出现 STOP 时请停止升级。若提示 MTD 列表不可用，请先另行确认有无同名冲突分区，无法确认时停止。
     - `boot root` 为 **`root=PARTLABEL=rootfs`**（或对应同盘 `rootfs` 分区设备），显示 **`/dev/fit0 absent`**，`/proc/mtd` 中无冲突的 `kernel`/`rootfs`/`ubi`/`firmware` 分区，且无 `PARTNAME=production` 分区；
     - 同一块启动 eMMC 上唯一存在精确命名的 **`PARTNAME=u-boot-env`**（≥ `1024` 扇区 = `512 KiB`）、**`PARTNAME=factory`**（≥ `1024` 扇区 = `512 KiB`）、**`PARTNAME=kernel`**（≥ `16384` 扇区 = `8 MiB`）与 **`PARTNAME=rootfs`**（≥ `262144` 扇区 = `128 MiB`；构建报告中的 `512 MiB` 仅为估算基准，请以本机实测扇区数为准）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-glinet-xe3000-squashfs-sysupgrade.bin` 与发布页 `SHA-256` 完全一致；
   - 接好外接电源后，在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。
   - **配置迁移说明**：本固件采用主线 `mt76`（`mt7915e` `wed_enable=Y`），全新安装默认启用 MT7981B PPE/WED 硬件流卸载（`flow_offloading=1` / `flow_offloading_hw=1`）、`bridger`、`fullconenat-sonic`、USB 精简轻 NAS（`Samba4` + `usbwan`）及开源 5G 模组驱动（`qmi_wwan` / `cdc_mbim` / `uqmi`）。保留配置升级时 `99-maowrt-defaults` 仅注册 LuCI 主题项，但 `90-fullconenat-sonic` 等包自带初始化脚本仍会维护防火墙配置。

## 二、受控环境首次初始化与默认参数

- **受控有线初始化顺序**：全新安装默认**管理密码为空**、**初始无线开放无加密**（即使断开 `WAN` 口且未插 SIM 卡，附近设备仍可连入未加密无线）。请先在受控环境中用网线连接千兆 `LAN` 口（`eth1`），访问 `http://192.168.6.1` 立即设置 `root` 管理密码与 Wi-Fi 加密密码后，再接入 `2.5G WAN` 口（`eth0`）或启用蜂窝网络。
- **默认网口与无线**：`eth1`（1×1G）为 `LAN`，`eth0`（1×2.5G）为 `WAN`；默认后台 `http://192.168.6.1`（`root` / 初始空密码），默认无线 `MaoWrt-2.4G` / `MaoWrt-5G`（`160MHz`，初始开放无密码）。
