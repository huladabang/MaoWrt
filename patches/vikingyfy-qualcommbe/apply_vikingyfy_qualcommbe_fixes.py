#!/usr/bin/env python3
"""
Idempotent platform fixups for VIKINGYFY/immortalwrt @ owrt Qualcomm Wi-Fi 7 routers
(vikingyfy-qualcommbe: qualcommbe/ipq53xx & qualcommbe/ipq95xx):
  1. Decouple JDCloud RE-CS-06 (BE6500 赵云) and RE-CS-08 Ethernet switch/SFP ports from
     hard-blocking kernel DT `nvmem-cells = <&lan_macaddr / &wan_macaddr>` on `partname = "factory"`.
     On QWRT / custom expanded 128G eMMC GPT layouts where `factory` (p25) was deleted/merged,
     `block-partition-factory` never registers an nvmem_device, causing `704-net-dsa-support-EPROBE_DEFER`
     to abort `dsa_port_setup(port@1)` with `-EPROBE_DEFER` forever and roll back all 4 QCA8386 2.5G ports.
  2. Resolve LAN/WAN(/SFP) MAC addresses safely in user space (`/etc/board.d/02_network` for clean installs
     AND `/etc/uci-defaults/13_fix-jdcloud-qca8386-mac` for config-preserving sysupgrades from v2026.12.22):
       Priority 1: `factory` GPT partition binary MACs (`0x0` LAN, `0x6` WAN) when `factory` exists;
       Priority 2: `0:APPSBLENV` U-Boot environment ASCII MACs (`ethaddr`, `wanaddr` / `eth1addr`);
       Priority 3: Live `c000000.wifi` (`0:ART` calibration BDF global OUI MAC - 2);
       Priority 4: Deterministic per-device hardware-unique MAC from `/sys/class/block/mmcblk0/device/cid`.
  3. Deduplicate `SUPPORTED_DEVICES` on `jdcloud_re-cs-06` / `jdcloud_re-cs-08`, align `glinet_gl-be6500`
     `BOARD_NAME`, auto-detect active UBI slot on dual-slot NAND boards, and harden `do_stage2`, `emmc.sh`,
     and `ipq53xx/base-files/lib/upgrade/platform.sh` with Fail-Closed dual-stage validation.
"""
import subprocess
import sys
from pathlib import Path


MAC_RESOLVER_SH = r'''maowrt_is_valid_unicast_mac() {
	local mac="$1"
	case "$mac" in
	[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]) ;;
	*) return 1 ;;
	esac
	[ "$mac" != "00:00:00:00:00:00" ] || return 1
	local b0="${mac%%:*}"
	[ $(( (0x$b0) & 1 )) -eq 0 ]
}

maowrt_is_global_unicast_mac() {
	local mac="$1"
	maowrt_is_valid_unicast_mac "$mac" || return 1
	local b0="${mac%%:*}"
	[ $(( (0x$b0) & 3 )) -eq 0 ]
}

maowrt_mac_offset() {
	local mac="$1"
	local delta="$2"
	local oui="${mac%:*:*:*}"
	local nic="${mac#*:*:*:}"
	local b3="${nic%%:*}"
	local rem="${nic#*:}"
	local b4="${rem%%:*}"
	local b5="${rem#*:}"
	local val=$(( (0x${b3}${b4}${b5} + delta) & 0xffffff ))
	local hex
	hex="$(printf "%06x" "$val")"
	printf "%s:%.2s:%.2s:%.2s\n" "$oui" "$hex" "${hex#??}" "${hex#????}"
}

maowrt_jdcloud_get_macs() {
	local lan_mac="" wan_mac="" sfp_mac="" cand="" k phy_f

	# 1. Stock / standard OpenWrt GPT 'factory' partition (offset 0 = LAN, offset 6 = WAN)
	if [ -n "$(find_mmc_part "factory" 2>/dev/null)" ]; then
		cand="$(mmc_get_mac_binary "factory" 0 2>/dev/null | tr 'A-F' 'a-f')"
		maowrt_is_valid_unicast_mac "$cand" && lan_mac="$cand"
		cand="$(mmc_get_mac_binary "factory" 6 2>/dev/null | tr 'A-F' 'a-f')"
		maowrt_is_valid_unicast_mac "$cand" && wan_mac="$cand"
	fi

	# 2. Qualcomm U-Boot env '0:APPSBLENV' (preserved on both stock & QWRT GPT layouts)
	if [ -z "$lan_mac" ] && [ -n "$(find_mmc_part "0:APPSBLENV" 2>/dev/null)" ]; then
		for k in ethaddr lanmac mac; do
			cand="$(mmc_get_mac_ascii "0:APPSBLENV" "$k" 2>/dev/null | tr 'A-F' 'a-f')"
			if maowrt_is_valid_unicast_mac "$cand"; then
				lan_mac="$cand"
				break
			fi
		done
		for k in wanaddr wanmac eth1addr; do
			cand="$(mmc_get_mac_ascii "0:APPSBLENV" "$k" 2>/dev/null | tr 'A-F' 'a-f')"
			if maowrt_is_valid_unicast_mac "$cand"; then
				wan_mac="$cand"
				break
			fi
		done
	fi

	# 3. Live IPQ5332 AHB Wi-Fi MAC parsed by ath12k from 0:ART calibration BDF (wifi0 = lan_mac + 2)
	if [ -z "$lan_mac" ]; then
		for phy_f in /sys/devices/platform/soc@0/c000000.wifi/ieee80211/phy*/macaddress; do
			[ -r "$phy_f" ] || continue
			cand="$(cat "$phy_f" 2>/dev/null | tr 'A-F' 'a-f')"
			if maowrt_is_global_unicast_mac "$cand"; then
				lan_mac="$(maowrt_mac_offset "$cand" -2)"
				break
			fi
		done
	fi

	# 4. Deterministic hardware-unique fallback from eMMC 128-bit CID serial
	if ! maowrt_is_valid_unicast_mac "$lan_mac"; then
		if [ -r /sys/class/block/mmcblk0/device/cid ]; then
			cand="$(macaddr_generate_from_mmc_cid mmcblk0 2>/dev/null | tr 'A-F' 'a-f')"
			maowrt_is_valid_unicast_mac "$cand" && lan_mac="$cand"
		fi
	fi

	maowrt_is_valid_unicast_mac "$lan_mac" || return 1
	if ! maowrt_is_valid_unicast_mac "$wan_mac" || [ "$wan_mac" = "$lan_mac" ]; then
		wan_mac="$(maowrt_mac_offset "$lan_mac" 1)"
	fi
	sfp_mac="$(maowrt_mac_offset "$lan_mac" 2)"
	if [ "$sfp_mac" = "$wan_mac" ]; then
		sfp_mac="$(maowrt_mac_offset "$lan_mac" 3)"
	fi
	echo "$lan_mac $wan_mac $sfp_mac"
	return 0
}
'''


