# 京东云 无线宝 BE6500 赵云 (JDCloud RE-CS-06) — MaoWrt 刷机与升级说明

- **适用硬件**：京东云无线宝 BE6500 赵云（`RE-CS-06` · `IPQ5322 + QCN9274` · `1GB RAM` · `128GB eMMC` · `4×2.5G (QCA8386) + USB 3.0`，目标板名 `jdcloud,re-cs-06`）
- **固件文件（纯固件单包）**：
  - `maowrt-v2026.12.30-jdcloud-be6500-squashfs-sysupgrade.bin`（**唯一正式固件包**，本仓库不提供第三方 U-Boot 与分区表）
  - **SHA-256**：`e312eee86dfa7beedee1e83d1e9c62bde46b78b52d2ff8a82f32be37ea621a8c`
- **满血硬件驱动与加速（真机实测通过）**：
  - 基于 `Linux 6.18.68` + `Qualcomm PPE` 硬件流量卸载与硬件 QoS（`luci-app-qca-ppe-qos`）、双频 Wi-Fi 7 `BE6500`（`ath12k` + 独立 128MB `MLO` 共享内存池）、`SONiC FullCone NAT1`、猫点饭主题 `v1.3.4` 及 USB 3.0 精简轻 NAS / 防抢占 `usbwan` 共享上网。
  - **原厂 / QWRT 扩容双 GPT 自适应（已修复无 `factory` 分区有线口缺失）**：解除 `QCA8386` 交换芯片对 `factory` 分区 `nvmem-cells` 的内核强依赖，兼容原厂标准 GPT 与删去 `p24/p25 (factory)` 的 QWRT 扩容 GPT，并通过 `factory → 0:APPSBLENV (U-Boot ethaddr/wanaddr) → 0:ART (无线校准基准 MAC) → eMMC CID` 四级用户态回退为 `br-lan`、`lan1~lan3`、`wan` 持久分配独立合法单播 MAC。

## 一、刷入与升级方式（基于 `sysupgrade.bin`）

> ⚠️ **分区备份与校验提示**：任何首次改写引导或分区前，请务必先将原厂 `0:ART`（无线校准数据）、`0:APPSBLENV`、`0:MIBIB`、`0:APPSBL` 完整离机备份到电脑本地。在线升级脚本会在刷写前自动核验 `0:HLOS`、`rootfs` 与 `0:ART` 分区完整性，校验不通过将拒绝写入（切勿使用 `-F` 强刷）。

1. **从旧版 MaoWrt（`v2026.12.22`）在线升级**：
   - 即使旧版因 QWRT 扩容 GPT 缺少有线口，也可直接通过手机/电脑连接 `MaoWrt-2.4G / MaoWrt-5G` Wi-Fi，进入后台 **「系统 → 备份与升级 → 刷写新的固件」** 上传 `maowrt-v2026.12.30-jdcloud-be6500-squashfs-sysupgrade.bin`；
   - **支持保留配置升级**：升级重启后系统会自动为 `br-lan`、`lan1~lan3`、`wan` 补齐持久 MAC 并恢复全部 4 个 2.5G 有线口，无需重置已有宽带与无线配置。
2. **从同板名 OpenWrt / ImmortalWrt 在线升级或 Web U-Boot 刷入**：
   - 已运行同板名（`jdcloud,re-cs-06`）兼容开源系统的设备，在后台「系统 → 备份与升级」上传本包（**跨固件首次切换请取消勾选「保留配置」**）；
   - 若本机已刷入支持 `sysupgrade.bin` 格式的 `RE-CS-06` 第三方 Web U-Boot，也可在 U-Boot 恢复页直接上传本包刷入。

## 二、默认登录与无线信息

- **默认网口分配**：`lan1 ~ lan3` 为 2.5G `LAN`，`wan` 为 2.5G `WAN`
- **后台管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**）
- **默认 Wi-Fi 名称**：`MaoWrt-2.4G` / `MaoWrt-5G`（初始开放无密码，首次登录后请在受控环境下及时设置管理员与无线密码）
