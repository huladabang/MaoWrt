#!/usr/bin/env python3
"""
Idempotent platform fixups & Oray X1 Pro board integration
for padavanonly/immortalwrt-mt798x-6.6 (openwrt-24.10-6.6):
  - oray_x1pro-v1-ubootmod   : Official 112M UBI @ 0x800000 + real bdinfo@0x580000 (offset 0x9 MAC)
  - oray_x1pro-migrate-uboot : Legacy TR3000 U-Boot migration image (fip@0x380000 + ubi@0x5c0000 + kmod-mtd-rw)
  - tplink_tl-xdr6086 / 6088 : Align MTD partitions (640k factory, 1024k reserved, 512k u-boot-env, 1536k fip, 117760k ubi@0x500000) with hanwckf/Yuzhii0718 U-Boot
  - jcg_q30-pro              : Align UBI size to 113152k (0x6e80000 = 110.5M) matching hanwckf/Yuzhii0718 U-Boot
  - cmcc_rax3000m-nand-mtk, cmcc_rax3000m-emmc-mtk, ruijie_rg-x60-pro-107m :
    Align DTB compatible[0], supported_devices, sysupgrade-*/CONTROL, platform.sh, and uboot-envtools while keeping variant isolation
"""
import shutil
import sys
from pathlib import Path