UCI_DEFAULTS_JDCLOUD_MAC_SH = (
    "#!/bin/sh\n"
    "# Backfill distinct LAN/WAN MACs on JDCloud IPQ53xx QCA8386 boards across both\n"
    "# clean installs and config-preserving upgrades (compatible with QWRT & stock GPT).\n\n"
    ". /lib/functions.sh\n"
    ". /lib/functions/system.sh\n\n"
    'board="$(board_name)"\n'
    'case "$board" in\n'
    "jdcloud,re-cs-06|jdcloud,re-cs-08) ;;\n"
    "*) exit 0 ;;\n"
    "esac\n\n"
    "[ -s /etc/config/network ] || exit 0\n\n"
    + MAC_RESOLVER_SH
    + r'''
macs="$(maowrt_jdcloud_get_macs)" || exit 0
set -- $macs
lan_mac="$1"
wan_mac="$2"
sfp_mac="$3"

changed=0
ensure_device_mac() {
	local devname="$1"
	local target_mac="$2"
	[ -n "$devname" ] && [ -n "$target_mac" ] || return 0
	local idx=0 found=0 cur_name cur_mac sec
	while uci -q get "network.@device[$idx]" >/dev/null 2>&1; do
		cur_name="$(uci -q get "network.@device[$idx].name" 2>/dev/null)"
		if [ "$cur_name" = "$devname" ]; then
			found=1
			cur_mac="$(uci -q get "network.@device[$idx].macaddr" 2>/dev/null | tr 'A-F' 'a-f')"
			if ! maowrt_is_valid_unicast_mac "$cur_mac"; then
				uci -q set "network.@device[$idx].macaddr=$target_mac"
				changed=1
			fi
			break
		fi
		idx=$((idx + 1))
	done
	if [ "$found" = "0" ]; then
		sec="$(uci -q add network device)"
		if [ -n "$sec" ]; then
			uci -q set "network.${sec}.name=$devname"
			uci -q set "network.${sec}.macaddr=$target_mac"
			changed=1
		fi
	fi
}

for p in br-lan lan1 lan2 lan3; do
	ensure_device_mac "$p" "$lan_mac"
done
ensure_device_mac "wan" "$wan_mac"
if [ "$board" = "jdcloud,re-cs-08" ]; then
	ensure_device_mac "sfp" "$sfp_mac"
fi

[ "$changed" = "1" ] && uci -q commit network
exit 0
'''
)


