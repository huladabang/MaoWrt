#!/usr/bin/env python3
"""
Idempotent platform & disk-upgrade hardening for VIKINGYFY/immortalwrt @ owrt
Disk / SD / eMMC targets (x86/64 Generic UEFI & rockchip/armv8 RK3328/RK3399/RK3568/RK3588S):
  1. Harden package/base-files/files/lib/upgrade/do_stage2 so platform_do_upgrade and
     platform_copy_config failures abort immediately without printing "Upgrade completed"
     or rebooting silently as if upgrade succeeded.
  2. Harden package/base-files/files/lib/upgrade/common.sh:
     - get_image_dd(): check source readability, preserve real dd & decompressor exit codes,
       verify non-zero records read and exact block count on counted sector/byte writes
       (catching truncated streams / short writes), while tolerating normal broken-pipe on
       early-stop reads and FWx0 trailing metadata under both busybox zcat and GNU gzip.
     - get_partitions(): fix dash-incompatible $'\\x55\\xAA' hex literal and upstream 'exit 0'
       bug on invalid 0x55AA signature; require target file/blockdev to exist and contain at
       least one valid partition entry.
  3. Harden package/base-files/files/lib/upgrade/legacy-sdcard.sh:
     - legacy_sdcard_get_partitions(): propagate image/bootdisk partition-read errors, require
       both partition 1 (boot) and partition 2 (rootfs) with valid non-overlapping geometry,
       and reject images whose partition end exceeds /sys/class/block/<disk>/size when present.
     - legacy_sdcard_check_image() & legacy_sdcard_upgrade_mode(): Fail-Closed on unreadable
       image or bootdisk partition tables (never default to 'full' wipe when bootdisk table fails).
     - legacy_sdcard_do_upgrade() & legacy_sdcard_copy_config(): check every get_image_dd,
       partx, export_partdevice, mount, cp, and post-upgrade hook return code.
  4. Harden target/linux/rockchip/armv8/base-files/lib/upgrade/platform.sh:
     - Enforce dual-stage (platform_check_image + platform_do_upgrade) validation of board_name
       vs /sys/firmware/devicetree/base/compatible, FWx0 metadata board match, non-MTD boot disk
       partitions 1 & 2, U-Boot sector headroom (p1 start >= 32768), R4S vs R4S-Enterprise I2C
       EEPROM (2-0051) isolation, and Fail-Closed platform_copy_config.
  5. Harden target/linux/x86/base-files/lib/upgrade/platform.sh & 02_network:
     - Enforce dual-stage UEFI environment check (/sys/firmware/efi), reject ONIE installs,
       require GPT EFI image magic (part_magic_efi) & boot disk partitions 1 & 2, harden
       platform_copy_config / platform_do_bootloader_upgrade / GPT PARTUUID grub.cfg patching,
       and bridge multi-port generic x86_64 NICs (eth0 + eth2..ethN -> LAN, eth1 -> WAN).
"""
import re
import subprocess
import sys
from pathlib import Path


HARDENED_DO_STAGE2 = """#!/bin/sh

. /lib/functions.sh

include /lib/upgrade

v "Performing system upgrade..."
# MAOWRT_HARDENED_DO_STAGE2
upgrade_rc=0
if type 'platform_do_upgrade' >/dev/null 2>/dev/null; then
\tplatform_do_upgrade "$IMAGE" || upgrade_rc=$?
else
\tdefault_do_upgrade "$IMAGE" || upgrade_rc=$?
fi
if [ "$upgrade_rc" -ne 0 ]; then
\tv "System upgrade failed (status=${upgrade_rc}); aborting without completion."
\texit "$upgrade_rc"
fi

if [ -n "$UPGRADE_BACKUP" ] && type 'platform_copy_config' >/dev/null 2>/dev/null; then
\tif ! platform_copy_config; then
\t\tv "Config restore failed; aborting without completion."
\t\texit 1
\tfi
fi

v "Upgrade completed"
sleep 1

v "Rebooting system..."
umount -a
reboot -f
sleep 5
echo b 2>/dev/null >/proc/sysrq-trigger
"""


