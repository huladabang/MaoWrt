#!/usr/bin/env python3
"""
Apply MaoWrt surgical patches onto padavanonly/immortalwrt-mt798x-6.6 (mt798x-mt799x-6.6-mtwifi):
  1. Install mt7987a-tenda-be12-pro.dts for Tenda BE7200 Ultra / BE12 Pro (MT7987A + MT7992E closed-source Wi-Fi 7)
  2. Add Build/tenda-mkdualimageheader (16-byte 'God1' header) and Device/tenda_be12-pro to filogic.mk
  3. Add tenda,be12-pro network port mapping ("lan3 lan4 lan5 eth1" / WAN eth2) to 02_network
"""
import shutil
import sys
from pathlib import Path

MAOWRT_ROOT = Path(sys.argv[1])
PATCH_DIR = MAOWRT_ROOT / "patches" / "237-mtwifi7-6.6"
SRC_DIR = Path.cwd()

# 1. Copy DTS
dts_src = PATCH_DIR / "mt7987a-tenda-be12-pro.dts"
dts_dst = SRC_DIR / "target/linux/mediatek/dts/mt7987a-tenda-be12-pro.dts"
shutil.copy2(dts_src, dts_dst)
print(f"[PATCH-MTWIFI7] Installed {dts_dst}")

# 2. Patch target/linux/mediatek/image/filogic.mk
mk_path = SRC_DIR / "target/linux/mediatek/image/filogic.mk"
mk = mk_path.read_text(encoding="utf-8")

if "define Build/tenda-mkdualimageheader" not in mk:
    hdr_recipe = """
define Build/tenda-mkdualimageheader
\tprintf '%b' "\\x47\\x6f\\x64\\x31\\x00\\x00\\x00\\x00" >"$@.new"
\tgzip -c "$@" | tail -c8 >>"$@.new"
\tcat "$@" >>"$@.new"
\tmv "$@.new" "$@"
endef
"""
    anchor = "define Device/hiveton-h5000m"
    if anchor not in mk:
        raise SystemExit(f"[FATAL] Anchor '{anchor}' not found in filogic.mk")
    mk = mk.replace(anchor, hdr_recipe + "\n" + anchor, 1)

if "define Device/tenda_be12-pro" not in mk:
    dev_block = """
define Device/tenda_be12-pro
  DEVICE_VENDOR := Tenda
  DEVICE_MODEL := BE12 Pro
  DEVICE_DTS := mt7987a-tenda-be12-pro
  DEVICE_DTS_DIR := ../dts
  DEVICE_PACKAGES := kmod-mt798x-2p5g-phy mt798x-2p5g-phy-firmware-internal \\
\tkmod-phy-airoha-en8811h airoha-en8811h-firmware \\
\tkmod-mediatek_hnat kmod-mtk_wed kmod-warp \\
\tkmod-mt_wifi7 kmod-mt7992 kmod-mt799a kmod-mt_hwifi \\
\tmtwifi-cfg luci-app-mtwifi-cfg luci-app-turboacc-mtk luci-app-eqos-mtk \\
\tkmod-gpio-button-hotplug kmod-leds-gpio kmod-crypto-hw-safexcel kmod-mtd-rw
  UBINIZE_OPTS := -E 5
  BLOCKSIZE := 128k
  PAGESIZE := 2048
  KERNEL_LOADADDR := 0x40000000
  KERNEL_INITRAMFS := kernel-bin | lzma | \\
\tfit lzma $$(KDIR)/image-$$(firstword $$(DEVICE_DTS)).dtb with-initrd | pad-to 64k
  IMAGE/sysupgrade.bin := append-kernel | tenda-mkdualimageheader | sysupgrade-tar kernel=$$$$@ | append-metadata
  SUPPORTED_DEVICES += tenda,be12-pro
endef
TARGET_DEVICES += tenda_be12-pro
"""
    mk = mk.rstrip() + "\n" + dev_block + "\n"

mk_path.write_text(mk, encoding="utf-8")
print(f"[PATCH-MTWIFI7] Updated {mk_path} with Device/tenda_be12-pro + tenda-mkdualimageheader")

# 3. Patch target/linux/mediatek/filogic/base-files/etc/board.d/02_network
net_path = SRC_DIR / "target/linux/mediatek/filogic/base-files/etc/board.d/02_network"
net = net_path.read_text(encoding="utf-8")
if "tenda,be12-pro)" not in net:
    anchor = "\thiveton,h5000m|\\"
    add_blk = '\ttenda,be12-pro)\n\t\tucidef_set_interfaces_lan_wan "lan3 lan4 lan5 eth1" eth2\n\t\t;;\n'
    if anchor not in net:
        raise SystemExit(f"[FATAL] Anchor '{anchor}' not found in 02_network")
    net = net.replace(anchor, add_blk + anchor, 1)
    net_path.write_text(net, encoding="utf-8")
    print(f"[PATCH-MTWIFI7] Updated {net_path} with tenda,be12-pro port mapping")