HARDENED_EMMC_SH = r'''# Copyright (C) 2021 OpenWrt.org
# MAOWRT_HARDENED_EMMC_WRITERS

. /lib/functions.sh

emmc_upgrade_tar() {
	local tar_file="$1"
	[ -f "$tar_file" ] || return 1
	if [ -n "$CI_KERNPART" ] && [ -z "$EMMC_KERN_DEV" ]; then
		export EMMC_KERN_DEV="$(find_mmc_part "$CI_KERNPART" "$CI_ROOTDEV")"
	fi
	if [ -n "$CI_ROOTPART" ] && [ -z "$EMMC_ROOT_DEV" ]; then
		export EMMC_ROOT_DEV="$(find_mmc_part "$CI_ROOTPART" "$CI_ROOTDEV")"
	fi
	if [ -n "$CI_DATAPART" ] && [ -z "$EMMC_DATA_DEV" ]; then
		export EMMC_DATA_DEV="$(find_mmc_part "$CI_DATAPART" "$CI_ROOTDEV")"
	fi
	if [ -n "$CI_DTBPART" ] && [ -z "$EMMC_DTB_DEV" ]; then
		export EMMC_DTB_DEV="$(find_mmc_part "$CI_DTBPART" "$CI_ROOTDEV")"
	fi
	[ -z "$CI_KERNPART" ] || [ -b "$EMMC_KERN_DEV" ] || {
		echo "Missing eMMC kernel block device for partition '${CI_KERNPART}'."
		return 1
	}
	[ -z "$CI_ROOTPART" ] || [ -b "$EMMC_ROOT_DEV" ] || {
		echo "Missing eMMC rootfs block device for partition '${CI_ROOTPART}'."
		return 1
	}

	local has_kernel=""
	local has_rootfs=""
	local has_dtb=""
	local gz=""
	local board_dir
	[ "$(identify_magic_long $(get_magic_long "$tar_file" cat))" = "gzip" ] && gz="z"
	board_dir=$(tar t${gz}f "$tar_file" 2>/dev/null | grep -m 1 '^sysupgrade-.*/$')
	board_dir=${board_dir%/}
	[ -n "$board_dir" ] || return 1

	tar t${gz}f "$tar_file" "${board_dir}/kernel" >/dev/null 2>&1 && has_kernel=1
	tar t${gz}f "$tar_file" "${board_dir}/root" >/dev/null 2>&1 && has_rootfs=1
	tar t${gz}f "$tar_file" "${board_dir}/dtb" >/dev/null 2>&1 && has_dtb=1
	[ -z "$CI_KERNPART" ] || [ "$has_kernel" = "1" ] || return 1
	[ -z "$CI_ROOTPART" ] || [ "$has_rootfs" = "1" ] || return 1

	if [ "$has_rootfs" = "1" ] && [ -n "$EMMC_ROOT_DEV" ]; then
		local root_bytes exp_root_blks rec_expr
		root_bytes=$(tar x${gz}f "$tar_file" "${board_dir}/root" -O 2>/dev/null | wc -c)
		set -- $root_bytes; root_bytes="${1:-0}"
		[ "$root_bytes" -gt 0 ] || return 1
		exp_root_blks=$(( (root_bytes + 511) / 512 ))

		# Invalidate kernel image while rootfs is being written
		if [ "$has_kernel" = "1" ] && [ -n "$EMMC_KERN_DEV" ]; then
			dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 count=8 || return 1
			sync
		fi

		rec_expr=$(tar x${gz}f "$tar_file" "${board_dir}/root" -O | dd of="$EMMC_ROOT_DEV" bs=512 2>&1 | grep "records out" | cut -d' ' -f1)
		[ -n "$rec_expr" ] || return 1
		export EMMC_ROOTFS_BLOCKS=$(( $rec_expr ))
		[ "$EMMC_ROOTFS_BLOCKS" -eq "$exp_root_blks" ] || {
			echo "Short write on ${EMMC_ROOT_DEV}: wrote ${EMMC_ROOTFS_BLOCKS} blocks, expected ${exp_root_blks}."
			return 1
		}
		# Account for 64KiB ROOTDEV_OVERLAY_ALIGN in libfstools
		EMMC_ROOTFS_BLOCKS=$(((EMMC_ROOTFS_BLOCKS + 127) & ~127))
		sync
	fi

	if [ "$has_dtb" = "1" ] && [ -n "$EMMC_DTB_DEV" ]; then
		local dtb_bytes exp_dtb_blks dtb_expr
		dtb_bytes=$(tar x${gz}f "$tar_file" "${board_dir}/dtb" -O 2>/dev/null | wc -c)
		set -- $dtb_bytes; dtb_bytes="${1:-0}"
		[ "$dtb_bytes" -gt 0 ] || return 1
		exp_dtb_blks=$(( (dtb_bytes + 511) / 512 ))
		dtb_expr=$(tar x${gz}f "$tar_file" "${board_dir}/dtb" -O | dd of="$EMMC_DTB_DEV" bs=512 2>&1 | grep "records out" | cut -d' ' -f1)
		[ -n "$dtb_expr" ] || return 1
		export EMMC_DTB_BLOCKS=$(( $dtb_expr ))
		[ "$EMMC_DTB_BLOCKS" -eq "$exp_dtb_blks" ] || return 1
		sync
	fi

	if [ "$has_kernel" = "1" ] && [ -n "$EMMC_KERN_DEV" ]; then
		local kern_bytes exp_kern_blks kern_expr
		kern_bytes=$(tar x${gz}f "$tar_file" "${board_dir}/kernel" -O 2>/dev/null | wc -c)
		set -- $kern_bytes; kern_bytes="${1:-0}"
		[ "$kern_bytes" -gt 0 ] || return 1
		exp_kern_blks=$(( (kern_bytes + 511) / 512 ))
		kern_expr=$(tar x${gz}f "$tar_file" "${board_dir}/kernel" -O | dd of="$EMMC_KERN_DEV" bs=512 2>&1 | grep "records out" | cut -d' ' -f1)
		[ -n "$kern_expr" ] || return 1
		export EMMC_KERNEL_BLOCKS=$(( $kern_expr ))
		[ "$EMMC_KERNEL_BLOCKS" -eq "$exp_kern_blks" ] || {
			echo "Short write on ${EMMC_KERN_DEV}: wrote ${EMMC_KERNEL_BLOCKS} blocks, expected ${exp_kern_blks}."
			return 1
		}
		sync
	fi

	if [ -z "$UPGRADE_BACKUP" ]; then
		if [ -n "$EMMC_DATA_DEV" ]; then
			dd if=/dev/zero of="$EMMC_DATA_DEV" bs=512 count=8 || return 1
		elif [ -n "$EMMC_ROOTFS_BLOCKS" ]; then
			dd if=/dev/zero of="$EMMC_ROOT_DEV" bs=512 seek=$EMMC_ROOTFS_BLOCKS count=8 || return 1
		elif [ -n "$EMMC_KERNEL_BLOCKS" ]; then
			dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS count=8 || return 1
		fi
		sync
	fi
	return 0
}

emmc_upgrade_fit() {
	local fit_file="$1"
	[ -n "$CI_KERNPART" ] && [ -z "$EMMC_KERN_DEV" ] && export EMMC_KERN_DEV="$(find_mmc_part "$CI_KERNPART" "$CI_ROOTDEV")"
	[ -b "$EMMC_KERN_DEV" ] || return 1

	local kern_expr
	kern_expr=$(get_image "$fit_file" | fwtool -i /dev/null -T - | dd of="$EMMC_KERN_DEV" bs=512 2>&1 | grep "records out" | cut -d' ' -f1)
	[ -n "$kern_expr" ] || return 1
	export EMMC_KERNEL_BLOCKS=$(( $kern_expr ))
	[ "$EMMC_KERNEL_BLOCKS" -gt 0 ] || return 1
	[ -z "$UPGRADE_BACKUP" ] && { dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS count=8 || return 1; }
	sync
	return 0
}

emmc_copy_config() {
	[ -f "$UPGRADE_BACKUP" ] || return 1
	if [ -n "$EMMC_DATA_DEV" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_DATA_DEV" bs=512 || return 1
	elif [ -n "$EMMC_ROOTFS_BLOCKS" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_ROOT_DEV" bs=512 seek=$EMMC_ROOTFS_BLOCKS || return 1
	elif [ -n "$EMMC_KERNEL_BLOCKS" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS || return 1
	else
		return 1
	fi
	sync
	return 0
}

emmc_do_upgrade() {
	local file_type=$(identify_magic_long "$(get_magic_long "$1")")

	case "$file_type" in
		"fit")  emmc_upgrade_fit "$1" ;;
		*)      emmc_upgrade_tar "$1" ;;
	esac
}
'''


