#!/usr/bin/env python3
"""
Idempotent platform fixups for VIKINGYFY/immortalwrt @ owrt MediaTek routers
(mediatek/mt7622 Redmi AX6S & mediatek/filogic SuperGateway S20P, GL-MT2500 / MT2500-Airoha,
GL-X3000 / XE3000, TP-Link TL-XTR8488, TL-7DR7230 v1/v2, TL-7DR7250 v1, COMFAST CF-WR632AX ubootmod,
Zyxel EX5601-T0 ubootmod, Zyxel EX5700 Telenor, CreatLentem CLT-R30B1 112M, and Cudy TR3600 v1):
  1. Harden package/base-files/files/lib/upgrade/{nand.sh,emmc.sh,do_stage2} and
     package/utils/fitblk/files/fit.sh so every low-level volume/partition write checks return
     status (|| return 1) and never reports false upgrade completion on short/failed writes.
  2. Inject Cudy TR3600 v1 (OpenWrt PR #24596 + hardware-verified LED/PWM0-fan/Wi-Fi-MAC fixes)
     with strict board_name isolation (["cudy,tr3600-v1"], vendor R126 stripped).
  3. Strip redundant e2fsprogs, unused factory.bin targets, and ambiguous cross-layout aliases
     (GL-MT2500 PHY variants, CLT-R30B1 64M vs 112M).
  4. Enforce Fail-Closed dual-stage layout, archive, calibration MTD/eMMC, NMBM/bmt-v2, FIT
     rootdisk, and active boot-root guards in BOTH platform_check_image() and platform_do_upgrade()
     across mt7622 and filogic.
"""
import subprocess
import sys
from pathlib import Path

PATCH_DIR = Path(__file__).resolve().parent


def must_replace(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"Expected anchor not found for {label}")
    return text.replace(old, new, 1)


def clean_device_block(text: str, dev_name: str, replacements: list[tuple[str, str]]) -> str:
    marker = f"define Device/{dev_name}\n"
    idx = text.find(marker)
    if idx == -1:
        return text
    end = text.find("\nendef", idx)
    if end == -1:
        return text
    blk = text[idx:end]
    for old, new in replacements:
        blk = blk.replace(old, new)
    return text[:idx] + blk + text[end:]


HARDENED_NAND_TAR_SH = r'''nand_upgrade_tar() {
	local tar_file="$1"
	local cmd="${2:-cat}"
	local jffs2_markers="${CI_JFFS2_CLEAN_MARKERS:-0}"

	# MAOWRT_HARDENED_NAND_WRITERS
	# WARNING: This fails if tar contains more than one 'sysupgrade-*' directory.
	local board_dir="$($cmd < "$tar_file" | tar tf - | grep -m 1 '^sysupgrade-.*/')"
	board_dir="${board_dir%%/*}"
	[ -n "$board_dir" ] || return 1

	local kernel_mtd kernel_length
	if [ "$CI_KERNPART" != "none" ]; then
		kernel_mtd="$(find_mtd_index "$CI_KERNPART")"
		kernel_length=$( ($cmd < "$tar_file" | tar xOf - "$board_dir/kernel" | wc -c) 2> /dev/null)
		set -- $kernel_length
		kernel_length="${1:-0}"
		[ "$kernel_length" = "0" ] && kernel_length=
		[ -n "$kernel_length" ] || return 1
	fi
	local rootfs_length=$( ($cmd < "$tar_file" | tar xOf - "$board_dir/root" | wc -c) 2> /dev/null)
	set -- $rootfs_length
	rootfs_length="${1:-0}"
	[ "$rootfs_length" = "0" ] && rootfs_length=
	[ -n "$rootfs_length" ] || return 1
	local rootfs_type
	if [ "$rootfs_length" ]; then
		rootfs_type="$(identify_tar "$tar_file" "$cmd" "$board_dir/root")"
		[ -n "$rootfs_type" ] || return 1
	fi

	# If CI_SKIP_KERNEL_MTD is set, ignore any potential kernel MTD partition that was found.
	# This is needed if there's an MTD partition with the same name as the kernel's UBI volume.
	[ "${CI_SKIP_KERNEL_MTD:-}" ] && kernel_mtd=

	local ubi_kernel_length
	if [ "$kernel_length" ]; then
		if [ "$kernel_mtd" ]; then
			# On some devices, the raw kernel and ubi partitions overlap.
			# These devices brick if the kernel partition is erased.
			# Hence only invalidate kernel for now.
			dd if=/dev/zero bs=4096 count=1 2> /dev/null | \
				mtd write - "$CI_KERNPART" || return 1
		else
			ubi_kernel_length="$kernel_length"
		fi
	fi

	local has_env=0
	nand_upgrade_prepare_ubi "$rootfs_length" "$rootfs_type" "$ubi_kernel_length" "$has_env" || return 1

	if [ "$rootfs_length" ]; then
		local ubidev="$( nand_find_ubi "${CI_ROOT_UBIPART:-$CI_UBIPART}" )"
		[ -n "$ubidev" ] || return 1
		local root_ubivol="$( nand_find_volume $ubidev "$CI_ROOTPART" )"
		[ -n "$root_ubivol" ] || return 1
		$cmd < "$tar_file" | tar xOf - "$board_dir/root" | \
			ubiupdatevol /dev/$root_ubivol -s "$rootfs_length" - || return 1
	fi
	if [ "$kernel_length" ]; then
		if [ "$kernel_mtd" ]; then
			if [ "$jffs2_markers" = 1 ]; then
				flash_erase -j "/dev/mtd${kernel_mtd}" 0 0 || return 1
				$cmd < "$tar_file" | tar xOf - "$board_dir/kernel" | \
					nandwrite "/dev/mtd${kernel_mtd}" - || return 1
			else
				$cmd < "$tar_file" | tar xOf - "$board_dir/kernel" | \
					mtd write - "$CI_KERNPART" || return 1
			fi
		else
			local ubidev="$( nand_find_ubi "${CI_KERN_UBIPART:-$CI_UBIPART}" )"
			[ -n "$ubidev" ] || return 1
			local kern_ubivol="$( nand_find_volume $ubidev "$CI_KERNPART" )"
			[ -n "$kern_ubivol" ] || return 1
			$cmd < "$tar_file" | tar xOf - "$board_dir/kernel" | \
				ubiupdatevol /dev/$kern_ubivol -s "$kernel_length" - || return 1
		fi
	fi

	return 0
}'''