HARDENED_GET_IMAGE_DD = r'''get_image_dd() {
	# MAOWRT_HARDENED_DISK_UPGRADE
	local from="$1"; shift
	[ -n "$from" ] && { [ -f "$from" ] || [ -b "$from" ]; } && [ -r "$from" ] || {
		v "Input image $from is missing or unreadable"
		return 1
	}

	local exp_count="" is_bootsec=0 arg
	for arg in "$@"; do
		case "$arg" in
			count=*) exp_count="${arg#count=}" ;;
			bs=512b|ibs=512b) is_bootsec=1 ;;
		esac
	done

	local err_src="/tmp/maowrt_dd_src.$$.err"
	local err_dd="/tmp/maowrt_dd_out.$$.err"
	local st_src="/tmp/maowrt_dd_src.$$.rc"
	local rc_dd=0 rc_src=1
	rm -f "$err_src" "$err_dd" "$st_src"

	(
		get_image "$from" 2>"$err_src"
		echo $? >"$st_src"
	) | (
		dd "$@" 2>"$err_dd"
		exit $?
	)
	rc_dd=$?
	if [ -f "$st_src" ]; then
		read rc_src <"$st_src" || rc_src=1
	fi

	if [ -f "$err_src" ]; then
		grep -v -F ' Broken pipe' "$err_src" | grep -v -F 'trailing garbage ignored' >&2 || true
	fi
	if [ -f "$err_dd" ]; then
		grep -v -E ' records (in|out)|bytes .* copied' "$err_dd" >&2 || true
	fi

	if [ "$rc_dd" -ne 0 ]; then
		rm -f "$err_src" "$err_dd" "$st_src"
		return "$rc_dd"
	fi

	if [ -f "$err_dd" ] && grep -q ' records in' "$err_dd" 2>/dev/null; then
		local rec_line full_in part_in
		rec_line="$(sed -n 's/^\([0-9][0-9]*\)+\([0-9][0-9]*\) records in.*/\1 \2/p' "$err_dd" | tail -n 1)"
		if [ -n "$rec_line" ]; then
			set -- $rec_line
			full_in="${1:-0}"
			part_in="${2:-0}"
			if [ "$((full_in + part_in))" -le 0 ]; then
				rm -f "$err_src" "$err_dd" "$st_src"
				v "Short read: 0 bytes read from $from"
				return 1
			fi
			case "$exp_count" in
				""|*[!0-9]*) ;;
				*)
					if [ "$is_bootsec" -eq 0 ]; then
						if [ "$full_in" -ne "$exp_count" ] || [ "$part_in" -ne 0 ]; then
							rm -f "$err_src" "$err_dd" "$st_src"
							v "Short read: expected ${exp_count}+0 records, got ${full_in}+${part_in}"
							return 1
						fi
					fi
					;;
			esac
		fi
	fi

	if [ -z "$exp_count" ]; then
		if [ "$rc_src" -ne 0 ]; then
			if ! { [ "$rc_src" -eq 2 ] && [ -f "$err_src" ] && grep -q 'trailing garbage ignored' "$err_src" 2>/dev/null; }; then
				rm -f "$err_src" "$err_dd" "$st_src"
				return "$rc_src"
			fi
		fi
	else
		if [ "$rc_src" -ne 0 ] && [ "$rc_src" -ne 141 ]; then
			if [ -f "$err_src" ]; then
				local rem_err
				rem_err="$(grep -v -F ' Broken pipe' "$err_src" | grep -v -F 'trailing garbage ignored' || true)"
				if [ -n "$rem_err" ]; then
					rm -f "$err_src" "$err_dd" "$st_src"
					return "$rc_src"
				fi
			else
				rm -f "$err_src" "$err_dd" "$st_src"
				return "$rc_src"
			fi
		fi
	fi

	rm -f "$err_src" "$err_dd" "$st_src"
	return 0
}'''


HARDENED_EXPORT_BOOTDEVICE = r'''export_bootdevice() {
	local cmdline uuid blockdev disk bname uevent line class hits=0
	local MAJOR MINOR DEVNAME DEVTYPE DISKSEQ PARTN
	local rootpart="$(cmdline_get_var root)"

	case "$rootpart" in
		PARTUUID=[a-fA-F0-9][a-fA-F0-9][a-fA-F0-9][a-fA-F0-9][a-fA-F0-9][a-fA-F0-9][a-fA-F0-9][a-fA-F0-9]-[a-fA-F0-9][a-fA-F0-9])
			uuid="${rootpart#PARTUUID=}"
			uuid="${uuid%-[a-fA-F0-9][a-fA-F0-9]}"
			uuid="$(printf '%s' "$uuid" | tr 'A-F' 'a-f')"
			for blockdev in $(find /dev -type b); do
				bname="${blockdev##*/}"
				case "$bname" in ram*|zram*|mtdblock*) continue ;; esac
				if [ -r "/sys/class/block/${bname}/uevent" ] && grep -q '^DEVTYPE=partition$' "/sys/class/block/${bname}/uevent" 2>/dev/null; then
					continue
				fi
				set -- $(dd if="$blockdev" bs=1 skip=440 count=4 2>/dev/null | hexdump -v -e '4/1 "%02x "')
				if [ "$4$3$2$1" = "$uuid" ]; then
					uevent="/sys/class/block/${bname}/uevent"
					hits=$((hits + 1))
				fi
			done
			if [ "$hits" -ne 1 ]; then
				v "Expected one matching MBR boot disk for $rootpart, found $hits"
				return 1
			fi
		;;
		PARTUUID=????????-????-????-????-??????????0?/PARTNROFF=1 | \
		PARTUUID=????????-????-????-????-??????????0?)
			uuid="${rootpart#PARTUUID=}"
			uuid="${uuid%/PARTNROFF=1}"
			uuid="${uuid%0?}00"
			uuid="$(printf '%s' "$uuid" | tr 'A-F' 'a-f')"
			for disk in $(find /dev -type b); do
				bname="${disk##*/}"
				case "$bname" in ram*|zram*|mtdblock*) continue ;; esac
				if [ -r "/sys/class/block/${bname}/uevent" ] && grep -q '^DEVTYPE=partition$' "/sys/class/block/${bname}/uevent" 2>/dev/null; then
					continue
				fi
				set -- $(dd if="$disk" bs=1 skip=568 count=16 2>/dev/null | hexdump -v -e '8/1 "%02x "" "2/1 "%02x""-"6/1 "%02x"')
				if [ "$4$3$2$1-$6$5-$8$7-$9" = "$uuid" ]; then
					uevent="/sys/class/block/${bname}/uevent"
					hits=$((hits + 1))
				fi
			done
			if [ "$hits" -ne 1 ]; then
				v "Expected one matching GPT boot disk for $rootpart, found $hits"
				return 1
			fi
		;;
		/dev/*)
			uevent="/sys/class/block/${rootpart##*/}/../uevent"
		;;
		0x[a-f0-9][a-f0-9][a-f0-9] | 0x[a-f0-9][a-f0-9][a-f0-9][a-f0-9] | \
		[a-f0-9][a-f0-9][a-f0-9] | [a-f0-9][a-f0-9][a-f0-9][a-f0-9])
			rootpart=0x${rootpart#0x}
			for class in /sys/class/block/*; do
				[ -r "$class/uevent" ] || continue
				MAJOR="" MINOR=""
				while read line; do
					export -n "$line"
				done < "$class/uevent"
				if [ -n "$MAJOR" ] && [ -n "$MINOR" ] && [ $((rootpart/256)) = $MAJOR -a $((rootpart%256)) = $MINOR ]; then
					uevent="$class/../uevent"
				fi
			done
		;;
	esac

	if [ -e "$uevent" ]; then
		while read line; do
			export -n "$line"
		done < "$uevent"
		export BOOTDEV_DISKSEQ=$DISKSEQ
		return 0
	fi

	return 1
}'''