# 4. Enable Airoha AN8855 MFD/DSA/MDIO/PHY/eFuse drivers built-in for filogic 6.6 (used by Tenda BE12 Pro)
kcfg_path = SRC_DIR / "target/linux/mediatek/filogic/config-6.6"
if kcfg_path.is_file():
    kcfg = kcfg_path.read_text(encoding="utf-8")
    for sym in (
        "CONFIG_MFD_AIROHA_AN8855",
        "CONFIG_NET_DSA_AN8855",
        "CONFIG_MDIO_AN8855",
        "CONFIG_AIR_AN8855_PHY",
        "CONFIG_NVMEM_AN8855_EFUSE",
    ):
        unset = f"# {sym} is not set"
        if unset in kcfg:
            kcfg = kcfg.replace(unset, f"{sym}=y")
        elif f"{sym}=y" not in kcfg:
            kcfg += f"\n{sym}=y\n"
    kcfg_path.write_text(kcfg, encoding="utf-8")
    print(f"[PATCH-MTWIFI7] Enabled AN8855 built-in drivers in {kcfg_path}")

# 5. Restore mainline Linux 6.10 backport Airoha EN8811H 2.5G PHY driver (air_en8811h.ko) instead of 237's
#    broken 5.4 fixed-link driver (air_en8811.ko, which lacks .read_status/.config_aneg and locks 2.5G WAN at 1Gbps!)
hack_patch = SRC_DIR / "target/linux/mediatek/patches-6.6/9995-hack.patch"
if hack_patch.is_file():
    hp = hack_patch.read_text(encoding="utf-8")
    if "drivers/net/phy/Makefile" in hp and "--- a/drivers/usb/serial/option.c" in hp:
        hp = hp[hp.index("--- a/drivers/usb/serial/option.c"):]
        hack_patch.write_text(hp, encoding="utf-8")
        print(f"[PATCH-MTWIFI7] Removed broken 5.4 air_en8811 Makefile override from {hack_patch}")

for phy_mk in SRC_DIR.glob("build_dir/target-*/linux-mediatek_*/linux-6.6.*/drivers/net/phy/Makefile"):
    pm = phy_mk.read_text(encoding="utf-8")
    bad_blk = "air_en8811-y := air_en8811h_main.o air_en8811h_api.o\nobj-$(CONFIG_AIR_EN8811H_PHY)   += air_en8811.o"
    if bad_blk in pm:
        pm = pm.replace(bad_blk, "obj-$(CONFIG_AIR_EN8811H_PHY)   += air_en8811h.o")
        phy_mk.write_text(pm, encoding="utf-8")
        print(f"[PATCH-MTWIFI7] Restored mainline air_en8811h.o in warm kernel {phy_mk}")

netdev_mk = SRC_DIR / "package/kernel/linux/modules/netdevices.mk"
if netdev_mk.is_file():
    nd = netdev_mk.read_text(encoding="utf-8")
    nd_new = nd.replace(
        "$(LINUX_DIR)/drivers/net/phy/air_en8811.ko",
        "$(LINUX_DIR)/drivers/net/phy/air_en8811h.ko",
    ).replace(
        "AutoLoad,20,air_en8811h,1",
        "AutoLoad,18,air_en8811h,1",
    ).replace(
        "AutoLoad,20,air_en8811,1",
        "AutoLoad,18,air_en8811h,1",
    )
    if nd_new != nd:
        netdev_mk.write_text(nd_new, encoding="utf-8")
        print(f"[PATCH-MTWIFI7] Restored mainline air_en8811h.ko packaging & AutoLoad in {netdev_mk}")

# 7. Make mt_hwifi/Makefile honor CONFIG_MTK_HWIFI_MEM_SHRINK=n (override hardcoded CONFIG_HWIFI_MEM_SHRINK=y in config.mk)
hwifi_mk = SRC_DIR / "package/mtk/drivers/mt_hwifi/Makefile"
if hwifi_mk.is_file():
    hm = hwifi_mk.read_text(encoding="utf-8")
    old_shrink = "ifeq ($(CONFIG_MTK_HWIFI_MEM_SHRINK),y)\n\tMTK_HWIFI_C_FLAGS+=CONFIG_HWIFI_MEM_SHRINK=y\nendif"
    new_shrink = (
        "ifeq ($(CONFIG_MTK_HWIFI_MEM_SHRINK),y)\n"
        "\tMTK_HWIFI_C_FLAGS+=CONFIG_HWIFI_MEM_SHRINK=y\n"
        "else\n"
        "\tMTK_HWIFI_C_FLAGS+=CONFIG_HWIFI_MEM_SHRINK=n\n"
        "endif"
    )
    if old_shrink in hm:
        hm = hm.replace(old_shrink, new_shrink, 1)
        hwifi_mk.write_text(hm, encoding="utf-8")
        print(f"[PATCH-MTWIFI7] Fixed CONFIG_MTK_HWIFI_MEM_SHRINK=n propagation in {hwifi_mk}")
