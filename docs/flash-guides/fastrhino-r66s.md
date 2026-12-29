# 电犀牛 FastRhino R66S（双 2.5G 软路由）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限 TF 卡启动版 `Lunzn FastRhino R66S`（目标板名严格为 `lunzn,fastrhino-r66s`）MicroSD/TF 卡全新写盘或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离与单槽写盘风险提示**：
> 1. **严禁与四网口内置 eMMC 款 `FastRhino R68S`（`lunzn,fastrhino-r68s`）或第三方自行焊接 SPI/eMMC 改版布局混刷**。
> 2. 全新写盘会清空目标 MicroSD/TF 卡全部数据。首次从旧系统执行 `sysupgrade` 时由当前运行的旧系统执行写盘；若 TF 卡建有 `p3` 等额外数据分区且前两分区布局与本镜像（`16 MiB + 512 MiB`）不同，`sysupgrade` 将返回 `74` 拒绝覆盖以保护额外分区数据。单槽写盘中途断电或 TF 卡损坏无自动回滚，建议备妥一张备用 TF 卡，严禁 `-F` 强刷，首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`电犀牛 Lunzn FastRhino R66S`（目标板名严格为 **`lunzn,fastrhino-r66s`** · `RK3568` 四核 · `1GB/2GB RAM` · `MicroSD/TF` 卡启动 · `2×2.5G Ethernet (eth0 LAN + eth1 WAN · RTL8125B)` · 机身无外置 USB-A 接口，已精简 USB 存储组件）
- **唯一固件文件**：`maowrt-*-fastrhino-r66s-squashfs-sysupgrade.img.gz`

## 一、MicroSD/TF 卡写盘与系统内升级前只读核验

1. **方式 A — MicroSD/TF 卡全新写盘（推荐，注意 `dd` 前须先解压）**：核对 `SHA-256` 后用 BalenaEtcher（自动解压 `.img.gz`）或流式解压命令 `gunzip -c maowrt-*-fastrhino-r66s-squashfs-sysupgrade.img.gz | dd of=/dev/<TF卡整盘设备> bs=4M conv=fsync` 将镜像写入高速 TF 卡（≥ `8GB`，会清空该卡数据；**切勿将未解压的 `.img.gz` 直接 `dd` 到扇区 0**），断电插卡上电启动。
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
   - **必须全部满足**：`board_name` 与 `dt_compat` 均严格为 **`lunzn,fastrhino-r66s`**，显示 `MTD check: OK`，当前启动 TF 卡存在 `p1`、`p2` 分区且整卡容量 ≥ `1,228,800` 扇区（`600 MiB`）。
   - **上传前重要风险核对**：① 若机内存在任何同签名（如默认 `PARTUUID=5452574f-02`）的第二存储介质请立即停止；② 首次从旧系统迁移由旧系统 `/sbin/sysupgrade` 执行写盘；③ 若曾直接拉伸 `p2` 分区，升级会走整盘重写还原为 `512 MiB`（若建有 `p3` 且改过 `p2` 则返回 `74` 拒绝覆盖，扩容建议保持 `p1/p2` 原始大小建独立 `p3` 并先离线备份数据）。
   - 在 LuCI「系统 → 备份与升级」直接上传原始 `.img.gz` 文件 `maowrt-*-fastrhino-r66s-squashfs-sysupgrade.img.gz`（在线升级无需解压）；**首次跨固件迁移取消勾选「保留配置」**，严禁 `-F` 强刷。

## 二、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**。请先在断开公网 `WAN` 的受控环境中用网线连接机身 **`2.5G LAN` 口（`eth0`）**，访问 **`http://192.168.6.1`** 立即设置 `root` 强密码后，再将 **`2.5G WAN` 口（`eth1`）** 接入外网。
- **默认参数**：`eth0`（`2.5G`）为 `LAN`，`eth1`（`2.5G`）为 `WAN`；默认启用软件流卸载、四核 SMP 中断分流及 `fullconenat-sonic`（NAT1）。