IPQ53XX_EMMC_GUARD_SH = r'''maowrt_ipq53xx_is_uint() {
	case "$1" in
	""|*[!0-9]*) return 1 ;;
	*) return 0 ;;
	esac
}

maowrt_ipq53xx_find_unique_mmc_part() {
	# Echoes "<dev_path> <start_sec> <size_bytes>" iff uniquely 1 eMMC partition matches exact PARTNAME
	local target_name="$1"
	local cnt=0 hit_dev="" hit_start="" hit_bytes="" uev pdir pname sz_sec st_sec
	for uev in /sys/block/mmcblk*/mmcblk*p*/uevent; do
		[ -r "$uev" ] || continue
		pname="$(sed -n 's/^PARTNAME=//p' "$uev" 2>/dev/null | head -n 1)"
		if [ "$pname" = "$target_name" ]; then
			pdir="${uev%/uevent}"
			[ -r "$pdir/size" ] && [ -r "$pdir/start" ] || return 1
			sz_sec="$(cat "$pdir/size" 2>/dev/null)"
			st_sec="$(cat "$pdir/start" 2>/dev/null)"
			maowrt_ipq53xx_is_uint "$sz_sec" && maowrt_ipq53xx_is_uint "$st_sec" || return 1
			cnt=$((cnt + 1))
			hit_dev="/dev/${pdir##*/}"
			hit_start="$st_sec"
			hit_bytes=$((sz_sec * 512))
		fi
	done
	[ "$cnt" = "1" ] && [ -b "$hit_dev" ] || return 1
	echo "$hit_dev $hit_start $hit_bytes"
	return 0
}

maowrt_ipq53xx_validate_jdcloud_emmc() {
	local file="$1"
	local exp_dir="$2"
	[ -f "$file" ] || return 1

	local gz=""
	[ "$(identify_magic_long "$(get_magic_long "$file" cat)")" = "gzip" ] && gz="z"
	local entries m
	entries="$(tar t${gz}f "$file" 2>/dev/null || true)"
	for m in CONTROL kernel root; do
		echo "$entries" | grep -qx "${exp_dir}/${m}" || {
			echo "Sysupgrade archive missing ${exp_dir}/${m}."
			return 1
		}
	done

	local kern_len root_len
	kern_len="$(tar x${gz}f "$file" "${exp_dir}/kernel" -O 2>/dev/null | wc -c)"
	set -- $kern_len; kern_len="${1:-0}"
	root_len="$(tar x${gz}f "$file" "${exp_dir}/root" -O 2>/dev/null | wc -c)"
	set -- $root_len; root_len="${1:-0}"
	maowrt_ipq53xx_is_uint "$kern_len" && [ "$kern_len" -ge 1048576 ] || {
		echo "Invalid kernel payload size (${kern_len}) in ${exp_dir}."
		return 1
	}
	maowrt_ipq53xx_is_uint "$root_len" && [ "$root_len" -ge 4194304 ] || {
		echo "Invalid rootfs payload size (${root_len}) in ${exp_dir}."
		return 1
	}

	# Require unique 0:HLOS, rootfs, and 0:ART (on RE-CS-06) without requiring 'factory' (compatible with both stock & QWRT GPT)
	local hlos_info root_info hlos_st hlos_sz root_st root_sz
	hlos_info="$(maowrt_ipq53xx_find_unique_mmc_part "0:HLOS")" || {
		echo "Missing unique '0:HLOS' eMMC GPT partition."
		return 1
	}
	set -- $hlos_info; hlos_st="$2"; hlos_sz="$3"
	root_info="$(maowrt_ipq53xx_find_unique_mmc_part "rootfs")" || {
		echo "Missing unique 'rootfs' eMMC GPT partition."
		return 1
	}
	set -- $root_info; root_st="$2"; root_sz="$3"

	[ "$hlos_st" != "$root_st" ] || return 1
	[ "$hlos_sz" -ge "$kern_len" ] || {
		echo "Kernel (${kern_len} B) exceeds '0:HLOS' partition capacity (${hlos_sz} B)."
		return 1
	}
	# Require at least rootfs payload + 64 KiB alignment + 16 MiB overlay headroom
	[ "$root_sz" -ge $((root_len + 65536 + 16777216)) ] || {
		echo "RootFS + overlay exceeds 'rootfs' partition capacity (${root_sz} B)."
		return 1
	}

	if [ "$exp_dir" = "sysupgrade-jdcloud_re-cs-06" ]; then
		local art_info
		art_info="$(maowrt_ipq53xx_find_unique_mmc_part "0:ART")" || {
			echo "Missing unique '0:ART' wireless calibration GPT partition on jdcloud,re-cs-06."
			return 1
		}
		set -- $art_info
		# 12-ath12k-caldata extracts QCN9274 up to 0x58800 + 0x2d000 = 546,816 bytes
		[ "$3" -ge 546816 ] || {
			echo "'0:ART' partition (${3} B) smaller than required 546816 B calibration data."
			return 1
		}
	fi
	return 0
}
'''