def must_replace(path: Path, old: str, new: str, marker: str) -> None:
    txt = path.read_text(encoding="utf-8")
    if marker in txt:
        return
    if old not in txt:
        raise RuntimeError(f"Expected anchor not found in {path}:\n{old!r}")
    path.write_text(txt.replace(old, new, 1), encoding="utf-8")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: apply_237_fixes.py <MAOWRT_ROOT>", file=sys.stderr)
        return 1

    maowrt_root = Path(sys.argv[1]).resolve()
    patch_dir = maowrt_root / "patches" / "237-2410-6.6"

    # 1. Install standalone Oray X1 Pro Device Trees (official ubi@0x800000 + migrate ubi@0x5c0000)
    for dts_name in [
        "mt7981b-oray-x1pro-v1-ubootmod.dts",
        "mt7981b-oray-x1pro-migrate-uboot.dts",
    ]:
        shutil.copyfile(
            patch_dir / dts_name,
            Path("target/linux/mediatek/dts") / dts_name,
        )

    # 1b. Fix TP-LINK TL-XDR6086 / TL-XDR6088 partition layout in mt7986a-tplink-tl-xdr-common.dtsi
    #     to match hanwckf / Yuzhii0718 U-Boot:
    #     spi-nand0:1024k(bl2),384k(config),640k(factory),1024k(reserved),512k(u-boot-env),1536k(fip),117760k(ubi)
    xdr_dtsi = Path("target/linux/mediatek/dts/mt7986a-tplink-tl-xdr-common.dtsi")
    must_replace(
        xdr_dtsi,
        """\t\t\tfactory: partition@160000 {
\t\t\t\tlabel = "factory";
\t\t\t\treg = <0x160000 0x0060000>;
\t\t\t\tread-only;
\t\t\t};

\t\t\tpartition@1c0000 {
\t\t\t\tlabel = "reserved";
\t\t\t\treg = <0x1c0000 0x01c0000>;
\t\t\t\tread-only;
\t\t\t};

\t\t\tpartition@380000 {
\t\t\t\tlabel = "fip";
\t\t\t\treg = <0x380000 0x0200000>;
\t\t\t\tread-only;
\t\t\t};

\t\t\tpartition@580000 {
\t\t\t\tlabel = "ubi";
\t\t\t\treg = <0x580000 0x7800000>;
\t\t\t};""",
        """\t\t\tfactory: partition@160000 {
\t\t\t\tlabel = "factory";
\t\t\t\treg = <0x160000 0x00a0000>;
\t\t\t\tread-only;
\t\t\t};

\t\t\tpartition@200000 {
\t\t\t\tlabel = "reserved";
\t\t\t\treg = <0x200000 0x0100000>;
\t\t\t\tread-only;
\t\t\t};

\t\t\tpartition@300000 {
\t\t\t\tlabel = "u-boot-env";
\t\t\t\treg = <0x300000 0x0080000>;
\t\t\t};

\t\t\tpartition@380000 {
\t\t\t\tlabel = "fip";
\t\t\t\treg = <0x380000 0x0180000>;
\t\t\t\tread-only;
\t\t\t};

\t\t\tpartition@500000 {
\t\t\t\tlabel = "ubi";
\t\t\t\treg = <0x500000 0x7300000>;
\t\t\t};""",
        "reg = <0x500000 0x7300000>;",
    )

    # 1c. Align JCG Q30 Pro UBI size to 113152k (0x6e80000 = 110.5 MiB) matching hanwckf / Yuzhii0718 NMBM U-Boot
    jcg_dts = Path("target/linux/mediatek/dts/mt7981b-jcg-q30-pro.dts")
    must_replace(
        jcg_dts,
        "reg = <0x0580000 0x7000000>;",
        "reg = <0x0580000 0x6e80000>;",
        "reg = <0x0580000 0x6e80000>;",
    )

    # 1d. Align DTB root compatible[0] with variant-isolated OpenWrt profile names so board_name,
    #     supported_devices, sysupgrade-*/CONTROL, 90_extract_caldata, and platform.sh agree 100%
    must_replace(
        Path("target/linux/mediatek/dts/mt7981b-cmcc-rax3000m-nand-mtk.dts"),
        'compatible = "cmcc,rax3000m-nand", "mediatek,mt7981";',
        'compatible = "cmcc,rax3000m-nand-mtk", "mediatek,mt7981";',
        'compatible = "cmcc,rax3000m-nand-mtk", "mediatek,mt7981";',
    )
    must_replace(
        Path("target/linux/mediatek/dts/mt7981b-cmcc-rax3000m-emmc-mtk.dts"),
        'compatible = "cmcc,rax3000m-emmc", "mediatek,mt7981";',
        'compatible = "cmcc,rax3000m-emmc-mtk", "mediatek,mt7981";',
        'compatible = "cmcc,rax3000m-emmc-mtk", "mediatek,mt7981";',
    )
    must_replace(
        Path("target/linux/mediatek/dts/mt7986a-ruijie-rg-x60-pro-107m.dts"),
        'compatible = "ruijie,rg-x60-pro", "mediatek,mt7986a";',
        'compatible = "ruijie,rg-x60-pro-107m", "mediatek,mt7986a";',
        'compatible = "ruijie,rg-x60-pro-107m", "mediatek,mt7986a";',
    )

    # 2. Clean open-source mt76 conflicts in filogic.mk & register Oray X1 Pro profiles
    filogic_mk = Path("target/linux/mediatek/image/filogic.mk")
    txt = filogic_mk.read_text(encoding="utf-8")

    def clean_block(text: str, dev_name: str, removals: list[str]) -> str:
        marker = f"define Device/{dev_name}\n"
        idx = text.find(marker)
        if idx == -1:
            return text
        end = text.find("\nendef", idx)
        if end == -1:
            return text
        blk = text[idx:end]
        for r in removals:
            blk = blk.replace(r, "")
        return text[:idx] + blk + text[end:]

    def ensure_in_block(text: str, dev_name: str, line: str) -> str:
        marker = f"define Device/{dev_name}\n"
        idx = text.find(marker)
        if idx == -1:
            raise RuntimeError(f"Device/{dev_name} not found in filogic.mk")
        end = text.find("\nendef", idx)
        if end == -1:
            raise RuntimeError(f"endef for Device/{dev_name} not found in filogic.mk")
        blk = text[idx:end]
        if line not in blk:
            blk = blk + f"\n  {line}"
        return text[:idx] + blk + text[end:]

    # Strip conflicting open-source mt76 packages across all MaoWrt 237-2410-6.6 target profiles
    mt76_conflict_pkgs = [
        "kmod-mt7915e ",
        "kmod-mt7915e",
        "kmod-mt7981-firmware ",
        "kmod-mt7981-firmware",
        "kmod-mt7986-firmware ",
        "kmod-mt7986-firmware",
        "mt7981-wo-firmware ",
        "mt7981-wo-firmware",
        "mt7986-wo-firmware ",
        "mt7986-wo-firmware",
    ]
    all_237_profiles = [
        "cudy_tr3000-v1-ubootmod",
        "cudy_tr3000-v1",
        "cudy_tr3000-v1-256mb",
        "netcore_n60-pro",
        "netcore_n30-pro",
        "xiaomi_mi-router-ax3000t-mtkuboot",
        "xiaomi_mi-router-wr30u-ubootmod",
        "h3c_magic-nx30-pro",
        "h3c_magic-nx30-pro-nmbm",
        "cmcc_rax3000m_common",
        "cmcc_rax3000m-emmc-mtk",
        "cmcc_rax3000m-nand-mtk",
        "glinet_gl-mt3000",
        "qihoo_360t7",
        "jcg_q30-pro",
        "abt_asr3000",
        "xiaomi_redmi-router-ax6000-ubootmod",
        "ruijie_rg-x60-pro-107m",
        "ruijie_rg-x60-pro",
        "glinet_gl-mt6000",
        "tplink_tl-xdr-common",
        "tplink_tl-xdr6088",
        "tplink_tl-xdr6086",
        "jdcloud_re-cp-03",
        "asus_tuf-ax4200",
        "asus_tuf-ax6000",
    ]
    for d in all_237_profiles:
        txt = clean_block(txt, d, mt76_conflict_pkgs)

    txt = clean_block(
        txt,
        "netcore_n30-pro",
        ["kmod-usb3 ", "kmod-usb-ledtrig-usbport ", "automount", "  UBOOTENV_IN_UBI := 1\n"],
    )
    # JDCloud RE-CP-03 uses SquashFS + F2FS (mkf2fs/f2fsck); drop redundant e2fsprogs
    txt = clean_block(txt, "jdcloud_re-cp-03", ["e2fsprogs ", "e2fsprogs"])
    # RAX3000M NAND uses UBIFS, no f2fs tools needed
    txt = clean_block(txt, "cmcc_rax3000m-nand-mtk", [" f2fsck", " mkf2fs"])
    # Strict variant isolation on RAX3000M eMMC MTK layout (prevent cross-flash with OpenWrt FIT cmcc,rax3000m-emmc)
    txt = clean_block(txt, "cmcc_rax3000m-emmc-mtk", ["  SUPPORTED_DEVICES += cmcc,rax3000m-emmc\n"])
    # TL-XDR6086 has NO physical USB port (unlike XDR6088); move kmod-usb3/automount off tplink_tl-xdr-common onto XDR6088 only
    txt = clean_block(txt, "tplink_tl-xdr-common", ["  DEVICE_PACKAGES := kmod-usb3 automount\n"])
    txt = ensure_in_block(txt, "tplink_tl-xdr-common", "IMAGE_SIZE := 117760k")
    txt = ensure_in_block(txt, "jcg_q30-pro", "IMAGE_SIZE := 113152k")
    txt = ensure_in_block(txt, "ruijie_rg-x60-pro-107m", "IMAGE_SIZE := 109568k")

    xdr88_old = "define Device/tplink_tl-xdr6088\n  DEVICE_MODEL := TL-XDR6088\n  DEVICE_DTS := mt7986a-tplink-tl-xdr6088\n  ARTIFACT/bl31-uboot.fip := mt7986-bl31-uboot tplink_tl-xdr6088\n  $(call Device/tplink_tl-xdr-common)\n"
    xdr88_new = xdr88_old + "  DEVICE_PACKAGES += kmod-usb3 automount\n"
    if xdr88_old in txt and "  $(call Device/tplink_tl-xdr-common)\n  DEVICE_PACKAGES += kmod-usb3 automount\n" not in txt:
        txt = txt.replace(xdr88_old, xdr88_new, 1)

    oray_blocks = """
define Device/oray_x1pro-v1-ubootmod
  DEVICE_VENDOR := Oray
  DEVICE_MODEL := X1 Pro
  DEVICE_VARIANT := v1 (112M UBI)
  DEVICE_DTS := mt7981b-oray-x1pro-v1-ubootmod
  DEVICE_DTS_DIR := ../dts
  SUPPORTED_DEVICES := oray,x1pro-v1-ubootmod
  UBINIZE_OPTS := -E 5
  BLOCKSIZE := 128k
  PAGESIZE := 2048
  IMAGE_SIZE := 114688k
  KERNEL_IN_UBI := 1
  IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata
  DEVICE_PACKAGES := kmod-usb3 automount
endef
TARGET_DEVICES += oray_x1pro-v1-ubootmod

define Device/oray_x1pro-migrate-uboot
  DEVICE_VENDOR := Oray
  DEVICE_MODEL := X1 Pro
  DEVICE_VARIANT := U-Boot Migrate (ubi@0x5c0000)
  DEVICE_DTS := mt7981b-oray-x1pro-migrate-uboot
  DEVICE_DTS_DIR := ../dts
  SUPPORTED_DEVICES += oray,x1pro-migrate-uboot oray,x1pro-v1-ubootmod oray,x1pro-v1 cudy,tr3000-v1-ubootmod cudy,tr3000-v1 R47
  UBINIZE_OPTS := -E 5
  BLOCKSIZE := 128k
  PAGESIZE := 2048
  IMAGE_SIZE := 114688k
  KERNEL_IN_UBI := 1
  IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata
  DEVICE_PACKAGES := kmod-mtd-rw
endef
TARGET_DEVICES += oray_x1pro-migrate-uboot
"""
    if "define Device/oray_x1pro-v1-ubootmod\n" not in txt:
        txt = txt.rstrip() + "\n" + oray_blocks
    filogic_mk.write_text(txt, encoding="utf-8")

    # 3. Wire 02_network:
    #    - 1G LAN (eth1) + 2.5G WAN (eth0)
    #    - Strictly read bdinfo@0x9 (NEVER bdinfo@0xde00!), fallback to Factory@0x4
    net_file = Path("target/linux/mediatek/filogic/base-files/etc/board.d/02_network")
    must_replace(
        net_file,
        "\tcudy,tr3000-v1-ubootmod|\\\n",
        "\tcudy,tr3000-v1-ubootmod|\\\n\toray,x1pro-v1-ubootmod|\\\n\toray,x1pro-migrate-uboot|\\\n",
        "\toray,x1pro-v1-ubootmod|\\\n",
    )

    oray_mac_case = """\tcudy,tr3000-v1)
\t\twan_mac=$(mtd_get_mac_binary bdinfo 0xde00)
                lan_mac=$(macaddr_add "$wan_mac" 1)
\t\t;;
\toray,x1pro-v1-ubootmod|\\
\toray,x1pro-migrate-uboot)
\t\tlocal m_bd9="$(mtd_get_mac_binary bdinfo 0x9 2>/dev/null)"
\t\tlocal m_f04="$(mtd_get_mac_binary Factory 0x4 2>/dev/null)"
\t\tis_valid_unicast_mac() {
\t\t\tcase "$1" in
\t\t\t""|00:00:00:00:00:00|ff:ff:ff:ff:ff:ff|FF:FF:FF:FF:FF:FF) return 1 ;;
\t\t\t?[02468aceACE]:??:??:??:??:??) return 0 ;;
\t\t\t*) return 1 ;;
\t\t\tesac
\t\t}
\t\tif is_valid_unicast_mac "$m_bd9"; then
\t\t\tlan_mac="$m_bd9"
\t\t\twan_mac="$(macaddr_add "$m_bd9" 1)"
\t\t\tlabel_mac="$m_bd9"
\t\telif is_valid_unicast_mac "$m_f04"; then
\t\t\tlabel_mac="$m_f04"
\t\t\tlan_mac="$(macaddr_add "$m_f04" 1)"
\t\t\twan_mac="$(macaddr_add "$m_f04" 2)"
\t\tfi
\t\t;;"""
    must_replace(
        net_file,
        """\tcudy,tr3000-v1)
\t\twan_mac=$(mtd_get_mac_binary bdinfo 0xde00)
                lan_mac=$(macaddr_add "$wan_mac" 1)
\t\t;;""",
        oray_mac_case,
        "\toray,x1pro-v1-ubootmod|\\\n",
    )

    abt_mac_case = """\tabt,asr3000)
\t\twan_mac=$(mtd_get_mac_binary art 0x0)
\t\t[ -n "$wan_mac" ] && lan_mac=$(macaddr_add "$wan_mac" 2)
\t\tlabel_mac=$wan_mac
\t\t;;
\tairpi,ap3000m)"""
    must_replace(
        net_file,
        "\tairpi,ap3000m)",
        abt_mac_case,
        "\tabt,asr3000)\n\t\twan_mac=$(mtd_get_mac_binary art 0x0)",
    )

    # 3b. Wire 01_leds for ABT ASR3000 2.4G / 5G closed-source mt_wifi interfaces (ra0 / rax0)
    leds_file = Path("target/linux/mediatek/filogic/base-files/etc/board.d/01_leds")
    if leds_file.is_file():
        must_replace(
            leds_file,
            """abt,asr3000)
\tucidef_set_led_netdev "wan" "WAN" "green:wan" "eth1"
\tucidef_set_led_netdev "wlan2g" "WLAN2G" "green:wlan-2ghz" "phy0-ap0"
\tucidef_set_led_netdev "wlan5g" "WLAN5G" "green:wlan-5ghz" "phy1-ap0"
\t;;""",
            """abt,asr3000)
\tucidef_set_led_netdev "wan" "WAN" "green:wan" "eth1"
\tucidef_set_led_netdev "wlan2g" "WLAN2G" "green:wlan-2ghz" "ra0"
\tucidef_set_led_netdev "wlan5g" "WLAN5G" "green:wlan-5ghz" "rax0"
\t;;""",
            'abt,asr3000)\n\tucidef_set_led_netdev "wan" "WAN" "green:wan" "eth1"\n\tucidef_set_led_netdev "wlan2g" "WLAN2G" "green:wlan-2ghz" "ra0"',
        )

    # 4. Wire 03_gpio_switches: enable USB 3.0 5V VBUS power (modem_power GPIO 9)
    #    Also fixes upstream 237 typo `cudy,tr3000-256mb-v1` -> `cudy,tr3000-v1-256mb`
    gpio_file = Path("target/linux/mediatek/filogic/base-files/etc/board.d/03_gpio_switches")
    must_replace(
        gpio_file,
        "cudy,tr3000-v1|\\\ncudy,tr3000-v1-ubootmod)",
        "cudy,tr3000-v1|\\\ncudy,tr3000-v1-256mb|\\\noray,x1pro-v1-ubootmod|\\\noray,x1pro-migrate-uboot|\\\ncudy,tr3000-v1-ubootmod)",
        "oray,x1pro-v1-ubootmod",
    )

    # 5. Wire 05_set_preinit_iface: failsafe on eth1 (1G LAN) + modem_power init
    preinit_file = Path("target/linux/mediatek/base-files/lib/preinit/05_set_preinit_iface")
    must_replace(
        preinit_file,
        "\tcudy,tr3000-v1-ubootmod|\\\n",
        "\tcudy,tr3000-v1-ubootmod|\\\n\tcudy,tr3000-v1-256mb|\\\n\toray,x1pro-v1-ubootmod|\\\n\toray,x1pro-migrate-uboot|\\\n",
        "oray,x1pro-v1-ubootmod",
    )

    # 6. Wire 11_fix_wifi_mac (strictly Factory@0x4, NEVER bdinfo@0xde00!) & uboot-envtools
    wifi_mac_file = Path("target/linux/mediatek/filogic/base-files/etc/hotplug.d/ieee80211/11_fix_wifi_mac")
    if wifi_mac_file.is_file():
        must_replace(
            wifi_mac_file,
            "\tmediatek,7981r128|\\\n",
            "\toray,x1pro-v1-ubootmod|\\\n\toray,x1pro-migrate-uboot|\\\n\tmediatek,7981r128|\\\n",
            "oray,x1pro-v1-ubootmod",
        )

    uboot_env_file = Path("package/boot/uboot-envtools/files/mediatek_filogic")
    if uboot_env_file.is_file():
        utxt = uboot_env_file.read_text(encoding="utf-8")
        # Remove boards with dedicated MTD u-boot-env ONLY from ubootenv_add_ubi_default section
        utxt = utxt.replace(
            'case "$board" in\nabt,asr3000|\\\n',
            'case "$board" in\n',
        )
        utxt = utxt.replace(
            "imou,lc-hx3001|\\\njcg,q30-pro|\\\nmediatek,7981r128|\\\n",
            "imou,lc-hx3001|\\\nmediatek,7981r128|\\\n",
        )
        utxt = utxt.replace(
            "tplink,tl-xdr4288|\\\ntplink,tl-xdr6086|\\\ntplink,tl-xdr6088|\\\ntplink,tl-xtr8488|\\\n",
            "tplink,tl-xdr4288|\\\ntplink,tl-xtr8488|\\\n",
        )
        # Wire 512k MTD u-boot-env (ENV_SIZE=0x80000) boards idempotently
        mtd_env_block = (
            "cudy,tr3000-v1-ubootmod|\\\n"
            "oray,x1pro-v1-ubootmod|\\\n"
            "oray,x1pro-migrate-uboot|\\\n"
            "cmcc,rax3000m-nand-mtk|\\\n"
            "tplink,tl-xdr6086|\\\n"
            "tplink,tl-xdr6088|\\\n"
        )
        if mtd_env_block not in utxt:
            for partial in [
                "oray,x1pro-v1-ubootmod|\\\noray,x1pro-migrate-uboot|\\\ncmcc,rax3000m-nand-mtk|\\\n",
                "oray,x1pro-v1-ubootmod|\\\noray,x1pro-migrate-uboot|\\\n",
            ]:
                utxt = utxt.replace(partial, "")
            if "cudy,tr3000-v1-ubootmod|\\\n" not in utxt:
                raise RuntimeError("Expected cudy,tr3000-v1-ubootmod anchor in uboot-envtools/files/mediatek_filogic")
            utxt = utxt.replace("cudy,tr3000-v1-ubootmod|\\\n", mtd_env_block, 1)
        # Wire ABT ASR3000 & JCG Q30 Pro 128k ENV_SIZE in MTD u-boot-env
        if "abt,asr3000|\\\njcg,q30-pro|\\\nmercusys,mr80x-v3|\\\n" not in utxt:
            utxt = utxt.replace("jcg,q30-pro|\\\nmercusys,mr80x-v3|\\\n", "mercusys,mr80x-v3|\\\n")
            if "mercusys,mr80x-v3|\\\n" not in utxt:
                raise RuntimeError("Expected mercusys,mr80x-v3 anchor in uboot-envtools/files/mediatek_filogic")
            utxt = utxt.replace("mercusys,mr80x-v3|\\\n", "abt,asr3000|\\\njcg,q30-pro|\\\nmercusys,mr80x-v3|\\\n", 1)
        # Wire RAX3000M eMMC MTK GPT u-boot-env (0x400000, size 0x80000)
        if "cmcc,rax3000m-emmc-mtk|\\\n" not in utxt:
            if "glinet,gl-mt6000|\\\n" not in utxt:
                raise RuntimeError("Expected glinet,gl-mt6000 anchor in uboot-envtools/files/mediatek_filogic")
            utxt = utxt.replace("glinet,gl-mt6000|\\\n", "cmcc,rax3000m-emmc-mtk|\\\nglinet,gl-mt6000|\\\n", 1)
        uboot_env_file.write_text(utxt, encoding="utf-8")

    # 7. Fix upstream 237 luci-app-mtwifi-cfg missing PKG_BUILD_DEPENDS:=luci-base/host (po2lmo race)
    mtwifi_luci_mk = Path("package/mtk/applications/luci-app-mtwifi-cfg/Makefile")
    if mtwifi_luci_mk.is_file():
        mtxt = mtwifi_luci_mk.read_text(encoding="utf-8")
        if "PKG_BUILD_DEPENDS" not in mtxt:
            mtxt = mtxt.replace(
                "LUCI_PKGARCH:=all\n",
                "LUCI_PKGARCH:=all\nPKG_BUILD_DEPENDS:=luci-base/host\n",
                1,
            )
            mtwifi_luci_mk.write_text(mtxt, encoding="utf-8")

    # 8. Fix upstream 237 platform.sh: route all UBI-NAND & eMMC MTK profiles explicitly
    platform_sh = Path("target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh")
    ptxt = platform_sh.read_text(encoding="utf-8")
    ptxt = ptxt.replace("\tcudy,tr3000-v1-ubootmod|\\\n\tcudy,wbr3000uax-v1-ubootmod|\\\n", "\tcudy,wbr3000uax-v1-ubootmod|\\\n")
    ptxt = ptxt.replace("\tabt,asr3000|\\\n\tbananapi,bpi-r3|\\\n", "\tbananapi,bpi-r3|\\\n")
    extra_nand_boards = (
        "\tabt,asr3000|\\\n"
        "\tcudy,tr3000-v1|\\\n"
        "\tcudy,tr3000-v1-ubootmod|\\\n"
        "\tcudy,tr3000-v1-256mb|\\\n"
        "\toray,x1pro-v1-ubootmod|\\\n"
        "\toray,x1pro-migrate-uboot|\\\n"
        "\txiaomi,mi-router-ax3000t-mtkuboot|\\\n"
        "\th3c,magic-nx30-pro-nmbm|\\\n"
        "\tcmcc,rax3000m-nand-mtk|\\\n"
        "\tcmcc,rax3000m-nand|\\\n"
        "\tglinet,gl-mt3000|\\\n"
        "\truijie,rg-x60-pro-107m|\\\n"
        "\truijie,rg-x60-pro|\\\n"
    )
    if "\tabt,asr3000|\\\n\tcudy,tr3000-v1|\\\n" not in ptxt:
        for old_chunk in [
            (
                "\tcudy,tr3000-v1|\\\n"
                "\tcudy,tr3000-v1-ubootmod|\\\n"
                "\tcudy,tr3000-v1-256mb|\\\n"
                "\toray,x1pro-v1-ubootmod|\\\n"
                "\toray,x1pro-migrate-uboot|\\\n"
                "\txiaomi,mi-router-ax3000t-mtkuboot|\\\n"
                "\th3c,magic-nx30-pro-nmbm|\\\n"
                "\tcmcc,rax3000m-nand-mtk|\\\n"
                "\tcmcc,rax3000m-nand|\\\n"
                "\tglinet,gl-mt3000|\\\n"
                "\truijie,rg-x60-pro-107m|\\\n"
                "\truijie,rg-x60-pro|\\\n"
            ),
            (
                "\tcudy,tr3000-v1-ubootmod|\\\n"
                "\tcudy,tr3000-v1-256mb|\\\n"
                "\toray,x1pro-v1-ubootmod|\\\n"
                "\toray,x1pro-migrate-uboot|\\\n"
                "\txiaomi,mi-router-ax3000t-mtkuboot|\\\n"
                "\th3c,magic-nx30-pro-nmbm|\\\n"
                "\tcmcc,rax3000m-nand-mtk|\\\n"
                "\tcmcc,rax3000m-nand|\\\n"
                "\tglinet,gl-mt3000|\\\n"
                "\truijie,rg-x60-pro-107m|\\\n"
                "\truijie,rg-x60-pro|\\\n"
            ),
            (
                "\tcudy,tr3000-v1-ubootmod|\\\n"
                "\tcudy,tr3000-v1-256mb|\\\n"
                "\toray,x1pro-v1-ubootmod|\\\n"
                "\toray,x1pro-migrate-uboot|\\\n"
                "\txiaomi,mi-router-ax3000t-mtkuboot|\\\n"
                "\th3c,magic-nx30-pro-nmbm|\\\n"
                "\tcmcc,rax3000m-nand|\\\n"
                "\tglinet,gl-mt3000|\\\n"
                "\truijie,rg-x60-pro|\\\n"
            ),
            "\tcudy,tr3000-v1-ubootmod|\\\n\toray,x1pro-v1-ubootmod|\\\n\toray,x1pro-migrate-uboot|\\\n",
        ]:
            ptxt = ptxt.replace(old_chunk, "")
        if "\tnetcore,n60-pro|\\\n" not in ptxt:
            raise RuntimeError("Expected netcore,n60-pro anchor not found in platform.sh")
        ptxt = ptxt.replace(
            "\tnetcore,n60-pro|\\\n",
            extra_nand_boards + "\tnetcore,n60-pro|\\\n",
            1,
        )

    # Wire cmcc,rax3000m-emmc-mtk in both platform_do_upgrade (emmc_do_upgrade) and platform_copy_config (emmc_copy_config)
    if "\tcmcc,rax3000m-emmc-mtk|\\\n" not in ptxt:
        if ptxt.count("\tcmcc,rax3000m-emmc|\\\n") < 2:
            raise RuntimeError("Expected 2 occurrences of cmcc,rax3000m-emmc in platform.sh")
        ptxt = ptxt.replace(
            "\tcmcc,rax3000m-emmc|\\\n",
            "\tcmcc,rax3000m-emmc-mtk|\\\n\tcmcc,rax3000m-emmc|\\\n",
        )
    platform_sh.write_text(ptxt, encoding="utf-8")

    print("[237-FIXES] Applied MaoWrt 237 platform cleanups, XDR608x/Q30Pro MTD alignment, RAX3000M/X60Pro sysupgrade alignment, & Oray X1 Pro support.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