HARDENED_EMMC_SH = r'''# Copyright (C) 2021 OpenWrt.org
# MAOWRT_HARDENED_EMMC_WRITERS

. /lib/functions.sh

emmc_upgrade_tar() {
	local tar_file="$1"
	[ "$CI_KERNPART" -a -z "$EMMC_KERN_DEV" ] && export EMMC_KERN_DEV="$(find_mmc_part $CI_KERNPART $CI_ROOTDEV)"
	[ "$CI_ROOTPART" -a -z "$EMMC_ROOT_DEV" ] && export EMMC_ROOT_DEV="$(find_mmc_part $CI_ROOTPART $CI_ROOTDEV)"
	[ "$CI_DATAPART" -a -z "$EMMC_DATA_DEV" ] && export EMMC_DATA_DEV="$(find_mmc_part $CI_DATAPART $CI_ROOTDEV)"
	[ "$CI_DTBPART" -a -z "$EMMC_DTB_DEV" ]   && export EMMC_DTB_DEV="$(find_mmc_part $CI_DTBPART $CI_ROOTDEV)"
	local has_kernel=0
	local has_rootfs=0
	local has_dtb=0
	local gz=""
	local board_dir
	[ "$(identify_magic_long $(get_magic_long "$tar_file" cat))" = "gzip" ] && \
		gz="z"
	board_dir=$(tar t${gz}f "$tar_file" 2>/dev/null | grep -m 1 '^sysupgrade-.*/')
	board_dir=${board_dir%%/*}
	[ -n "$board_dir" ] || return 1

	tar t${gz}f "$tar_file" "${board_dir}/kernel" 1>/dev/null 2>/dev/null && has_kernel=1
	tar t${gz}f "$tar_file" "${board_dir}/root" 1>/dev/null 2>/dev/null && has_rootfs=1
	tar t${gz}f "$tar_file" "${board_dir}/dtb" 1>/dev/null 2>/dev/null && has_dtb=1

	if [ -n "$CI_ROOTPART" ]; then
		[ "$has_rootfs" = 1 ] && [ -n "$EMMC_ROOT_DEV" ] || return 1
	fi
	if [ -n "$CI_KERNPART" ]; then
		[ "$has_kernel" = 1 ] && [ -n "$EMMC_KERN_DEV" ] || return 1
	fi
	if [ -n "$CI_DTBPART" ]; then
		[ "$has_dtb" = 1 ] && [ -n "$EMMC_DTB_DEV" ] || return 1
	fi

	if [ "$has_rootfs" = 1 ] && [ -n "$EMMC_ROOT_DEV" ]; then
		local root_bytes exp_root_blks dd_out rec_out
		root_bytes=$( (tar x${gz}f "$tar_file" "${board_dir}/root" -O | wc -c) 2>/dev/null )
		set -- $root_bytes
		root_bytes="${1:-0}"
		case "$root_bytes" in ""|0|*[!0-9]*) return 1 ;; esac
		exp_root_blks=$(( (root_bytes + 511) / 512 ))

		# Invalidate kernel image while rootfs is being written
		if [ "$has_kernel" = 1 ] && [ -n "$EMMC_KERN_DEV" ]; then
			dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 count=8 2>/dev/null || return 1
			sync
		fi

		dd_out="$( (tar x${gz}f "$tar_file" "${board_dir}/root" -O || echo "TAR_ERR" >&2) | dd of="$EMMC_ROOT_DEV" bs=512 2>&1 )" || return 1
		case "$dd_out" in *TAR_ERR*) return 1 ;; esac
		rec_out="$(printf '%s\n' "$dd_out" | sed -n 's/^\([0-9][0-9]*+[0-9][0-9]*\) records out.*/\1/p')"
		[ -n "$rec_out" ] || return 1
		export EMMC_ROOTFS_BLOCKS=$((rec_out))
		[ "$EMMC_ROOTFS_BLOCKS" -eq "$exp_root_blks" ] || return 1
		# Account for 64KiB ROOTDEV_OVERLAY_ALIGN in libfstools
		EMMC_ROOTFS_BLOCKS=$(((EMMC_ROOTFS_BLOCKS + 127) & ~127))
		sync
	fi

	if [ "$has_dtb" = 1 ] && [ -n "$EMMC_DTB_DEV" ]; then
		local dtb_bytes exp_dtb_blks dd_dtb rec_dtb
		dtb_bytes=$( (tar x${gz}f "$tar_file" "${board_dir}/dtb" -O | wc -c) 2>/dev/null )
		set -- $dtb_bytes
		dtb_bytes="${1:-0}"
		case "$dtb_bytes" in ""|0|*[!0-9]*) return 1 ;; esac
		exp_dtb_blks=$(( (dtb_bytes + 511) / 512 ))
		dd_dtb="$( (tar x${gz}f "$tar_file" "${board_dir}/dtb" -O || echo "TAR_ERR" >&2) | dd of="$EMMC_DTB_DEV" bs=512 2>&1 )" || return 1
		case "$dd_dtb" in *TAR_ERR*) return 1 ;; esac
		rec_dtb="$(printf '%s\n' "$dd_dtb" | sed -n 's/^\([0-9][0-9]*+[0-9][0-9]*\) records out.*/\1/p')"
		[ -n "$rec_dtb" ] || return 1
		export EMMC_DTB_BLOCKS=$((rec_dtb))
		[ "$EMMC_DTB_BLOCKS" -eq "$exp_dtb_blks" ] || return 1
		sync
	fi

	if [ "$has_kernel" = 1 ] && [ -n "$EMMC_KERN_DEV" ]; then
		local kern_bytes exp_kern_blks dd_kern rec_kern
		kern_bytes=$( (tar x${gz}f "$tar_file" "${board_dir}/kernel" -O | wc -c) 2>/dev/null )
		set -- $kern_bytes
		kern_bytes="${1:-0}"
		case "$kern_bytes" in ""|0|*[!0-9]*) return 1 ;; esac
		exp_kern_blks=$(( (kern_bytes + 511) / 512 ))
		dd_kern="$( (tar x${gz}f "$tar_file" "${board_dir}/kernel" -O || echo "TAR_ERR" >&2) | dd of="$EMMC_KERN_DEV" bs=512 2>&1 )" || return 1
		case "$dd_kern" in *TAR_ERR*) return 1 ;; esac
		rec_kern="$(printf '%s\n' "$dd_kern" | sed -n 's/^\([0-9][0-9]*+[0-9][0-9]*\) records out.*/\1/p')"
		[ -n "$rec_kern" ] || return 1
		export EMMC_KERNEL_BLOCKS=$((rec_kern))
		[ "$EMMC_KERNEL_BLOCKS" -eq "$exp_kern_blks" ] || return 1
		sync
	fi

	if [ -z "$UPGRADE_BACKUP" ]; then
		if [ "$EMMC_DATA_DEV" ]; then
			dd if=/dev/zero of="$EMMC_DATA_DEV" bs=512 count=8 2>/dev/null || return 1
		elif [ "$EMMC_ROOTFS_BLOCKS" ]; then
			dd if=/dev/zero of="$EMMC_ROOT_DEV" bs=512 seek=$EMMC_ROOTFS_BLOCKS count=8 2>/dev/null || return 1
		elif [ "$EMMC_KERNEL_BLOCKS" ]; then
			dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS count=8 2>/dev/null || return 1
		fi
		sync
	fi
	return 0
}

emmc_upgrade_fit() {
	local fit_file="$1"
	[ "$CI_KERNPART" -a -z "$EMMC_KERN_DEV" ] && export EMMC_KERN_DEV="$(find_mmc_part $CI_KERNPART $CI_ROOTDEV)"
	[ -n "$EMMC_KERN_DEV" ] || return 1

	local dd_fit rec_fit
	dd_fit="$( (get_image "$fit_file" | fwtool -i /dev/null -T - || echo "FIT_ERR" >&2) | dd of="$EMMC_KERN_DEV" bs=512 2>&1 )" || return 1
	case "$dd_fit" in *FIT_ERR*) return 1 ;; esac
	rec_fit="$(printf '%s\n' "$dd_fit" | sed -n 's/^\([0-9][0-9]*+[0-9][0-9]*\) records out.*/\1/p')"
	[ -n "$rec_fit" ] || return 1
	export EMMC_KERNEL_BLOCKS=$((rec_fit))
	[ "$EMMC_KERNEL_BLOCKS" -gt 0 ] || return 1
	if [ -z "$UPGRADE_BACKUP" ]; then
		dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS count=8 2>/dev/null || return 1
	fi
	sync
	return 0
}

emmc_copy_config() {
	if [ "$EMMC_DATA_DEV" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_DATA_DEV" bs=512 2>/dev/null || return 1
	elif [ "$EMMC_ROOTFS_BLOCKS" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_ROOT_DEV" bs=512 seek=$EMMC_ROOTFS_BLOCKS 2>/dev/null || return 1
	elif [ "$EMMC_KERNEL_BLOCKS" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS 2>/dev/null || return 1
	else
		return 1
	fi
	sync
	return 0
}

emmc_do_upgrade() {
	local file_type=$(identify_magic_long "$(get_magic_long "$1")")

	case "$file_type" in
		"fit")  emmc_upgrade_fit "$1" || return 1 ;;
		*)      emmc_upgrade_tar "$1" || return 1 ;;
	esac
}
'''