HARDENED_GET_PARTITIONS = r'''get_partitions() { # <device> <filename>
	local disk="$1"
	local filename="$2"

	[ -b "$disk" -o -f "$disk" ] || {
		v "Disk $disk not found"
		return 1
	}

	v "Reading partition table from $filename..."

	local magic
	magic="$(dd if="$disk" bs=2 count=1 skip=255 2>/dev/null | hexdump -v -n 2 -e '1/1 "%02x"')"
	if [ "$magic" != "55aa" ]; then
		v "Invalid partition table on $disk"
		return 1
	fi

	rm -f "/tmp/partmap.$filename"

	local part
	if part_magic_efi "$disk"; then
		local fmt
		fmt="$(hexdump -v -n 16 -s 584 -e '16/1 "%02x"' "$disk" 2>/dev/null)"
		if [ "$fmt" != "02000000000000008000000080000000" ]; then
			v "Unsupported GPT header entry layout on $disk"
			return 1
		fi
		#export_partdevice will fail when partition number is greater than 15, as
		#the partition major device number is not equal to the disk major device number
		for part in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
			set -- $(hexdump -v -n 48 -s "$((0x380 + $part * 0x80))" -e '4/4 "%08x"" "4/4 "%08x"" "4/4 "0x%08X "' "$disk" 2>/dev/null)
			[ "$#" -ge 6 ] || continue

			local type="$1"
			local lba="$(( $(hex_le32_to_cpu $4) * 0x100000000 + $(hex_le32_to_cpu $3) ))"
			local end="$(( $(hex_le32_to_cpu $6) * 0x100000000 + $(hex_le32_to_cpu $5) ))"
			[ "$type" = "00000000000000000000000000000000" ] && continue
			[ "$end" -ge "$lba" ] && [ "$lba" -gt 0 ] || {
				rm -f "/tmp/partmap.$filename"
				v "Invalid GPT partition $part bounds on $disk"
				return 1
			}
			local num="$(( $end - $lba + 1 ))"

			printf "%2d %5d %7d\n" $part $lba $num >> "/tmp/partmap.$filename"
		done
	else
		for part in 1 2 3 4; do
			set -- $(hexdump -v -n 12 -s "$((0x1B2 + $part * 16))" -e '3/4 "0x%08X "' "$disk" 2>/dev/null)
			[ "$#" -ge 3 ] || continue

			local type="$(( $(hex_le32_to_cpu $1) % 256))"
			local lba="$(( $(hex_le32_to_cpu $2) ))"
			local num="$(( $(hex_le32_to_cpu $3) ))"

			[ $type -gt 0 ] || continue
			[ "$lba" -gt 0 ] && [ "$num" -gt 0 ] || {
				rm -f "/tmp/partmap.$filename"
				v "Invalid MBR partition $part bounds on $disk"
				return 1
			}

			printf "%2d %5d %7d\n" $part $lba $num >> "/tmp/partmap.$filename"
		done
	fi

	[ -s "/tmp/partmap.$filename" ] || {
		rm -f "/tmp/partmap.$filename"
		v "No valid partitions found on $disk"
		return 1
	}
	return 0
}'''