def must_replace(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"Expected anchor not found for {label}")
    return text.replace(old, new, 1)


def patch_recs06_dts(dts_path: Path) -> None:
    if not dts_path.is_file():
        raise RuntimeError(f"Missing {dts_path}")
    txt = dts_path.read_text(encoding="utf-8")
    if "nvmem-cells = <&wan_macaddr 0>;" not in txt and Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(dts_path)], check=True)
        txt = dts_path.read_text(encoding="utf-8")

    old_ports = (
        "&qca8386_port1 {\n"
        "\tlabel = \"lan1\";\n"
        "\tnvmem-cells = <&lan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};\n\n"
        "&qca8386_port2 {\n"
        "\tlabel = \"lan2\";\n"
        "\tnvmem-cells = <&lan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};\n\n"
        "&qca8386_port3 {\n"
        "\tlabel = \"lan3\";\n"
        "\tnvmem-cells = <&lan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};\n\n"
        "/* PHY4 is on switch port 4. The OEM routes it via PCS0 to PPE port 2. */\n"
        "&qca8386_port4 {\n"
        "\tlabel = \"wan\";\n"
        "\tnvmem-cells = <&wan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};"
    )
    new_ports = (
        "/* Wired port MACs are assigned in user space (02_network + 13_fix-jdcloud-qca8386-mac)\n"
        " * so missing GPT 'factory' partitions on QWRT/expanded layouts never trigger DSA -EPROBE_DEFER.\n"
        " */\n"
        "&qca8386_port1 {\n"
        "\tlabel = \"lan1\";\n"
        "};\n\n"
        "&qca8386_port2 {\n"
        "\tlabel = \"lan2\";\n"
        "};\n\n"
        "&qca8386_port3 {\n"
        "\tlabel = \"lan3\";\n"
        "};\n\n"
        "/* PHY4 is on switch port 4. The OEM routes it via PCS0 to PPE port 2. */\n"
        "&qca8386_port4 {\n"
        "\tlabel = \"wan\";\n"
        "};"
    )
    txt = must_replace(txt, old_ports, new_ports, "ipq5322-re-cs-06.dts qca8386_port1..4 nvmem-cells removal")
    dts_path.write_text(txt, encoding="utf-8")


