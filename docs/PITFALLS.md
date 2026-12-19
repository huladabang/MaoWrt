# MaoWrt 跨平台编译与真机适配避坑规范 (`docs/PITFALLS.md`)

> 本文档永久沉淀 MaoWrt 在 **高通 (`qualcommax` / `qualcommbe`)** 与 **联发科 (`237-2410-6.6` / `237-mtwifi7-6.6` / `immortalwrt-master`)** 真机实测中排查出的底层驱动、内核模块与构建系统深坑。
> **任何新增机型或接入新上游分支时，必须对照本清单逐条核验，且对应的自动化门禁已固化在 `scripts/build.sh` 与 `scripts/verify_build.py` 中。**

---

## 1. 高通 `qualcommax` (`ath11k` + `nss_offload=1`) 开放无密码 Wi-Fi 无法获取 IP / 顶栏感叹号

### 实机现象（京东云 亚瑟 `IPQ6000` / 雅典娜 `IPQ6010`）
- 刷机首次启动后，手机/电脑可正常搜到并关联默认无密码 `MaoWrt-5G` / `MaoWrt-2.4G`（`iw station dump` 显示 `authorized: yes`、信号正常），但客户端迟迟拿不到 DHCP IP（回退到 `169.254.x.x`），macOS/手机顶栏显示 `!`（无互联网连接）；有线 LAN 口与 WAN 口上网完全正常。
- 底层计数器特征：`/sys/kernel/debug/qca-nss-drv/stats/wifili` 中 `wifili[0]_reo_reaped > 0`（Q6 无线固件已将上行帧送入 REO 环且被 NSS 收割），但 **`wifili[0]_rx_deliverd = 0`**（NSS 硬件层 100% 丢弃上行数据帧）。一旦在后台给 Wi-Fi 设上 WPA2/WPA3 密码，立刻恢复正常。

### 源码级根因
1. 高通 IPQ60xx / IPQ807x / IPQ50xx 开启 `ath11k nss_offload=1` 后，每个新关联客户端通过 `ath11k_nss_peer_create()` 在 NSS `wifili` 协处理器中注册时，初始状态为 **`auth_flag = 0`（未授权状态：NSS 仅放行 802.1X/WPA 握手 EAPOL 帧，丢弃一切 DHCP/ARP/IPv4/IPv6 数据包）**。
2. 在旧版 QSDK 移植补丁（如 `VIKINGYFY/immortalwrt @ main` 的 `199-003-ath11k-add-nss-support.patch`）中，`ath11k_nss_set_peer_authorize()`（发送 `NSS_WIFILI_PEER_UPDATE_AUTH_FLAG` 将 `auth_flag` 置为 `1`）**仅在 `ath11k_mac_op_set_key()`（安装加密密钥函数）中被调用**，而在 `ath11k_mac_op_sta_state()` 的 `IEEE80211_STA_ASSOC -> IEEE80211_STA_AUTHORIZED` 状态切换分支中漏掉了调用！（上游原作者是通过在 `mac80211.uc` 硬编码默认密码 `12345678` 掩盖了此 Bug；而在较新的 `owrt` 分支 `905-ath11k-tell-the-NSS-firmware-how-frames-are-protected.patch` 中才修复为跟随 `sta_state` 端口授权状态。）
3. MaoWrt 全系标准要求首次开机默认提供无密码开放 `MaoWrt-2.4G` / `MaoWrt-5G`（`encryption='none'`）方便免网线开箱配置；开放网络不走 `set_key`，导致 NSS 永远保持 `auth_flag = 0`，把所有客户端上行 DHCP 请求全部丢弃。

### 根治方案与自动化门禁（严禁再犯）
- **驱动热修复补丁**：`patches/vikingyfy-qualcommax/999-935-ath11k-nss-authorize-peer-on-sta-state.patch`（由 `apply_vikingyfy_qualcommax_fixes.py` 在 `scripts/build.sh` 中自动注入并在补丁变更时清理旧 `mac80211-*` 构建缓存）：
  1. 新增 `ath11k_nss_set_peer_auth_flag(ar, peer_id, auth_flag)`，在 `ath11k_mac_op_sta_state()` 的 `ASSOC -> AUTHORIZED` 时同步向 NSS 下发 `auth_flag = 1`，在 `AUTHORIZED -> ASSOC` 时下发 `auth_flag = 0`；
  2. 在 `ath11k_mac_op_set_key()` 中增加 `cmd == SET_KEY` 与 `if (peer)` 空指针保护，并在无客户端清空最后一个组密钥（加密切回开放模式）时将 NSS vdev 安全类型重置为 `0` (`PEER_SEC_TYPE_NONE`)。
