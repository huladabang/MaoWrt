# 友善 NanoPi R4SE（4GB + 32GB eMMC 版）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限内置 32GB eMMC 的 `NanoPi R4SE`（目标板名严格为 `friendlyarm,nanopi-r4se`）TF 卡写盘启动或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离与存储介质风险提示**：
> 1. **严禁与无内置 eMMC 的 `NanoPi R4S`（`friendlyarm,nanopi-r4s`）或 `R4S Enterprise` 混刷**。
> 2. 本镜像为标准 OpenWrt `sysupgrade.img.gz` 磁盘镜像（**并非友善官方闭源 `eflasher` 自动刷 eMMC 卡刷包**）：可直接写入 MicroSD/TF 卡插卡从 TF 启动，或在已运行 `board_name` 为 **`friendlyarm,nanopi-r4se`** 的兼容 OpenWrt 系统（无论是 TF 启动还是已装入内置 eMMC 启动）中对该当前活动启动介质执行在线 `sysupgrade`。首次从旧系统升级时由旧系统 `/sbin/sysupgrade` 执行写盘；若当前启动盘含第 `3` 个及以上自建数据分区且前两分区布局与本镜像（`16 MiB + 512 MiB`）不同，`sysupgrade` 会拒绝升级（返回码 `74`）以保护额外分区数据。单槽写盘无自动回滚，升级 eMMC 系统前请确保备有可启动的救援 TF 卡。首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`FriendlyElec NanoPi R4SE`（目标板名严格为 **`friendlyarm,nanopi-r4se`** · `RK3399` 六核 · `4GB LPDDR4 + 32GB eMMC + MicroSD` · `1×1G WAN (eth0) + 1×1G LAN (eth1) + 2×USB 3.0`）
- **唯一固件文件**：`maowrt-*-nanopi-r4se-squashfs-sysupgrade.img.gz`

## 一、MicroSD/TF 卡全新写盘与系统内升级前只读核验

1. **方式 A — MicroSD/TF 卡全新写盘启动（注意 `dd` 前须先解压）**：
   - 核对 `maowrt-*-nanopi-r4se-squashfs-sysupgrade.img.gz` 的 `SHA-256` 后，用 BalenaEtcher（自动解压 `.img.gz`）或流式解压命令 `gunzip -c maowrt-*-nanopi-r4se-squashfs-sysupgrade.img.gz | dd of=/dev/<TF卡整盘设备> bs=4M conv=fsync` 写入高速 TF 卡（会清空该 TF 卡全部数据；**切勿将未解压的 `.img.gz` 直接 `dd` 到扇区 0**），断电插入 `NanoPi R4SE` 即可从 TF 卡引导进入 MaoWrt。
2. **方式 B — 已运行兼容 OpenWrt 系统的在线升级前只读核验**（先确认板名与当前活动启动介质，出现 `STOP` 立即停止）：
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
   - **必须全部满足**：`board_name` 与 `dt_compat` 均严格为 **`friendlyarm,nanopi-r4se`**，显示 `MTD check: OK`，当前活动启动盘存在 `p1` 与 `p2` 分区且容量 ≥ `1,228,800` 扇区（`600 MiB`）。
   - **双盘同签名双向停止与扩容风险提示（上传前必读）**：① **无论打算升级内置 eMMC 还是 TF 卡，只要内置 eMMC 与卡槽内的 TF 卡同时具有相同的磁盘签名/根分区标识（如均刷有默认 `PARTUUID=5452574f-02` 的 OpenWrt 镜像），仅凭 `root=PARTUUID=...` 无法唯一区分，必须立即停止并先移除闲置介质后再升级**（本版升级程序检测到多盘同签名会直接拒绝，而旧系统升级程序可能按枚举顺序误写另一块盘）；② 首次从旧系统升级时由旧系统 `/sbin/sysupgrade` 控制写盘；③ 若曾直接拉伸 `p2` 分区，升级会触发整盘重写将 `p2` 还原为 `512 MiB`（若同时存在 `p3` 则返回 `74` 拒绝覆盖，扩容建议保持 `p1/p2` 原始大小建独立 `p3` 并先离线备份数据）。
   - 核验无误后在 LuCI「系统 → 备份与升级」直接上传原始 `.img.gz` 文件 `maowrt-*-nanopi-r4se-squashfs-sysupgrade.img.gz`（在线升级无需解压）；**首次跨固件迁移取消勾选「保留配置」**，严禁使用 `-F` 强刷。

## 二、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**。请先在受控局域网中连接机身 **`LAN` 口（`eth1`）**，登录 **`http://192.168.6.1`** 设置 `root` 强密码后，再将 **`WAN` 口（`eth0`）** 接入外网。
- **默认参数**：`eth1` 为 `LAN`（`192.168.6.1`），`eth0` 为 `WAN`；默认开启软件流卸载、多核 SMP 加速、`fullconenat-sonic`（NAT1）及 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。