HARDENED_LEGACY_SDCARD_SH = r'''# MAOWRT_HARDENED_LEGACY_SDCARD
# Enforce unique boot disk selection, verify mounted root device consistency when available,
# and reject non-standard GPT layouts or untracked partitions in high GPT slots 16..128.
maowrt_check_disks() {
	local diskdev disk fmt slots majmin maj min mseq line
	export_bootdevice && export_partdevice diskdev 0 || return 1
	disk="/dev/$diskdev"
	if [ -r /proc/self/mountinfo ]; then
		majmin="$(awk '$5 == "/rom" { print $3; exit } $5 == "/" { root=$3 } END { if (root) print root }' /proc/self/mountinfo 2>/dev/null)"
		maj="${majmin%%:*}"
		min="${majmin#*:}"
		if [ -n "$maj" ] && [ "$maj" != "0" ] && [ -r "/sys/dev/block/${maj}:${min}/uevent" ]; then
			mseq=""
			while read line; do
				case "$line" in
					DISKSEQ=*) mseq="${line#DISKSEQ=}" ;;
				esac
			done < "/sys/dev/block/${maj}:${min}/uevent"
			if [ -n "$mseq" ] && [ -n "$BOOTDEV_DISKSEQ" ] && [ "$mseq" != "$BOOTDEV_DISKSEQ" ]; then
				v "Mounted root device (${maj}:${min}, diskseq=$mseq) mismatches selected boot disk ($disk, diskseq=$BOOTDEV_DISKSEQ)"
				return 1
			fi
		fi
	fi
	if part_magic_efi "$disk"; then
		fmt="$(hexdump -v -n 16 -s 584 -e '16/1 "%02x"' "$disk" 2>/dev/null)"
		[ "$fmt" = "02000000000000008000000080000000" ] || {
			v "Unsupported GPT entry layout on $disk"
			return 1
		}
		slots="$(hexdump -v -s 2944 -n 14464 -e '128/1 "%02x" "\n"' "$disk" 2>/dev/null)" || return 1
		printf '%s\n' "$slots" | awk '
			length($0) != 256 { bad=1 }
			substr($0, 1, 32) == "00000000000000000000000000000000" { next }
			NR == 113 && substr($0, 1, 32) == "4861682149646f6e744e656564454649" { next }
			{ bad=1 }
			END { exit (NR != 113 || bad) }
		' || {
			v "Unreadable GPT or untracked partition in slots 16..128 on $disk"
			return 1
		}
	fi
	return 0
}

legacy_sdcard_get_partitions() { # <image> <diskdev>
	rm -f /tmp/image.bs /tmp/partmap.image /tmp/partmap.bootdisk
	# bs=512b reads up to 256 KiB, enough for an MBR or a GPT header and entries
	v "Extract boot sector from the image"
	get_image_dd "$1" of=/tmp/image.bs count=1 bs=512b || {
		rm -f /tmp/image.bs
		return 1
	}

	get_partitions /tmp/image.bs image || {
		rm -f /tmp/image.bs /tmp/partmap.image
		return 1
	}
	rm -f /tmp/image.bs

	# Require both partition 1 (boot) and partition 2 (rootfs) with non-overlapping positive sectors
	awk '
		$1 == 1 { p1=1; s1=$2; n1=$3 }
		$1 == 2 { p2=1; s2=$2; n2=$3 }
		($2 < 34 || $3 <= 0) { bad=1 }
		END {
			if (bad || !p1 || !p2) exit 1
			if ((s1 + n1) <= s2 || (s2 + n2) <= s1) exit 0
			exit 1
		}
	' /tmp/partmap.image || {
		rm -f /tmp/partmap.image
		v "Image partition layout is invalid or overlapping"
		return 1
	}

	get_partitions "/dev/$2" bootdisk || {
		rm -f /tmp/partmap.image /tmp/partmap.bootdisk
		return 1
	}

	if [ -r "/sys/class/block/$2/size" ]; then
		local disk_cap
		read disk_cap < "/sys/class/block/$2/size" 2>/dev/null || disk_cap=""
		case "$disk_cap" in
			""|0|*[!0-9]*) ;;
			*)
				awk -v cap="$disk_cap" '($2 + $3) > cap { exit 1 }' /tmp/partmap.image || {
					rm -f /tmp/partmap.image /tmp/partmap.bootdisk
					v "Target disk /dev/$2 is too small for image partitions"
					return 1
				}
				;;
		esac
	fi

	return 0
}

# partitions on the disk which the image does not have
legacy_sdcard_extra_partitions() {
	awk 'NR == FNR { img[$1]; next } !($1 in img) { printf "%s ", $1 }' \
		/tmp/partmap.image /tmp/partmap.bootdisk
}

legacy_sdcard_check_image() {
	local file="$1"
	local diskdev diff extra

	maowrt_check_disks || {
		v "Unable to validate unique upgrade boot disk"
		return 1
	}
	export_bootdevice && export_partdevice diskdev 0 || {
		v "Unable to determine upgrade device"
		return 1
	}

	legacy_sdcard_get_partitions "$file" "$diskdev" || {
		rm -f /tmp/partmap.bootdisk /tmp/partmap.image
		return 1
	}

	#compare tables
	diff="$(grep -F -x -v -f /tmp/partmap.bootdisk /tmp/partmap.image)"
	extra="$(legacy_sdcard_extra_partitions)"

	rm -f /tmp/partmap.bootdisk /tmp/partmap.image

	# Writing the full image erases the extra partitions, so
	# legacy_sdcard_do_upgrade refuses that without sysupgrade -p. Report
	# it here already when sysupgrade itself runs the check, and return 74
	# so --force cannot get past it. procd and LuCI validate without
	# SAVE_PARTITIONS and must pass, or sysupgrade -p could never work.
	if [ -n "$extra" ]; then
		if [ "$SAVE_PARTITIONS" = "0" ] && [ -z "$FAILSAFE" ]; then
			echo "sysupgrade -p writes the full image, which erases partition(s)" >&2
			echo "${extra}on /dev/$diskdev." >&2
		elif [ -n "$diff" ]; then
			if [ -n "$FAILSAFE" ]; then
				notify_firmware_test_result "partition_layout" 0
				echo "Partition layout has changed. Writing the full image would erase" >&2
				echo "partition(s) ${extra}on /dev/$diskdev. sysupgrade -p is not supported" >&2
				echo "in failsafe mode, remove the partition(s) first." >&2
				return 74
			fi
			if [ "$SAVE_PARTITIONS" = "1" ]; then
				notify_firmware_test_result "partition_layout" 0
				echo "Partition layout has changed. Writing the full image would erase" >&2
				echo "partition(s) ${extra}on /dev/$diskdev. Use sysupgrade -p to erase them." >&2
				return 74
			fi
			return 0
		fi
	fi

	[ -n "$diff" ] || return 0

	notify_firmware_test_result "partition_layout" 1
	v "Partition layout has changed. Full image will be written."
	ask_bool 0 "Abort" && exit 1
	return 0
}

# Prints how to write the image: "full", "partitions" or "refuse"
legacy_sdcard_upgrade_mode() { # <image> <diskdev>
	local diff=1 extra=""

	rm -f /tmp/partmap.bootdisk /tmp/partmap.image
	if ! legacy_sdcard_get_partitions "$1" "$2" >&2; then
		v "Unable to validate partition tables for upgrade"
		echo refuse
		return 1
	fi

	[ -s /tmp/partmap.image ] && [ -s /tmp/partmap.bootdisk ] || {
		v "Missing parsed partition map"
		echo refuse
		return 1
	}

	#compare tables
	diff="$(grep -F -x -v -f /tmp/partmap.bootdisk /tmp/partmap.image)"
	extra="$(legacy_sdcard_extra_partitions)"

	if [ "$UPGRADE_OPT_SAVE_PARTITIONS" = "0" ]; then
		# sysupgrade -p
		echo full
	elif [ -n "$extra" ]; then
		if [ -n "$diff" ]; then
			v "Partition layout has changed. Refusing to erase partition(s) ${extra}on /dev/$2, use sysupgrade -p to erase them."
			echo refuse
		else
			echo partitions
		fi
	elif [ -n "$diff" ] || [ -z "$UPGRADE_OPT_SAVE_PARTITIONS" ]; then
		# failsafe passes no options and writes the full image
		echo full
	else
		echo partitions
	fi
}

legacy_sdcard_do_upgrade() {
	local diskdev partdev mode

	maowrt_check_disks || {
		v "Unable to validate unique upgrade boot disk"
		return 1
	}
	export_bootdevice && export_partdevice diskdev 0 || {
		v "Unable to determine upgrade device"
		return 1
	}

	sync

	mode="$(legacy_sdcard_upgrade_mode "$1" "$diskdev")"

	case "$mode" in
	full)
		get_image_dd "$1" of="/dev/$diskdev" bs=4096 conv=fsync || return 1

		# Separate removal and addition is necessary; otherwise, partition 1
		# will be missing if it overlaps with the old partition 2
		partx -d - "/dev/$diskdev" 2>/dev/null || true
		partx -a - "/dev/$diskdev" || return 1
		;;
	partitions)
		[ -s /tmp/partmap.image ] || return 1
		#iterate over each partition from the image and write it to the boot disk
		while read part start size; do
			[ -n "$part" ] || continue
			if export_partdevice partdev "$part"; then
				v "Writing image to /dev/$partdev..."
				get_image_dd "$1" of="/dev/$partdev" ibs="512" obs=1M skip="$start" count="$size" conv=fsync || return 1
			else
				v "Unable to find partition $part device; aborting upgrade."
				return 1
			fi
		done < /tmp/partmap.image

		if ! part_magic_efi "/dev/$diskdev"; then
			v "Writing new UUID to /dev/$diskdev..."
			get_image_dd "$1" of="/dev/$diskdev" bs=1 skip=440 count=4 seek=440 conv=fsync || return 1
		fi

		if type 'platform_legacy_sdcard_post_upgrade' >/dev/null 2>/dev/null; then
			platform_legacy_sdcard_post_upgrade "$diskdev" || return 1
		fi
		;;
	*)
		v "Upgrade aborted, nothing was written."
		return 1
		;;
	esac

	sync
	sleep 1
	return 0
}

legacy_sdcard_copy_config() {
	local partdev

	export_bootdevice && export_partdevice partdev 1 || return 1
	mkdir -p /boot
	if [ ! -f /boot/kernel.img ]; then
		mount -o rw,noatime "/dev/$partdev" /boot || return 1
	fi
	if ! cp -af "$UPGRADE_BACKUP" "/boot/$BACKUP_FILE"; then
		umount /boot 2>/dev/null || true
		return 1
	fi
	[ -s "/boot/$BACKUP_FILE" ] || {
		umount /boot 2>/dev/null || true
		return 1
	}
	sync
	umount /boot || return 1
	return 0
}
'''


