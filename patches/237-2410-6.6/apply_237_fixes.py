#!/usr/bin/env python3
"""
Idempotent platform fixups & Oray X1 Pro board integration
for padavanonly/immortalwrt-mt798x-6.6 (openwrt-24.10-6.6):
  - oray_x1pro-v1-ubootmod   : Official 112M UBI @ 0x800000 + real bdinfo@0x580000 (offset 0x9 MAC)
  - oray_x1pro-migrate-uboot : Legacy TR3000 U-Boot migration image (fip@0x380000 + ubi@0x5c0000 + kmod-mtd-rw)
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
    # TL-XDR6086 has NO physical USB port (unlike XDR6088); move kmod-usb3/automount off tplink_tl-xdr-common onto XDR6088 only
    txt = clean_block(txt, "tplink_tl-xdr-common", ["  DEVICE_PACKAGES := kmod-usb3 automount\n"])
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
        must_replace(
            uboot_env_file,
            "cudy,tr3000-v1-ubootmod|\\\n",
            "cudy,tr3000-v1-ubootmod|\\\noray,x1pro-v1-ubootmod|\\\noray,x1pro-migrate-uboot|\\\n",
            "oray,x1pro-v1-ubootmod",
        )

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

    # 8. Fix upstream 237 platform.sh: route all UBI-NAND profiles explicitly to nand_do_upgrade
    platform_sh = Path("target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh")
    ptxt = platform_sh.read_text(encoding="utf-8")
    ptxt = ptxt.replace("\tcudy,tr3000-v1-ubootmod|\\\n\tcudy,wbr3000uax-v1-ubootmod|\\\n", "\tcudy,wbr3000uax-v1-ubootmod|\\\n")
    extra_nand_boards = (
        "\tcudy,tr3000-v1-ubootmod|\\\n"
        "\tcudy,tr3000-v1-256mb|\\\n"
        "\toray,x1pro-v1-ubootmod|\\\n"
        "\toray,x1pro-migrate-uboot|\\\n"
        "\txiaomi,mi-router-ax3000t-mtkuboot|\\\n"
        "\th3c,magic-nx30-pro-nmbm|\\\n"
        "\tcmcc,rax3000m-nand|\\\n"
        "\tglinet,gl-mt3000|\\\n"
        "\truijie,rg-x60-pro|\\\n"
    )
    if "\tcudy,tr3000-v1-256mb|\\\n" not in ptxt:
        # Remove old partial insertion if re-run on warm source tree
        ptxt = ptxt.replace(
            "\tcudy,tr3000-v1-ubootmod|\\\n\toray,x1pro-v1-ubootmod|\\\n\toray,x1pro-migrate-uboot|\\\n",
            "",
        )
        if "\tnetcore,n60-pro|\\\n" not in ptxt:
            raise RuntimeError("Expected netcore,n60-pro anchor not found in platform.sh")
        ptxt = ptxt.replace(
            "\tnetcore,n60-pro|\\\n",
            extra_nand_boards + "\tnetcore,n60-pro|\\\n",
            1,
        )
    platform_sh.write_text(ptxt, encoding="utf-8")

    print("[237-FIXES] Applied MaoWrt 237 platform cleanups, TR3000-256M USB fix, & Oray X1 Pro board support.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