def patch_recs08_dts(dts_path: Path) -> None:
    if not dts_path.is_file():
        return
    txt = dts_path.read_text(encoding="utf-8")
    if "nvmem-cells = <&wan_macaddr 0>;" not in txt and Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(dts_path)], check=True)
        txt = dts_path.read_text(encoding="utf-8")

    old_ports = (
        "&qca8386_port1 {\n"
        "\tlabel = \"wan\";\n"
        "\tnvmem-cells = <&wan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};\n\n"
        "&qca8386_port2 {\n"
        "\tlabel = \"lan1\";\n"
        "\tnvmem-cells = <&lan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};\n\n"
        "&qca8386_port3 {\n"
        "\tlabel = \"lan2\";\n"
        "\tnvmem-cells = <&lan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};\n\n"
        "&qca8386_port4 {\n"
        "\tlabel = \"lan3\";\n"
        "\tnvmem-cells = <&lan_macaddr 0>;\n"
        "\tnvmem-cell-names = \"mac-address\";\n"
        "};"
    )
    new_ports = (
        "&qca8386_port1 {\n"
        "\tlabel = \"wan\";\n"
        "};\n\n"
        "&qca8386_port2 {\n"
        "\tlabel = \"lan1\";\n"
        "};\n\n"
        "&qca8386_port3 {\n"
        "\tlabel = \"lan2\";\n"
        "};\n\n"
        "&qca8386_port4 {\n"
        "\tlabel = \"lan3\";\n"
        "};"
    )
    txt = must_replace(txt, old_ports, new_ports, "ipq5322-re-cs-08.dts qca8386_port1..4 nvmem-cells removal")
    txt = must_replace(
        txt,
        "\t\t\tlabel = \"sfp\";\n\t\t\tnvmem-cells = <&lan_macaddr 1>;\n\t\t\tnvmem-cell-names = \"mac-address\";\n",
        "\t\t\tlabel = \"sfp\";\n",
        "ipq5322-re-cs-08.dts ppe_sfp nvmem-cells removal",
    )
    dts_path.write_text(txt, encoding="utf-8")


def patch_02_network(net_path: Path) -> None:
    if not net_path.is_file():
        raise RuntimeError(f"Missing {net_path}")
    txt = net_path.read_text(encoding="utf-8")
    if "maowrt_jdcloud_get_macs()" in txt and Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(net_path)], check=True)
        txt = net_path.read_text(encoding="utf-8")

    setup_macs_fn = (
        MAC_RESOLVER_SH
        + "\nipq53xx_setup_macs()\n{\n"
        "\tlocal board=\"$1\"\n"
        "\tlocal macs lan_mac wan_mac\n\n"
        "\tcase \"$board\" in\n"
        "\tjdcloud,re-cs-06|\\\n"
        "\tjdcloud,re-cs-08)\n"
        "\t\tif macs=\"$(maowrt_jdcloud_get_macs)\"; then\n"
        "\t\t\tset -- $macs\n"
        "\t\t\tlan_mac=\"$1\"\n"
        "\t\t\twan_mac=\"$2\"\n"
        "\t\t\tucidef_set_interface_macaddr \"lan\" \"$lan_mac\"\n"
        "\t\t\tucidef_set_interface_macaddr \"wan\" \"$wan_mac\"\n"
        "\t\t\tucidef_set_label_macaddr \"$lan_mac\"\n"
        "\t\tfi\n"
        "\t\t;;\n"
        "\tesac\n"
        "}\n"
    )
    txt = must_replace(
        txt,
        ". /lib/functions/uci-defaults.sh\n. /lib/functions/system.sh\n",
        ". /lib/functions/uci-defaults.sh\n. /lib/functions/system.sh\n\n" + setup_macs_fn,
        "02_network helper injection",
    )
    txt = must_replace(
        txt,
        "ipq53xx_setup_interfaces $board\nipq53xx_setup_wlan $board\n",
        "ipq53xx_setup_interfaces $board\nipq53xx_setup_macs $board\nipq53xx_setup_wlan $board\n",
        "02_network call ipq53xx_setup_macs",
    )
    net_path.write_text(txt, encoding="utf-8")