- **双层自动化门禁**：
  1. `scripts/build.sh` `[PRE-CHECK]`：凡检测到启用 `kmod-ath11k` + `nss_offload=1`（`CONFIG_ATH11K_NSS_SUPPORT=y`），自动扫描 `package/kernel/mac80211/patches/` 是否包含 `ath11k_nss_set_peer_auth_flag` 或 `nss_wifi_peer_authorize`；若未来接入新的高通 NSS 仓库漏打补丁，**编译前直接 `[FATAL]` 阻断**。
  2. `scripts/verify_build.py`：编译完成后用 `unsquashfs` 直接解包固件内的 `/lib/modules/*/ath11k.ko` 二进制文件，校验 `.rodata` 中必须存在 `"Unable to authorize NSS peer"` 或 `"NSS peer authorization true failed"` 标记字符串，否则判定自检 `FAIL`——彻底杜绝旧缓存 `.ko` 混入发布包。

---

## 2. 高通双分区 eMMC / NAND 机型 U-Boot 环境变量与 `sysupgrade` 分区槽位

- **京东云 eMMC 机型（亚瑟 / 雅典娜）`0:APPSBLENV` 陷阱**：
  - 刷入第三方 `uBootKit` (`u-boot.mbn`) 后，**必须同步清空 `0:APPSBLENV` 分区**（`dd if=/dev/zero of=/dev/mmcblk0p...`），否则原厂残留的 `serverip=192.168.10.10` / `bootcmd` 环境变量会导致按 Reset 亮蓝灯后无法进入 `192.168.1.1` Web 恢复页。
- **小米万兆 (`xiaomi-be10000`) 双槽位 NAND 在线升级自适应**：
  - 原厂双分区 UBI 可能从 `rootfs` 或 `rootfs_1` 启动，而扩容单分区 U-Boot 固定为 `rootfs`；`scripts/build.sh` 已对 `target/linux/qualcommbe/ipq95xx/base-files/lib/upgrade/platform.sh` 注入 `/sys/class/ubi/ubi0/mtd_num` 动态探测逻辑，确保两种布局下 LuCI 在线升级均写入当前活跃 UBI 分区。

---

## 3. eMMC 机型 `autosamba` (`20-smb`) 热插拔死锁导致开机慢

- **根因**：ImmortalWrt `autosamba` 的 `/etc/hotplug.d/block/20-smb` 默认未正确跳过内置 eMMC 的几十个 `mmcblk0p*` 分区且调用 `wait_for_init` 循环 `sleep 30`，阻塞 `procd` 热插拔队列长达数分钟。
- **根治与门禁**：`scripts/build.sh` 自动剔除 `20-smb` 中的 `mmcblk*)` 误匹配与 `wait_for_init`，`scripts/verify_build.py` 解包 SquashFS 抽检 `20-smb` 确保零残留。

---

## 4. 引入 `istore` feed 导致 `distfeeds.conf` / `distfeeds.list` 出现 404 `/istore` 死链

- **根因**：`feeds.conf.default` 加入 `src-git istore` 后，若未显式关闭 `CONFIG_FEED_istore`，构建系统会在 `/etc/opkg/distfeeds.conf`（或 APK `distfeeds.list`）写入镜像站不存在的 `/istore` 目录，导致 `opkg update` 报 `wget returned 8` (HTTP 404)。
- **根治与门禁**：`configs/common.config` 强制 `# CONFIG_FEED_istore is not set`，`scripts/build.sh` 与 `scripts/verify_build.py` 双重扫描 `.config` 与解包后的 `distfeeds`，发现 `/istore` 死链直接阻断构建。

---

## 5. 联发科 Wi-Fi 7 (`MT7987A` + `MT7992E` / 主线 `mt76`) 射频微码与 WED 硬件卸载

- **闭源 `237-mtwifi7-6.6`（如腾达 BE7200 Ultra）**：
  1. 必须核对 `CONFIG_MTK_WIFI7_SKU_TYPE="BE7200"`（防 `defconfig` 默认残留 `"BE5040"` 打错 `_2_1` 微码导致 `hwifi_mcu_tx() ret -12` 无无线信号）；
  2. `mt7992.1.dat` 保持精简稳定配置（`E2pAccessMode=2` + `WHNAT=1`，不开启实验性 `MloSyncTx=1`），并在切换机型编译前执行 `mt_hwifi`/`mt_wifi7`/`warp` 模块 `clean`。
- **主线开源 `mt76` (`mt7996e`)**：
  - OpenWrt 的 `kmodloader` **不识别** `/etc/modules.d/` 下的 `options mt7996e wed_enable=Y` 语法，必须直接写 `mt7996e wed_enable=Y` 到 `/etc/modules.d/mt7996e` 才能真正激活无线 WED 硬件加速。