def harden_nand_sh(nand_sh: Path) -> None:
    if not nand_sh.is_file():
        return
    ntxt = nand_sh.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_NAND_WRITERS" not in ntxt and Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(nand_sh)], check=True)
        ntxt = nand_sh.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_NAND_WRITERS" in ntxt:
        return

    ntxt = must_replace(
        ntxt,
        '\t# kill volumes\n'
        '\t[ "$kern_ubivol" ] && ubirmvol /dev/$kern_ubidev -N "$CI_KERNPART" || :\n'
        '\t[ "$root_ubivol" ] && ubirmvol /dev/$root_ubidev -N "$CI_ROOTPART" || :\n'
        '\t[ "$data_ubivol" ] && ubirmvol /dev/$data_ubidev -N rootfs_data || :\n',
        '\t# kill volumes\n'
        '\t[ "$kern_ubivol" ] && { ubirmvol /dev/$kern_ubidev -N "$CI_KERNPART" || return 1; }\n'
        '\t[ "$root_ubivol" ] && { ubirmvol /dev/$root_ubidev -N "$CI_ROOTPART" || return 1; }\n'
        '\t[ "$data_ubivol" ] && { ubirmvol /dev/$data_ubidev -N rootfs_data || return 1; }\n',
        "nand_upgrade_prepare_ubi kill volumes check",
    )
    ntxt = must_replace(
        ntxt,
        '\tlocal mtdnum="$( find_mtd_index "$CI_UBIPART" )"\n'
        '\t$cmd < "$ubi_file" | ubiformat "/dev/mtd$mtdnum" -S "$ubi_length" -y -f - && ubiattach -m "$mtdnum"\n',
        '\tlocal mtdnum="$( find_mtd_index "$CI_UBIPART" )"\n'
        '\t[ -n "$mtdnum" ] || return 1\n'
        '\t$cmd < "$ubi_file" | ubiformat "/dev/mtd$mtdnum" -S "$ubi_length" -y -f - && ubiattach -m "$mtdnum" || return 1\n',
        "nand_upgrade_ubinized check",
    )
    ntxt = must_replace(
        ntxt,
        '\tlocal root_ubidev="$( nand_find_ubi "${CI_ROOT_UBIPART:-$CI_UBIPART}" )"\n'
        '\tlocal root_ubivol="$(nand_find_volume $root_ubidev "$CI_ROOTPART")"\n'
        '\t$cmd < "$ubifs_file" | ubiupdatevol /dev/$root_ubivol -s "$ubifs_length" -\n',
        '\tlocal root_ubidev="$( nand_find_ubi "${CI_ROOT_UBIPART:-$CI_UBIPART}" )"\n'
        '\t[ -n "$root_ubidev" ] || return 1\n'
        '\tlocal root_ubivol="$(nand_find_volume $root_ubidev "$CI_ROOTPART")"\n'
        '\t[ -n "$root_ubivol" ] || return 1\n'
        '\t$cmd < "$ubifs_file" | ubiupdatevol /dev/$root_ubivol -s "$ubifs_length" - || return 1\n',
        "nand_upgrade_ubifs check",
    )
    ntxt = must_replace(
        ntxt,
        '\tlocal fit_ubidev="$(nand_find_ubi "${CI_KERN_UBIPART:-$CI_UBIPART}")"\n'
        '\tlocal fit_ubivol="$(nand_find_volume $fit_ubidev "$CI_KERNPART")"\n'
        '\t$cmd < "$fit_file" | ubiupdatevol /dev/$fit_ubivol -s "$fit_length" -\n',
        '\tlocal fit_ubidev="$(nand_find_ubi "${CI_KERN_UBIPART:-$CI_UBIPART}")"\n'
        '\t[ -n "$fit_ubidev" ] || return 1\n'
        '\tlocal fit_ubivol="$(nand_find_volume $fit_ubidev "$CI_KERNPART")"\n'
        '\t[ -n "$fit_ubivol" ] || return 1\n'
        '\t$cmd < "$fit_file" | ubiupdatevol /dev/$fit_ubivol -s "$fit_length" - || return 1\n',
        "nand_upgrade_fit check",
    )

    old_tar_start = ntxt.find("nand_upgrade_tar() {\n")
    if old_tar_start == -1:
        raise RuntimeError("Missing nand_upgrade_tar() in nand.sh")
    old_tar_end = ntxt.find("\n}\n", old_tar_start)
    if old_tar_end == -1:
        raise RuntimeError("Missing end of nand_upgrade_tar() in nand.sh")
    ntxt = ntxt[:old_tar_start] + HARDENED_NAND_TAR_SH + ntxt[old_tar_end + 2 :]

    ntxt = must_replace(
        ntxt,
        '\tlocal ubidev=$( nand_find_ubi "${CI_DATA_UBIPART:-$CI_UBIPART}" )\n'
        '\tlocal ubivol="$( nand_find_volume $ubidev rootfs_data )"\n'
        '\tif [ ! "$ubivol" ]; then\n'
        '\t\tlocal ubidev=$( nand_find_ubi "${CI_ROOT_UBIPART:-$CI_UBIPART}" )\n'
        '\t\tubivol="$( nand_find_volume $ubidev "$CI_ROOTPART" )"\n',
        '\tlocal ubidev="$( nand_find_ubi "${CI_DATA_UBIPART:-$CI_UBIPART}" )"\n'
        '\tlocal ubivol=""\n'
        '\t[ -n "$ubidev" ] && ubivol="$( nand_find_volume "$ubidev" rootfs_data )"\n'
        '\tif [ ! "$ubivol" ]; then\n'
        '\t\tubidev="$( nand_find_ubi "${CI_ROOT_UBIPART:-$CI_UBIPART}" )"\n'
        '\t\t[ -n "$ubidev" ] && ubivol="$( nand_find_volume "$ubidev" "$CI_ROOTPART" )"\n',
        "nand_restore_config ubidev quoting check",
    )
    ntxt = must_replace(
        ntxt,
        '\tmkdir /tmp/new_root\n',
        '\tmkdir -p /tmp/new_root || return 1\n',
        "nand_restore_config mkdir check",
    )
    nand_sh.write_text(ntxt, encoding="utf-8")


def harden_emmc_sh(emmc_sh: Path) -> None:
    if not emmc_sh.is_file():
        return
    etxt = emmc_sh.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_EMMC_WRITERS" not in etxt:
        emmc_sh.write_text(HARDENED_EMMC_SH, encoding="utf-8")


def harden_do_stage2(do_stage2: Path) -> None:
    if not do_stage2.is_file():
        return
    dtxt = do_stage2.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_DO_STAGE2" not in dtxt and Path(".git").exists():
        subprocess.run(["git", "checkout", "--", str(do_stage2)], check=True)
        dtxt = do_stage2.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_DO_STAGE2" not in dtxt:
        dtxt = must_replace(
            dtxt,
            'if type \'platform_do_upgrade\' >/dev/null 2>/dev/null; then\n'
            '\tplatform_do_upgrade "$IMAGE"\n'
            'else\n'
            '\tdefault_do_upgrade "$IMAGE"\n'
            'fi\n',
            '# MAOWRT_HARDENED_DO_STAGE2\n'
            'upgrade_rc=0\n'
            'if type \'platform_do_upgrade\' >/dev/null 2>/dev/null; then\n'
            '\tplatform_do_upgrade "$IMAGE" || upgrade_rc=$?\n'
            'else\n'
            '\tdefault_do_upgrade "$IMAGE" || upgrade_rc=$?\n'
            'fi\n'
            'if [ "$upgrade_rc" -ne 0 ]; then\n'
            '\tv "System upgrade failed (status=${upgrade_rc}); aborting without completion."\n'
            '\texit "$upgrade_rc"\n'
            'fi\n',
            "do_stage2 failure status gate",
        )
        dtxt = must_replace(
            dtxt,
            'if [ -n "$UPGRADE_BACKUP" ] && type \'platform_copy_config\' >/dev/null 2>/dev/null; then\n'
            '\tplatform_copy_config\n'
            'fi\n',
            'if [ -n "$UPGRADE_BACKUP" ] && type \'platform_copy_config\' >/dev/null 2>/dev/null; then\n'
            '\tif ! platform_copy_config; then\n'
            '\t\tv "Config restore failed; aborting without completion."\n'
            '\t\texit 1\n'
            '\tfi\n'
            'fi\n',
            "do_stage2 copy_config status gate",
        )
        do_stage2.write_text(dtxt, encoding="utf-8")


def harden_fit_sh(fit_sh: Path) -> None:
    if not fit_sh.is_file():
        return
    ftxt = fit_sh.read_text(encoding="utf-8")
    if "MAOWRT_HARDENED_FIT_SH" not in ftxt:
        ftxt = must_replace(
            ftxt,
            "\t[ -e /dev/fit0 ] && fitblk /dev/fit0\n"
            "\t[ -e /dev/fitrw ] && fitblk /dev/fitrw\n",
            "\t# MAOWRT_HARDENED_FIT_SH\n"
            "\t[ -e /dev/fit0 ] && { fitblk /dev/fit0 || return 1; }\n"
            "\t[ -e /dev/fitrw ] && { fitblk /dev/fitrw || return 1; }\n",
            "fit_sh fitblk release gate",
        )
        fit_sh.write_text(ftxt, encoding="utf-8")


def inject_cudy_tr3600_v1() -> None:
    src_dts = PATCH_DIR / "mt7987b-cudy-tr3600-v1.dts"
    if not src_dts.is_file():
        raise RuntimeError(f"Missing Cudy TR3600 v1 DTS at {src_dts}")
    dst_dts = Path("target/linux/mediatek/dts/mt7987b-cudy-tr3600-v1.dts")
    dst_dts.write_text(src_dts.read_text(encoding="utf-8"), encoding="utf-8")

    preinit_p = Path("target/linux/mediatek/base-files/lib/preinit/05_set_preinit_iface")
    if preinit_p.is_file():
        ptxt = preinit_p.read_text(encoding="utf-8")
        if "cudy,tr3600-v1" not in ptxt:
            ptxt = must_replace(
                ptxt,
                "\tcudy,tr3000-v1-ubootmod|\\\n",
                "\tcudy,tr3000-v1-ubootmod|\\\n\tcudy,tr3600-v1|\\\n",
                "05_set_preinit_iface cudy,tr3600-v1",
            )
            preinit_p.write_text(ptxt, encoding="utf-8")

    net02_p = Path("target/linux/mediatek/filogic/base-files/etc/board.d/02_network")
    if net02_p.is_file():
        ntxt = net02_p.read_text(encoding="utf-8")
        if "cudy,tr3600-v1" not in ntxt:
            ntxt = must_replace(
                ntxt,
                "\tcudy,tr3000-v1-ubootmod|\\\n",
                "\tcudy,tr3000-v1-ubootmod|\\\n\tcudy,tr3600-v1|\\\n",
                "02_network cudy,tr3600-v1",
            )
            net02_p.write_text(ntxt, encoding="utf-8")

    filogic_mk = Path("target/linux/mediatek/image/filogic.mk")
    if filogic_mk.is_file():
        mtxt = filogic_mk.read_text(encoding="utf-8")
        if "define Device/cudy_tr3600-v1\n" not in mtxt:
            tr3600_blk = (
                "define Device/cudy_tr3600-v1\n"
                "  DEVICE_VENDOR := Cudy\n"
                "  DEVICE_MODEL := TR3600\n"
                "  DEVICE_VARIANT := v1\n"
                "  DEVICE_DTS := mt7987b-cudy-tr3600-v1\n"
                "  DEVICE_DTS_DIR := ../dts\n"
                "  DEVICE_PACKAGES := mt7987-2p5g-phy-firmware kmod-mt7990-firmware \\\n"
                "\tkmod-hwmon-pwmfan kmod-usb3 automount\n"
                "  KERNEL_IN_UBI := 1\n"
                "  KERNEL_LOADADDR := 0x40000000\n"
                "  UBINIZE_OPTS := -E 5\n"
                "  BLOCKSIZE := 128k\n"
                "  PAGESIZE := 2048\n"
                "  IMAGES := sysupgrade.bin\n"
                "  IMAGE_SIZE := 237824k\n"
                "  IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata\n"
                "endef\n"
                "TARGET_DEVICES += cudy_tr3600-v1\n\n"
            )
            mtxt = must_replace(
                mtxt,
                "define Device/cudy_wr3000-v1\n",
                tr3600_blk + "define Device/cudy_wr3000-v1\n",
                "filogic.mk Device/cudy_tr3600-v1",
            )
            filogic_mk.write_text(mtxt, encoding="utf-8")
            for stale_cache in ("tmp/.targetinfo", "tmp/.config-target.in"):
                p_cache = Path(stale_cache)
                if p_cache.exists():
                    p_cache.unlink()