def write_uci_defaults_mac_fix() -> None:
    ud_dir = Path("target/linux/qualcommbe/ipq53xx/base-files/etc/uci-defaults")
    ud_dir.mkdir(parents=True, exist_ok=True)
    ud_file = ud_dir / "13_fix-jdcloud-qca8386-mac"
    ud_file.write_text(UCI_DEFAULTS_JDCLOUD_MAC_SH, encoding="utf-8")
    ud_file.chmod(0o755)


def patch_ipq53xx_mk(mk_path: Path) -> None:
    if not mk_path.is_file():
        raise RuntimeError(f"Missing {mk_path}")
    txt = mk_path.read_text(encoding="utf-8")
    if Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(mk_path)], check=True)
        txt = mk_path.read_text(encoding="utf-8")

    # 1. Align GL-BE6500 BOARD_NAME with DTB compatible[0] ('gl.inet,gl-be6500')
    target_gl = "\tDEVICE_MODEL := GL-BE6500\n"
    if target_gl in txt and "BOARD_NAME := gl.inet_gl-be6500" not in txt:
        txt = txt.replace(target_gl, target_gl + "\tBOARD_NAME := gl.inet_gl-be6500\n", 1)

    # 2. Remove duplicate redundant SUPPORTED_DEVICES += jdcloud,re-cs-06 / 08 (already implied by Device/jdcloud_re-cs-06)
    txt = txt.replace("\tSUPPORTED_DEVICES += jdcloud,re-cs-06\n", "")
    txt = txt.replace("\tSUPPORTED_DEVICES += jdcloud,re-cs-08\n", "")
    mk_path.write_text(txt, encoding="utf-8")


def harden_do_stage2(do_stage2: Path) -> None:
    if not do_stage2.is_file():
        return
    dtxt = do_stage2.read_text(encoding="utf-8")
    if "upgrade_rc=" not in dtxt and Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(do_stage2)], check=True)
        dtxt = do_stage2.read_text(encoding="utf-8")
    if "upgrade_rc=" not in dtxt:
        dtxt = must_replace(
            dtxt,
            "if type 'platform_do_upgrade' >/dev/null 2>/dev/null; then\n"
            "\tplatform_do_upgrade \"$IMAGE\"\n"
            "else\n"
            "\tdefault_do_upgrade \"$IMAGE\"\n"
            "fi\n",
            "upgrade_rc=0\n"
            "if type 'platform_do_upgrade' >/dev/null 2>/dev/null; then\n"
            "\tplatform_do_upgrade \"$IMAGE\" || upgrade_rc=$?\n"
            "else\n"
            "\tdefault_do_upgrade \"$IMAGE\" || upgrade_rc=$?\n"
            "fi\n"
            "if [ \"$upgrade_rc\" -ne 0 ]; then\n"
            "\tv \"System upgrade failed (status=${upgrade_rc}); aborting without completion.\"\n"
            "\texit \"$upgrade_rc\"\n"
            "fi\n",
            "do_stage2 failure status gate",
        )
        do_stage2.write_text(dtxt, encoding="utf-8")


def harden_emmc_sh(emmc_sh: Path) -> None:
    if not emmc_sh.is_file():
        raise RuntimeError(f"Missing {emmc_sh}")
    etxt = emmc_sh.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_EMMC_WRITERS" not in etxt:
        emmc_sh.write_text(HARDENED_EMMC_SH, encoding="utf-8")


