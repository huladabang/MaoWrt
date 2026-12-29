# 电犀牛 FastRhino R68S（四网口 2.5G+1G 内置 eMMC）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限已运行主线 OpenWrt / ImmortalWrt 的 `Lunzn FastRhino R68S`（目标板名严格为 `lunzn,fastrhino-r68s`，`compat_version = 1.1`）TF 卡写盘启动或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离、`compat_version 1.1` 与存储风险提示**：
> 1. **严禁与双网口款 `FastRhino R66S`（`lunzn,fastrhino-r66s`）混刷，严禁从电犀牛原厂固件（Rockchip 专有 parameter/loader 分区表，非主线 MBR 双分区布局）直接在线刷入本包**（本页不提供 Maskrom `rkdeveloptool` 线刷教程）。
> 2. **`compat_version = 1.1` 接口命名迁移提示**：主线 OpenWrt 自 `compat_version 1.1` 起统一了 `R68S` 的 `eth0..eth3` 网口顺序。若当前旧系统 `compat_version` 为 `1.0`（或为空），升级时**必须取消勾选「保留配置」（`sysupgrade -n`）**，否则会被版本兼容检查直接拦截，切勿加 `-F` 强行保留旧网口配置导致失联！
> 3. 若活动启动盘（TF 卡或已刷主线布局的内置 eMMC）存在 `p3` 等额外数据分区且前两分区布局与本镜像（`16 MiB + 512 MiB`）不同，`sysupgrade` 将返回 `74` 拒绝覆盖以保护额外分区数据。单槽写盘无自动回滚，建议备妥救援 TF 卡。

- **适用硬件**：`电犀牛 Lunzn FastRhino R68S`（目标板名严格为 **`lunzn,fastrhino-r68s`** · `RK3568` 四核 · `2GB/4GB RAM` · `16GB/32GB eMMC + MicroSD` · `2×2.5G + 2×1G Ethernet [eth0/eth1/eth2 LAN + eth3 WAN] + USB 3.0 + USB 2.0`）
- **唯一固件文件**：`maowrt-*-fastrhino-r68s-squashfs-sysupgrade.img.gz`

## 一、TF 卡写盘与系统内升级前只读核验

1. **方式 A — MicroSD/TF 卡全新写盘（注意 `dd` 前须先解压）**：核对 `SHA-256` 后用 BalenaEtcher（自动解压 `.img.gz`）或流式解压命令 `gunzip -c maowrt-*-fastrhino-r68s-squashfs-sysupgrade.img.gz | dd of=/dev/<TF卡整盘设备> bs=4M conv=fsync` 将镜像写入高速 TF 卡（会清空该 TF 卡数据；**切勿将未解压的 `.img.gz` 直接 `dd` 到扇区 0**），断电插卡引导（需设备引导顺序支持 SD 优先或已运行主线 U-Boot）。
2. **方式 B — 已运行主线兼容 OpenWrt 系统的在线升级前只读核验**（出现 `STOP` 请立即停止）：
   ```sh
   printf 'board_name:     '; cat /tmp/sysinfo/board_name 2>/dev/null || echo 'missing - STOP'
   printf 'dt_compat:      '; tr '\0' '\n' < /sys/firmware/devicetree/base/compatible 2>/dev/null | head -n 1
   printf 'compat_version: '; uci -q get system.@system[0].compat_version || echo '1.0 (must upgrade WITHOUT keeping config: sysupgrade -n)'
   if [ -r /proc/mtd ] && grep -qE '"(kernel|rootfs|ubi|firmware)"' /proc/mtd; then
     echo 'MTD conflict - STOP'
   else
     echo 'MTD check: OK'
   fi
   printf 'boot root:      '; tr ' ' '\n' < /proc/cmdline | grep '^root=' || echo 'unknown - STOP'
   for b in /sys/class/block/mmcblk[0-9]*; do
     [ -e "$b" ] || continue
     case "${b##*/}" in *boot[0-9]*|*rpmb*) continue ;; esac
     printf '%-12s start=%-10s sectors=%s\n' "${b##*/}" "$(cat "$b/start" 2>/dev/null || echo -)" "$(cat "$b/size" 2>/dev/null || echo -)"
   done
   ```
   - **必须全部满足**：
     - `board_name` 与 `dt_compat` 均严格为 **`lunzn,fastrhino-r68s`**，显示 `MTD check: OK`；
     - `boot root` 为主线 MBR 双分区布局（`root=PARTUUID=xxxxxxxx-02`），当前活动启动盘存在 `p1`（`start=65536`）与 `p2` 分区且容量 ≥ `1,228,800` 扇区（`600 MiB`）（若看到多个 `PARTNAME=uboot/boot/rootfs/userdata` 原厂 GPT 分区说明仍为原厂分区表，请立即停止！）。
   - **双盘同签名双向停止与扩容风险提示（上传前必读）**：① **无论计划升级内置 eMMC 还是 TF 卡，只要两个在线介质具有相同的磁盘签名/根分区标识（如默认 `PARTUUID=5452574f-02`），仅凭 `root=PARTUUID=...` 无法区分目标盘，必须立即停止并先移除闲置同签名介质**；② 首次从旧系统迁移由旧系统 `/sbin/sysupgrade` 执行写盘；③ 若曾直接拉伸 `p2` 分区，升级会走整盘重写还原为 `512 MiB`（若同时存在 `p3` 则返回 `74` 拒绝覆盖，扩容建议保持 `p1/p2` 原始大小建独立 `p3` 并提前离线备份数据）。
   - 在 LuCI「系统 → 备份与升级」直接上传原始 `.img.gz` 文件 `maowrt-*-fastrhino-r68s-squashfs-sysupgrade.img.gz`（在线升级无需解压）；**首次跨固件或从 `compat_version 1.0` 迁移时必须取消勾选「保留配置」**，严禁 `-F` 强刷。

## 二、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**。请先在断开公网 `WAN` 的受控环境中用网线连接机身任一 **`LAN` 口（`eth0`、`eth1` 或 `eth2`）**，访问 **`http://192.168.6.1`** 立即设置 `root` 强密码后，再将 **`WAN` 口（`eth3`）** 接入外网。
- **默认参数**：`eth0 + eth1 + eth2` 桥接为 `LAN`（`192.168.6.1`），`eth3` 为 `WAN`；默认启用软件流卸载、四核 SMP 中断分流、`fullconenat-sonic`（NAT1）及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。
