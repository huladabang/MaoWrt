# 烽火 HG5582A — MaoWrt 万兆光猫系统内升级说明 (`fiberhome-hg5582a`)

> **适用范围与风险提示**：本镜像的 `FWx0` 元数据、默认设备树及升级脚本均为 **`fiberhome,hg5382a`**，未针对 `HG5582A` 全批次硬件做原厂首刷验证。**仅面向已使用 `fiberhome,hg5382a` 板名且能正常启动的 `HG5582A` 同布局 UBI 设备系统内升级测试**。**严禁在烽火原厂固件后台或未经核验的 U-Boot 中直刷本 `.itb` 文件**（本仓库不提供原厂首刷镜像与 U-Boot）。板名、UBI 卷、可用空间、离机校准备份或恢复方案有任何一项无法确认，或 LuCI 提示校验告警时，**请立即停止，切勿强制升级，也切勿新建空卷凑齐名称**。

- **适用硬件**：已运行兼容 `fiberhome,hg5382a` OpenWrt / PonWrt UBI 布局的烽火 `HG5582A`（达发 `AN7581DT` · `512MB RAM` · `256MB Parallel NAND` · `1×2.5G (GPY211) + 3×1G`）
- **严格升级板名**：**仅** `fiberhome,hg5382a`
- **唯一固件文件**：`maowrt-*-fiberhome-hg5582a-squashfs-sysupgrade.itb`（FIT `sysupgrade.itb` 系统内升级包，刷前必核完整文件名与 `SHA-256`）

## 一、升级前 UBI 卷与校准备份核验步骤

1. **只读核验板名、启动卷与必需 UBI 基础卷**：
   - SSH 登录当前兼容系统，执行 `cat /tmp/sysinfo/board_name` 确认输出严格为 **`fiberhome,hg5382a`**；
   - 执行 `cat /proc/mtd` 与 `ubinfo -a`（切勿把 LuCI 允许上传等同于分区已匹配），确认当前系统使用 `ubi0` 的 **`fit`** 启动卷、剩余可用 UBI 容量充足，且 **`fip`（非空引导链）、`ubootenv`、`ubootenv2` 以及小写 `factory` 卷**完整存在。
   - **离机备份生命线**：设备树将本机激光器光校准参数、MAC 地址与 PON 序列号全部映射在**小写 `factory` 卷**内（偏移 `0x0`、`0x2000`、`0x2010`）。升级前请确认本机原厂全分区与有效 `factory` 校准数据已离机保存至电脑本地。
2. **校验文件并执行系统内升级**：
   - 核对完整文件名 `maowrt-*-fiberhome-hg5582a-squashfs-sysupgrade.itb` 与 `SHA-256` 校验值一致；
   - 通过当前兼容系统正常的 LuCI「系统 → 备份与升级」入口上传升级；**跨固件首次转入请取消勾选「保留配置」**（即便后续在 MaoWrt 同系内保留配置升级，升级后也请复查防火墙、FullCone 与 WAN 伪装 `masq` 设置；如需维持自定义防火墙规则请提前备份）。

## 二、协议支持边界与首次登录安全设置

- **开源 xPON 支持边界**：内置 `airoha-en7581-npu-firmware` NPU 流卸载、`bridger`、`kmod-airoha-xpon`（`kmod-airoha-paged-bosa` 光前端驱动）、`luci-app-pon`、`luci-app-iptv` 与 `fullconenat-sonic`。上游驱动当前仅标明支持 **`XG-PON`** 与 **`10G-EPON 10G/1G`（下行 10G / 上行 1G）**（传统 1G `GPON` / `1G EPON` 不支持，`10G/10G` 对称 EPON、各运营商局端光注册及实机吞吐表现仍需用户按当地线路验证）。
- **受控初始化与默认后台**：`lan1 ~ lan4`（`lan1` 为 `2.5G`）桥接为 `br-lan`，`pon0` 为 `WAN`；全新安装默认管理地址 **`http://192.168.6.1`**（账号 `root`，初始密码为空），请在受控内网有线连接后**第一时间设置 `root` 管理密码**，再接入光纤或上级网络。