HARDENED_ROCKCHIP_PLATFORM_SH = r'''REQUIRE_IMAGE_METADATA=1
RAMFS_COPY_BIN='fwtool tr head'
RAMFS_COPY_DATA='/etc/board.json'

# MAOWRT_HARDENED_ROCKCHIP_PLATFORM
maowrt_rockchip_validate_target() {
	local image="$1"
	local board dt_compat diskdev p1 p2 meta_file="/tmp/maowrt_rk_meta.$$"

	[ -n "$image" ] && [ -f "$image" ] && [ -r "$image" ] || {
		v "Rockchip upgrade: image file missing or unreadable"
		return 1
	}

	board="$(board_name 2>/dev/null)"
	[ -n "$board" ] || [ ! -r /tmp/sysinfo/board_name ] || read board < /tmp/sysinfo/board_name
	[ -n "$board" ] || {
		v "Rockchip upgrade: unable to determine board_name"
		return 1
	}

	if [ -e /sys/firmware/devicetree/base/compatible ]; then
		[ -r /sys/firmware/devicetree/base/compatible ] || {
			v "Rockchip upgrade: devicetree compatible unreadable"
			return 1
		}
		dt_compat="$(tr '\0' '\n' < /sys/firmware/devicetree/base/compatible 2>/dev/null | head -n 1)"
		if [ -z "$dt_compat" ] || [ "$dt_compat" != "$board" ]; then
			v "Rockchip upgrade: board_name ($board) mismatches devicetree compatible ($dt_compat)"
			return 1
		fi
	fi

	# Prevent cross-flashing standard NanoPi R4S onto R4S Enterprise Edition (which has 2-0051 MAC EEPROM) and vice versa
	case "$board" in
		friendlyarm,nanopi-r4s)
			if [ -e /sys/bus/i2c/devices/2-0051/eeprom ]; then
				v "Rockchip upgrade: detected I2C MAC EEPROM (2-0051); use NanoPi R4S Enterprise firmware instead"
				return 1
			fi
			;;
		friendlyarm,nanopi-r4s-enterprise)
			if [ ! -e /sys/bus/i2c/devices/2-0051/eeprom ]; then
				v "Rockchip upgrade: missing I2C MAC EEPROM (2-0051) required by NanoPi R4S Enterprise"
				return 1
			fi
			;;
	esac

	if [ -r /proc/mtd ]; then
		awk -F'"' 'NR > 1 && ($2 == "ubi" || $2 == "rootfs" || $2 == "kernel" || $2 == "firmware") { exit 1 }' /proc/mtd || {
			v "Rockchip upgrade: conflicting MTD system partition detected in /proc/mtd"
			return 1
		}
	fi

	if command -v fwtool >/dev/null 2>&1; then
		rm -f "$meta_file"
		if ! fwtool -q -i "$meta_file" "$image" 2>/dev/null || [ ! -s "$meta_file" ]; then
			rm -f "$meta_file"
			v "Rockchip upgrade: missing or invalid FWx0 image metadata"
			return 1
		fi
		if ! grep -Fq "\"$board\"" "$meta_file" 2>/dev/null; then
			rm -f "$meta_file"
			v "Rockchip upgrade: image metadata does not match board $board"
			return 1
		fi
		rm -f "$meta_file"
	fi

	maowrt_check_disks || {
		v "Rockchip upgrade: ambiguous or invalid boot disk"
		return 1
	}
	export_bootdevice && export_partdevice diskdev 0 || {
		v "Rockchip upgrade: unable to locate active boot disk"
		return 1
	}
	[ -b "/dev/$diskdev" ] || {
		v "Rockchip upgrade: /dev/$diskdev is not a block device"
		return 1
	}
	export_partdevice p1 1 && [ -b "/dev/$p1" ] || {
		v "Rockchip upgrade: boot partition 1 missing on /dev/$diskdev"
		return 1
	}
	export_partdevice p2 2 && [ -b "/dev/$p2" ] || {
		v "Rockchip upgrade: rootfs partition 2 missing on /dev/$diskdev"
		return 1
	}

	# Ensure image partition 1 leaves >= 16 MiB (32768 sectors; standard 65536 = 32 MiB) for Rockchip idbloader/U-Boot/ATF
	rm -f /tmp/rk_hdr.$$ /tmp/partmap.rk_hdr
	get_image_dd "$image" of="/tmp/rk_hdr.$$" count=1 bs=512b || {
		rm -f /tmp/rk_hdr.$$
		return 1
	}
	get_partitions "/tmp/rk_hdr.$$" rk_hdr || {
		rm -f /tmp/rk_hdr.$$ /tmp/partmap.rk_hdr
		return 1
	}
	rm -f /tmp/rk_hdr.$$
	awk '$1 == 1 { ok = ($2 >= 32768 && $3 >= 16384) } END { exit !ok }' /tmp/partmap.rk_hdr || {
		rm -f /tmp/partmap.rk_hdr
		v "Rockchip upgrade: image partition 1 overlaps Rockchip U-Boot area (< 16 MiB offset)"
		return 1
	}
	rm -f /tmp/partmap.rk_hdr

	return 0
}

platform_check_image() {
	[ "$#" -gt 1 ] && return 1
	maowrt_rockchip_validate_target "$1" || return 1
	legacy_sdcard_check_image "$1"
}

platform_copy_config() {
	local partdev

	export_bootdevice && export_partdevice partdev 1 || {
		v "Rockchip copy_config: unable to resolve boot partition 1"
		return 1
	}
	mkdir -p /mnt
	mount -t ext4 -o rw,noatime "/dev/$partdev" /mnt 2>/dev/null || \
		mount -o rw,noatime "/dev/$partdev" /mnt || {
		v "Rockchip copy_config: failed to mount /dev/$partdev"
		return 1
	}
	if ! cp -af "$UPGRADE_BACKUP" "/mnt/$BACKUP_FILE"; then
		umount /mnt 2>/dev/null || true
		return 1
	fi
	if [ ! -s "/mnt/$BACKUP_FILE" ]; then
		umount /mnt 2>/dev/null || true
		return 1
	fi
	sync
	umount /mnt || return 1
	return 0
}

platform_do_upgrade() {
	maowrt_rockchip_validate_target "$1" || return 1
	legacy_sdcard_do_upgrade "$1"
}
'''


