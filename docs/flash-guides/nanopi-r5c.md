# 友善 NanoPi R5C（双 2.5G + 可选 RTL8822CE 无线）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限 `FriendlyElec NanoPi R5C`（目标板名严格为 `friendlyarm,nanopi-r5c`）TF 卡写盘启动或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离与单槽写盘风险提示**：
> 1. **严禁与三网口款 `NanoPi R5S`（`friendlyarm,nanopi-r5s`）或 `NanoPi R6C` 混刷**。
> 2. 本包为标准 OpenWrt `sysupgrade.img.gz` 镜像（非友善闭源 `eflasher` 卡刷包），支持写入 MicroSD/TF 卡直接启动，或在已运行 `friendlyarm,nanopi-r5c` 兼容 OpenWrt 系统（TF 或内置 eMMC）中在线升级当前活动启动盘。若启动盘存在 `p3` 等额外数据分区且前两分区布局与本镜像（`16 MiB + 512 MiB`）不同，`sysupgrade` 将返回 `74` 拒绝覆盖以保护额外分区数据。单槽写盘无自动回滚，建议备妥救援 TF 卡，严禁 `-F` 强刷，首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`FriendlyElec NanoPi R5C`（目标板名严格为 **`friendlyarm,nanopi-r5c`** · `RK3568` 四核 · `1GB/2GB/4GB RAM` · `8GB/16GB/32GB eMMC + MicroSD` · `1×2.5G LAN (eth0) + 1×2.5G WAN (eth1) + 2×USB 3.2 Gen1 + M.2 E-Key 无线网卡位`）
- **M.2 无线网卡说明**：已按上游默认配置内置 **`RTL8822CE`（`kmod-rtw88-8822ce` + `rtl8822ce-firmware` + `wpad-openssl`）** 驱动；若本机加装了 `RTL8822CE` 网卡，全新启动会自动初始化 `MaoWrt-2.4G` / `MaoWrt-5G`；若未安装无线网卡，则作为纯有线双 2.5G 软路由正常全功能运行（其他型号 M.2 无线卡需进系统后自行补装对应驱动）。
- **唯一固件文件**：`maowrt-*-nanopi-r5c-squashfs-sysupgrade.img.gz`

## 一、TF 卡写盘与系统内升级前只读核验

1. **方式 A — MicroSD/TF 卡全新写盘（注意 `dd` 前须先解压）**：核对 `SHA-256` 后用 BalenaEtcher（自动解压 `.img.gz`）或流式解压命令 `gunzip -c maowrt-*-nanopi-r5c-squashfs-sysupgrade.img.gz | dd of=/dev/<TF卡整盘设备> bs=4M conv=fsync` 写入高速 TF 卡（会清空该 TF 卡数据；**切勿将未解压的 `.img.gz` 直接 `dd` 到扇区 0**），断电插卡上电即可从 TF 卡引导启动。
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
     case "${b##*/}" in *boot[0-9]*|*rpmb*) continue ;; esac
     printf '%-12s start=%-10s sectors=%s\n' "${b##*/}" "$(cat "$b/start" 2>/dev/null || echo -)" "$(cat "$b/size" 2>/dev/null || echo -)"
   done
   ```
   - **必须全部满足**：`board_name` 与 `dt_compat` 均严格为 **`friendlyarm,nanopi-r5c`**，显示 `MTD check: OK`，当前活动启动盘存在 `p1`、`p2` 分区且容量 ≥ `1,228,800` 扇区（`600 MiB`）。
   - **双盘同签名双向停止与扩容风险提示（上传前必读）**：① **无论计划升级内置 eMMC 还是 TF 卡，只要两个在线介质具有相同的磁盘签名/根分区标识（如默认 `PARTUUID=5452574f-02`），仅凭 `root=PARTUUID=...` 无法区分目标盘，必须立即停止并先移除闲置同签名介质**；② 首次从旧系统迁移由旧系统 `/sbin/sysupgrade` 执行写盘；③ 若曾直接拉伸 `p2` 分区，升级会走整盘重写还原为 `512 MiB`（若同时存在 `p3` 则返回 `74` 拒绝覆盖，扩容建议保持 `p1/p2` 原始大小建独立 `p3` 并提前离线备份数据）。
   - 在 LuCI「系统 → 备份与升级」直接上传原始 `.img.gz` 文件 `maowrt-*-nanopi-r5c-squashfs-sysupgrade.img.gz`（在线升级无需解压）；**首次跨固件迁移取消勾选「保留配置」**，严禁 `-F` 强刷。

## 二、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**，且若机身装有 `RTL8822CE` 无线模块则**初始无线开放无加密**（即使断开 `WAN` 口，附近设备仍可连入未加密无线）。请先在受控环境中用网线连接机身 **`2.5G LAN` 口（`eth0`）**，访问 **`http://192.168.6.1`** 立即设置 `root` 强密码（及无线加密密码）后，再将 **`2.5G WAN` 口（`eth1`）** 接入外网。
- **默认参数**：`eth0`（`2.5G`）为 `LAN`，`eth1`（`2.5G`）为 `WAN`；默认启用软件流卸载、多核 SMP 加速、`fullconenat-sonic`（NAT1）及 USB 3.2 精简轻 NAS（`Samba4` + `usbwan`）。
