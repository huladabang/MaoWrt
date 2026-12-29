# 友善 NanoPi R5S（三网口 2.5G + NVMe）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限 `FriendlyElec NanoPi R5S`（目标板名严格为 `friendlyarm,nanopi-r5s`）TF 卡写盘启动或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离与存储风险提示**：
> 1. **严禁与双网口款 `NanoPi R5C`（`friendlyarm,nanopi-r5c`）或 `NanoPi R6S` 混刷**。
> 2. 本包为标准 OpenWrt `sysupgrade.img.gz` 镜像（非友善闭源 `eflasher` 卡刷包），既可直接写入 MicroSD/TF 卡引导启动，也可在已运行 `friendlyarm,nanopi-r5s` 兼容 OpenWrt 系统（TF 或内置 eMMC 启动）中在线升级当前活动启动盘。若当前启动盘建有 `p3` 等额外数据分区且前两分区布局与本镜像（`16 MiB + 512 MiB`）不同，`sysupgrade` 将拒绝升级（返回码 `74`）以防擦除额外分区；升级前请确认底部 M.2 NVMe 数据盘已做好备份并备妥救援 TF 卡。单槽写盘无自动回滚，严禁使用 `-F` 强刷，首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`FriendlyElec NanoPi R5S`（目标板名严格为 **`friendlyarm,nanopi-r5s`** · `RK3568` 四核 · `2GB/4GB RAM` · `8GB/16GB/32GB eMMC + MicroSD + M.2 NVMe 插槽` · `1×1G WAN (eth0) + 2×2.5G LAN (eth1, eth2 · RTL8125BG) + 2×USB 3.0`）
- **唯一固件文件**：`maowrt-*-nanopi-r5s-squashfs-sysupgrade.img.gz`（已内置 `kmod-r8125` 与 `kmod-nvme`）

## 一、TF 卡写盘与系统内升级前只读核验

1. **方式 A — MicroSD/TF 卡全新写盘**：核对 `SHA-256` 后用 BalenaEtcher 或 `dd` 将镜像写入高速 TF 卡（会清空该 TF 卡数据），断电插卡上电即可从 TF 卡优先引导启动。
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
   for b in /sys/class/block/mmcblk[0-9]* /sys/class/block/nvme[0-9]*n[0-9]*; do
     [ -e "$b" ] || continue
     case "${b##*/}" in *boot[0-9]*|*rpmb*) continue ;; esac
     printf '%-12s start=%-10s sectors=%s\n' "${b##*/}" "$(cat "$b/start" 2>/dev/null || echo -)" "$(cat "$b/size" 2>/dev/null || echo -)"
   done
   ```
   - **必须全部满足**：`board_name` 与 `dt_compat` 均严格为 **`friendlyarm,nanopi-r5s`**，显示 `MTD check: OK`，当前活动启动 MMC 设备包含 `p1`、`p2` 分区且容量 ≥ `1,228,800` 扇区（`600 MiB`）。**双介质同签名防误写提示**：若内置 eMMC 与卡槽内的 TF 卡同时刷有默认签名（`PARTUUID=5452574f-02`）的 OpenWrt 镜像，在线升级内置 eMMC 前请先拔出闲置的 OpenWrt TF 卡，避免跨介质命中。
   - 在 LuCI「系统 → 备份与升级」上传 `maowrt-*-nanopi-r5s-squashfs-sysupgrade.img.gz`；**首次跨固件迁移取消勾选「保留配置」**，严禁 `-F` 强刷。

## 二、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**。请先在断开公网 `WAN` 的受控环境中连接机身任一 **`2.5G LAN` 口（`eth1` = `LAN1` 或 `eth2` = `LAN2`）**，访问 **`http://192.168.6.1`** 立即设置 `root` 强密码后，再将千兆 **`WAN` 口（`eth0`）** 接入外网。
- **默认网口与功能**：`eth1` + `eth2`（双 `2.5G`）桥接为 `LAN`，`eth0`（`1G`）为 `WAN`；默认启用软件流卸载、多核 SMP 加速、`fullconenat-sonic`（NAT1）、M.2 NVMe 驱动及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。