HARDENED_X86_PLATFORM_SH = r'''RAMFS_COPY_BIN='grub-bios-setup grub-editenv tr'

# MAOWRT_HARDENED_X86_EFI_PLATFORM
find_partname_dev() {
	local partname="$1"
	local uevent dev
	for uevent in /sys/class/block/*/uevent; do
		grep -q "^PARTNAME=$partname\$" "$uevent" 2>/dev/null || continue
		dev=$(sed -n 's/^DEVNAME=//p' "$uevent")
		[ -n "$dev" ] && { echo "/dev/$dev"; return 0; }
	done
	return 1
}

is_onie_install() {
	grep -q '^PARTNAME=ONIE-BOOT$' /sys/class/block/*/uevent 2>/dev/null || return 1
	grep -q '^PARTNAME=OPENWRT-ROOT$' /sys/class/block/*/uevent 2>/dev/null || return 1
	return 0
}

maowrt_x86_has_bios_boot_part() {
	local disk="$1"
	local part type
	part_magic_efi "$disk" || return 1
	for part in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 128; do
		type="$(hexdump -v -n 16 -s "$((0x380 + $part * 0x80))" -e '16/1 "%02x"' "$disk" 2>/dev/null)"
		# GPT BIOS Boot Partition GUID 21686148-6449-6E6F-744E-656564454649 ("Hah!IdontNeedEFI")
		if [ "$type" = "4861682149646f6e744e656564454649" ]; then
			return 0
		fi
	done
	return 1
}

maowrt_x86_validate_efi_target() {
	local image="$1"
	local diskdev p1 p2

	[ -n "$image" ] && [ -f "$image" ] && [ -r "$image" ] || {
		v "x86_64 EFI upgrade: image missing or unreadable"
		return 1
	}

	if is_onie_install; then
		v "x86_64 EFI upgrade: ONIE switch installations are not supported by this UEFI disk image"
		return 1
	fi

	if [ ! -d /sys/firmware/efi ]; then
		v "x86_64 EFI upgrade: active UEFI boot (/sys/firmware/efi) is required; Legacy BIOS systems must not flash EFI image in-place"
		return 1
	fi

	case "$(get_magic_word "$image")" in
		eb48|eb63) ;;
		*)
			v "Invalid x86 boot sector magic"
			return 1
			;;
	esac

	if ! part_magic_efi "$image"; then
		v "Invalid image: expected GPT UEFI disk image"
		return 1
	fi

	maowrt_check_disks || {
		v "x86_64 EFI upgrade: ambiguous boot disk or unsupported GPT layout"
		return 1
	}
	export_bootdevice && export_partdevice diskdev 0 || {
		v "Unable to determine active boot disk"
		return 1
	}
	[ -b "/dev/$diskdev" ] || {
		v "/dev/$diskdev is not a block device"
		return 1
	}
	export_partdevice p1 1 && [ -b "/dev/$p1" ] || {
		v "Boot partition 1 missing on /dev/$diskdev"
		return 1
	}
	export_partdevice p2 2 && [ -b "/dev/$p2" ] || {
		v "Rootfs partition 2 missing on /dev/$diskdev"
		return 1
	}

	return 0
}

platform_check_image() {
	[ "$#" -gt 1 ] && return 1
	maowrt_x86_validate_efi_target "$1" || return 1
	legacy_sdcard_check_image "$1"
}

platform_copy_config() {
	local partdev parttype=ext4

	export_bootdevice && export_partdevice partdev 1 || {
		v "x86_64 copy_config: unable to resolve boot partition 1"
		return 1
	}
	part_magic_fat "/dev/$partdev" && parttype=vfat
	mkdir -p /mnt
	mount -t "$parttype" -o rw,noatime "/dev/$partdev" /mnt || {
		v "x86_64 copy_config: failed to mount /dev/$partdev"
		return 1
	}
	if ! cp -af "$UPGRADE_BACKUP" "/mnt/$BACKUP_FILE"; then
		umount /mnt 2>/dev/null || true
		return 1
	fi
	if [ ! -s "/mnt/$BACKUP_FILE" ]; then
		umount /mnt 2>/dev/null || true
		return 1
	fi
	sync
	umount /mnt || return 1
	return 0
}

platform_do_bootloader_upgrade() {
	local bootpart parttable=msdos parttype=ext4
	local diskdev="$1"

	export_partdevice bootpart 1 || return 1
	part_magic_fat "/dev/$bootpart" && parttype=vfat
	mkdir -p /tmp/boot
	mount -t "$parttype" -o rw,noatime "/dev/$bootpart" /tmp/boot || return 1

	if [ ! -s /tmp/boot/efi/boot/bootx64.efi ] || [ ! -s /tmp/boot/boot/vmlinuz ] || [ ! -s /tmp/boot/boot/grub/grub.cfg ]; then
		v "x86_64 bootloader check: missing bootx64.efi, vmlinuz, or grub.cfg on /dev/$bootpart"
		umount /tmp/boot 2>/dev/null || true
		return 1
	fi

	echo "(hd0) /dev/$diskdev" > /tmp/device.map
	part_magic_efi "/dev/$diskdev" && parttable=gpt

	if [ "$parttable" = "msdos" ] || maowrt_x86_has_bios_boot_part "/dev/$diskdev"; then
		if command -v grub-bios-setup >/dev/null 2>&1; then
			v "Upgrading hybrid BIOS bootloader on /dev/$diskdev..."
			if ! grub-bios-setup -m "/tmp/device.map" -d "/tmp/boot/boot/grub" -r "hd0,${parttable}1" "/dev/$diskdev"; then
				if [ ! -d /sys/firmware/efi ]; then
					umount /tmp/boot 2>/dev/null || true
					return 1
				fi
			fi
		fi
	fi

	sync
	umount /tmp/boot || return 1
	return 0
}

platform_legacy_sdcard_post_upgrade() {
	local diskdev="$1"
	local partdev parttype=ext4 new_uuid

	platform_do_bootloader_upgrade "$diskdev" || return 1
	part_magic_efi "/dev/$diskdev" || {
		v "x86_64 post_upgrade: target disk /dev/$diskdev is not GPT"
		return 1
	}

	export_partdevice partdev 1 || return 1
	part_magic_fat "/dev/$partdev" && parttype=vfat

	set -- $(dd if="/dev/$diskdev" bs=1 skip=1168 count=16 2>/dev/null | hexdump -v -e '8/1 "%02x "" "2/1 "%02x""-"6/1 "%02x"')
	[ "$#" -ge 9 ] || {
		v "x86_64 post_upgrade: failed to read GPT partition 2 GUID"
		return 1
	}
	new_uuid="$4$3$2$1-$6$5-$8$7-$9"
	case "$new_uuid" in
		00000000-0000-0000-0000-000000000000|"")
			v "x86_64 post_upgrade: empty GPT partition 2 GUID"
			return 1
			;;
		[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F])
			;;
		*)
			v "x86_64 post_upgrade: malformed GPT partition 2 GUID ($new_uuid)"
			return 1
			;;
	esac

	mkdir -p /mnt
	mount -t "$parttype" -o rw,noatime "/dev/$partdev" /mnt || return 1
	if [ ! -f /mnt/boot/grub/grub.cfg ] || ! sed -i "s/\(PARTUUID=\)[a-f0-9-]\+/\1${new_uuid}/ig" /mnt/boot/grub/grub.cfg; then
		umount /mnt 2>/dev/null || true
		return 1
	fi
	if ! grep -qi "PARTUUID=${new_uuid}" /mnt/boot/grub/grub.cfg; then
		umount /mnt 2>/dev/null || true
		return 1
	fi
	sync
	umount /mnt || return 1
	return 0
}

platform_do_upgrade() {
	maowrt_x86_validate_efi_target "$1" || return 1
	legacy_sdcard_do_upgrade "$1"
}
'''