def patch_platform_sh() -> None:
    slot_detect = (
        "\t\tif [ -e /sys/class/ubi/ubi0/mtd_num ]; then\n"
        "\t\t\tactive_mtd=\"$(cat /sys/class/ubi/ubi0/mtd_num 2>/dev/null)\"\n"
        "\t\t\tactive_name=\"$(cat /sys/class/mtd/mtd${active_mtd}/name 2>/dev/null)\"\n"
        "\t\t\tcase \"$active_name\" in\n"
        "\t\t\t\trootfs|rootfs_1) CI_UBIPART=\"$active_name\" ;;\n"
        "\t\t\tesac\n"
        "\t\tfi\n"
    )

    p95 = Path("target/linux/qualcommbe/ipq95xx/base-files/lib/upgrade/platform.sh")
    if p95.is_file():
        if Path(".git").exists():
            subprocess.run(["git", "checkout", "--", str(p95)], check=True)
        t95 = p95.read_text(encoding="utf-8")
        old95 = "\txiaomi,be10000|\\\n\txiaomi,be10000-es)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;"
        if old95 in t95:
            t95 = t95.replace(
                old95,
                "\txiaomi,be10000|\\\n\txiaomi,be10000-es)\n" + slot_detect + "\t\tnand_do_upgrade \"$1\"\n\t\t;;",
                1,
            )
            p95.write_text(t95, encoding="utf-8")

    p53 = Path("target/linux/qualcommbe/ipq53xx/base-files/lib/upgrade/platform.sh")
    if not p53.is_file():
        raise RuntimeError(f"Missing {p53}")
    if Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(p53)], check=True)
    t53 = p53.read_text(encoding="utf-8")

    t53 = must_replace(
        t53,
        "RAMFS_COPY_BIN='fitblk fit_check_sign'\n",
        "RAMFS_COPY_BIN='fitblk fit_check_sign tr head'\n\n" + IPQ53XX_EMMC_GUARD_SH,
        "ipq53xx RAMFS_COPY_BIN & eMMC guard helpers",
    )
    t53 = must_replace(
        t53,
        "\tjdcloud,re-cs-06|\\\n\tjdcloud,re-cs-08)\n\t\tCI_KERNPART=\"0:HLOS\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;",
        "\tjdcloud,re-cs-06)\n"
        "\t\tmaowrt_ipq53xx_validate_jdcloud_emmc \"$1\" \"sysupgrade-jdcloud_re-cs-06\" || return 1\n"
        "\t\tCI_KERNPART=\"0:HLOS\"\n"
        "\t\tCI_ROOTPART=\"rootfs\"\n"
        "\t\temmc_do_upgrade \"$1\"\n"
        "\t\t;;\n"
        "\tjdcloud,re-cs-08)\n"
        "\t\tmaowrt_ipq53xx_validate_jdcloud_emmc \"$1\" \"sysupgrade-jdcloud_re-cs-08\" || return 1\n"
        "\t\tCI_KERNPART=\"0:HLOS\"\n"
        "\t\tCI_ROOTPART=\"rootfs\"\n"
        "\t\temmc_do_upgrade \"$1\"\n"
        "\t\t;;",
        "ipq53xx platform_do_upgrade jdcloud eMMC validation",
    )
    t53 = must_replace(
        t53,
        "\txiaomi,be6500|\\\n\txiaomi,be3600-pro-wired-*)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;",
        "\txiaomi,be6500|\\\n\txiaomi,be3600-pro-wired-*)\n" + slot_detect + "\t\tnand_do_upgrade \"$1\"\n\t\t;;",
        "ipq53xx platform_do_upgrade active UBI slot detect",
    )
    t53 = must_replace(
        t53,
        "\tgl.inet,gl-be6500|\\\n\tjdcloud,re-cs-06|\\\n\tjdcloud,re-cs-08|\\\n\txiaomi,be3600-pro-wired-*|\\\n\txiaomi,be6500)\n\t\treturn 0\n\t\t;;",
        "\tjdcloud,re-cs-06)\n"
        "\t\tmaowrt_ipq53xx_validate_jdcloud_emmc \"$1\" \"sysupgrade-jdcloud_re-cs-06\"\n"
        "\t\t;;\n"
        "\tjdcloud,re-cs-08)\n"
        "\t\tmaowrt_ipq53xx_validate_jdcloud_emmc \"$1\" \"sysupgrade-jdcloud_re-cs-08\"\n"
        "\t\t;;\n"
        "\tgl.inet,gl-be6500|\\\n\txiaomi,be3600-pro-wired-*|\\\n\txiaomi,be6500)\n\t\treturn 0\n\t\t;;",
        "ipq53xx platform_check_image jdcloud eMMC validation",
    )
    p53.write_text(t53, encoding="utf-8")


def main() -> int:
    patch_recs06_dts(Path("target/linux/qualcommbe/dts/ipq5322-re-cs-06.dts"))
    patch_recs08_dts(Path("target/linux/qualcommbe/dts/ipq5322-re-cs-08.dts"))
    patch_02_network(Path("target/linux/qualcommbe/ipq53xx/base-files/etc/board.d/02_network"))
    write_uci_defaults_mac_fix()
    patch_ipq53xx_mk(Path("target/linux/qualcommbe/image/ipq53xx.mk"))
    harden_do_stage2(Path("package/base-files/files/lib/upgrade/do_stage2"))
    harden_emmc_sh(Path("package/base-files/files/lib/upgrade/emmc.sh"))
    patch_platform_sh()
    print(
        "[QUALCOMMBE-FIXES] Decoupled JDCloud QCA8386 ports from 'factory' nvmem-cells -EPROBE_DEFER, "
        "added 4-tier user-space MAC fallback + config-preserving backfill, & hardened eMMC sysupgrade."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
