#!/usr/bin/env python3
"""
MaoWrt Post-Build Compliance, Package Completeness & 128MB Flash Overlay Verifier
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

BANNED_PATTERNS = [
    r"^luci-app-openclash\b",
    r"^luci-app-passwall2?\b",
    r"^luci-app-homeproxy\b",
    r"^luci-app-ssr-plus\b",
    r"^luci-app-vssr\b",
    r"^luci-app-dae(d)?\b",
    r"^luci-app-nikki\b",
    r"^luci-app-neko\b",
    r"^luci-app-bypass\b",
    r"^xray-core\b",
    r"^v2ray-core\b",
    r"^sing-box\b",
    r"^clash\b",
    r"^mihomo\b",
    r"^ruby\b",
    r"^ruby-yaml\b",
    r"^libruby",
    r"^luci-app-dockerman\b",
    r"^luci-app-diskman\b",
    r"^luci-app-easytier\b",
    r"^easytier\b",
    r"^luci-app-zerotier\b",
    r"^zerotier\b",
    r"^luci-app-openlist2\b",
    r"^luci-app-oaf\b",
]

REQUIRED_COMMON = [
    "luci-theme-maofan",
    "luci-app-maofan",
    "maofan-data",
    "maofan-stun",
    "luci-app-device-gateway",
    "quark-webdav-lite",
    "luci-ssl-openssl",
    "luci-i18n-base-zh-cn",
    "luci-app-package-manager",
    "luci-app-store",
    "tailscale",
    "luci-app-tailscale-community",
    "luci-i18n-tailscale-community-zh-cn",
    "kmod-tun",
    "kmod-nft-tproxy",
    "kmod-inet-diag",
    "dnsmasq-full",
    "curl",
    "ca-bundle",
    "ip-full",
    "bash",
    "unzip",
    "luci-app-nlbwmon",
    "luci-app-ttyd",
    "luci-app-upnp",
    "miniupnpd-nftables",
    "luci-app-filemanager",
    "openssh-sftp-server",
    "htop",
    "jq",
    "openssl-util",
    "kmod-mtd-rw",
]

REQUIRED_USB_LITE = [
    "kmod-usb3",
    "kmod-usb-storage",
    "kmod-usb-storage-uas",
    "kmod-scsi-core",
    "kmod-fs-ext4",
    "kmod-fs-exfat",
    "kmod-fs-ntfs3",
    "ntfs3-mount",
    "block-mount",
    "autosamba",
    "luci-app-samba4",
    "luci-i18n-samba4-zh-cn",
    "samba4-server",
    "kmod-usb-net",
    "kmod-usb-net-rndis",
    "kmod-usb-net-cdc-ether",
    "kmod-usb-net-cdc-ncm",
]

BANNED_USB_BLOAT = [
    "e2fsprogs",
    "exfat-fsck",
    "lsblk",
    "usbutils",
    "kmod-usb-net-qmi-wwan",
    "kmod-usb-net-cdc-mbim",
    "kmod-usb-net-ipheth",
    "usbmuxd",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_manifest(manifest_path: Path) -> dict[str, str]:
    pkgs: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or " - " not in line:
            continue
        name, ver = line.split(" - ", 1)
        pkgs[name.strip()] = ver.strip()
    return pkgs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--devices-json", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--rootfs-squashfs", default="")
    ap.add_argument("--kernel-bin", default="")
    ap.add_argument("--min-overlay-mib", type=float, default=25.0)
    args = ap.parse_args()

    cfg = json.loads(Path(args.devices_json).read_text(encoding="utf-8"))
    dev = next((d for d in cfg["devices"] if d["slug"] == args.slug), None)
    if not dev:
        print(f"[ERROR] Unknown device slug: {args.slug}", file=sys.stderr)
        return 1

    out_dir = Path(args.output_dir)
    sysupgrade_files = sorted(out_dir.glob("maowrt-*-squashfs-sysupgrade.*"))
    if not sysupgrade_files:
        sysupgrade_files = sorted(out_dir.glob(dev["sysupgrade_glob"]))
    if not sysupgrade_files:
        print(f"[ERROR] Missing maowrt-* sysupgrade image in {out_dir}", file=sys.stderr)
        return 1
    fw_file = sysupgrade_files[0]

    manifests = sorted(out_dir.glob("maowrt-*.manifest")) or sorted(out_dir.glob("*.manifest"))
    if not manifests:
        print(f"[ERROR] Missing .manifest in {out_dir}", file=sys.stderr)
        return 1
    manifest_file = manifests[0]

    pkgs = parse_manifest(manifest_file)
    errors: list[str] = []
    warnings: list[str] = []

    if not fw_file.name.startswith("maowrt-"):
        errors.append(f"Firmware filename must be normalized to maowrt-*, got: {fw_file.name}")

    # 1. Check banned proxy / bloat packages
    banned_hits: list[str] = []
    for pkg_name in pkgs:
        for pat in BANNED_PATTERNS:
            if re.search(pat, pkg_name):
                banned_hits.append(f"{pkg_name} ({pkgs[pkg_name]})")
                break
    if banned_hits:
        errors.append(f"Compliance redline violated! Banned packages found: {', '.join(banned_hits)}")

    # 2. Check required common packages & ip-full vs ip-tiny conflict
    missing_common = [p for p in REQUIRED_COMMON if p not in pkgs]
    if missing_common:
        errors.append(f"Missing required common packages: {', '.join(missing_common)}")
    if "ip-tiny" in pkgs:
        errors.append("Conflicting package ip-tiny found alongside ip-full!")

    # 3. Check USB packages
    if dev["usb_lite"]:
        missing_usb = [p for p in REQUIRED_USB_LITE if p not in pkgs]
        if missing_usb:
            errors.append(f"Missing required usb-lite packages: {', '.join(missing_usb)}")
    else:
        unexpected_usb = [p for p in ["luci-app-samba4", "samba4-server", "kmod-usb-storage"] if p in pkgs]
        if unexpected_usb:
            warnings.append(f"Non-USB model includes USB packages: {', '.join(unexpected_usb)}")

    is_emmc = dev.get("storage_type", "nand") == "emmc"
    allow_e2fsprogs = is_emmc and dev.get("target") in ("qualcommax", "qualcommbe")
    usb_bloat_hits = [p for p in BANNED_USB_BLOAT if p in pkgs and not (allow_e2fsprogs and p == "e2fsprogs")]
    if usb_bloat_hits:
        warnings.append(f"Slim USB policy warning - unwanted tools present: {', '.join(usb_bloat_hits)}")

    # 3b. Check eMMC F2FS overlay tools when storage_type == "emmc"
    if is_emmc:
        req_emmc = ["kmod-fs-f2fs", "mkf2fs", "f2fsck"]
        if dev.get("target") == "mediatek":
            req_emmc.insert(0, "kmod-mmc")
        missing_emmc = [p for p in req_emmc if p not in pkgs]
        if missing_emmc:
            errors.append(f"eMMC model missing required F2FS/MMC overlay packages: {', '.join(missing_emmc)}")

    # 4. Check platform wireless / HNAT packages
    if dev["source_group"] == "237-2410-6.6":
        for p in ["kmod-mt_wifi", "luci-app-mtwifi-cfg", "mtwifi-cfg", "luci-app-turboacc-mtk", "kmod-mediatek_hnat", "kmod-warp"]:
            if p not in pkgs:
                errors.append(f"Missing 237 Wi-Fi 6 / HNAT package: {p}")
        if "kmod-mt7915e" in pkgs:
            errors.append("Conflicting open-source kmod-mt7915e found alongside closed-source kmod-mt_wifi!")
    elif dev["source_group"] == "237-mtwifi7-6.6":
        for p in ["kmod-mt_wifi7", "kmod-mt7992", "luci-app-mtwifi-cfg", "mtwifi-cfg", "luci-app-turboacc-mtk", "kmod-mediatek_hnat", "kmod-mtk_wed"]:
            if p not in pkgs:
                errors.append(f"Missing 237 Wi-Fi 7 / HNAT package: {p}")
    elif dev["source_group"] == "immortalwrt-master":
        for p in ["kmod-mt7996e", "firewall4", "kmod-nft-offload", "kmod-nft-fullcone"]:
            if p not in pkgs:
                errors.append(f"Missing ImmortalWrt master Wi-Fi 7 / HNAT package: {p}")
        if not any(fw in pkgs for fw in ("kmod-mt7990-firmware", "kmod-mt7992-firmware", "kmod-mt7996-firmware")):
            errors.append("Missing ImmortalWrt master Wi-Fi 7 RF firmware (kmod-mt7990/7992/7996-firmware)!")
    elif dev["source_group"] == "vikingyfy-qualcommax":
        req_qca = ["kmod-ath11k", "kmod-qca-nss-drv", "kmod-qca-nss-ecm", "kmod-qca-nss-dp", "kmod-qca-ssdk", "firewall4", "fullconenat-sonic"]
        if dev["slug"] == "jdcloud-ax6600":
            req_qca.append("luci-app-athena-led")
        for p in req_qca:
            if p not in pkgs:
                errors.append(f"Missing Qualcomm IPQ60xx NSS / Wi-Fi 6 package: {p}")
    elif dev["source_group"] == "vikingyfy-qualcommbe":
        req_qbe = ["kmod-ath12k", "kmod-qcom-ppe", "qca-ppe-qos", "luci-app-qca-ppe-qos", "firewall4", "fullconenat-sonic"]
        if dev["slug"] == "xiaomi-be10000":
            req_qbe.extend([
                "ath12k-firmware-qcn9274-ddwrt",
                "ipq-wifi-xiaomi_be10000",
                "kmod-phy-aquantia",
                "kmod-sfp",
                "luci-app-xiaomi-controller",
                "kmod-hwmon-emc2305",
                "kmod-leds-pwm",
            ])
        for p in req_qbe:
            if p not in pkgs:
                errors.append(f"Missing Qualcomm IPQ95xx PPE / Wi-Fi 7 package: {p}")

    # 5. Kernel & Flash / Overlay Free Space Math
    fw_bytes = fw_file.stat().st_size
    fw_mib = fw_bytes / (1024 * 1024)
    fw_sha256 = sha256_file(fw_file)

    factory_ubi_files = sorted(out_dir.glob("maowrt-*-squashfs-factory.ubi"))
    factory_ubi_file = factory_ubi_files[0] if factory_ubi_files else None
    factory_ubi_bytes = factory_ubi_file.stat().st_size if factory_ubi_file else 0
    factory_ubi_mib = factory_ubi_bytes / (1024 * 1024) if factory_ubi_file else 0.0
    factory_ubi_sha256 = sha256_file(factory_ubi_file) if factory_ubi_file else ""

    kernel_mib = 0.0
    if args.kernel_bin and Path(args.kernel_bin).is_file():
        kernel_mib = Path(args.kernel_bin).stat().st_size / (1024 * 1024)
        if "kernel_max_mib" in dev and kernel_mib > dev["kernel_max_mib"]:
            errors.append(
                f"Kernel image ({kernel_mib:.2f} MiB) exceeds dedicated kernel MTD partition ({dev['kernel_max_mib']:.2f} MiB)!"
            )

    rootfs_mib = 0.0
    rootfs_checks: list[str] = []
    if args.rootfs_squashfs and Path(args.rootfs_squashfs).is_file():
        rootfs_mib = Path(args.rootfs_squashfs).stat().st_size / (1024 * 1024)
        if shutil.which("unsquashfs"):
            sq_list = subprocess.check_output(
                ["unsquashfs", "-ll", str(args.rootfs_squashfs)],
                text=True,
                errors="replace",
            )
            menu_hit = "/usr/share/luci/menu.d/luci-app-tailscale-community.json" in sq_list
            lmo_matches = re.findall(r"(/usr/\S+/luci/i18n/(?:community|tailscale-community)\.zh-cn\.lmo)", sq_list)
            stun_hit = "/usr/libexec/maofan-stun" in sq_list
            if not menu_hit:
                errors.append("SquashFS missing /usr/share/luci/menu.d/luci-app-tailscale-community.json!")
            else:
                rootfs_checks.append("`/usr/share/luci/menu.d/luci-app-tailscale-community.json` ✅")
            if not lmo_matches:
                errors.append("SquashFS missing Tailscale Chinese .lmo translation file!")
            else:
                rootfs_checks.append(f"`{lmo_matches[0]}` ✅")
            if not stun_hit:
                errors.append("SquashFS missing /usr/libexec/maofan-stun!")
            else:
                rootfs_checks.append("`/usr/libexec/maofan-stun` ✅")

            # Verify default Wi-Fi SSIDs (MaoWrt-2.4G / MaoWrt-5G) in SquashFS wireless generator script
            wifi_script_rel = (
                "lib/wifi/mac80211.uc"
                if dev["source_group"] in ("immortalwrt-master", "vikingyfy-qualcommax", "vikingyfy-qualcommbe")
                else "lib/wifi/mtwifi.sh"
            )
            with tempfile.TemporaryDirectory() as td:
                ext_dir = Path(td) / "sq"
                extract_paths = [
                    wifi_script_rel,
                    "etc/opkg/distfeeds.conf",
                    "etc/apk/repositories.d/distfeeds.list",
                    "etc/hotplug.d/block/20-smb",
                ]
                ath11k_ko_rel = ""
                if "kmod-ath11k" in pkgs and "kmod-qca-nss-drv" in pkgs:
                    extract_paths.append("etc/modules.d/ath11k")
                    ko_match = re.search(r"/(lib/modules/[^/\s]+/ath11k\.ko)\b", sq_list)
                    if ko_match:
                        ath11k_ko_rel = ko_match.group(1)
                        extract_paths.append(ath11k_ko_rel)
                subprocess.run(
                    [
                        "unsquashfs",
                        "-n",
                        "-d",
                        str(ext_dir),
                        str(args.rootfs_squashfs),
                        *extract_paths,
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                ext_file = ext_dir / wifi_script_rel
                wifi_script_txt = ext_file.read_text(encoding="utf-8", errors="replace") if ext_file.is_file() else ""
                opkg_dist_file = ext_dir / "etc/opkg/distfeeds.conf"
                apk_dist_file = ext_dir / "etc/apk/repositories.d/distfeeds.list"
                smb_hotplug_file = ext_dir / "etc/hotplug.d/block/20-smb"
                opkg_dist_txt = opkg_dist_file.read_text(encoding="utf-8", errors="replace") if opkg_dist_file.is_file() else ""
                apk_dist_txt = apk_dist_file.read_text(encoding="utf-8", errors="replace") if apk_dist_file.is_file() else ""
                smb_hotplug_txt = smb_hotplug_file.read_text(encoding="utf-8", errors="replace") if smb_hotplug_file.is_file() else ""
                if smb_hotplug_txt and ("mmcblk*)" in smb_hotplug_txt or "\twait_for_init" in smb_hotplug_txt):
                    errors.append("SquashFS /etc/hotplug.d/block/20-smb still contains mmcblk* / wait_for_init hotplug deadlock!")
                if "kmod-ath11k" in pkgs and "kmod-qca-nss-drv" in pkgs:
                    ath11k_mod_file = ext_dir / "etc/modules.d/ath11k"
                    ath11k_mod_txt = ath11k_mod_file.read_text(encoding="utf-8", errors="replace") if ath11k_mod_file.is_file() else ""
                    if "nss_offload=1" in ath11k_mod_txt:
                        ko_file = (ext_dir / ath11k_ko_rel) if ath11k_ko_rel else Path()
                        ko_bytes = ko_file.read_bytes() if (ath11k_ko_rel and ko_file.is_file()) else b""
                        if (
                            b"Unable to authorize NSS peer" not in ko_bytes
                            and b"NSS peer authorization true failed" not in ko_bytes
                        ):
                            errors.append(
                                "SquashFS ath11k.ko has nss_offload=1 enabled without STA_AUTHORIZED open-Wi-Fi NSS peer authorization patch (will drop RX/DHCP on open SSIDs)!"
                            )
                        else:
                            rootfs_checks.append("`ath11k.ko` (开放 Wi-Fi NSS 授权补丁已内置) ✅")
            if "MaoWrt-2.4G" not in wifi_script_txt or "MaoWrt-5G" not in wifi_script_txt:
                errors.append(
                    f"SquashFS /{wifi_script_rel} missing default MaoWrt-2.4G / MaoWrt-5G SSIDs!"
                )
            elif "ImmortalWrt" in wifi_script_txt or "'OWRT'" in wifi_script_txt:
                errors.append(
                    f"SquashFS /{wifi_script_rel} still contains residual 'ImmortalWrt'/'OWRT' SSID!"
                )
            else:
                rootfs_checks.append(f"`/{wifi_script_rel}` (`MaoWrt-2.4G`/`MaoWrt-5G`) ✅")

            if opkg_dist_txt and re.search(r"(?m)^\s*src/gz\s+\S+\s+\S*/istore\s*$", opkg_dist_txt):
                errors.append("SquashFS /etc/opkg/distfeeds.conf contains dead 404 /istore feed!")
            elif apk_dist_txt and re.search(r"(?m)^\s*https?://\S*/istore/\S*\s*$", apk_dist_txt):
                errors.append("SquashFS /etc/apk/repositories.d/distfeeds.list contains dead 404 /istore/ feed!")
            elif opkg_dist_txt or apk_dist_txt:
                rootfs_checks.append("`distfeeds` (无 `/istore` 404 死链) ✅")

    # Extract appended fwtool supported_devices metadata if present
    supported_devices: list[str] = []
    with fw_file.open("rb") as f:
        if fw_bytes > 4096:
            f.seek(fw_bytes - 4096)
        tail_txt = f.read().decode("utf-8", errors="ignore")
    m_meta = re.search(r'\{\s*"metadata_version".*?"supported_devices"\s*:\s*(\[[^\]]*\])', tail_txt, re.S)
    if m_meta:
        try:
            supported_devices = json.loads(m_meta.group(1))
        except Exception:
            supported_devices = []
    if dev["slug"] == "oray-x1pro" and supported_devices != ["oray,x1pro-v1-ubootmod"]:
        errors.append(
            f"oray-x1pro supported_devices must be strictly ['oray,x1pro-v1-ubootmod'], got {supported_devices}!"
        )

    # 5b. Verify sysupgrade tar CONTROL directory & embedded DTB compatible[0] match supported_devices
    if fw_file.suffix == ".bin" and fw_bytes > 1024:
        import io
        import struct
        import tarfile

        with fw_file.open("rb") as f_raw:
            raw_head = f_raw.read(4)
        if raw_head != b"God1" and raw_head != bytes.fromhex("d00dfeed"):
            try:
                with tarfile.open(fw_file, mode="r:") as tf:
                    ctrl_names = [m.name for m in tf.getmembers() if m.name.endswith("/CONTROL") and m.size > 0]
                    kern_members = [m for m in tf.getmembers() if m.name.endswith("/kernel")]
                    if kern_members:
                        kdata = tf.extractfile(kern_members[0]).read()
                        fdt_magic = bytes.fromhex("d00dfeed")
                        # Extract first root compatible string from embedded board DTB inside FIT
                        compat_first = ""
                        for m_fdt in re.finditer(re.escape(fdt_magic), kdata):
                            pos = m_fdt.start()
                            if pos == 0 or pos + 40 > len(kdata):
                                continue
                            tot_len, off_struct, off_str, _, _, _, _, size_str, size_struct = struct.unpack_from(">9I", kdata, pos + 4)
                            if not (128 <= tot_len <= len(kdata) - pos):
                                continue
                            # Quick root property scan (depth 1) for 'compatible'
                            cur = pos + off_struct
                            end = cur + size_struct
                            depth = 0
                            found_compat = ""
                            found_model = ""
                            while cur + 4 <= end:
                                tok = struct.unpack_from(">I", kdata, cur)[0]
                                cur += 4
                                if tok == 1:
                                    nul = kdata.find(b"\0", cur, end)
                                    if nul == -1:
                                        break
                                    depth += 1
                                    cur = (nul + 4) & ~3
                                elif tok == 2:
                                    depth -= 1
                                    if depth <= 0:
                                        break
                                elif tok == 3:
                                    plen, noff = struct.unpack_from(">II", kdata, cur)
                                    cur += 8
                                    if depth == 1:
                                        s_start = pos + off_str + noff
                                        s_end = kdata.find(b"\0", s_start, pos + off_str + size_str)
                                        pname = kdata[s_start:s_end].decode("utf-8", "ignore") if s_end != -1 else ""
                                        if pname == "compatible" and plen > 1:
                                            found_compat = kdata[cur:cur + plen].split(b"\0")[0].decode("utf-8", "ignore")
                                        elif pname == "model" and plen > 1:
                                            found_model = kdata[cur:cur + plen].split(b"\0")[0].decode("utf-8", "ignore")
                                    cur = (cur + plen + 3) & ~3
                                elif tok == 9:
                                    break
                            if found_compat and found_model:
                                compat_first = found_compat
                                break
                        if compat_first:
                            if supported_devices and compat_first not in supported_devices:
                                errors.append(
                                    f"DTB compatible[0] '{compat_first}' is NOT in metadata supported_devices {supported_devices}!"
                                )
                            expected_ctrl = f"sysupgrade-{compat_first.replace(',', '_')}/CONTROL"
                            if ctrl_names and expected_ctrl not in ctrl_names:
                                errors.append(
                                    f"sysupgrade tar CONTROL mismatch: DTB board_name='{compat_first}' expects '{expected_ctrl}', got {ctrl_names}!"
                                )
            except tarfile.ReadError:
                pass

    # UBI / eMMC usable capacity estimation
    part_total_mib = float(dev["ubi_size_mib"])
    if is_emmc:
        part_usable_mib = part_total_mib * 0.98
        occupied_in_ubi_mib = rootfs_mib if rootfs_mib > 0 else fw_mib
        part_label = "eMMC rootfs 分区容量"
        part_desc = "SquashFS + F2FS 自动挂载剩余空间（支持按需扩容）"
    else:
        part_usable_mib = part_total_mib * (124.0 / 128.0) - 4.2
        if dev.get("kernel_in_ubi", True):
            occupied_in_ubi_mib = fw_mib
        else:
            occupied_in_ubi_mib = rootfs_mib if rootfs_mib > 0 else max(0.0, fw_mib - (kernel_mib or 4.8))
        part_label = "UBI 分区总容量"
        part_desc = "Kernel + RootFS + Overlay 共用 UBI" if dev.get("kernel_in_ubi", True) else "独立 6M Kernel + 90M UBI"

    est_overlay_mib = part_usable_mib - occupied_in_ubi_mib
    if est_overlay_mib < args.min_overlay_mib:
        errors.append(
            f"Estimated free overlay ({est_overlay_mib:.1f} MiB) is below {args.min_overlay_mib:.1f} MiB redline!"
        )

    kernel_ver = pkgs.get("kernel", "unknown")
    kmod_tun_ver = pkgs.get("kmod-tun", "missing")
    build_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    status_str = "PASS" if not errors else "FAIL"

    report_lines = [
        f"# MaoWrt 编译自检报告 — {dev['name']} (`{dev['slug']}`)",
        "",
        f"- **自检结论**: **{'✅ 通过 (PASS)' if not errors else '❌ 未通过 (FAIL)'}**",
        f"- **构建时间**: `{build_time} (Asia/Shanghai)`",
        f"- **目标平台**: `{dev['target']}/{dev['subtarget']}` · Profile `{dev['device_profile']}` ({dev['soc']} · {dev['ram']}/{dev['flash']})",
        f"- **上游源码**: `{dev['repo']}` (`{dev['branch']}`)",
        f"- **内核与同源 `kmod-tun`**: `kernel = {kernel_ver}` / `kmod-tun = {kmod_tun_ver}`",
        "",
        "## 一、固件产物与闪存空间核算",
        "",
        f"| 指标 | 数值 | 说明 |",
        f"| :--- | :--- | :--- |",
        f"| **升级包文件名** | `{fw_file.name}` | 刷机主固件（统一 `maowrt-*` 命名） |",
        f"| **SHA256** | `{fw_sha256}` | 完整性校验 |",
        f"| **升级包体积** | **`{fw_mib:.2f} MiB`** (`{fw_bytes:,}` bytes) | SquashFS 256K xz 压缩 |",
    ]
    if factory_ubi_file:
        report_lines.extend([
            f"| **首刷 UBI 工厂包** | `{factory_ubi_file.name}` | 原厂 SSH `ubiformat` / U-Boot 首刷包 |",
            f"| **UBI 工厂包体积 / SHA256** | **`{factory_ubi_mib:.2f} MiB`** (`{factory_ubi_bytes:,}` bytes) | `{factory_ubi_sha256}` |",
        ])
    if kernel_mib > 0:
        max_note = f"上限 {dev['kernel_max_mib']} MiB" if "kernel_max_mib" in dev else "FIT 内核"
        report_lines.append(f"| **独立内核体积** | `{kernel_mib:.2f} MiB` | {max_note} |")
    if rootfs_mib > 0:
        report_lines.append(f"| **SquashFS RootFS** | `{rootfs_mib:.2f} MiB` | 只读根文件系统净体积 |")
    report_lines.extend([
        f"| **{part_label}** | `{part_total_mib:.1f} MiB` | `{part_desc}` |",
        f"| **预估可用 `overlay` 空间** | **`~{est_overlay_mib:.1f} MiB`** | 已扣除文件系统元数据开销（红线 ≥ 25~30 MiB） |",
        "",
        "## 二、猫点饭生态与核心必装包核对 (`.manifest`)",
        "",
        "| 组件 | 包名 | 实际编译版本 | 状态 |",
        "| :--- | :--- | :--- | :---: |",
    ])

    highlight_pkgs = [
        ("默认主题", "luci-theme-maofan"),
        ("猫点饭仪表盘", "luci-app-maofan"),
        ("仪表盘数据后端", "maofan-data"),
        ("内置纯 C STUN 探测", "maofan-stun"),
        ("旁路由按设备指定网关", "luci-app-device-gateway"),
        ("轻量夸克 WebDAV", "quark-webdav-lite"),
        ("iStore 应用商店", "luci-app-store"),
        ("异地组网 Tailscale", "tailscale"),
        ("Tailscale 网页管理界面", "luci-app-tailscale-community"),
        ("Tailscale 中文语言包", "luci-i18n-tailscale-community-zh-cn"),
        ("同源内核 TUN 模块", "kmod-tun"),
        ("流量监控 (仪表盘联动)", "luci-app-nlbwmon"),
        ("网页终端 ttyd", "luci-app-ttyd"),
        ("文件管理器", "luci-app-filemanager"),
        ("UPnP / NAT-PMP", "miniupnpd-nftables"),
    ]
    if dev["usb_lite"]:
        highlight_pkgs.extend([
            ("轻 NAS Samba4", "samba4-server"),
            ("NTFS3 内核驱动", "kmod-fs-ntfs3"),
            ("安卓 USB 共享上网 (RNDIS)", "kmod-usb-net-rndis"),
            ("随身 WiFi 驱动 (CDC-Ether/NCM)", "kmod-usb-net-cdc-ncm"),
        ])

    for label, p in highlight_pkgs:
        ver = pkgs.get(p)
        st = "✅" if ver else "❌ 缺失"
        report_lines.append(f"| {label} | `{p}` | `{ver or 'MISSING'}` | {st} |")

    report_lines.extend([
        "",
        "## 三、纯净合规与瘦身红线扫描",
        "",
        f"- **代理/科学上网插件扫描** (`openclash`/`passwall`/`homeproxy`/`ssr-plus`/`daed`/`xray`/`sing-box`/`mihomo`/`ruby`): **{'✅ 0 残留 (纯净通过)' if not banned_hits else '❌ 命中黑名单: ' + ', '.join(banned_hits)}**",
        f"- **精简 USB 冗余工具扫描** (`e2fsprogs`/`exfat-fsck`/`lsblk`/`usbutils`/`qmi`/`mbim`/`ipheth`): **{'✅ 0 残留 (极简通过)' if not usb_bloat_hits else '⚠️ 存在: ' + ', '.join(usb_bloat_hits)}**",
        f"- **`ip-full` / `ip-tiny` 冲突核查**: **{'✅ 仅保留 ip-full (' + pkgs.get('ip-full', '') + ')，无 ip-tiny' if 'ip-tiny' not in pkgs else '❌ 存在 ip-tiny 冲突'}**",
        f"- **RootFS 解包实锤抽检 (`unsquashfs`)**: {' · '.join(rootfs_checks) if rootfs_checks else 'N/A'}",
        f"- **固件末尾 `supported_devices` 元数据**: `{json.dumps(supported_devices, ensure_ascii=False) if supported_devices else 'FIT/ITB 镜像内嵌检查'}`",
        f"- **总计已装软件包数**: `{len(pkgs)}` 个",
    ])

    if warnings:
        report_lines.extend(["", "## 四、提示项", ""] + [f"- ⚠️ {w}" for w in warnings])
    if errors:
        report_lines.extend(["", "## 五、阻断错误", ""] + [f"- ❌ {e}" for e in errors])

    report_md = "\n".join(report_lines) + "\n"
    (out_dir / "REPORT.md").write_text(report_md, encoding="utf-8")

    manifest_entry = {
        "slug": dev["slug"],
        "name": dev["name"],
        "soc": dev["soc"],
        "ram": dev["ram"],
        "flash": dev["flash"],
        "branch": dev["branch"],
        "kernel": kernel_ver,
        "filename": fw_file.name,
        "size_bytes": fw_bytes,
        "size_mib": round(fw_mib, 2),
        "estimated_overlay_mib": round(est_overlay_mib, 1),
        "sha256": fw_sha256,
        **({
            "factory_ubi_filename": factory_ubi_file.name,
            "factory_ubi_size_bytes": factory_ubi_bytes,
            "factory_ubi_sha256": factory_ubi_sha256,
        } if factory_ubi_file else {}),
        "usb_lite": dev["usb_lite"],
        "default_ssid_2g": "MaoWrt-2.4G",
        "default_ssid_5g": "MaoWrt-5G",
        "tailscale_luci": pkgs.get("luci-app-tailscale-community", ""),
        "supported_devices": supported_devices,
        "built_at": build_time,
        "status": status_str,
    }
    (out_dir / "manifest-entry.json").write_text(
        json.dumps(manifest_entry, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(report_md)
    return 0 if not errors else 2


if __name__ == "__main__":
    sys.exit(main())