X86_DEFAULT_NETWORK_CASE = """\t*)
\t\t# MAOWRT_X86_MULTIPORT_DEFAULT
\t\tlan_ifs=""
\t\tfor netdev in /sys/class/net/eth[0-9]*; do
\t\t\t[ -e "$netdev" ] || continue
\t\t\tifname="${netdev##*/}"
\t\t\t[ "$ifname" = "eth1" ] && continue
\t\t\tlan_ifs="${lan_ifs:+$lan_ifs }$ifname"
\t\tdone
\t\t[ -n "$lan_ifs" ] || lan_ifs="eth0"
\t\tif [ -e /sys/class/net/eth1 ]; then
\t\t\tucidef_set_interfaces_lan_wan "$lan_ifs" "eth1"
\t\telse
\t\t\tucidef_set_interface_lan "$lan_ifs"
\t\tfi
\t\t;;
esac"""


def replace_shell_func(text: str, fn_name: str, replacement: str) -> str:
    pat = re.compile(rf"(?ms)^{re.escape(fn_name)}\(\)\s*\{{.*?^\}}")
    m = pat.search(text)
    if not m:
        raise RuntimeError(f"Function {fn_name}() not found")
    return text[: m.start()] + replacement + text[m.end() :]


def main() -> int:
    # 1. Harden do_stage2
    p_stage2 = Path("package/base-files/files/lib/upgrade/do_stage2")
    if p_stage2.is_file():
        p_stage2.write_text(HARDENED_DO_STAGE2, encoding="utf-8")
        p_stage2.chmod(0o755)

    # 2. Harden common.sh (export_bootdevice + get_image_dd + get_partitions)
    p_common = Path("package/base-files/files/lib/upgrade/common.sh")
    if not p_common.is_file():
        raise RuntimeError("Missing package/base-files/files/lib/upgrade/common.sh")
    ctxt = p_common.read_text(encoding="utf-8")
    ctxt = replace_shell_func(ctxt, "export_bootdevice", HARDENED_EXPORT_BOOTDEVICE)
    ctxt = replace_shell_func(ctxt, "get_image_dd", HARDENED_GET_IMAGE_DD)
    ctxt = replace_shell_func(ctxt, "get_partitions", HARDENED_GET_PARTITIONS)
    p_common.write_text(ctxt, encoding="utf-8")

    # 3. Harden legacy-sdcard.sh
    p_sdcard = Path("package/base-files/files/lib/upgrade/legacy-sdcard.sh")
    if not p_sdcard.is_file():
        raise RuntimeError("Missing package/base-files/files/lib/upgrade/legacy-sdcard.sh")
    p_sdcard.write_text(HARDENED_LEGACY_SDCARD_SH, encoding="utf-8")

    # 4. Harden Rockchip armv8 platform.sh
    p_rk_plat = Path("target/linux/rockchip/armv8/base-files/lib/upgrade/platform.sh")
    if p_rk_plat.is_file():
        p_rk_plat.write_text(HARDENED_ROCKCHIP_PLATFORM_SH, encoding="utf-8")

    # 5. Harden x86 platform.sh & multi-port default 02_network
    p_x86_plat = Path("target/linux/x86/base-files/lib/upgrade/platform.sh")
    if p_x86_plat.is_file():
        p_x86_plat.write_text(HARDENED_X86_PLATFORM_SH, encoding="utf-8")

    p_x86_net = Path("target/linux/x86/base-files/etc/board.d/02_network")
    if p_x86_net.is_file():
        ntxt = p_x86_net.read_text(encoding="utf-8")
        if "MAOWRT_X86_MULTIPORT_DEFAULT" not in ntxt:
            if "\nesac\nboard_config_flush" not in ntxt:
                raise RuntimeError("Unexpected structure in target/linux/x86/base-files/etc/board.d/02_network")
            ntxt = ntxt.replace(
                "\nesac\nboard_config_flush",
                "\n" + X86_DEFAULT_NETWORK_CASE + "\nboard_config_flush",
                1,
            )
            p_x86_net.write_text(ntxt, encoding="utf-8")

    # 6. Patch target/linux/x86/image/Makefile so combined-efi builds repair & verify backup GPT before gzip compression
    p_x86_img_mk = Path("target/linux/x86/image/Makefile")
    if p_x86_img_mk.is_file():
        import shutil

        gpt_helper_src = Path(__file__).resolve().parent / "fix_x86_efi_backup_gpt.py"
        gpt_helper_dst = p_x86_img_mk.parent / "fix_x86_efi_backup_gpt.py"
        shutil.copyfile(gpt_helper_src, gpt_helper_dst)
        gpt_helper_dst.chmod(0o755)
        mk_txt = p_x86_img_mk.read_text(encoding="utf-8")
        if "fix_x86_efi_backup_gpt.py" not in mk_txt:
            anchor = '\t\t-r "hd0,$(if $(filter $(1),efi),gpt1,msdos1)" \\\n\t\t$@\nendef'
            if anchor not in mk_txt:
                raise RuntimeError("Unexpected Build/grub-install block in target/linux/x86/image/Makefile")
            hook = (
                '\t\t-r "hd0,$(if $(filter $(1),efi),gpt1,msdos1)" \\\n'
                "\t\t$@\n"
                '\t$(if $(filter $(1),efi),python3 $(CURDIR)/fix_x86_efi_backup_gpt.py "$@")\n'
                "endef"
            )
            p_x86_img_mk.write_text(mk_txt.replace(anchor, hook, 1), encoding="utf-8")

    # Syntax-check all modified shell files with /bin/sh -n
    for sp in (p_stage2, p_common, p_sdcard, p_rk_plat, p_x86_plat, p_x86_net):
        if sp.is_file():
            subprocess.run(["/bin/sh", "-n", str(sp)], check=True)

    print("[VIKINGYFY-DISK-OWRT] Hardened do_stage2, common.sh, legacy-sdcard.sh, rockchip & x86 platform.sh + x86 backup-GPT hook + multi-port x86 02_network.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
