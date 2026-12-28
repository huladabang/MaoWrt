# 诺基亚贝尔 XG-040G-MF — MaoWrt 万兆光猫系统内升级说明 (`nokia-xg-040g-mf`)

> **适用范围与风险提示**：本包仅供**已完成 UBI 分区转换、正在运行兼容 OpenWrt / ImmortalWrt / PonWrt 系统（板名严格为 `nokia,xg-040g-mf-ubi`）且 UBI 启动卷与校准卷完整匹配**的诺基亚贝尔 `XG-040G-MF` 系统内升级测试。**严禁在原厂固件后台、未经核验的 U-Boot 或非 UBI 版 `nokia,xg-040g-mf` 上直刷本 `.itb` 文件**（本仓库不提供原厂首刷镜像与引导文件）。板名、UBI 卷、可用空间、离机校准备份或恢复方案有任何一项无法确认，或出现校验告警时，**请立即停止，切勿强制升级，也切勿新建空卷凑齐名称**。

- **适用硬件**：诺基亚贝尔 `XG-040G-MF`（达发双核 `AN7583DT` · `512MB RAM` · `256MB SPI-NAND` · `1×2.5G (EN8811H) + 3×1G + USB 3.0 + USB 2.0` · `XG-PON`）
  - ⚠️ **严格型号与布局隔离**：**仅**适用于板名为 **`nokia,xg-040g-mf-ubi`** 的双核 `AN7583DT` UBI 布局机型；**严禁用于非 UBI 布局的 `nokia,xg-040g-mf`、四核 `AN7581DT` 的 `XG-040G-MD` 以及无 USB 的 `XG-040G-TF`**！
- **严格升级板名**：**仅** `nokia,xg-040g-mf-ubi`
- **唯一固件文件**：`maowrt-*-nokia-xg-040g-mf-squashfs-sysupgrade.itb`（FIT `sysupgrade.itb` 系统内升级包，刷前必核完整文件名与 `SHA-256`）

## 一、升级前 UBI 卷与校准备份核验步骤

1. **只读核验板名、`fit` 启动卷与必需 UBI 基础卷**：
   - SSH 登录现有兼容系统，执行 `cat /tmp/sysinfo/board_name` 确认输出严格为 **`nokia,xg-040g-mf-ubi`**；
   - 执行 `cat /proc/mtd` 与 `ubinfo -a`（切勿将 LuCI 允许上传视为分区已经匹配），确认当前系统使用 `ubi0` 的 **`fit`** 启动卷、剩余可用 UBI 容量充足，且 **`fip`（非空引导链）、`ubootenv`、`ubootenv2`、`bosa`（逐机激光校准数据）、`ri`（出厂 `PON SN` / `MAC` 与双校验和）** 六个卷均完整存在。
   - **离机备份生命线**：升级前请确认本机原厂全分区以及有效的 `bosa`、`ri` 校准与身份卷数据已离机保存至电脑本地（卷名存在不代表内容未损坏，丢失 `bosa` 将导致光口无法发光注册）。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-nokia-xg-040g-mf-squashfs-sysupgrade.itb` 与 `SHA-256` 校验值一致；
   - 通过当前兼容系统正常的 LuCI「系统 → 备份与升级」入口上传升级；**跨固件首次转入请取消勾选「保留配置」**（即便后续保留配置升级，也请复查防火墙、FullCone 与 WAN 伪装 `masq` 设置；有自定义防火墙规则请提前备份）。

## 二、协议支持边界与首次登录安全设置

- **开源 xPON 支持边界**：内置 `airoha-an7583-npu-firmware` NPU 流卸载、`bridger`、`kmod-airoha-xpon`（`kmod-airoha-en7572` 光前端）、`luci-app-pon`、`luci-app-iptv`、USB 3.0 轻 NAS（Samba4 / `usbwan`）与 `fullconenat-sonic`。上游驱动当前面向 **10G `XG-PON`** 线路（传统 1G `GPON` 局端暂不支持；光注册、运营商局端适配与吞吐表现仍需按当地线路实机验证）。
- **受控初始化与默认后台**：`lan1 ~ lan4`（`lan1` 为 `2.5G`）桥接为 `br-lan`，`pon0` 为 `WAN`；全新安装默认管理地址 **`http://192.168.6.1`**（账号 `root`，初始密码为空），请在受控内网有线连接后**第一时间设置 `root` 管理密码**，再接入光纤或上级网络。
