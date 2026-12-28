# 奇虎 360 无线路由器 V6 — MaoWrt 系统内升级说明

> **适用范围与风险提示**：本包仅供**已运行兼容 OpenWrt / ImmortalWrt 系统（`qualcommax/ipq60xx`）、板名（`qihoo,360v6`）和 NAND 分区容量均匹配**的用户测试。**尚未验证原厂固件直接转入和第三方 Web U-Boot 首刷**（例如 uBootKit 的支持表中 360 V6 NAND 模式不支持直接刷入 OpenWrt `sysupgrade.bin`，请勿在 Web U-Boot 中上传本包）。升级前请先备份配置与关键分区（`0:ART`、含本机 MAC 的 `factory`、`0:MIBIB`、`0:APPSBL`），确认具备可用的恢复方案。跨固件首次转入请**勿勾选「保留旧配置」**，升级后重新设置网络；遇到**型号/板名不符、校验失败、提示要求强制升级或无法确定当前分区**时，请立即停止操作。

- **适用硬件**：奇虎 360 全屋路由 V6（板名 `qihoo,360v6` · `IPQ6000` · `512MB RAM` · `128MB NAND` · `4×1G (QCA8075)`）
- **严格机型隔离提示**：
  - **严禁与 `Redmi AX5` 固件交换使用**！两款 `IPQ6000` 固件包体积接近，但内嵌 DTB 设备树、无线板级射频校准数据（`Qihoo-360V6` vs `Redmi-AX5`）及 `factory` 分区 MAC 地址读取逻辑完全不同，刷机前必须核对完整文件名与 `SHA-256` 校验值。
- **唯一固件文件**：`maowrt-*-qihoo-360v6-squashfs-sysupgrade.bin`（约 `30.5 MiB`，带 `FWx0` 元数据的 `sysupgrade-tar` 系统内升级包，不附带 U-Boot 或 `MIBIB`）

## 一、升级前分区核验与系统内升级步骤

1. **在当前运行的兼容 OpenWrt 系统中核对板名与分区容量**：
   - SSH 执行 `cat /tmp/sysinfo/board_name` 确认输出严格为 **`qihoo,360v6`**；
   - 本机通过 `SMEM` 获取分区，且首次升级时的写入动作由当前运行的旧系统执行。请执行 `cat /proc/mtd` 与 `ubinfo -a` 核实 `factory` 分区存在、当前 `ubi0` 所在分区容量充足（需远大于 `30.5 MiB` 留足 `overlay` 余量；构建报告中的 `108 MiB` 仅为扩容分区核算参数，实际容量以实机 `ubinfo -a` 为准）及旧系统 `/lib/upgrade/platform.sh` 升级路径。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-qihoo-360v6-squashfs-sysupgrade.bin` 与 `SHA-256` 校验值一致；
   - 在现有 LuCI 后台「系统 → 备份与升级」上传升级（跨固件首次转入请**取消勾选「保留配置」**；升级后请逐一核对本机 `LAN / WAN` MAC 地址及 `lan1 ~ lan3 / wan` 四个千兆网口对应关系）。

## 二、首次启动安全初始化顺序与默认参数

- **推荐初始化顺序**：全新不保留配置安装默认采用**空管理密码**与**开放无线**，建议先**断开上级外网、通过有线连接千兆 `LAN` 口（`lan1 ~ lan3`）**，访问 `http://192.168.6.1` 第一时间设置管理员 `root` 密码与 Wi-Fi 加密密码后，再接入 `WAN` 口外网。
- **默认网口分配**：`lan1 ~ lan3` 为千兆 `LAN`，`wan` 为千兆 `WAN`
- **默认后台地址**：`http://192.168.6.1`（用户名 `root`，全新安装初始密码为空）
- **默认无线名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（全新安装初始开放无密码）
