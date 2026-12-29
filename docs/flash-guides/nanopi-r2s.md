# 友善 NanoPi R2S（经典双千兆迷你软路由）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限 `FriendlyElec NanoPi R2S`（目标板名严格为 `friendlyarm,nanopi-r2s`）MicroSD/TF 卡全新写盘或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离与单槽写盘风险提示**：
> 1. **严禁与 `NanoPi R2C`（`YT8521S`/`Motorcomm` PHY）、`NanoPi R2S Plus`（内置 32G eMMC + Wi-Fi）或 `Orange Pi R1 Plus` 混刷**。
> 2. 全新写盘会清空目标 MicroSD/TF 卡全部数据。首次从旧系统执行 `sysupgrade` 时由当前运行的旧系统执行写盘；若 TF 卡存在 `p3` 等额外数据分区且前两分区布局与本镜像（`16 MiB + 512 MiB`）不同，`sysupgrade` 将返回 `74` 拒绝覆盖以保护额外分区数据。单槽写盘中途断电或 TF 卡损坏无自动回滚，建议备妥一张备用 TF 卡，严禁 `-F` 强刷，首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`FriendlyElec NanoPi R2S`（目标板名严格为 **`friendlyarm,nanopi-r2s`** · `RK3328` 四核 · `1GB DDR4` · `MicroSD/TF` 卡启动 · `1×1G WAN (eth0, 原生 RTL8211E) + 1×1G LAN (eth1, 内部 USB3 RTL8153B) + 1×USB 2.0 Host`）
- **唯一固件文件**：`maowrt-*-nanopi-r2s-squashfs-sysupgrade.img.gz`

## 一、MicroSD/TF 卡写盘与系统内升级前只读核验

1. **方式 A — MicroSD/TF 卡全新写盘（推荐，注意 `dd` 前须先解压）**：核对 `SHA-256` 后，用 BalenaEtcher（自动解压 `.img.gz`）或流式解压命令 `gunzip -c maowrt-*-nanopi-r2s-squashfs-sysupgrade.img.gz | dd of=/dev/<TF卡整盘设备> bs=4M conv=fsync` 写入高速 TF 卡（≥ `8GB`，会清空该卡全部数据；**切勿将未解压的 `.img.gz` 直接 `dd` 到扇区 0**），写完断电插卡上电启动。
2. **方式 B — 已运行兼容 OpenWrt 系统的在线升级前只读核验**（出现 `STOP` 请立即停止）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name 2>/dev/null || echo 'missing - STOP'
   printf 'dt_compat:  '; tr '\0' '\n' < /sys/firmware/devicetree/base/compatible 2>/dev/null | head -n 1
   if [ -r /proc/mtd ] && grep -qE '"(kernel|rootfs|ubi|firmware)"' /proc/mtd; then
     echo 'MTD conflict - STOP'
   else
     echo 'MTD check: OK'
   fi
   printf 'boot root:  '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown - STOP'
   for b in /sys/class/block/mmcblk[0-9]*; do
     [ -e "$b" ] || continue
     printf '%-12s start=%-10s sectors=%s\n' "${b##*/}" "$(cat "$b/start" 2>/dev/null || echo -)" "$(cat "$b/size" 2>/dev/null || echo -)"
   done
   ```
   - **必须全部满足**：`board_name` 与 `dt_compat` 均严格为 **`friendlyarm,nanopi-r2s`**，显示 `MTD check: OK`，当前启动 TF 卡存在 `p1`、`p2` 分区且整卡容量 ≥ `1,228,800` 扇区（`600 MiB`）。
   - **上传前重要风险核对**：① 若连接了同签名（如默认 `PARTUUID=5452574f-02`）的其他 OpenWrt 磁盘请先拔除；② 首次从旧系统在线升级由旧系统 `/sbin/sysupgrade` 执行写盘；③ 若此前直接拉伸了 `p2` 分区容量，在线升级会触发整盘重写还原为 `512 MiB`（若建有 `p3` 且改过 `p2` 则会返回 `74` 拒绝覆盖，扩容建议保持 `p1/p2` 原始大小建独立 `p3` 并先离线备份数据）；④ 若保留旧配置升级且旧配置曾出现 `usbwan` 与 `LAN` 重复绑定，请先备份并人工核对 `network.usbwan.device`。
   - 在 LuCI「系统 → 备份与升级」直接上传原始压缩包 `maowrt-*-nanopi-r2s-squashfs-sysupgrade.img.gz`（在线升级无需提前解压）；**首次跨固件迁移取消勾选「保留配置」**，严禁 `-F` 强刷。

## 二、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**。请先在断开公网 `WAN` 的受控环境中用网线连接机身 **`LAN` 口（`eth1`）**，访问 **`http://192.168.6.1`** 立即设置 `root` 强密码后，再将 **`WAN` 口（`eth0`）** 接入外网。
- **默认参数**：`eth1` 为 `LAN`（`192.168.6.1`），`eth0` 为 `WAN`；默认启用软件流卸载、四核 SMP 中断分流、`fullconenat-sonic`（NAT1）及 USB Host 精简轻 NAS（`Samba4` + `usbwan`）。