FILOGIC_HELPERS_SH = r'''maowrt_filogic_is_uint() {
	case "$1" in
	""|*[!0-9]*) return 1 ;;
	*) return 0 ;;
	esac
}

maowrt_filogic_mtd_absent() {
	local target m bn mname
	for target in "$@"; do
		for m in /sys/class/mtd/mtd[0-9]*; do
			[ -d "$m" ] || continue
			bn="${m##*/}"
			case "$bn" in mtd*[!0-9]*) continue ;; esac
			[ -r "$m/name" ] || {
				echo "Cannot inspect MTD sysfs name under ${m}."
				return 1
			}
			mname="$(cat "$m/name" 2>/dev/null)"
			if [ "$mname" = "$target" ]; then
				echo "Incompatible flash layout: unexpected '${target}' MTD partition."
				return 1
			fi
		done
	done
	return 0
}

maowrt_filogic_require_mtd_part() {
	local part_name="$1"
	local exp_off="$2"
	local exp_size="$3"
	local sys_cnt=0 hit_idx="" m bn
	for m in /sys/class/mtd/mtd[0-9]*; do
		[ -d "$m" ] || continue
		bn="${m##*/}"
		case "$bn" in mtd*[!0-9]*) continue ;; esac
		[ -r "$m/name" ] || {
			echo "Cannot read MTD sysfs name under ${m}."
			return 1
		}
		if [ "$(cat "$m/name" 2>/dev/null)" = "$part_name" ]; then
			sys_cnt=$((sys_cnt + 1))
			hit_idx="${bn#mtd}"
		fi
	done
	if [ "$sys_cnt" != "1" ] || ! maowrt_filogic_is_uint "$hit_idx"; then
		echo "Expected uniquely one sysfs MTD named '${part_name}' (found ${sys_cnt})."
		return 1
	fi
	local f_idx="$(find_mtd_index "$part_name")"
	if [ -n "$f_idx" ] && [ "$f_idx" != "$hit_idx" ]; then
		echo "MTD index mismatch between /proc/mtd (${f_idx}) and sysfs (${hit_idx}) on '${part_name}'."
		return 1
	fi
	local mtd_dir="/sys/class/mtd/mtd${hit_idx}"
	if [ ! -r "$mtd_dir/offset" ] || [ "$(cat "$mtd_dir/offset" 2>/dev/null)" != "$exp_off" ]; then
		echo "Incompatible or unreadable MTD '${part_name}' offset (expected ${exp_off})."
		return 1
	fi
	if [ ! -r "$mtd_dir/size" ] || [ "$(cat "$mtd_dir/size" 2>/dev/null)" != "$exp_size" ]; then
		echo "Incompatible or unreadable MTD '${part_name}' size (expected ${exp_size})."
		return 1
	fi
	MAOWRT_LAST_MTD_IDX="$hit_idx"
	return 0
}

maowrt_filogic_check_nmbm_dt() {
	local expect_nmbm="$1"
	if [ ! -d /sys/firmware/devicetree/base ] || [ ! -r /sys/firmware/devicetree/base ] || [ ! -r /sys/firmware/devicetree/base/compatible ]; then
		echo "Cannot verify NAND scheme: /sys/firmware/devicetree/base unreadable."
		return 1
	fi
	local has_nmbm
	if ! has_nmbm="$(find /sys/firmware/devicetree/base -name 'mediatek,nmbm' 2>/dev/null)"; then
		echo "Cannot verify NAND scheme: devicetree query failed."
		return 1
	fi
	if [ "$expect_nmbm" = "1" ] && [ -z "$has_nmbm" ]; then
		echo "Incompatible NAND scheme: expected mediatek,nmbm enabled."
		return 1
	fi
	if [ "$expect_nmbm" = "0" ] && [ -n "$has_nmbm" ]; then
		echo "Incompatible NAND scheme: unexpected mediatek,nmbm on non-NMBM target."
		return 1
	fi
	return 0
}

maowrt_filogic_check_tar_board() {
	local file="$1"
	local exp_dir="$2"
	[ -f "$file" ] || return 1
	if [ "$(get_magic_long "$file")" = "d00dfeed" ]; then
		echo "Invalid image type: FIT (.itb) is incompatible with tar upgrade target."
		return 1
	fi
	if [ "$(dd if="$file" bs=1 skip=257 count=5 2>/dev/null)" != "ustar" ]; then
		echo "Invalid image type: expected sysupgrade tar archive."
		return 1
	fi
	local entries m byte_chk other_dirs
	entries="$(tar -tf "$file" 2>/dev/null || true)"
	other_dirs="$(printf '%s\n' "$entries" | sed -n 's|^\(sysupgrade-[^/]*\)/.*|\1|p' | sort -u)"
	if [ "$other_dirs" != "$exp_dir" ]; then
		echo "Sysupgrade archive board directory mismatch (expected uniquely ${exp_dir}, got '${other_dirs}')."
		return 1
	fi
	for m in CONTROL kernel root; do
		printf '%s\n' "$entries" | grep -qx "${exp_dir}/${m}" || {
			echo "Sysupgrade archive missing ${exp_dir}/${m}."
			return 1
		}
		byte_chk="$(tar -xOf "$file" "${exp_dir}/${m}" 2>/dev/null | dd bs=1 count=1 2>/dev/null | wc -c)"
		set -- $byte_chk
		[ "${1:-0}" = "1" ] || {
			echo "Sysupgrade archive member ${exp_dir}/${m} is empty or unreadable."
			return 1
		}
	done
	return 0
}

maowrt_filogic_finish_fit_ubi_check() {
	local ubi_idx="$1"
	if [ ! -r /sys/firmware/devicetree/base/chosen/rootdisk ]; then
		echo "Missing chosen/rootdisk FIT device-tree property."
		return 1
	fi
	local rootdisk="$(cat /sys/firmware/devicetree/base/chosen/rootdisk)"
	local handle matched_vol=""
	for handle in "/sys/class/mtd/mtd${ubi_idx}/of_node/volumes/"*/phandle; do
		[ -r "$handle" ] || continue
		if [ "$rootdisk" = "$(cat "$handle")" ] && [ -r "${handle%/phandle}/volname" ]; then
			matched_vol="$(cat "${handle%/phandle}/volname")"
			break
		fi
	done
	if [ "$matched_vol" != "fit" ]; then
		echo "Active chosen/rootdisk does not point to UBI volume 'fit' on MTD 'ubi'."
		return 1
	fi
	local ubidev="$(nand_find_ubi ubi)"
	if [ -z "$ubidev" ]; then
		echo "Required UBI device on MTD 'ubi' not found."
		return 1
	fi
	if [ -r "/sys/class/ubi/${ubidev}/mtd_num" ] && [ "$(cat "/sys/class/ubi/${ubidev}/mtd_num" 2>/dev/null)" != "$ubi_idx" ]; then
		echo "UBI device ${ubidev} mtd_num mismatch with MTD 'ubi' (${ubi_idx})."
		return 1
	fi
	if [ -z "$(nand_find_volume "$ubidev" fit)" ]; then
		echo "Required UBI volume 'fit' not found on ${ubidev}."
		return 1
	fi
	if [ -r /proc/cmdline ]; then
		local tok
		for tok in $(cat /proc/cmdline 2>/dev/null); do
			case "$tok" in
			root=/dev/mmcblk*|root=PARTLABEL=*|root=/dev/ubiblock*)
				echo "Incompatible active boot parameter '${tok}' for FIT UBI target."
				return 1
				;;
			esac
		done
	fi
	return 0
}

maowrt_filogic_require_xtr8488_fit_ubi() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	if [ "$(get_magic_long "$file")" != "d00dfeed" ]; then
		echo "Invalid image type: expected FIT (.itb) firmware."
		return 1
	fi
	if [ ! -e /dev/fit0 ]; then
		echo "Incompatible flash layout: /dev/fit0 absent."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 0 || return 1
	maowrt_filogic_require_mtd_part "config" 1048576 262144 || return 1
	maowrt_filogic_require_mtd_part "factory" 1310720 262144 || return 1
	maowrt_filogic_require_mtd_part "fip" 3670016 2097152 || return 1
	maowrt_filogic_require_mtd_part "ubi" 5767168 125829120 || return 1
	maowrt_filogic_finish_fit_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_require_7dr_fit_ubi() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	if [ "$(get_magic_long "$file")" != "d00dfeed" ]; then
		echo "Invalid image type: expected FIT (.itb) firmware."
		return 1
	fi
	if [ ! -e /dev/fit0 ]; then
		echo "Incompatible flash layout: /dev/fit0 absent."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 0 || return 1
	maowrt_filogic_require_mtd_part "bl2" 0 1048576 || return 1
	maowrt_filogic_require_mtd_part "u-boot-env" 1048576 524288 || return 1
	maowrt_filogic_require_mtd_part "factory" 1572864 4194304 || return 1
	maowrt_filogic_require_mtd_part "fip" 5767168 2097152 || return 1
	maowrt_filogic_require_mtd_part "ubi" 7864320 117964800 || return 1
	maowrt_filogic_finish_fit_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_require_wr632ax_fit_ubi() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	if [ "$(get_magic_long "$file")" != "d00dfeed" ]; then
		echo "Invalid image type: expected FIT (.itb) firmware."
		return 1
	fi
	if [ ! -e /dev/fit0 ]; then
		echo "Incompatible flash layout: /dev/fit0 absent."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 0 || return 1
	maowrt_filogic_require_mtd_part "BL2" 0 1048576 || return 1
	maowrt_filogic_require_mtd_part "u-boot-env" 1048576 524288 || return 1
	maowrt_filogic_require_mtd_part "Factory" 1572864 2097152 || return 1
	maowrt_filogic_require_mtd_part "FIP" 3670016 2097152 || return 1
	maowrt_filogic_require_mtd_part "ubi" 5767168 128450560 || return 1
	maowrt_filogic_finish_fit_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_require_ex5601_fit_ubi() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	if [ "$(get_magic_long "$file")" != "d00dfeed" ]; then
		echo "Invalid image type: expected FIT (.itb) firmware."
		return 1
	fi
	if [ ! -e /dev/fit0 ]; then
		echo "Incompatible flash layout: /dev/fit0 absent."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 0 || return 1
	maowrt_filogic_require_mtd_part "bl2" 0 1048576 || return 1
	maowrt_filogic_require_mtd_part "u-boot-env" 1048576 524288 || return 1
	maowrt_filogic_require_mtd_part "factory" 1572864 2097152 || return 1
	maowrt_filogic_require_mtd_part "fip" 3670016 1835008 || return 1
	maowrt_filogic_require_mtd_part "zloader" 5505024 262144 || return 1
	maowrt_filogic_require_mtd_part "ubi" 5767168 497549312 || return 1
	maowrt_filogic_finish_fit_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_finish_nand_tar_ubi_check() {
	local ubi_idx="$1"
	local ubidev="$(nand_find_ubi ubi)"
	if [ -z "$ubidev" ]; then
		echo "Required UBI device attached to MTD 'ubi' not found."
		return 1
	fi
	if [ -r "/sys/class/ubi/${ubidev}/mtd_num" ] && [ "$(cat "/sys/class/ubi/${ubidev}/mtd_num" 2>/dev/null)" != "$ubi_idx" ]; then
		echo "UBI device ${ubidev} mtd_num mismatch with MTD 'ubi' (${ubi_idx})."
		return 1
	fi
	if [ -n "$(nand_find_volume "$ubidev" fit)" ]; then
		echo "Incompatible UBI layout: unexpected 'fit' volume found on ${ubidev}."
		return 1
	fi
	local req_vol
	for req_vol in kernel rootfs rootfs_data; do
		if [ -z "$(nand_find_volume "$ubidev" "$req_vol")" ]; then
			echo "Required UBI volume '${req_vol}' not found on ${ubidev}."
			return 1
		fi
	done
	if [ -r /proc/cmdline ]; then
		local tok
		for tok in $(cat /proc/cmdline 2>/dev/null); do
			case "$tok" in
			root=/dev/fit*|root=/dev/mmcblk*|root=PARTLABEL=*)
				echo "Incompatible active boot parameter '${tok}' for NAND UBI tar target."
				return 1
				;;
			esac
		done
	fi
	return 0
}

maowrt_filogic_require_ex5700_nand_tar() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	maowrt_filogic_check_tar_board "$file" "sysupgrade-zyxel_ex5700-telenor" || return 1
	if [ -e /dev/fit0 ] || [ -e /sys/firmware/devicetree/base/chosen/rootdisk ]; then
		echo "Incompatible flash layout: active system uses FIT (/dev/fit0); expected kernel/rootfs UBI layout."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 1 || return 1
	maowrt_filogic_require_mtd_part "u-boot-env" 1048576 524288 || return 1
	maowrt_filogic_require_mtd_part "Factory" 1572864 2097152 || return 1
	maowrt_filogic_require_mtd_part "FIP" 3670016 2097152 || return 1
	maowrt_filogic_require_mtd_part "ubi" 5767168 497549312 || return 1
	maowrt_filogic_finish_nand_tar_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_require_clt_r30b1_112m_nand_tar() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	maowrt_filogic_check_tar_board "$file" "sysupgrade-creatlentem_clt-r30b1-112m" || return 1
	if [ -e /dev/fit0 ] || [ -e /sys/firmware/devicetree/base/chosen/rootdisk ]; then
		echo "Incompatible flash layout: active system uses FIT (/dev/fit0); expected 112M NMBM kernel/rootfs UBI layout."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 1 || return 1
	maowrt_filogic_require_mtd_part "BL2" 0 1048576 || return 1
	maowrt_filogic_require_mtd_part "u-boot-env" 1048576 524288 || return 1
	maowrt_filogic_require_mtd_part "Factory" 1572864 2097152 || return 1
	maowrt_filogic_require_mtd_part "FIP" 3670016 2097152 || return 1
	maowrt_filogic_require_mtd_part "ubi" 5767168 117440512 || return 1
	maowrt_filogic_finish_nand_tar_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_require_tr3600_nand_tar() {
	local file="$1"
	[ -r /lib/upgrade/nand.sh ] && . /lib/upgrade/nand.sh
	maowrt_filogic_check_tar_board "$file" "sysupgrade-cudy_tr3600-v1" || return 1
	if [ -e /dev/fit0 ] || [ -e /sys/firmware/devicetree/base/chosen/rootdisk ]; then
		echo "Incompatible flash layout: active system uses FIT (/dev/fit0); expected Cudy TR3600 v1 232.25M NMBM UBI layout."
		return 1
	fi
	maowrt_filogic_mtd_absent kernel rootfs rootfs_data firmware fit data ubi2 zyubi rootfs_1 || return 1
	maowrt_filogic_check_nmbm_dt 1 || return 1
	maowrt_filogic_require_mtd_part "BL2" 0 1048576 || return 1
	maowrt_filogic_require_mtd_part "backup" 1048576 524288 || return 1
	maowrt_filogic_require_mtd_part "Factory" 1572864 4194304 || return 1
	maowrt_filogic_require_mtd_part "bdinfo" 5767168 262144 || return 1
	maowrt_filogic_require_mtd_part "FIP" 6029312 2097152 || return 1
	maowrt_filogic_require_mtd_part "ubi" 8126464 243531776 || return 1
	maowrt_filogic_finish_nand_tar_ubi_check "$MAOWRT_LAST_MTD_IDX"
}

maowrt_filogic_require_emmc_tar() {
	local file="$1"
	local need_factory="${2:-1}"
	local need_env="${3:-0}"
	local need_boot1="${4:-0}"
	if [ "$(get_magic_long "$file")" = "d00dfeed" ]; then
		echo "Invalid image type: FIT (.itb) is incompatible with eMMC kernel/rootfs GPT layout."
		return 1
	fi
	local magic="$(dd if="$file" bs=1 skip=257 count=5 2>/dev/null)"
	if [ "$magic" != "ustar" ]; then
		echo "Invalid image type: expected sysupgrade tar archive."
		return 1
	fi
	if [ -e /dev/fit0 ] || [ -e /sys/firmware/devicetree/base/chosen/rootdisk ]; then
		echo "Incompatible boot layout: active system uses FIT (/dev/fit0)."
		return 1
	fi
	if [ -r /proc/mtd ] && grep -Eq '"(kernel|rootfs|ubi|firmware)"' /proc/mtd; then
		echo "Incompatible hybrid MTD layout detected in /proc/mtd."
		return 1
	fi
	local pdir parent disk pname
	local k_disk="" k_part="" k_cnt=0 k_size=0
	local r_disk="" r_part="" r_cnt=0 r_size=0
	local f_disk="" f_cnt=0 f_size=0
	local e_disk="" e_cnt=0 e_size=0
	for pdir in /sys/block/*/*; do
		[ -r "$pdir/uevent" ] || continue
		pname="$(sed -n 's/^PARTNAME=//p' "$pdir/uevent")"
		parent="${pdir%/*}"
		disk="${parent##*/}"
		case "$pname" in
		production)
			echo "Incompatible GPT layout: 'production' FIT partition detected on ${disk}."
			return 1
			;;
		kernel|rootfs|factory|u-boot-env)
			case "$disk" in
			mmcblk*) ;;
			*)
				echo "Conflicting GPT label '${pname}' found on non-eMMC device ${disk}."
				return 1
				;;
			esac
			;;
		esac
		case "$pname" in
		kernel)
			k_cnt=$((k_cnt + 1))
			k_disk="$disk"
			k_part="${pdir##*/}"
			[ -r "$pdir/size" ] && k_size="$(cat "$pdir/size")"
			;;
		rootfs)
			r_cnt=$((r_cnt + 1))
			r_disk="$disk"
			r_part="${pdir##*/}"
			[ -r "$pdir/size" ] && r_size="$(cat "$pdir/size")"
			;;
		factory)
			f_cnt=$((f_cnt + 1))
			f_disk="$disk"
			[ -r "$pdir/size" ] && f_size="$(cat "$pdir/size")"
			;;
		u-boot-env)
			e_cnt=$((e_cnt + 1))
			e_disk="$disk"
			[ -r "$pdir/size" ] && e_size="$(cat "$pdir/size")"
			;;
		esac
	done
	if [ "$k_cnt" != "1" ] || [ "$r_cnt" != "1" ] || [ "$k_disk" != "$r_disk" ]; then
		echo "Required unique same-disk eMMC GPT partitions ('kernel', 'rootfs') missing or duplicated."
		return 1
	fi
	if [ "$need_factory" = "1" ]; then
		if [ "$f_cnt" != "1" ] || [ "$k_disk" != "$f_disk" ]; then
			echo "Required unique same-disk eMMC GPT 'factory' partition missing or duplicated."
			return 1
		fi
		case "$f_size" in ""|*[!0-9]*) return 1 ;; esac
		if [ "$f_size" -lt 1024 ]; then
			echo "eMMC 'factory' partition too small (< 512 KiB)."
			return 1
		fi
	fi
	if [ "$need_env" = "1" ]; then
		if [ "$e_cnt" != "1" ] || [ "$k_disk" != "$e_disk" ]; then
			echo "Required unique same-disk eMMC GPT 'u-boot-env' partition missing or duplicated."
			return 1
		fi
		case "$e_size" in ""|*[!0-9]*) return 1 ;; esac
		if [ "$e_size" -lt 1024 ]; then
			echo "eMMC 'u-boot-env' partition too small (< 512 KiB)."
			return 1
		fi
	fi
	if [ "$need_boot1" = "1" ]; then
		local b1_size=""
		[ -r "/sys/block/${k_disk}boot1/size" ] && b1_size="$(cat "/sys/block/${k_disk}boot1/size")"
		case "$b1_size" in ""|*[!0-9]*) echo "Missing eMMC ${k_disk}boot1 MAC/calibration partition."; return 1 ;; esac
		if [ "$b1_size" -lt 1024 ]; then
			echo "eMMC ${k_disk}boot1 partition too small (< 512 KiB)."
			return 1
		fi
	fi
	case "$k_size" in ""|*[!0-9]*) return 1 ;; esac
	case "$r_size" in ""|*[!0-9]*) return 1 ;; esac
	if [ "$k_size" -lt 16384 ]; then
		echo "eMMC 'kernel' partition too small (< 8 MiB)."
		return 1
	fi
	if [ "$r_size" -lt 262144 ]; then
		echo "eMMC 'rootfs' partition too small (< 128 MiB required for SquashFS + F2FS overlay)."
		return 1
	fi
	if [ ! -r "/proc/cmdline" ]; then
		echo "Cannot verify active boot root: /proc/cmdline unreadable."
		return 1
	fi
	local cmdline tok root_val="" root_cnt=0
	cmdline="$(cat "/proc/cmdline")" || return 1
	for tok in $cmdline; do
		case "$tok" in
		ubi.mtd=*|rootfstype=ubifs)
			echo "Incompatible active boot parameter '${tok}' for eMMC target."
			return 1
			;;
		root=*)
			root_cnt=$((root_cnt + 1))
			root_val="${tok#root=}"
			;;
		esac
	done
	if [ "$root_cnt" != "1" ] || [ -z "$root_val" ]; then
		echo "Cannot verify unique active root= parameter in /proc/cmdline."
		return 1
	fi
	case "$root_val" in
	"PARTLABEL=rootfs"|"/dev/${r_part}")
		;;
	*)
		echo "Active boot root (${root_val}) does not resolve to target eMMC rootfs (/dev/${r_part})."
		return 1
		;;
	esac
	return 0
}

'''


