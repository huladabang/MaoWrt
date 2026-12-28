# Brightspeed XG2010G (Gemtek) — MaoWrt 双万兆光猫系统内升级说明 (`brightspeed-xg2010g`)

> **适用范围与风险提示**：本包仅供**已完成 UBI 分区转换、正在运行兼容 OpenWrt / ImmortalWrt / PonWrt 系统（板名严格为 `gemtek,xg2010g`）且 UBI 启动卷与基础校准卷完整**的 `XG2010G` 系统内升级。**严禁在原厂固件后台直刷本 `.itb` 文件**（本仓库仅提供单一 `sysupgrade.itb`，不提供原厂首刷引导）。板名、UBI 卷、可用容量、离机校准备份或恢复方案有任何一项无法确认，或出现校验告警时，**请立即停止，切勿强制升级，也切勿新建空卷凑齐名称**。

- **适用硬件**：Brightspeed / Gemtek `XG2010G`（达发 `AN7581PT` · `1GB DDR4` · `512MB Winbond SPI-NAND` · `2×10G RJ45 (RTL8261N) + 1×2.5G (EN8811H) + 1×1G` · `10G PON`）
  - ⚠️ **型号区分**：**仅**适用于纯有线双万兆光猫 **`gemtek,xg2010g`**（带 Wi-Fi 7 的 `XR1710G` / `W1700K` 严禁混刷）。
- **严格升级板名**：**仅** `gemtek,xg2010g`
- **唯一固件文件**：`maowrt-*-brightspeed-xg2010g-squashfs-sysupgrade.itb`（FIT `sysupgrade.itb` 系统内升级包，刷前必核完整文件名与 `SHA-256`）
- **站内参考长文**：[300 元的双万兆光猫：Brightspeed XG2010G 刷机 OpenWrt 组网指南](https://mao.fan/article/564)

## 一、升级前 UBI 卷与校准备份核验步骤

1. **只读核验板名、`fit` 启动卷与必需 UBI 基础卷**：
   - SSH 登录当前兼容系统，执行 `cat /tmp/sysinfo/board_name` 确认输出严格为 **`gemtek,xg2010g`**；
   - 执行 `cat /proc/mtd` 与 `ubinfo -a`（切勿把 LuCI 允许上传视为分区已经匹配），确认当前系统使用 `ubi0` 的 **`fit`** 启动卷、可用 UBI 容量充足，且 **`fip`（非空引导链）、`ubootenv`、`ubootenv2` 以及小写 `factory` 卷**（转换自原厂 DSD 分区，内含光模块校准数据、`FSAN` 序列号与 MAC 地址）均完整存在，并已在电脑本地保留离机全分区与 `factory` 备份。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-brightspeed-xg2010g-squashfs-sysupgrade.itb` 与 `SHA-256` 校验值一致；
   - 在当前兼容系统 LuCI「系统 → 备份与升级」上传升级；**跨固件首次转入请取消勾选「保留配置」**（后续若保留配置升级，也请复查防火墙、FullCone 与 WAN 伪装设置）。

## 二、协议支持边界与首次登录安全设置

- **开源 xPON 支持边界**：内置双 `RTL8261N` 万兆电口固件（`rtl826x-firmware`）、`EN8811H` 2.5G 驱动、`airoha-en7581-npu-firmware` NPU 流卸载、`bridger`、`kmod-airoha-xpon`、`luci-app-pon`、`luci-app-iptv` 与 `fullconenat-sonic`。上游驱动当前已测通 **`XG-PON`** 与 **`10G-EPON 10G/1G`**（`XGS-PON` 仍在实验演进，传统 1G `GPON` 暂不支持光口直连）。
- **受控初始化与默认后台**：`lan1 ~ lan4`（双 10G + 2.5G + 1G）桥接为 `br-lan`，`pon0` 为 `WAN`；全新安装默认管理地址 **`http://192.168.6.1`**（账号 `root`，初始密码为空），请在受控有线环境下首次登录后**立即设置 `root` 管理密码**。
