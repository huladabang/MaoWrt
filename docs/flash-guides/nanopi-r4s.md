# 友善 NanoPi R4S（标准版）— MaoWrt 刷写与系统内升级说明

> **社区测试版｜仅限无独立 MAC EEPROM 的标准版 `NanoPi R4S`（目标板名严格为 `friendlyarm,nanopi-r4s`）MicroSD/TF 卡全新写盘或同板名系统内升级｜未经本批实机验证**
>
> **机型隔离与单槽写盘风险提示**：
> 1. **严禁用于内置 32GB eMMC 的 `NanoPi R4SE`（`friendlyarm,nanopi-r4se`）或带板载 `24AA02E48` I2C MAC EEPROM（`2-0051`）的 `NanoPi R4S Enterprise Edition / 独立 MAC 企业版`（`friendlyarm,nanopi-r4s-enterprise`）**。
> 2. **写盘与升级数据说明**：全新写盘会清空目标 MicroSD/TF 卡全部数据（`32 MiB` 引导预留区 + `16 MiB` `/boot` + `512 MiB` SquashFS/F2FS `rootfs`）。首次从其他系统在线执行 `sysupgrade` 时，**实际执行校验与写盘的是当前旧系统**；若 TF 卡建有第 `3` 分区且前两分区布局与本镜像不同，`sysupgrade` 将拒绝升级（返回码 `74`）以防误删额外分区。单槽写盘中途断电或 TF 卡坏块无自动回滚，建议常备一张备用引导 TF 卡。首次跨固件迁移请取消勾选「保留配置」。

- **适用硬件**：`FriendlyElec NanoPi R4S` **标准版**（目标板名严格为 **`friendlyarm,nanopi-r4s`** · `RK3399` 六核 · `4GB LPDDR4` 或无独立 MAC 芯片的 `1GB DDR3` 标准版，采用官方 `rkbin` 自适应内存初始化引导 · `MicroSD/TF` 卡启动 · `1×1G WAN (eth0, 原生 GMAC) + 1×1G LAN (eth1, PCIe RTL8111H) + 2×USB 3.0`）
- **唯一固件文件**：`maowrt-*-nanopi-r4s-squashfs-sysupgrade.img.gz`（兼具 TF 卡直写首刷与带 `FWx0` 元数据的系统内在线升级功能）

## 一、MicroSD/TF 卡全新写盘步骤（推荐最稳妥方式）

1. 核对下载的 `maowrt-*-nanopi-r4s-squashfs-sysupgrade.img.gz` 文件 `SHA-256` 与发布页完全一致；
2. 准备容量 ≥ `8GB` 的高速 MicroSD/TF 卡，使用 BalenaEtcher、Rufus（DD 模式）或 `gunzip -c maowrt-*-nanopi-r4s-squashfs-sysupgrade.img.gz | dd of=/dev/<TF卡设备> bs=4M conv=fsync` 写入，确认校验无误后断电插卡开机。

## 二、已运行兼容 OpenWrt 系统的在线升级前只读核验

1. **在当前运行系统中执行只读板名、EEPROM 冲突与分区核验**（出现 `STOP` 请立即停止，切勿使用 `-F` 强刷）：
   ```sh
   printf 'board_name: '; cat /tmp/sysinfo/board_name 2>/dev/null || echo 'missing - STOP'
   printf 'dt_compat:  '; tr '\0' '\n' < /sys/firmware/devicetree/base/compatible 2>/dev/null | head -n 1
   [ -e /sys/bus/i2c/devices/2-0051/eeprom ] && echo 'I2C 2-0051 MAC EEPROM detected (Enterprise Edition) - STOP' || echo 'No 2-0051 EEPROM (Standard R4S): OK'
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
   - **必须全部满足以下实测条件**：
     - `board_name` 与 `dt_compat` 均严格为 **`friendlyarm,nanopi-r4s`**；
     - 显示 **`No 2-0051 EEPROM (Standard R4S): OK`** 且 **`MTD check: OK`**；
     - 当前启动 TF 卡存在分区 `p1` 与 `p2`，整卡容量 ≥ `1,228,800` 扇区（`600 MiB`）。
2. **执行系统内升级（上传前风险核对）**：
   - **上传前核对**：① 若连接了同签名（如默认 `PARTUUID=5452574f-02`）的其他 OpenWrt 存储盘请先移除；② 首次从旧系统迁移由旧系统 `/sbin/sysupgrade` 执行写盘；③ 若此前直接拉伸过 `p2` 分区容量，在线升级会触发整盘重写将 `p2` 还原为 `512 MiB`（若建有 `p3` 且改过 `p2` 则返回 `74` 拒绝覆盖，持久化扩容建议保持 `p1/p2` 原始大小建独立 `p3` 并提前离线备份数据）。
   - 在 LuCI「系统 → 备份与升级」直接上传原始压缩包 `maowrt-*-nanopi-r4s-squashfs-sysupgrade.img.gz`（在线升级无需解压）；**首次跨固件迁移请取消勾选「保留配置」**，严禁使用 `-F` 强刷。

## 三、受控环境首次初始化与默认网口

- **受控有线初始化**：全新安装默认**`root` 管理密码为空**。请先在断开公网 `WAN` 的受控环境中用网线连接机身 **`LAN` 口（`eth1`）**，访问 **`http://192.168.6.1`** 立即设置 `root` 管理密码后，再将 **`WAN` 口（`eth0`）** 接入上游网络。
- **默认参数**：`eth1` 为 `LAN`（`192.168.6.1`），`eth0` 为 `WAN`；默认启用软件流卸载（`flow_offloading=1`）、多核 `packet_steering=1` + 大核 SMP 中断亲和、`fullconenat-sonic`（NAT1）及双 USB 3.0 精简轻 NAS（`Samba4` + `usbwan`）。
