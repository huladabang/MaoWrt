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


def verify_restore_and_offload_sandbox(ext_dir: Path, sq_list: str) -> tuple[list[str], list[str]]:
    """
    Verify preinit/config_generate/99-maowrt-defaults/991_set-network.sh behavior across all 8
    clean-install & legacy config-restore scenarios by executing the extracted shell scripts
    inside an isolated temporary sandbox root.
    """
    errs: list[str] = []
    checks: list[str] = []

    defaults_p = ext_dir / "etc/uci-defaults/99-maowrt-defaults"
    mount_root_p = ext_dir / "lib/preinit/80_mount_root"
    cfg_gen_p = ext_dir / "bin/config_generate"
    shadow_p = ext_dir / "etc/shadow"
    sysupg_p = ext_dir / "etc/sysupgrade.conf"
    net991_p = ext_dir / "etc/uci-defaults/991_set-network.sh"

    for req_p, label in [
        (defaults_p, "/etc/uci-defaults/99-maowrt-defaults"),
        (mount_root_p, "/lib/preinit/80_mount_root"),
        (cfg_gen_p, "/bin/config_generate"),
        (shadow_p, "/etc/shadow"),
        (sysupg_p, "/etc/sysupgrade.conf"),
    ]:
        if not req_p.is_file():
            errs.append(f"SquashFS missing {label} for restore-safety verification!")
            return errs, checks

    defaults_txt = defaults_p.read_text(encoding="utf-8", errors="replace")
    mount_root_txt = mount_root_p.read_text(encoding="utf-8", errors="replace")
    cfg_gen_txt = cfg_gen_p.read_text(encoding="utf-8", errors="replace")
    shadow_txt = shadow_p.read_text(encoding="utf-8", errors="replace")
    sysupg_txt = sysupg_p.read_text(encoding="utf-8", errors="replace")
    net991_txt = net991_p.read_text(encoding="utf-8", errors="replace") if net991_p.is_file() else ""

    # 1. Build-time empty root password & zero runtime /etc/shadow tampering
    if not re.search(r"(?m)^root::", shadow_txt):
        errs.append("SquashFS /etc/shadow does not have empty initial root password (root::)!")
    active_defaults = "\n".join(
        ln for ln in defaults_txt.splitlines() if not ln.lstrip().startswith("#")
    )
    if "/etc/shadow" in active_defaults or "passwd " in active_defaults:
        errs.append("99-maowrt-defaults modifies /etc/shadow or passwd at runtime (risks unlocking locked accounts)!")

    # 2. Preinit & config_generate markers + sysupgrade.conf persistence
    if "/tmp/maowrt/restored_from_sysupgrade" not in mount_root_txt:
        errs.append("SquashFS /lib/preinit/80_mount_root missing /tmp/maowrt/restored_from_sysupgrade marker!")
    if "/tmp/maowrt/fresh_install" not in cfg_gen_txt or "192.168.6.1" not in cfg_gen_txt:
        errs.append("SquashFS /bin/config_generate missing /tmp/maowrt/fresh_install marker or 192.168.6.1 default!")
    if "/etc/maowrt_initialized" not in sysupg_txt.splitlines():
        errs.append("SquashFS /etc/sysupgrade.conf missing /etc/maowrt_initialized entry!")
    if net991_txt and "/tmp/maowrt/fresh_install" not in net991_txt:
        errs.append("SquashFS /etc/uci-defaults/991_set-network.sh missing /tmp/maowrt/fresh_install restore guard!")
    if errs:
        return errs, checks

    # 3. Rewrite absolute root prefixes in an in-memory sandbox copy and execute real /bin/sh across 8 scenarios
    def sandbox_script(src: str) -> str:
        out = src
        # Protect LuCI web URL path '/luci-static/maofan' while prefixing filesystem roots with $SB
        out = out.replace("/luci-static/maofan", "__LUCI_MAOFAN_URL__")
        for prefix in ("/etc/", "/tmp/", "/lib/", "/usr/"):
            out = out.replace(prefix, f"$SB{prefix}")
        out = out.replace("__LUCI_MAOFAN_URL__", "/luci-static/maofan")
        return out

    has_ecm = bool(re.search(r"/(?:lib/modules/[^/\s]+/(?:ecm|qca-nss-drv)\.ko|etc/init\.d/qca-nss-ecm)\b", sq_list))
    has_ppe = bool(re.search(r"/lib/modules/[^/\s]+/qcom-ppe\.ko\b", sq_list))
    has_mt7996 = bool(re.search(r"/lib/modules/[^/\s]+/mt7996e\.ko\b", sq_list))
    has_mt7915 = bool(re.search(r"/lib/modules/[^/\s]+/mt7915e\.ko\b", sq_list))
    has_bridger = "/usr/sbin/bridger" in sq_list
    has_an7581_npu = "/lib/firmware/airoha/en7581_npu_data.bin" in sq_list
    has_an7583_npu = "/lib/firmware/airoha/an7583_npu_data.bin" in sq_list
    has_airoha_npu = has_an7581_npu or has_an7583_npu
    has_turboacc = "/etc/init.d/turboacc" in sq_list
    has_usb_net = bool(re.search(r"/lib/modules/[^/\s]+/(?:rndis_host|cdc_ether)\.ko\b", sq_list))
    has_sonic = "/usr/share/fullconenat-sonic/version" in sq_list

    mock_uci_py = r'''#!/usr/bin/env python3
import json, os, shlex, sys
from pathlib import Path

db_path = Path(os.environ["SB"]) / "uci_db.json"
db = json.loads(db_path.read_text()) if db_path.is_file() else {}

def apply_cmd(tokens):
    if not tokens:
        return 0
    op = tokens[0]
    if op == "get" and len(tokens) >= 2:
        k = tokens[1]
        if k in db:
            val = db[k]
            print(" ".join(val) if isinstance(val, list) else str(val))
            return 0
        # Also return 0 if prefix matches an existing section
        if any(ek == k or ek.startswith(k + ".") for ek in db):
            print("section")
            return 0
        return 1
    if op == "set" and len(tokens) >= 2 and "=" in tokens[1]:
        k, v = tokens[1].split("=", 1)
        db[k] = v.strip("'\"")
        return 0
    if op == "add_list" and len(tokens) >= 2 and "=" in tokens[1]:
        k, v = tokens[1].split("=", 1)
        v = v.strip("'\"")
        cur = db.get(k, [])
        if not isinstance(cur, list):
            cur = [str(cur)] if cur else []
        cur.append(v)
        db[k] = cur
        return 0
    if op in ("delete", "del") and len(tokens) >= 2:
        k = tokens[1]
        for ek in [ek for ek in db if ek == k or ek.startswith(k + ".")]:
            del db[ek]
        return 0
    if op == "show":
        pfx = tokens[1] if len(tokens) >= 2 else ""
        for ek in sorted(db):
            if not pfx or ek == pfx or ek.startswith(pfx + "."):
                val = db[ek]
                sval = " ".join(val) if isinstance(val, list) else str(val)
                print(f"{ek}={sval}")
        return 0
    if op == "commit":
        return 0
    return 0

args = [a for a in sys.argv[1:] if a != "-q"]
rc = 0
if args and args[0] == "batch":
    for raw in sys.stdin.read().splitlines():
        line = raw.strip()
        if line:
            rc = apply_cmd(shlex.split(line))
else:
    rc = apply_cmd(args)

db_path.write_text(json.dumps(db))
sys.exit(rc)
'''

    scenarios = [
        ("clean", False, False, "root::0:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "192.168.6.1", "network.globals.ula_prefix": "fd11:2233:4455::/48"}),
        ("new_marker", True, True, "root::0:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "192.168.1.1"}),
        ("legacy_password", True, False, "root:$6$saltsalt$hashhash:19000:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "192.168.1.1"}),
        ("legacy_custom_network", True, False, "root::0:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "10.10.0.1"}),
        ("legacy_default_network", True, False, "root::0:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "192.168.1.1"}),
        ("legacy_disabled_radio", True, False, "root::0:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "192.168.6.1", "wireless.@wifi-device[0]": "wifi-device", "wireless.@wifi-device[0].disabled": "1"}),
        ("legacy_lan_dhcp_no_ip", True, False, "root::0:0:99999:7:::\n", {"network.lan.proto": "dhcp"}),
        ("legacy_locked", True, False, "root:!:0:0:99999:7:::\n", {"network.lan.proto": "static", "network.lan.ipaddr": "192.168.1.1", "network.globals.ula_prefix": "fd99:8877:6655::/48"}),
    ]

    with tempfile.TemporaryDirectory() as sb_parent:
        for name, is_restored_tar, has_marker, shadow_line, init_uci in scenarios:
            sb = Path(sb_parent) / name
            for sub in ("bin", "etc/config", "etc/init.d", "tmp", "lib/modules/6.18.0", "lib/firmware/airoha", "usr/sbin", "usr/share/fullconenat-sonic"):
                (sb / sub).mkdir(parents=True, exist_ok=True)
            uci_bin = sb / "bin/uci"
            uci_bin.write_text(mock_uci_py, encoding="utf-8")
            uci_bin.chmod(0o755)
            (sb / "etc/sysupgrade.conf").write_text(sysupg_txt, encoding="utf-8")
            (sb / "etc/shadow").write_text(shadow_line, encoding="utf-8")
            if has_marker:
                (sb / "etc/maowrt_initialized").write_text("MaoWrt initialized\n", encoding="utf-8")
            if "wireless.@wifi-device[0]" in init_uci or name == "clean":
                (sb / "etc/config/wireless").write_text("# wireless\n", encoding="utf-8")

            # Mirror build's hardware acceleration & USB module layout inside sandbox
            if has_ecm:
                (sb / "lib/modules/6.18.0/ecm.ko").write_bytes(b"")
                (sb / "lib/modules/6.18.0/qca-nss-drv.ko").write_bytes(b"")
                p_init = sb / "etc/init.d/qca-nss-ecm"
                p_init.write_text("#!/bin/sh\n", encoding="utf-8")
                p_init.chmod(0o755)
            if has_ppe:
                (sb / "lib/modules/6.18.0/qcom-ppe.ko").write_bytes(b"")
            if has_mt7996:
                (sb / "lib/modules/6.18.0/mt7996e.ko").write_bytes(b"")
            if has_mt7915:
                (sb / "lib/modules/6.18.0/mt7915e.ko").write_bytes(b"")
            if has_bridger:
                p_br = sb / "usr/sbin/bridger"
                p_br.write_text("#!/bin/sh\n", encoding="utf-8")
                p_br.chmod(0o755)
            if has_an7581_npu:
                (sb / "lib/firmware/airoha/en7581_npu_data.bin").write_bytes(b"")
            if has_an7583_npu:
                (sb / "lib/firmware/airoha/an7583_npu_data.bin").write_bytes(b"")
            if has_turboacc:
                (sb / "etc/init.d/turboacc").write_text("#!/bin/sh\n", encoding="utf-8")
            if has_usb_net:
                (sb / "lib/modules/6.18.0/rndis_host.ko").write_bytes(b"")
            if has_sonic:
                (sb / "usr/share/fullconenat-sonic/version").write_text("1\n", encoding="utf-8")

            base_uci = {
                "firewall.@defaults[0]": "defaults",
                "firewall.@zone[0]": "zone",
                "firewall.@zone[0].name": "lan",
                "firewall.@zone[1]": "zone",
                "firewall.@zone[1].name": "wan",
                "firewall.@zone[1].network": ["wan", "wan6"],
                "network.wan": "interface",
                "fstab.@global[0]": "global",
            }
            base_uci.update(init_uci)
            (sb / "uci_db.json").write_text(json.dumps(base_uci), encoding="utf-8")

            # Simulate 80_mount_root -> 82_config_generate markers exactly as patched in SquashFS
            if is_restored_tar:
                (sb / "tmp/maowrt").mkdir(parents=True, exist_ok=True)
                (sb / "tmp/maowrt/restored_from_sysupgrade").write_text("1\n", encoding="utf-8")
                (sb / "etc/config/network").write_text("# restored\n", encoding="utf-8")
                (sb / "etc/config/system").write_text("# restored\n", encoding="utf-8")
            else:
                if not has_marker:
                    (sb / "tmp/maowrt").mkdir(parents=True, exist_ok=True)
                    (sb / "tmp/maowrt/fresh_install").write_text("1\n", encoding="utf-8")

            env = os.environ.copy()
            env["SB"] = str(sb)
            env["PATH"] = f"{sb / 'bin'}:{env.get('PATH', '/usr/bin:/bin')}"

            sb_def = sb / "run_defaults.sh"
            sb_def.write_text(sandbox_script(defaults_txt), encoding="utf-8")
            r1 = subprocess.run(["/bin/sh", str(sb_def)], env=env, capture_output=True, text=True)
            if r1.returncode != 0:
                errs.append(f"99-maowrt-defaults failed in sandbox case '{name}': {r1.stderr.strip()}")
                continue

            if net991_txt:
                sb_991 = sb / "run_991.sh"
                sb_991.write_text(sandbox_script(net991_txt), encoding="utf-8")
                r2 = subprocess.run(["/bin/sh", str(sb_991)], env=env, capture_output=True, text=True)
                if r2.returncode != 0:
                    errs.append(f"991_set-network.sh failed in sandbox case '{name}': {r2.stderr.strip()}")
                    continue

            final_uci = json.loads((sb / "uci_db.json").read_text())
            final_shadow = (sb / "etc/shadow").read_text(encoding="utf-8")
            if final_shadow != shadow_line:
                errs.append(f"Sandbox case '{name}': /etc/shadow was unexpectedly modified!")

            if name == "clean":
                if final_uci.get("system.@system[0].hostname") != "MaoWrt":
                    errs.append("Sandbox 'clean': hostname was not initialized to MaoWrt!")
                if final_uci.get("network.lan.ipaddr") != "192.168.6.1":
                    errs.append("Sandbox 'clean': LAN IP is not 192.168.6.1!")
                if has_usb_net and final_uci.get("network.usbwan.proto") != "dhcp":
                    errs.append("Sandbox 'clean': usbwan was not initialized on USB-capable model!")
                if not has_turboacc:
                    fo = final_uci.get("firewall.@defaults[0].flow_offloading")
                    fo_hw = final_uci.get("firewall.@defaults[0].flow_offloading_hw")
                    if has_ecm and (fo != "0" or fo_hw != "0"):
                        errs.append(f"Sandbox 'clean' (NSS ecm.ko): expected flow_offloading=0/hw=0, got {fo}/{fo_hw}!")
                    elif (has_ppe or has_mt7996 or has_mt7915 or has_bridger or has_airoha_npu) and (fo != "1" or fo_hw != "1"):
                        errs.append(f"Sandbox 'clean' (HW flowtable): expected flow_offloading=1/hw=1, got {fo}/{fo_hw}!")
                    elif not has_ecm and not (has_ppe or has_mt7996 or has_mt7915 or has_bridger or has_airoha_npu) and (fo != "1" or fo_hw != "0"):
                        errs.append(f"Sandbox 'clean' (SW flowtable): expected flow_offloading=1/hw=0, got {fo}/{fo_hw}!")
            else:
                # All 7 restored-config scenarios MUST preserve user settings
                if final_uci.get("network.lan.ipaddr") != init_uci.get("network.lan.ipaddr"):
                    errs.append(
                        f"Sandbox '{name}': restored LAN IP '{init_uci.get('network.lan.ipaddr')}' was overwritten to '{final_uci.get('network.lan.ipaddr')}'!"
                    )
                if name == "legacy_disabled_radio" and final_uci.get("wireless.@wifi-device[0].disabled") != "1":
                    errs.append("Sandbox 'legacy_disabled_radio': manually disabled radio was re-enabled on upgrade!")
                if has_usb_net and ("network.usbwan" in final_uci or "network.wan.metric" in final_uci):
                    errs.append(f"Sandbox '{name}': usbwan / wan.metric was injected during config-preserving upgrade!")
                if "network.globals.ula_prefix" in init_uci and final_uci.get("network.globals.ula_prefix") != init_uci["network.globals.ula_prefix"]:
                    errs.append(f"Sandbox '{name}': restored IPv6 ula_prefix was modified/deleted on upgrade!")

    if not errs:
        checks.append("`8/8 配置迁移沙箱 & 硬件卸载一致性` ✅")
    return errs, checks


def verify_airoha_layout_guard_sandbox(ext_dir: Path, dev: dict) -> tuple[list[str], list[str]]:
    """
    Verify Airoha PON UBI volume guard (`airoha_require_ubi_layout`) in both `platform_check_image`
    and `platform_do_upgrade` against empty-stdout `nand_find_volume` bypass across `/bin/sh`,
    `/bin/dash`, and `busybox ash` using isolated fake-sysfs fixtures.
    """
    errs: list[str] = []
    checks: list[str] = []

    plat_p = ext_dir / "lib/upgrade/platform.sh"
    nand_p = ext_dir / "lib/upgrade/nand.sh"
    for p, label in ((plat_p, "/lib/upgrade/platform.sh"), (nand_p, "/lib/upgrade/nand.sh")):
        if not p.is_file():
            errs.append(f"SquashFS missing {label} for Airoha UBI layout verification!")
            return errs, checks

    plat_txt = plat_p.read_text(encoding="utf-8", errors="replace")
    nand_txt = nand_p.read_text(encoding="utf-8", errors="replace")

    if "if ! nand_find_volume" in plat_txt:
        errs.append("SquashFS /lib/upgrade/platform.sh still contains buggy 'if ! nand_find_volume' (ignores empty stdout)!")
        return errs, checks
    if 'if [ -z "$(nand_find_volume "$ubidev" "$volume")" ]; then' not in plat_txt:
        errs.append("SquashFS /lib/upgrade/platform.sh missing non-empty stdout check on nand_find_volume!")
        return errs, checks

    slug = dev["slug"]
    is_nokia = slug.startswith("nokia-")
    extra_vols = ["bosa", "ri"] if is_nokia else ["factory"]
    arg_str = " ".join(extra_vols)
    board_map = {
        "fiberhome-hg5382a": "fiberhome,hg5382a",
        "fiberhome-hg5582a": "fiberhome,hg5382a",
        "zhaoneng-zn504xg-d": "znxt,zn504xg-d",
        "brightspeed-xg2010g": "gemtek,xg2010g",
        "nokia-xg-040g-md": "nokia,xg-040g-md-ubi",
        "nokia-xg-040g-mf": "nokia,xg-040g-mf-ubi",
    }
    bid = board_map.get(slug, "")

    if f"fit_check_image \"$1\" && airoha_require_ubi_layout {arg_str}" not in plat_txt:
        errs.append(f"platform_check_image() missing pre-check 'airoha_require_ubi_layout {arg_str}'!")
    if f"airoha_require_ubi_layout {arg_str} && fit_do_upgrade \"$1\"" not in plat_txt:
        errs.append(f"platform_do_upgrade() missing secondary check 'airoha_require_ubi_layout {arg_str}'!")
    if errs:
        return errs, checks

    def extract_fn(src: str, fn_name: str) -> str:
        norm = src.replace("()\n{", "() {")
        body = norm.split(fn_name + "() {", 1)[1].split("\n}", 1)[0]
        return f"{fn_name}() {{{body}\n}}\n"

    find_fn = extract_fn(nand_txt, "nand_find_volume")
    guard_fn = extract_fn(plat_txt, "airoha_require_ubi_layout")
    check_fn = extract_fn(plat_txt, "platform_check_image")

    shells: list[list[str]] = [["/bin/sh"]]
    if Path("/bin/dash").is_file():
        shells.append(["/bin/dash"])
    if shutil.which("busybox"):
        shells.append([shutil.which("busybox"), "ash"])

    need_vols = ["fip", "ubootenv", "ubootenv2", *extra_vols]
    cases = ["none", *need_vols, "empty_fip"]

    for missing in cases:
        with tempfile.TemporaryDirectory() as tmp:
            for idx, vol in enumerate([*need_vols, "fit", "rootfs_data"]):
                if vol == missing:
                    continue
                vdir = Path(tmp) / "sys/class/ubi" / f"ubi0_{idx}"
                vdir.mkdir(parents=True, exist_ok=True)
                (vdir / "name").write_text(vol + "\n", encoding="utf-8")
                (vdir / "data_bytes").write_text(
                    "0\n" if (missing == "empty_fip" and vol == "fip") else "4096\n",
                    encoding="utf-8",
                )
            expect_ok = missing == "none"
            for sh_cmd in shells:
                for call_expr in (
                    f"airoha_require_ubi_layout {arg_str}",
                    'platform_check_image /tmp/dummy.itb',
                ):
                    prog = (
                        "nand_find_ubi() { echo ubi0; }\n"
                        "ubi_mknod() { :; }\n"
                        f"board_name() {{ echo '{bid}'; }}\n"
                        "fit_check_image() { return 0; }\n"
                        "nand_do_platform_check() { return 1; }\n"
                        + find_fn
                        + guard_fn
                        + check_fn
                        + call_expr
                        + "\n"
                    ).replace("/sys/class/ubi/", "./sys/class/ubi/")
                    r = subprocess.run(
                        sh_cmd,
                        input=prog,
                        text=True,
                        capture_output=True,
                        cwd=tmp,
                        timeout=5,
                        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                    )
                    got_ok = r.returncode == 0
                    if got_ok != expect_ok:
                        errs.append(
                            f"Airoha UBI layout test '{missing}' via {' '.join(sh_cmd)} ({call_expr}): expected accept={expect_ok}, got rc={r.returncode}!"
                        )

    if not errs:
        sh_names = "+".join("busybox-ash" if len(s) > 1 else Path(s[0]).name for s in shells)
        checks.append(f"`{len(cases)}/{len(cases)} UBI 缺卷预检/升级双阶沙箱 ({sh_names})` ✅")
    return errs, checks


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
        sysupgrade_files = sorted(out_dir.glob("maowrt-*-squashfs-combined-efi.img.gz"))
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
    is_disk_target = dev.get("target") in ("x86", "rockchip") or dev.get("storage_type") in ("disk", "sd-emmc")
    missing_common = [
        p
        for p in REQUIRED_COMMON
        if p not in pkgs and not (is_disk_target and p == "kmod-mtd-rw")
    ]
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
    allow_e2fsprogs = is_disk_target or (is_emmc and dev.get("target") in ("qualcommax", "qualcommbe"))
    allow_cellular_wwan = dev["slug"] in ("glinet-x3000", "glinet-xe3000")
    usb_bloat_hits = [
        p
        for p in BANNED_USB_BLOAT
        if p in pkgs
        and not (allow_e2fsprogs and p == "e2fsprogs")
        and not (allow_cellular_wwan and p in ("kmod-usb-net-qmi-wwan", "kmod-usb-net-cdc-mbim"))
    ]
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
        qca_board_pkgs = {
            "jdcloud-ax6600": ["luci-app-athena-led"],
            "redmi-ax5": ["ath11k-firmware-ipq6018-ddwrt", "ipq-wifi-redmi_ax5", "uboot-envtools", "nand-utils", "ubi-utils"],
            "xiaomi-ax1800": ["ath11k-firmware-ipq6018-ddwrt", "ipq-wifi-xiaomi_ax1800", "uboot-envtools", "nand-utils", "ubi-utils"],
            "qihoo-360v6": ["ath11k-firmware-ipq6018-ddwrt", "ipq-wifi-qihoo_360v6", "uboot-envtools", "nand-utils", "ubi-utils"],
            "cmiot-ax18": ["ath11k-firmware-ipq6018-ddwrt", "ipq-wifi-cmiot_ax18", "uboot-envtools", "nand-utils", "ubi-utils"],
            "glinet-axt1800": [
                "ath11k-firmware-ipq6018-ddwrt",
                "ipq-wifi-glinet_gl-axt1800",
                "kmod-hwmon-pwmfan",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "linksys-mx4200-v1": [
                "ath11k-firmware-ipq8074-ddwrt",
                "ipq-wifi-linksys_mx4200",
                "kmod-leds-pca963x",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "linksys-mx4200-v2": [
                "ath11k-firmware-ipq8074-ddwrt",
                "ipq-wifi-linksys_mx4200",
                "kmod-leds-st1202",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "linksys-mx5300": [
                "ath11k-firmware-ipq8074-ddwrt",
                "ipq-wifi-linksys_mx5300",
                "kmod-ath10k",
                "ath10k-firmware-qca9984",
                "kmod-rtc-ds1307",
                "kmod-leds-pca963x",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "asus-rt-ax89x": [
                "ath11k-firmware-ipq8074-ddwrt",
                "ipq-wifi-asus_rt-ax89x",
                "kmod-hwmon-gpiofan",
                "kmod-sfp",
                "kmod-phy-aquantia",
                "kmod-dsa-qca8k",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "redmi-ax6": ["ath11k-firmware-ipq8074-ddwrt", "ipq-wifi-redmi_ax6", "uboot-envtools", "nand-utils"],
            "xiaomi-ax3600": [
                "ath11k-firmware-ipq8074-ddwrt",
                "ipq-wifi-xiaomi_ax3600",
                "ath10k-firmware-qca9887",
                "kmod-ath10k-smallbuffers",
                "uboot-envtools",
                "nand-utils",
            ],
            "xiaomi-ax9000": [
                "ath11k-firmware-ipq8074-ddwrt",
                "ath11k-firmware-qcn9074-ddwrt",
                "ipq-wifi-xiaomi_ax9000",
                "ath10k-firmware-qca9887",
                "kmod-ath10k-smallbuffers",
                "kmod-hwmon-emc2305",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
            ],
        }
        req_qca.extend(qca_board_pkgs.get(dev["slug"], []))
        for p in req_qca:
            if p not in pkgs:
                errors.append(f"Missing Qualcomm AX NSS / Wi-Fi 6 package: {p}")
    elif dev["source_group"] == "vikingyfy-qualcommbe":
        req_qbe = ["kmod-ath12k", "kmod-qcom-ppe", "qca-ppe-qos", "luci-app-qca-ppe-qos", "firewall4", "fullconenat-sonic"]
        qbe_board_pkgs = {
            "xiaomi-be10000": [
                "ath12k-firmware-qcn9274-ddwrt",
                "ipq-wifi-xiaomi_be10000",
                "kmod-phy-aquantia",
                "kmod-sfp",
                "luci-app-xiaomi-controller",
                "kmod-hwmon-emc2305",
                "kmod-leds-pwm",
            ],
            "xiaomi-be7000": [
                "kmod-ath11k",
                "kmod-ath11k-ahb",
                "ath11k-firmware-ipq9574-ddwrt",
                "ath12k-firmware-qcn9274-ddwrt",
                "ipq-wifi-xiaomi_be7000",
                "kmod-phy-qca83xx",
                "luci-app-xiaomi-controller",
                "kmod-i2c-core",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "jdcloud-be6500": [
                "ath12k-firmware-ipq5332-ddwrt",
                "ath12k-firmware-qcn9274-ddwrt",
                "ipq-wifi-jdcloud_re-cs-06",
                "kmod-phy-qca83xx",
                "kmod-usb-dwc3-qcom",
            ],
            "xiaomi-be6500": [
                "ath12k-firmware-ipq5332-ddwrt",
                "ath12k-firmware-qcn9274-ddwrt",
                "ipq-wifi-xiaomi_be6500",
                "kmod-phy-qca83xx",
                "uboot-envtools",
                "nand-utils",
            ],
            "glinet-be6500": [
                "ath12k-firmware-ipq5332-ddwrt",
                "ath12k-firmware-qcn9274-ddwrt",
                "ipq-wifi-glinet_gl-be6500",
                "kmod-dsa-rtl837x",
                "kmod-hwmon-pwmfan",
                "kmod-usb-dwc3-qcom",
                "uboot-envtools",
                "nand-utils",
            ],
        }
        req_qbe.extend(qbe_board_pkgs.get(dev["slug"], []))
        for p in req_qbe:
            if p not in pkgs:
                errors.append(f"Missing Qualcomm BE PPE / Wi-Fi 7 package: {p}")
    elif dev["source_group"] == "vikingyfy-qualcommax-owrt":
        req_qax_owrt = [
            "kmod-ath11k",
            "kmod-ath11k-ahb",
            "kmod-dsa-qca8k",
            "kmod-phy-qca83xx",
            "firewall4",
            "kmod-nft-offload",
            "fullconenat-sonic",
        ]
        qax_owrt_board_pkgs = {
            "xiaomi-ax6000": [
                "kmod-ath11k-pci",
                "ath11k-firmware-ipq5018",
                "ath11k-firmware-qcn9074",
                "kmod-ath10k-smallbuffers",
                "ath10k-firmware-qca9887",
                "ipq-wifi-xiaomi_ax6000",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "glinet-b3000": [
                "ath11k-firmware-ipq5018-qcn6122",
                "ipq-wifi-glinet_gl-b3000",
                "dumpimage",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "redmi-ax5400": [
                "kmod-ath11k-pci",
                "ath11k-firmware-ipq5018",
                "ath11k-firmware-qcn9074",
                "ipq-wifi-xiaomi_redmi-ax5400",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
            "cmcc-mr3000d-ci": [
                "ath11k-firmware-ipq5018-qcn6122",
                "ipq-wifi-cmcc_mr3000d-ci",
                "uboot-envtools",
                "nand-utils",
                "ubi-utils",
            ],
        }
        req_qax_owrt.extend(qax_owrt_board_pkgs.get(dev["slug"], []))
        for p in req_qax_owrt:
            if p not in pkgs:
                errors.append(f"Missing Qualcomm AX Mainline / Wi-Fi 6 package: {p}")
    elif dev["source_group"] == "vikingyfy-mtk-owrt":
        wifi_desc = str(dev.get("wifi", ""))
        is_no_wifi_dev = wifi_desc.startswith("无 Wi-Fi")
        is_wifi7_dev = ("Wi-Fi 7" in wifi_desc) or ("BE" in wifi_desc)
        req_mtk_owrt = [
            "bridger",
            "firewall4",
            "kmod-nft-offload",
            "fullconenat-sonic",
            "fitblk",
            "uboot-envtools",
        ]
        if not is_no_wifi_dev:
            req_mtk_owrt.extend(
                [
                    "kmod-mt7996e" if is_wifi7_dev else "kmod-mt7915e",
                    "wpad-openssl",
                    "wifi-scripts",
                    "iwinfo",
                ]
            )
        mtk_owrt_board_pkgs = {
            "redmi-ax6s": [
                "kmod-mt7615e",
                "kmod-mt7622-firmware",
                "kmod-mt7915-firmware",
                "nand-utils",
                "ubi-utils",
            ],
            "clx-s20p": [
                "kmod-mt7986-firmware",
                "mt7986-wo-firmware",
                "kmod-nvme",
                "kmod-mmc",
                "kmod-phy-realtek",
                "kmod-fs-f2fs",
                "mkf2fs",
                "f2fsck",
                "losetup",
            ],
            "glinet-mt2500": [
                "kmod-mmc",
                "kmod-fs-f2fs",
                "mkf2fs",
                "f2fsck",
                "losetup",
            ],
            "glinet-mt2500-airoha": [
                "kmod-phy-airoha-en8811h",
                "airoha-en8811h-firmware",
                "kmod-mmc",
                "kmod-fs-f2fs",
                "mkf2fs",
                "f2fsck",
                "losetup",
            ],
            "glinet-x3000": [
                "kmod-mt7981-firmware",
                "mt7981-wo-firmware",
                "kmod-hwmon-pwmfan",
                "kmod-mmc",
                "kmod-fs-f2fs",
                "mkf2fs",
                "f2fsck",
                "losetup",
                "kmod-usb-serial-option",
                "kmod-usb-net-qmi-wwan",
                "kmod-usb-net-cdc-mbim",
                "uqmi",
            ],
            "glinet-xe3000": [
                "kmod-mt7981-firmware",
                "mt7981-wo-firmware",
                "kmod-hwmon-pwmfan",
                "kmod-mmc",
                "kmod-fs-f2fs",
                "mkf2fs",
                "f2fsck",
                "losetup",
                "kmod-usb-serial-option",
                "kmod-usb-net-qmi-wwan",
                "kmod-usb-net-cdc-mbim",
                "uqmi",
            ],
            "tplink-xtr8488": [
                "kmod-mt7986-firmware",
                "mt7986-wo-firmware",
                "kmod-mt7915-firmware",
                "nand-utils",
                "ubi-utils",
            ],
            "tplink-7dr7230-v1": [
                "kmod-mt7996e",
                "kmod-mt7992-firmware",
                "mt7988-wo-firmware",
                "mt7988-2p5g-phy-firmware",
                "kmod-phy-mediatek-2p5g",
                "nand-utils",
                "ubi-utils",
            ],
            "tplink-7dr7230-v2": [
                "kmod-mt7996e",
                "kmod-mt7992-firmware",
                "mt7988-wo-firmware",
                "mt7988-2p5g-phy-firmware",
                "kmod-phy-mediatek-2p5g",
                "nand-utils",
                "ubi-utils",
            ],
            "tplink-7dr7250-v1": [
                "kmod-mt7996e",
                "kmod-mt7992-firmware",
                "mt7988-wo-firmware",
                "mt7988-2p5g-phy-firmware",
                "kmod-phy-mediatek-2p5g",
                "kmod-phy-airoha-en8811h",
                "airoha-en8811h-firmware",
                "nand-utils",
                "ubi-utils",
            ],
            "comfast-cf-wr632ax": [
                "kmod-mt7981-firmware",
                "mt7981-wo-firmware",
                "kmod-hwmon-pwmfan",
                "nand-utils",
                "ubi-utils",
            ],
            "zyxel-ex5601-t0": [
                "kmod-mt7986-firmware",
                "mt7986-wo-firmware",
                "nand-utils",
                "ubi-utils",
            ],
            "zyxel-ex5700": [
                "kmod-mt7986-firmware",
                "mt7986-wo-firmware",
                "kmod-mt7916-firmware",
                "kmod-ubootenv-nvram",
                "nand-utils",
                "ubi-utils",
            ],
            "clt-r30b1-112m": [
                "kmod-mt7981-firmware",
                "mt7981-wo-firmware",
                "nand-utils",
                "ubi-utils",
            ],
            "cudy-tr3600-v1": [
                "kmod-mt7996e",
                "kmod-mt7990-firmware",
                "mt7987-2p5g-phy-firmware",
                "kmod-phy-mediatek-2p5g",
                "kmod-hwmon-pwmfan",
                "nand-utils",
                "ubi-utils",
            ],
        }
        req_mtk_owrt.extend(mtk_owrt_board_pkgs.get(dev["slug"], []))
        for p in req_mtk_owrt:
            if p not in pkgs:
                errors.append(f"Missing MediaTek Mainline OpenWrt / WED package: {p}")
        if is_no_wifi_dev:
            for dead_wifi in ("kmod-mt7915e", "wpad-openssl", "wpad-basic-mbedtls", "wifi-scripts"):
                if dead_wifi in pkgs:
                    errors.append(f"Wired-only router {dev['slug']} includes unneeded wireless package: {dead_wifi}!")
    elif dev["source_group"] == "vikingyfy-x86-owrt":
        req_x86 = [
            "firewall4",
            "kmod-nft-offload",
            "fullconenat-sonic",
            "autocore",
            "ethtool",
            "kmod-fs-vfat",
            "kmod-fs-f2fs",
            "mkf2fs",
            "f2fsck",
            "e2fsprogs",
            "partx-utils",
            "losetup",
            "grub2-bios-setup",
            "grub2-efi",
            "intel-microcode",
            "amd64-microcode",
            "qemu-ga",
            "kmod-igc",
            "kmod-igb",
            "kmod-e1000e",
            "kmod-ixgbe",
            "kmod-i40e",
            "kmod-ice",
            "kmod-mlx4-core",
            "kmod-mlx5-core",
            "kmod-atlantic",
            "kmod-r8125",
            "kmod-r8126",
            "kmod-r8168",
            "kmod-usb-net-rtl8152-vendor",
            "kmod-usb-net-aqc111",
            "kmod-usb-net-asix-ax88179",
        ]
        for p in req_x86:
            if p not in pkgs:
                errors.append(f"Missing x86_64 UEFI / NIC / Virtualization package: {p}")
        for dead_wifi in ("wpad-openssl", "wpad-basic-mbedtls", "wifi-scripts", "bridger"):
            if dead_wifi in pkgs:
                errors.append(f"x86_64 wired soft-router includes unneeded package: {dead_wifi}!")
    elif dev["source_group"] == "vikingyfy-rockchip-owrt":
        is_no_wifi_rk = str(dev.get("wifi", "")).startswith("无 Wi-Fi")
        req_rk = [
            "firewall4",
            "kmod-nft-offload",
            "fullconenat-sonic",
            "autocore",
            "uboot-envtools",
            "kmod-fs-ext4",
            "kmod-fs-f2fs",
            "mkf2fs",
            "f2fsck",
            "e2fsprogs",
            "partx-utils",
            "losetup",
        ]
        rk_board_pkgs = {
            "nanopi-r2s": ["kmod-usb-net-rtl8152"],
            "nanopi-r4s": ["kmod-r8169"],
            "nanopi-r4se": ["kmod-r8169"],
            "nanopi-r5s": ["kmod-r8125", "kmod-nvme", "kmod-button-hotplug", "kmod-input-adc-keys"],
            "nanopi-r5c": [
                "kmod-r8125",
                "kmod-button-hotplug",
                "kmod-input-adc-keys",
                "kmod-rtw88-8822ce",
                "rtl8822ce-firmware",
                "wpad-openssl",
                "wifi-scripts",
                "iwinfo",
            ],
            "nanopi-r6s": ["kmod-r8125", "kmod-button-hotplug", "kmod-input-adc-keys"],
            "nanopi-r6c": ["kmod-r8125", "kmod-nvme", "kmod-button-hotplug", "kmod-input-adc-keys"],
            "fastrhino-r66s": ["kmod-r8125"],
            "fastrhino-r68s": ["kmod-r8125"],
        }
        req_rk.extend(rk_board_pkgs.get(dev["slug"], []))
        for p in req_rk:
            if p not in pkgs:
                errors.append(f"Missing Rockchip ARMv8 / NIC / storage package: {p}")
        if "bridger" in pkgs:
            errors.append(f"Rockchip soft-router {dev['slug']} must not include MediaTek PPE bridger!")
        if is_no_wifi_rk:
            for dead_wifi in ("wpad-openssl", "wpad-basic-mbedtls", "wifi-scripts"):
                if dead_wifi in pkgs:
                    errors.append(f"Wired-only Rockchip router {dev['slug']} includes unneeded wireless package: {dead_wifi}!")
    elif dev["source_group"] == "vikingyfy-airoha-pon":
        npu_pkg = "airoha-an7583-npu-firmware" if dev.get("subtarget") == "an7583" else "airoha-en7581-npu-firmware"
        req_pon = [
            npu_pkg,
            "kmod-airoha-pon-frontend",
            "kmod-airoha-xpon",
            "airoha-ponctl",
            "airoha-pond",
            "luci-app-pon",
            "luci-i18n-pon-zh-cn",
            "luci-app-iptv",
            "luci-i18n-iptv-zh-cn",
            "bridger",
            "firewall4",
            "kmod-nft-offload",
            "fullconenat-sonic",
            "fitblk",
            "nand-utils",
            "ubi-utils",
        ]
        pon_board_pkgs = {
            "fiberhome-hg5382a": ["kmod-airoha-paged-bosa", "kmod-phy-maxlinear"],
            "fiberhome-hg5582a": ["kmod-airoha-paged-bosa", "kmod-phy-maxlinear"],
            "nokia-xg-040g-md": ["kmod-airoha-en7572", "kmod-phy-airoha-en8811h", "kmod-regulator-userspace-consumer"],
            "nokia-xg-040g-mf": ["kmod-airoha-en7572", "kmod-phy-airoha-en8811h", "kmod-regulator-userspace-consumer"],
            "zhaoneng-zn504xg-d": ["kmod-airoha-en7572", "kmod-phy-airoha-en8811h"],
            "brightspeed-xg2010g": ["kmod-airoha-en7572", "kmod-phy-airoha-en8811h", "kmod-phy-realtek", "rtl826x-firmware"],
        }
        req_pon.extend(pon_board_pkgs.get(dev["slug"], []))
        for p in req_pon:
            if p not in pkgs:
                errors.append(f"Missing Airoha PON / NPU / PHY package: {p}")
        for dead_wifi in ("wpad-openssl", "wpad-basic-mbedtls", "wifi-scripts"):
            if dead_wifi in pkgs:
                warnings.append(f"Wireless-free PON optical modem includes unneeded wireless package: {dead_wifi}")

    # 5. Kernel & Flash / Overlay Free Space Math
    fw_bytes = fw_file.stat().st_size
    fw_mib = fw_bytes / (1024 * 1024)
    fw_sha256 = sha256_file(fw_file)

    factory_bin_files = sorted(out_dir.glob("maowrt-*-squashfs-factory.bin"))
    factory_bin_file = factory_bin_files[0] if factory_bin_files else None
    factory_bin_bytes = factory_bin_file.stat().st_size if factory_bin_file else 0
    factory_bin_mib = factory_bin_bytes / (1024 * 1024) if factory_bin_file else 0.0
    factory_bin_sha256 = sha256_file(factory_bin_file) if factory_bin_file else ""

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

            is_modem = dev.get("device_type") == "modem" or dev["source_group"] == "vikingyfy-airoha-pon"
            is_wireless_free = is_modem or str(dev.get("wifi", "")).startswith("无 Wi-Fi")
            # Verify default Wi-Fi SSIDs (for wireless routers) OR PON/NPU RootFS files (for optical modems)
            wifi_script_rel = (
                "lib/wifi/mac80211.uc"
                if dev["source_group"] in ("immortalwrt-master", "vikingyfy-qualcommax", "vikingyfy-qualcommbe", "vikingyfy-qualcommax-owrt", "vikingyfy-mtk-owrt", "vikingyfy-rockchip-owrt")
                else "lib/wifi/mtwifi.sh"
            )
            with tempfile.TemporaryDirectory() as td:
                ext_dir = Path(td) / "sq"
                extract_paths = [
                    "etc/opkg/distfeeds.conf",
                    "etc/apk/repositories.d/distfeeds.list",
                    "etc/hotplug.d/block/20-smb",
                    "etc/hotplug.d/net/99-maowrt-usbwan",
                    "etc/uci-defaults/99-maowrt-defaults",
                    "etc/uci-defaults/991_set-network.sh",
                    "lib/preinit/80_mount_root",
                    "bin/config_generate",
                    "etc/shadow",
                    "etc/sysupgrade.conf",
                    "lib/upgrade/stage2",
                    "lib/upgrade/common.sh",
                    "lib/upgrade/platform.sh",
                    "lib/upgrade/nand.sh",
                    "lib/upgrade/emmc.sh",
                    "etc/board.d/02_network",
                    "etc/uci-defaults/13_fix-jdcloud-qca8386-mac",
                ]
                if not is_wireless_free:
                    extract_paths.insert(0, wifi_script_rel)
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
                wifi_script_txt = ext_file.read_text(encoding="utf-8", errors="replace") if (not is_wireless_free and ext_file.is_file()) else ""
                opkg_dist_file = ext_dir / "etc/opkg/distfeeds.conf"
                apk_dist_file = ext_dir / "etc/apk/repositories.d/distfeeds.list"
                smb_hotplug_file = ext_dir / "etc/hotplug.d/block/20-smb"
                opkg_dist_txt = opkg_dist_file.read_text(encoding="utf-8", errors="replace") if opkg_dist_file.is_file() else ""
                apk_dist_txt = apk_dist_file.read_text(encoding="utf-8", errors="replace") if apk_dist_file.is_file() else ""
                smb_hotplug_txt = smb_hotplug_file.read_text(encoding="utf-8", errors="replace") if smb_hotplug_file.is_file() else ""
                sb_errs, sb_checks = verify_restore_and_offload_sandbox(ext_dir, sq_list)
                errors.extend(sb_errs)
                rootfs_checks.extend(sb_checks)
                if is_disk_target or dev["slug"] == "jdcloud-be6500":
                    stage2_p = ext_dir / "lib/upgrade/stage2"
                    u_common_p = ext_dir / "lib/upgrade/common.sh"
                    u_plat_p = ext_dir / "lib/upgrade/platform.sh"
                    if not (stage2_p.is_file() and u_common_p.is_file() and u_plat_p.is_file()):
                        errors.append("SquashFS missing lib/upgrade/{stage2,common.sh,platform.sh} for Stage-2 RAMFS verification!")
                    else:
                        import shlex

                        st2_txt = stage2_p.read_text(encoding="utf-8", errors="replace")
                        uc_txt = u_common_p.read_text(encoding="utf-8", errors="replace")
                        up_txt = u_plat_p.read_text(encoding="utf-8", errors="replace")
                        m_loop = re.search(r"for binary in (.*?)\n\s*do\s", st2_txt, re.S)
                        avail_bins: set[str] = set()
                        if m_loop:
                            raw_toks = shlex.split(m_loop.group(1).replace("\\\n", " "))
                            avail_bins.update(Path(t).name for t in raw_toks if not t.startswith("$"))
                            if "$RAMFS_COPY_BIN" in raw_toks:
                                m_rcb = re.search(r'''^RAMFS_COPY_BIN=['"]([^'"]*)['"]''', up_txt, re.M)
                                if m_rcb:
                                    avail_bins.update(Path(t).name for t in m_rcb.group(1).split())
                        req_bins: set[str] = set()
                        if re.search(r"\|\s*tr\s", uc_txt):
                            req_bins.add("tr")
                        if "maowrt_rockchip_validate_target" in up_txt and "dt_compat=" in up_txt:
                            req_bins.update(("tr", "head"))
                        if "maowrt_ipq53xx_validate_jdcloud_emmc" in up_txt:
                            req_bins.update(("tr", "head", "losetup"))
                        missing_ramfs = sorted(req_bins - avail_bins)
                        absent_rootfs = sorted(
                            b
                            for b in req_bins
                            if not any(f"/{d}/{b}" in sq_list for d in ("usr/bin", "bin", "sbin", "usr/sbin"))
                        )
                        if missing_ramfs or absent_rootfs:
                            errors.append(
                                f"Stage-2 RAMFS missing required upgrade binaries: missing_from_ramfs={missing_ramfs}, absent_from_rootfs={absent_rootfs}!"
                            )
                        else:
                            rootfs_checks.append(f"`Stage2 RAMFS 工具链 ({'+'.join(sorted(req_bins))})` ✅")
                if is_modem:
                    ubi_errs, ubi_checks = verify_airoha_layout_guard_sandbox(ext_dir, dev)
                    errors.extend(ubi_errs)
                    rootfs_checks.extend(ubi_checks)
                if smb_hotplug_txt and ("mmcblk*)" in smb_hotplug_txt or "\twait_for_init" in smb_hotplug_txt):
                    errors.append("SquashFS /etc/hotplug.d/block/20-smb still contains mmcblk* / wait_for_init hotplug deadlock!")
                usbwan_hp_file = ext_dir / "etc/hotplug.d/net/99-maowrt-usbwan"
                if dev["usb_lite"]:
                    if not usbwan_hp_file.is_file():
                        errors.append("SquashFS missing /etc/hotplug.d/net/99-maowrt-usbwan on usb_lite=true device!")
                    else:
                        usbwan_hp_txt = usbwan_hp_file.read_text(encoding="utf-8", errors="replace")
                        if "is_assigned_elsewhere" not in usbwan_hp_txt or "@bridge-vlan" not in usbwan_hp_txt:
                            errors.append("SquashFS /etc/hotplug.d/net/99-maowrt-usbwan missing is_assigned_elsewhere() / @bridge-vlan LAN/WAN hijack guard!")
                        else:
                            rootfs_checks.append("`99-maowrt-usbwan` (防抢占 LAN/WAN/Bridge-VLAN USB 网卡保护) ✅")
                if dev["slug"] == "jdcloud-be6500":
                    b_net_p = ext_dir / "etc/board.d/02_network"
                    ud_mac_p = ext_dir / "etc/uci-defaults/13_fix-jdcloud-qca8386-mac"
                    emmc_p = ext_dir / "lib/upgrade/emmc.sh"
                    plat_p = ext_dir / "lib/upgrade/platform.sh"
                    if not (b_net_p.is_file() and ud_mac_p.is_file() and emmc_p.is_file() and plat_p.is_file()):
                        errors.append("SquashFS missing JDCloud BE6500 MAC fallback or eMMC upgrade scripts!")
                    else:
                        b_net_txt = b_net_p.read_text(encoding="utf-8", errors="replace")
                        ud_mac_txt = ud_mac_p.read_text(encoding="utf-8", errors="replace")
                        emmc_txt = emmc_p.read_text(encoding="utf-8", errors="replace")
                        plat_txt = plat_p.read_text(encoding="utf-8", errors="replace")
                        if "maowrt_jdcloud_get_macs" not in b_net_txt or "maowrt_jdcloud_get_macs" not in ud_mac_txt:
                            errors.append("JDCloud BE6500 02_network or 13_fix-jdcloud-qca8386-mac missing 4-tier MAC fallback!")
                        elif "MAOWRT_HARDENED_EMMC_WRITERS" not in emmc_txt or "maowrt_ipq53xx_validate_jdcloud_emmc" not in plat_txt:
                            errors.append("JDCloud BE6500 emmc.sh / platform.sh missing Fail-Closed eMMC validation!")
                        else:
                            rootfs_checks.append("`JDCloud QCA8386 无 factory 分区 4 级 MAC 回退 + 保留配置补齐` ✅")
                    # Inspect embedded FIT DTB in sysupgrade.bin to guarantee switch@10 ports have zero nvmem-cells
                    sysupg_file = sysupgrade_files[0] if sysupgrade_files else None
                    if sysupg_file and sysupg_file.is_file() and shutil.which("dtc"):
                        import tarfile as _tf

                        dtb_checked = False
                        with _tf.open(sysupg_file, "r:*") as tf:
                            km = next((m for m in tf.getmembers() if m.name.endswith("/kernel")), None)
                            if km:
                                kdata = tf.extractfile(km).read()
                                idx = 0
                                while True:
                                    pos = kdata.find(b"\xd0\x0d\xfe\xed", idx)
                                    if pos < 0:
                                        break
                                    sz = int.from_bytes(kdata[pos + 4 : pos + 8], "big")
                                    if 4096 <= sz <= len(kdata) - pos:
                                        chunk = kdata[pos : pos + sz]
                                        if b"jdcloud,re-cs-06" in chunk and b"switch@10" in chunk and b"images" not in chunk[:512]:
                                            dtb_tmp = Path(td) / "recs06.dtb"
                                            dtb_tmp.write_bytes(chunk)
                                            dts_proc = subprocess.run(
                                                ["dtc", "-I", "dtb", "-O", "dts", str(dtb_tmp)],
                                                capture_output=True,
                                                text=True,
                                                check=False,
                                            )
                                            if dts_proc.returncode == 0:
                                                m_sw = re.search(r"switch@10\s*\{(.*?)\n\t\t\};\n\t\};", dts_proc.stdout, re.S)
                                                if not m_sw:
                                                    errors.append("Failed to locate switch@10 node in embedded DTB!")
                                                elif "nvmem-cells" in m_sw.group(1):
                                                    errors.append(
                                                        "Embedded DTB switch@10 ports still contain nvmem-cells (will trigger -EPROBE_DEFER on QWRT GPT without factory partition)!"
                                                    )
                                                else:
                                                    dtb_checked = True
                                                    rootfs_checks.append("`DTB switch@10 零 nvmem-cells 硬阻塞` ✅")
                                            break
                                    idx = pos + 4
                        if not dtb_checked and not any("switch@10" in e for e in errors):
                            errors.append("Could not verify embedded DTB switch@10 node in JDCloud BE6500 kernel FIT!")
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
            if is_modem:
                npu_bin_path = (
                    "/lib/firmware/airoha/an7583_npu_data.bin"
                    if dev.get("subtarget") == "an7583"
                    else "/lib/firmware/airoha/en7581_npu_data.bin"
                )
                npu_bin_label = (
                    "`an7583_npu` 硬件加速固件 ✅"
                    if dev.get("subtarget") == "an7583"
                    else "`en7581_npu` 硬件加速固件 ✅"
                )
                for pon_path, pon_label in [
                    ("/usr/share/luci/menu.d/luci-app-pon.json", "`luci-app-pon` 光猫管理菜单 ✅"),
                    ("/usr/share/luci/menu.d/luci-app-iptv.json", "`luci-app-iptv` IPTV 桥接菜单 ✅"),
                    ("/usr/sbin/airoha-pond", "`airoha-pond` OMCI/OAM 守护进程 ✅"),
                    ("/usr/sbin/ponctl", "`ponctl` 线路控制工具 ✅"),
                    (npu_bin_path, npu_bin_label),
                ]:
                    if pon_path not in sq_list:
                        errors.append(f"SquashFS missing required PON/NPU file {pon_path}!")
                    else:
                        rootfs_checks.append(pon_label)
            elif is_wireless_free:
                rootfs_checks.append("`纯有线无无线射频机型 (零冗余无线栈)` ✅")
            elif "MaoWrt-2.4G" not in wifi_script_txt or "MaoWrt-5G" not in wifi_script_txt:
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
    m_new = re.search(r'\{\s*"metadata_version".*?"new_supported_devices"\s*:\s*(\[[^\]]*\])', tail_txt, re.S)
    m_meta = re.search(r'\{\s*"metadata_version".*?"supported_devices"\s*:\s*(\[[^\]]*\])', tail_txt, re.S)
    if m_new:
        try:
            supported_devices = json.loads(m_new.group(1))
        except Exception:
            supported_devices = []
    elif m_meta:
        try:
            supported_devices = json.loads(m_meta.group(1))
        except Exception:
            supported_devices = []
    if len(supported_devices) != len(set(supported_devices)):
        errors.append(
            f"Duplicate entries found in metadata supported_devices: {supported_devices}!"
        )
    if any("Image version mismatch" in s or "force required" in s for s in supported_devices):
        errors.append(
            f"Legacy compat_version mismatch warning leaked into extracted supported_devices: {supported_devices}!"
        )
    strict_supported_map = {
        "oray-x1pro": ["oray,x1pro-v1-ubootmod"],
        "cmcc-a10": ["cmcc,a10-ubootmod"],
        "sl-3000-emmc": ["sl,3000-emmc"],
        "routerich-ax3000": ["routerich,ax3000-ubootmod"],
        "cudy-m3000": ["cudy,m3000-v1"],
        "ruijie-x60-new": ["ruijie,rg-x60-new-ubootmod"],
        "glinet-mt2500": ["glinet,gl-mt2500"],
        "glinet-mt2500-airoha": ["glinet,gl-mt2500-airoha"],
        "glinet-x3000": ["glinet,gl-x3000"],
        "glinet-xe3000": ["glinet,gl-xe3000"],
        "tplink-xtr8488": ["tplink,tl-xtr8488"],
        "tplink-7dr7230-v1": ["tplink,tl-7dr7230-v1"],
        "tplink-7dr7230-v2": ["tplink,tl-7dr7230-v2"],
        "tplink-7dr7250-v1": ["tplink,tl-7dr7250-v1"],
        "comfast-cf-wr632ax": ["comfast,cf-wr632ax-ubootmod"],
        "zyxel-ex5601-t0": ["zyxel,ex5601-t0-ubootmod"],
        "zyxel-ex5700": ["zyxel,ex5700-telenor"],
        "clt-r30b1-112m": ["creatlentem,clt-r30b1-112m"],
        "cudy-tr3600-v1": ["cudy,tr3600-v1"],
        "glinet-b3000": ["glinet,gl-b3000"],
        "redmi-ax5400": ["xiaomi,redmi-ax5400"],
        "cmcc-mr3000d-ci": ["cmcc,mr3000d-ci"],
        "linksys-mx4200-v1": ["linksys,mx4200v1"],
        "linksys-mx4200-v2": ["linksys,mx4200v2"],
        "linksys-mx5300": ["linksys,mx5300"],
        "xiaomi-ax1800": ["xiaomi,ax1800"],
        "x86-64-efi": [],
        "nanopi-r2s": ["friendlyarm,nanopi-r2s"],
        "nanopi-r4s": ["friendlyarm,nanopi-r4s"],
        "nanopi-r4se": ["friendlyarm,nanopi-r4se"],
        "nanopi-r5s": ["friendlyarm,nanopi-r5s"],
        "nanopi-r5c": ["friendlyarm,nanopi-r5c"],
        "nanopi-r6s": ["friendlyarm,nanopi-r6s"],
        "nanopi-r6c": ["friendlyarm,nanopi-r6c"],
        "fastrhino-r66s": ["lunzn,fastrhino-r66s"],
        "fastrhino-r68s": ["lunzn,fastrhino-r68s"],
    }
    if dev["slug"] in strict_supported_map and supported_devices != strict_supported_map[dev["slug"]]:
        errors.append(
            f"{dev['slug']} supported_devices must be strictly {strict_supported_map[dev['slug']]}, got {supported_devices}!"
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

    # 5c. On x86-64-efi combined-efi.img.gz, verify BOTH Primary AND Backup GPT headers, entry arrays & CRC32
    if dev["slug"] == "x86-64-efi" and fw_file.name.endswith(".img.gz"):
        import gzip
        import struct
        import zlib

        raw_gpt_img = gzip.decompress(fw_file.read_bytes())
        if len(raw_gpt_img) % 512 != 0:
            errors.append(f"x86-64-efi raw disk size ({len(raw_gpt_img)}) is not 512-byte sector aligned!")
        else:
            tot_sec = len(raw_gpt_img) // 512
            prim_ent = raw_gpt_img[1024:17408]
            back_ent = raw_gpt_img[-33 * 512 : -512]
            if prim_ent != back_ent:
                errors.append("x86-64-efi Backup GPT partition array at LBA (sectors-33..sectors-2) is missing or mismatches Primary GPT!")
            else:
                gpt_ok = True
                for here_lba, alt_lba, arr_lba, tag_lbl in [
                    (1, tot_sec - 1, 2, "Primary"),
                    (tot_sec - 1, 1, tot_sec - 33, "Backup"),
                ]:
                    ghdr = bytearray(raw_gpt_img[here_lba * 512 : here_lba * 512 + 92])
                    exp_hcrc = struct.unpack_from("<I", ghdr, 16)[0]
                    ghdr[16:20] = b"\x00\x00\x00\x00"
                    if (
                        ghdr[:8] != b"EFI PART"
                        or struct.unpack_from("<QQ", ghdr, 24) != (here_lba, alt_lba)
                        or struct.unpack_from("<Q", ghdr, 72)[0] != arr_lba
                        or struct.unpack_from("<I", ghdr, 88)[0] != (zlib.crc32(prim_ent) & 0xFFFFFFFF)
                        or (zlib.crc32(ghdr) & 0xFFFFFFFF) != exp_hcrc
                    ):
                        errors.append(f"x86-64-efi {tag_lbl} GPT header/CRC invalid at LBA {here_lba}!")
                        gpt_ok = False
                if gpt_ok:
                    rootfs_checks.append("`主/备 GPT 表头与分区数组 CRC32 完整` ✅")

    # UBI / eMMC / Disk usable capacity estimation
    part_total_mib = float(dev["ubi_size_mib"])
    if is_disk_target:
        part_usable_mib = part_total_mib * 0.98
        occupied_in_ubi_mib = rootfs_mib if rootfs_mib > 0 else fw_mib
        part_label = "磁盘 RootFS 分区默认容量"
        part_desc = "SquashFS + F2FS 自动挂载剩余空间（默认 512 MiB 分区，支持按需扩容）"
    elif is_emmc:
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
        part_desc = (
            "Kernel + RootFS + Overlay 共用 UBI"
            if dev.get("kernel_in_ubi", True)
            else f"独立 {dev.get('kernel_max_mib', 6.0):g}M Kernel + {part_total_mib:g}M RootFS/Overlay UBI"
        )

    est_overlay_mib = part_usable_mib - occupied_in_ubi_mib
    min_overlay_mib = float(dev.get("min_overlay_mib", args.min_overlay_mib))
    if est_overlay_mib < min_overlay_mib:
        errors.append(
            f"Estimated free overlay ({est_overlay_mib:.1f} MiB) is below {min_overlay_mib:.1f} MiB redline!"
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
    if factory_bin_file:
        report_lines.extend([
            f"| **首刷 BIN 工厂包** | `{factory_bin_file.name}` | U-Boot Web 首刷工厂固件 |",
            f"| **BIN 工厂包体积 / SHA256** | **`{factory_bin_mib:.2f} MiB`** (`{factory_bin_bytes:,}` bytes) | `{factory_bin_sha256}` |",
        ])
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
    if dev["source_group"] == "vikingyfy-airoha-pon":
        highlight_pkgs.extend([
            ("达发 NPU 硬件加速固件", "airoha-an7583-npu-firmware" if dev.get("subtarget") == "an7583" else "airoha-en7581-npu-firmware"),
            ("开源 10G xPON 内核驱动", "kmod-airoha-xpon"),
            ("OMCI/OAM 协议守护进程", "airoha-pond"),
            ("LuCI 光猫注册与身份管理", "luci-app-pon"),
            ("LuCI IPTV 桥接管理", "luci-app-iptv"),
            ("二层桥接硬件卸载", "bridger"),
            ("SONiC FullCone NAT1", "fullconenat-sonic"),
        ])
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

    is_no_wifi_manifest = dev.get("device_type") == "modem" or dev["source_group"] == "vikingyfy-airoha-pon" or str(dev.get("wifi", "")).startswith("无 Wi-Fi")
    manifest_entry = {
        "slug": dev["slug"],
        "device_type": dev.get("device_type", "router"),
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
            "factory_bin_filename": factory_bin_file.name,
            "factory_bin_size_bytes": factory_bin_bytes,
            "factory_bin_sha256": factory_bin_sha256,
        } if factory_bin_file else {}),
        **({
            "factory_ubi_filename": factory_ubi_file.name,
            "factory_ubi_size_bytes": factory_ubi_bytes,
            "factory_ubi_sha256": factory_ubi_sha256,
        } if factory_ubi_file else {}),
        "usb_lite": dev["usb_lite"],
        "default_ssid_2g": "" if is_no_wifi_manifest else "MaoWrt-2.4G",
        "default_ssid_5g": "" if is_no_wifi_manifest else "MaoWrt-5G",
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