def main() -> int:
    # 0. Harden low-level upgrade writers (nand.sh, emmc.sh, do_stage2, fit.sh)
    harden_nand_sh(Path("package/base-files/files/lib/upgrade/nand.sh"))
    harden_emmc_sh(Path("package/base-files/files/lib/upgrade/emmc.sh"))
    harden_do_stage2(Path("package/base-files/files/lib/upgrade/do_stage2"))
    harden_fit_sh(Path("package/utils/fitblk/files/fit.sh"))

    # 1. Inject Cudy TR3600 v1 (PR #24596 + hardware-verified fixes) & clean filogic.mk profiles
    inject_cudy_tr3600_v1()

    filogic_target_mk = Path("target/linux/mediatek/filogic/target.mk")
    if filogic_target_mk.is_file():
        ttxt = filogic_target_mk.read_text(encoding="utf-8")
        ttxt_new = ttxt.replace(" e2fsprogs ", " ")
        if ttxt_new != ttxt:
            filogic_target_mk.write_text(ttxt_new, encoding="utf-8")

    filogic_mk = Path("target/linux/mediatek/image/filogic.mk")
    if filogic_mk.is_file():
        ftxt = filogic_mk.read_text(encoding="utf-8")
        ftxt = clean_device_block(ftxt, "supergateway_s20-common", [(" e2fsprogs ", " ")])
        ftxt = clean_device_block(
            ftxt,
            "glinet_gl-mt2500",
            [
                (" e2fsprogs ", " "),
                ("  SUPPORTED_DEVICES += glinet,mt2500-emmc\n", ""),
                ("  IMAGES := sysupgrade.bin factory.bin\n", "  IMAGES := sysupgrade.bin\n"),
            ],
        )
        ftxt = clean_device_block(
            ftxt,
            "glinet_gl-mt2500-airoha",
            [
                (" e2fsprogs ", " "),
                ("  SUPPORTED_DEVICES += glinet,mt2500-emmc\n", ""),
            ],
        )
        ftxt = clean_device_block(
            ftxt,
            "glinet_gl-x3000-xe3000-common",
            [
                ("  IMAGES += factory.bin\n", "  IMAGES := sysupgrade.bin\n"),
                ("  IMAGE/factory.bin := append-kernel | pad-to 32M | append-rootfs\n", ""),
            ],
        )
        ftxt = clean_device_block(
            ftxt,
            "tplink_tl-7dr7230-v1",
            [
                ("  IMAGES += factory.bin\n", ""),
                (
                    "  IMAGE/factory.bin := append-squashfs4-fakeroot | sysupgrade-tar \\\n"
                    "\tkernel=$$$$(BIN_DIR)/$$(KERNEL_INITRAMFS_IMAGE) rootfs=$$$$@ | append-metadata\n",
                    "",
                ),
            ],
        )
        ftxt = clean_device_block(
            ftxt,
            "creatlentem_clt-r30b1-112m",
            [
                ("  SUPPORTED_DEVICES += clt,r30b1 clt,r30b1-112m\n", ""),
                ("  IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata\n", "  IMAGES := sysupgrade.bin\n  IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata\n"),
            ],
        )
        filogic_mk.write_text(ftxt, encoding="utf-8")

    # 2. Harden mediatek/mt7622 platform.sh for xiaomi,redmi-router-ax6s
    mt7622_plat = Path("target/linux/mediatek/mt7622/base-files/lib/upgrade/platform.sh")
    if mt7622_plat.is_file():
        ptxt = mt7622_plat.read_text(encoding="utf-8")
        helper = (
            "maowrt_mt7622_require_fit_ubi() {\n"
            "\tlocal file=\"$1\"\n"
            "\tif [ -r /lib/upgrade/nand.sh ]; then\n"
            "\t\t. /lib/upgrade/nand.sh\n"
            "\tfi\n"
            "\tif [ \"$(get_magic_long \"$file\")\" != \"d00dfeed\" ]; then\n"
            "\t\techo \"Invalid image type: expected FIT (.itb) firmware.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -e /dev/fit0 ]; then\n"
            "\t\techo \"Incompatible flash layout: /dev/fit0 absent.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tlocal raw_part\n"
            "\tfor raw_part in kernel rootfs rootfs_data firmware fit; do\n"
            "\t\tif [ -n \"$(find_mtd_index \"$raw_part\")\" ]; then\n"
            "\t\t\techo \"Incompatible hybrid MTD layout: unexpected raw '${raw_part}' MTD partition.\"\n"
            "\t\t\treturn 1\n"
            "\t\tfi\n"
            "\tdone\n"
            "\tlocal loader_idx=\"$(find_mtd_index \"ubi-loader\")\"\n"
            "\tcase \"$loader_idx\" in\n"
            "\t\"\"|*[!0-9]*)\n"
            "\t\techo \"Required OpenWrt 2.0 MTD partition 'ubi-loader' not found.\"\n"
            "\t\treturn 1\n"
            "\t\t;;\n"
            "\tesac\n"
            "\tif [ ! -r \"/sys/class/mtd/mtd${loader_idx}/name\" ] || [ \"$(cat \"/sys/class/mtd/mtd${loader_idx}/name\")\" != \"ubi-loader\" ]; then\n"
            "\t\techo \"MTD sysfs name mismatch on 'ubi-loader' (mtd${loader_idx}).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -r \"/sys/class/mtd/mtd${loader_idx}/offset\" ] || [ \"$(cat \"/sys/class/mtd/mtd${loader_idx}/offset\")\" != \"2883584\" ]; then\n"
            "\t\techo \"Incompatible or unreadable MTD 'ubi-loader' offset (expected 0x2c0000).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -r \"/sys/class/mtd/mtd${loader_idx}/size\" ] || [ \"$(cat \"/sys/class/mtd/mtd${loader_idx}/size\")\" != \"524288\" ]; then\n"
            "\t\techo \"Incompatible or unreadable MTD 'ubi-loader' size (expected 0x80000).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tlocal mtd_idx=\"$(find_mtd_index \"ubi\")\"\n"
            "\tcase \"$mtd_idx\" in\n"
            "\t\"\"|*[!0-9]*)\n"
            "\t\techo \"Unique MTD partition 'ubi' not found.\"\n"
            "\t\treturn 1\n"
            "\t\t;;\n"
            "\tesac\n"
            "\tlocal ubi_sys_cnt=0 m\n"
            "\tfor m in /sys/class/mtd/mtd[0-9]*; do\n"
            "\t\tcase \"${m##*/}\" in mtd*[!0-9]*) continue ;; esac\n"
            "\t\t[ -r \"$m/name\" ] || return 1\n"
            "\t\tif [ \"$(cat \"$m/name\")\" = \"ubi\" ]; then\n"
            "\t\t\tubi_sys_cnt=$((ubi_sys_cnt + 1))\n"
            "\t\tfi\n"
            "\tdone\n"
            "\tif [ \"$ubi_sys_cnt\" != \"1\" ]; then\n"
            "\t\techo \"Expected uniquely one sysfs MTD named 'ubi' (found ${ubi_sys_cnt}).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tlocal mtd_dir=\"/sys/class/mtd/mtd${mtd_idx}\"\n"
            "\tif [ ! -r \"$mtd_dir/name\" ] || [ \"$(cat \"$mtd_dir/name\")\" != \"ubi\" ]; then\n"
            "\t\techo \"MTD sysfs name mismatch on mtd${mtd_idx}.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -r \"$mtd_dir/offset\" ] || [ \"$(cat \"$mtd_dir/offset\")\" != \"3407872\" ]; then\n"
            "\t\techo \"Incompatible MTD 'ubi' offset: expected 0x340000 (3407872).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -r \"$mtd_dir/size\" ] || [ \"$(cat \"$mtd_dir/size\")\" != \"120061952\" ]; then\n"
            "\t\techo \"Incompatible MTD 'ubi' size: expected 0x7280000 (120061952).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -d /sys/firmware/devicetree/base ] || [ ! -r /sys/firmware/devicetree/base ] || [ ! -r /sys/firmware/devicetree/base/compatible ]; then\n"
            "\t\techo \"Cannot verify NAND scheme: /sys/firmware/devicetree/base unreadable.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tlocal has_nmbm has_bmt\n"
            "\thas_nmbm=\"$(find /sys/firmware/devicetree/base -name 'mediatek,nmbm' 2>/dev/null)\" || return 1\n"
            "\thas_bmt=\"$(find /sys/firmware/devicetree/base -name 'mediatek,bmt-v2' 2>/dev/null)\" || return 1\n"
            "\tif [ -n \"$has_nmbm\" ] || [ -z \"$has_bmt\" ]; then\n"
            "\t\techo \"Incompatible NAND scheme: expected mediatek,bmt-v2 enabled (and no mediatek,nmbm).\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ ! -r /sys/firmware/devicetree/base/chosen/rootdisk ]; then\n"
            "\t\techo \"Missing chosen/rootdisk FIT device-tree property.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tlocal rootdisk=\"$(cat /sys/firmware/devicetree/base/chosen/rootdisk)\"\n"
            "\tlocal handle matched_vol=\"\"\n"
            "\tfor handle in \"$mtd_dir\"/of_node/volumes/*/phandle; do\n"
            "\t\t[ -r \"$handle\" ] || continue\n"
            "\t\tif [ \"$rootdisk\" = \"$(cat \"$handle\")\" ] && [ -r \"${handle%/phandle}/volname\" ]; then\n"
            "\t\t\tmatched_vol=\"$(cat \"${handle%/phandle}/volname\")\"\n"
            "\t\t\tbreak\n"
            "\t\tfi\n"
            "\tdone\n"
            "\tif [ \"$matched_vol\" != \"fit\" ]; then\n"
            "\t\techo \"Active chosen/rootdisk does not point to UBI volume 'fit' on MTD 'ubi'.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tlocal ubidev=\"$(nand_find_ubi ubi)\"\n"
            "\tif [ -z \"$ubidev\" ]; then\n"
            "\t\techo \"Required UBI device on MTD 'ubi' not found; incompatible flash layout.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\tif [ -z \"$(nand_find_volume \"$ubidev\" fit)\" ]; then\n"
            "\t\techo \"Required UBI volume 'fit' not found; incompatible flash layout.\"\n"
            "\t\treturn 1\n"
            "\tfi\n"
            "\treturn 0\n"
            "}\n\n"
        )
        if "maowrt_mt7622_require_fit_ubi()" not in ptxt:
            anchor_top = "RAMFS_COPY_BIN='fitblk fit_check_sign'\n"
            ptxt = must_replace(ptxt, anchor_top, anchor_top + "\n" + helper, "mt7622 RAMFS_COPY_BIN")
            old_do = "\tubnt,unifi-6-lr-v3-ubootmod|\\\n\txiaomi,redmi-router-ax6s)\n\t\tfit_do_upgrade \"$1\"\n\t\t;;"
            new_do = (
                "\tubnt,unifi-6-lr-v3-ubootmod)\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\txiaomi,redmi-router-ax6s)\n"
                "\t\tmaowrt_mt7622_require_fit_ubi \"$1\" || return 1\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;"
            )
            ptxt = must_replace(ptxt, old_do, new_do, "mt7622 do_upgrade")
            old_chk = "\t*)\n\t\tfit_check_image \"$1\"\n\t\treturn $?\n\t\t;;"
            new_chk = (
                "\txiaomi,redmi-router-ax6s)\n"
                "\t\tfit_check_image \"$1\" && maowrt_mt7622_require_fit_ubi \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\t*)\n\t\tfit_check_image \"$1\"\n\t\treturn $?\n\t\t;;"
            )
            ptxt = must_replace(ptxt, old_chk, new_chk, "mt7622 check_image")
            mt7622_plat.write_text(ptxt, encoding="utf-8")

    # 3. Harden mediatek/filogic platform.sh for all MaoWrt Filogic targets
    filogic_plat = Path("target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh")
    if filogic_plat.is_file():
        fptxt = filogic_plat.read_text(encoding="utf-8")
        if "maowrt_filogic_require_tr3600_nand_tar()" not in fptxt and Path(".git").exists():
            subprocess.run(["git", "checkout", "--", str(filogic_plat)], check=True)
            fptxt = filogic_plat.read_text(encoding="utf-8")
        if "maowrt_filogic_require_tr3600_nand_tar()" not in fptxt:
            idx_fn = fptxt.find("platform_do_upgrade()")
            if idx_fn == -1:
                raise RuntimeError(f"platform_do_upgrade() not found in {filogic_plat}")
            fptxt = fptxt[:idx_fn] + FILOGIC_HELPERS_SH + fptxt[idx_fn:]

            # 3a. Extract FIT UBI targets into dedicated guarded branches in platform_do_upgrade
            fptxt = must_replace(
                fptxt,
                "\tcomfast,cf-wr632ax-ubi|\\\n\tcomfast,cf-wr632ax-ubootmod|\\\n",
                "\tcomfast,cf-wr632ax-ubi|\\\n",
                "do_upgrade strip cf-wr632ax-ubootmod",
            )
            fptxt = must_replace(
                fptxt,
                "\ttplink,be450-ubi|\\\n\ttplink,tl-7dr7230-v1|\\\n\ttplink,tl-7dr7230-v2|\\\n\ttplink,tl-7dr7250-v1|\\\n",
                "\ttplink,be450-ubi|\\\n",
                "do_upgrade strip 7dr7230/7dr7250",
            )
            fptxt = must_replace(
                fptxt,
                "\ttplink,tl-xdr6088|\\\n\ttplink,tl-xtr8488|\\\n",
                "\ttplink,tl-xdr6088|\\\n",
                "do_upgrade strip tl-xtr8488",
            )
            fptxt = must_replace(
                fptxt,
                "\tzyxel,ex5601-t0-ubootmod|\\\n\tzyxel,wx5600-t0-ubootmod)\n\t\tfit_do_upgrade \"$1\"\n\t\t;;",
                "\tzyxel,wx5600-t0-ubootmod)\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\ttplink,tl-xtr8488)\n"
                "\t\tmaowrt_filogic_require_xtr8488_fit_ubi \"$1\" || return 1\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\ttplink,tl-7dr7230-v1|\\\n"
                "\ttplink,tl-7dr7230-v2|\\\n"
                "\ttplink,tl-7dr7250-v1)\n"
                "\t\tmaowrt_filogic_require_7dr_fit_ubi \"$1\" || return 1\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\tcomfast,cf-wr632ax-ubootmod)\n"
                "\t\tmaowrt_filogic_require_wr632ax_fit_ubi \"$1\" || return 1\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\tzyxel,ex5601-t0-ubootmod)\n"
                "\t\tmaowrt_filogic_require_ex5601_fit_ubi \"$1\" || return 1\n"
                "\t\tfit_do_upgrade \"$1\"\n"
                "\t\t;;",
                "do_upgrade dedicated FIT UBI branches",
            )

            # 3b. Extract eMMC targets into dedicated guarded branches in platform_do_upgrade (leave platform_copy_config untouched)
            fptxt = must_replace(
                fptxt,
                "\tglinet,gl-be14000|\\\n\tglinet,gl-mt2500|\\\n\tglinet,gl-mt2500-airoha|\\\n\tglinet,gl-mt6000|\\\n\tglinet,gl-x3000|\\\n\tglinet,gl-xe3000|\\\n",
                "\tglinet,gl-be14000|\\\n\tglinet,gl-mt6000|\\\n",
                "do_upgrade strip gl-mt2500* & gl-x3000/xe3000",
            )
            old_s20_do = "\tsmartrg,sdg-8734|\\\n\tsupergateway,s20*|\\\n\tsmartrg,sdg-9000)\n\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;"
            new_s20_do = (
                "\tsmartrg,sdg-8734|\\\n\tsmartrg,sdg-9000)\n"
                "\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;\n"
                "\tglinet,gl-mt2500)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-mt2500\" || return 1\n"
                "\t\tmaowrt_filogic_require_emmc_tar \"$1\" 0 1 1 || return 1\n"
                "\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;\n"
                "\tglinet,gl-mt2500-airoha)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-mt2500-airoha\" || return 1\n"
                "\t\tmaowrt_filogic_require_emmc_tar \"$1\" 0 1 1 || return 1\n"
                "\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;\n"
                "\tglinet,gl-x3000)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-x3000\" || return 1\n"
                "\t\tmaowrt_filogic_require_emmc_tar \"$1\" 1 1 0 || return 1\n"
                "\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;\n"
                "\tglinet,gl-xe3000)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-xe3000\" || return 1\n"
                "\t\tmaowrt_filogic_require_emmc_tar \"$1\" 1 1 0 || return 1\n"
                "\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;\n"
                "\tsupergateway,s20*)\n"
                "\t\tmaowrt_filogic_require_emmc_tar \"$1\" 1 0 0 || return 1\n"
                "\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n\t\temmc_do_upgrade \"$1\"\n\t\t;;"
            )
            fptxt = must_replace(fptxt, old_s20_do, new_s20_do, "do_upgrade dedicated eMMC branches")

            # 3c. Extract NMBM NAND tar targets in platform_do_upgrade
            old_def_do = "\t*)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;"
            new_def_do = (
                "\tzyxel,ex5700-telenor)\n"
                "\t\tmaowrt_filogic_require_ex5700_nand_tar \"$1\" || return 1\n"
                "\t\tCI_UBIPART=\"ubi\"\n\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n"
                "\t\tnand_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\tcreatlentem,clt-r30b1-112m)\n"
                "\t\tmaowrt_filogic_require_clt_r30b1_112m_nand_tar \"$1\" || return 1\n"
                "\t\tCI_UBIPART=\"ubi\"\n\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n"
                "\t\tnand_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\tcudy,tr3600-v1)\n"
                "\t\tmaowrt_filogic_require_tr3600_nand_tar \"$1\" || return 1\n"
                "\t\tCI_UBIPART=\"ubi\"\n\t\tCI_KERNPART=\"kernel\"\n\t\tCI_ROOTPART=\"rootfs\"\n"
                "\t\tnand_do_upgrade \"$1\"\n"
                "\t\t;;\n"
                "\t*)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;"
            )
            fptxt = must_replace(fptxt, old_def_do, new_def_do, "do_upgrade dedicated NMBM NAND tar branches")

            # 3d. Strip targets from generic platform_check_image branches (including upstream ustar-only bypass on clt-r30b1-112m!)
            fptxt = must_replace(
                fptxt,
                "\tcomfast,cf-wr632ax-ubi|\\\n\tcomfast,cf-wr632ax-ubootmod|\\\n",
                "\tcomfast,cf-wr632ax-ubi|\\\n",
                "check_image strip cf-wr632ax-ubootmod",
            )
            fptxt = must_replace(
                fptxt,
                "\ttplink,be450-ubi|\\\n\ttplink,tl-7dr7230-v2|\\\n\ttplink,tl-7dr7250-v1|\\\n",
                "\ttplink,be450-ubi|\\\n",
                "check_image strip 7dr7230-v2 & 7dr7250-v1",
            )
            fptxt = must_replace(
                fptxt,
                "\ttplink,tl-xdr6088|\\\n\ttplink,tl-xtr8488|\\\n",
                "\ttplink,tl-xdr6088|\\\n",
                "check_image strip tl-xtr8488",
            )
            fptxt = must_replace(
                fptxt,
                "\tzyxel,ex5601-t0-ubootmod|\\\n\tzyxel,wx5600-t0-ubootmod)\n\t\tfit_check_image \"$1\"",
                "\tzyxel,wx5600-t0-ubootmod)\n\t\tfit_check_image \"$1\"",
                "check_image strip ex5601-t0-ubootmod",
            )
            fptxt = must_replace(
                fptxt,
                "\tcreatlentem,clt-r30b1|\\\n\tcreatlentem,clt-r30b1-112m|\\\n",
                "\tcreatlentem,clt-r30b1|\\\n",
                "check_image strip clt-r30b1-112m from ustar-only block",
            )

            old_s20_chk = "\t*)\n\t\tnand_do_platform_check \"$board\" \"$1\"\n\t\treturn $?\n\t\t;;"
            new_s20_chk = (
                "\ttplink,tl-xtr8488)\n"
                "\t\tfit_check_image \"$1\" && maowrt_filogic_require_xtr8488_fit_ubi \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\ttplink,tl-7dr7230-v1|\\\n"
                "\ttplink,tl-7dr7230-v2|\\\n"
                "\ttplink,tl-7dr7250-v1)\n"
                "\t\tfit_check_image \"$1\" && maowrt_filogic_require_7dr_fit_ubi \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tcomfast,cf-wr632ax-ubootmod)\n"
                "\t\tfit_check_image \"$1\" && maowrt_filogic_require_wr632ax_fit_ubi \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tzyxel,ex5601-t0-ubootmod)\n"
                "\t\tfit_check_image \"$1\" && maowrt_filogic_require_ex5601_fit_ubi \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tglinet,gl-mt2500)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-mt2500\" && maowrt_filogic_require_emmc_tar \"$1\" 0 1 1 && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tglinet,gl-mt2500-airoha)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-mt2500-airoha\" && maowrt_filogic_require_emmc_tar \"$1\" 0 1 1 && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tglinet,gl-x3000)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-x3000\" && maowrt_filogic_require_emmc_tar \"$1\" 1 1 0 && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tglinet,gl-xe3000)\n"
                "\t\tmaowrt_filogic_check_tar_board \"$1\" \"sysupgrade-glinet_gl-xe3000\" && maowrt_filogic_require_emmc_tar \"$1\" 1 1 0 && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tsupergateway,s20*)\n"
                "\t\tmaowrt_filogic_require_emmc_tar \"$1\" 1 0 0 && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tzyxel,ex5700-telenor)\n"
                "\t\tmaowrt_filogic_require_ex5700_nand_tar \"$1\" && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tcreatlentem,clt-r30b1-112m)\n"
                "\t\tmaowrt_filogic_require_clt_r30b1_112m_nand_tar \"$1\" && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\tcudy,tr3600-v1)\n"
                "\t\tmaowrt_filogic_require_tr3600_nand_tar \"$1\" && nand_do_platform_check \"$board\" \"$1\"\n"
                "\t\treturn $?\n"
                "\t\t;;\n"
                "\t*)\n\t\tnand_do_platform_check \"$board\" \"$1\"\n\t\treturn $?\n\t\t;;"
            )
            fptxt = must_replace(fptxt, old_s20_chk, new_s20_chk, "check_image dedicated Filogic branches")
            filogic_plat.write_text(fptxt, encoding="utf-8")

    print("[VIKINGYFY-MTK-OWRT] Hardened nand.sh/emmc.sh/do_stage2/fit.sh, injected Cudy TR3600 v1, & applied dual-stage Fail-Closed Filogic guards.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
