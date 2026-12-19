# 小米（MI）万兆路由器 (Xiaomi BE10000 / RC01) — MaoWrt 刷机与升级说明

- **适用硬件**：小米（MI）万兆路由器（型号 `RC01` / `Xiaomi BE10000` · `IPQ9570` 四核 A73 2.2GHz · `2GB DDR4` · `256MB SPI-NAND` · 三频 Wi-Fi 7 `BE10000` + `1×10G SFP+` + `1×10G RJ45` + `4×2.5G` + `USB 3.0` + 主动散热风扇 / 顶部 RGB 灯带 / NFC）
- **固件文件**：
  - `maowrt-*-xiaomi-be10000-squashfs-factory.ubi`（**首次刷入专用 UBI 工厂包**，同时支持「原厂固件解锁 SSH 双分区无损直刷」与「大分区第三方 U-Boot Web 刷入」）
  - `maowrt-*-xiaomi-be10000-squashfs-sysupgrade.bin`（**LuCI 后台在线升级包**，自动识别当前激活的 `rootfs` / `rootfs_1` 分区）
- **满血硬件驱动与加速**：基于 `Linux 6.18` + `Qualcomm PPE` 万兆硬件流量卸载与硬件 QoS（`luci-app-qca-ppe-qos`）、`AQR113C` 万兆电口（自动从原厂 `0:ethphyfw` 分区加载 PHY 固件）、`10G SFP+` 光口、`QCA8084` 4×2.5G 交换芯片、三频 `QCN9274` Wi-Fi 7 (`ath12k` + `WSI` 硬件环网)、`SONiC FullCone NAT1`、小米专属**风扇温控 / 顶部 RGB 氛围灯 / NFC 碰一碰配网控制面板**（`luci-app-xiaomi-controller`）以及精简 USB 3.0 轻 NAS / 共享上网套餐。

---

## 一、首次刷入步骤（1-2-3-4-5 标准流程）

> **重要提示**：无论采用方案 A（原厂引导 SSH 双分区直刷，无需改 U-Boot、零变砖风险）还是方案 B（刷入大分区 `mibib` + 第三方不死 U-Boot），**动闪存前请务必先完整备份 `0:MIBIB`、`0:APPSBL`、`0:ART`、`0:ETHPHYFW`、`bdata` 等原厂关键分区**！

### 方案 A：原厂固件解锁 SSH 双分区直刷（推荐新手 · 免改 U-Boot · 保留原厂第二分区）

1. **解锁原厂 SSH 并备份关键分区**：将原厂固件置于可解锁版本（如 `1.0.53`），使用 `xmir-patcher` 开启 SSH 并登录（`root`），执行 `cat /proc/mtd` 核对分区编号，并用 `nanddump` 备份 `0:MIBIB`、`0:ART`、`0:ETHPHYFW`、`bdata` 到电脑妥善保存。
2. **上传 `factory.ubi` 固件**：通过 SCP / WinSCP 将 `maowrt-*-xiaomi-be10000-squashfs-factory.ubi` 上传至路由器 `/tmp/factory.ubi`。
3. **确认当前引导槽位并定位备用分区**：
   ```sh
   nvram get flag_boot_rootfs
   grep -E '"rootfs(_1)?"' /proc/mtd
   ```
   - 若 `flag_boot_rootfs=0`（当前运行在 `rootfs`），则刷入目标为备用槽 **`rootfs_1`**（通常为 `/dev/mtd25`，请以 `grep` 实际显示的 `mtd` 编号为准，目标槽位号 `TARGET_SLOT=1`）；
   - 若 `flag_boot_rootfs=1`（当前运行在 `rootfs_1`），则刷入目标为备用槽 **`rootfs`**（通常为 `/dev/mtd24`，目标槽位号 `TARGET_SLOT=0`）。
4. **使用 `ubiformat` 刷入备用分区并切换引导标记**：
   ```sh
   # 示例：当前 flag_boot_rootfs=0，备用分区 rootfs_1 对应 /dev/mtd25
   ubiformat /dev/mtd25 -y -f /tmp/factory.ubi
   nvram set flag_boot_rootfs=1
   nvram set flag_last_success=1
   nvram set flag_boot_success=1
   nvram set flag_try_sys1_failed=0
   nvram set flag_try_sys2_failed=0
   nvram commit
   reboot
   ```
5. **等待首次启动进入 MaoWrt**：重启等待约 90 秒，待系统指示灯常亮后，电脑网线接任意 `2.5G LAN` 口（或 `10G SFP+` 口），浏览器访问 `http://192.168.6.1` 即可进入后台（`10G RJ45` 电口默认为 `WAN` 口）。

### 方案 B：已刷大分区 `mibib` + 第三方 Web U-Boot 刷入（~190MB 超大单分区空间）

1. 若设备已刷入小米万兆专用扩容 `mibib.bin` 与第三方 Web U-Boot，先将电脑网卡设为静态 IP `192.168.1.2`（掩码 `255.255.255.0`，网关 `192.168.1.1`），网线连接 `2.5G LAN` 口。
2. 路由器断电，按住机身 `Reset` 键不放并通电，约 15~20 秒待指示灯变为橙色常亮后松开。
3. 浏览器访问 `http://192.168.1.1` 进入 U-Boot Web 恢复界面，选择上传 **`maowrt-*-xiaomi-be10000-squashfs-factory.ubi`** 并点击刷入。
4. 刷写完成后将电脑网卡改回「自动获取 IP (DHCP)」，访问 `http://192.168.6.1` 登录 MaoWrt。

---

## 二、后续在线升级（LuCI 后台）

- 登录 MaoWrt 后台「**系统 → 备份与升级**」，点击「刷写新的固件」，上传 **`maowrt-*-xiaomi-be10000-squashfs-sysupgrade.bin`** 即可平滑升级（升级脚本会自动识别当前挂载的 `rootfs` 或 `rootfs_1` UBI 分区，原厂双分区与大分区 U-Boot 均完美支持保留配置升级）。

---

## 三、默认网口、登录与无线信息

- **默认网口分配**：`4×2.5G 电口 (lan1~lan4) + 1×10G SFP+ 光口 (sfp)` 桥接为 `LAN`，`1×10G RJ45 万兆电口 (wan)` 为 `WAN`（可在「网络 → 接口」自由互换）。
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（2.4G + 5.2G + 5.8G 三频自动初始化，初始开放无密码，首次登录后请及时设置密码）
- **专属硬件控制**：后台「**控制 → 小米硬件控制 (Xiaomi Control)**」支持调节主动散热风扇温控曲线、顶部 RGB 氛围灯模式/亮度/定时夜间开关以及 NFC 碰一碰连 Wi-Fi；「**网络 → PPE 硬件 QoS**」支持万兆硬件队列限速。
