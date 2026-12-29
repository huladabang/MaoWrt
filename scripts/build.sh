#!/usr/bin/env bash
# =====================================================================
# MaoWrt Unified Build & Verification Script (scripts/build.sh)
# Runs inside Ubuntu 24.04 environment (local Lima VM or GitHub Actions)
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAOWRT_ROOT="${MAOWRT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
DEVICES_JSON="$MAOWRT_ROOT/devices.json"
WORKDIR="${WORKDIR:-/workdir}"
DL_CACHE_DIR="${DL_CACHE_DIR:-$MAOWRT_ROOT/cache/dl}"
CCACHE_DIR="${CCACHE_DIR:-$WORKDIR/.ccache}"

SLUG="${1:-}"
CLEAN_OTHER="${CLEAN_OTHER:-0}"
SKIP_FEEDS="${SKIP_FEEDS:-0}"
export GOPROXY="${GOPROXY:-https://goproxy.cn,direct}"

if [ -z "$SLUG" ]; then
  echo "Usage: $0 <device-slug>   (e.g. cudy-tr3000 | oray-x1pro | 7dr7299 | netcore-n30-pro | netcore-n60-pro | tenda-be7200-ultra)" >&2
  exit 1
fi

export TZ="Asia/Shanghai"
mkdir -p "$WORKDIR" "$DL_CACHE_DIR" "$CCACHE_DIR" "$MAOWRT_ROOT/output"

# Parse device metadata from devices.json
eval "$(python3 - "$DEVICES_JSON" "$SLUG" <<'PY'
import json, shlex, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
dev = next((d for d in data["devices"] if d["slug"] == sys.argv[2]), None)
if not dev:
    sys.exit(f"Device slug not found: {sys.argv[2]}")
for k, v in dev.items():
    if isinstance(v, bool):
        v_str = "1" if v else "0"
    else:
        v_str = str(v)
    print(f"DEV_{k.upper()}={shlex.quote(v_str)}")
PY
)"

SRC_DIR="$WORKDIR/src-${DEV_SOURCE_GROUP}"
OUT_DIR="$MAOWRT_ROOT/output/${DEV_SLUG}"
BUILD_DATE="$(date +'%Y.%m.%d')"
BUILD_STAMP="$(date +'%Y.%m.%d-%H%M')"
MAOWRT_VER="${MAOWRT_VER:-v${BUILD_DATE}}"

echo "=================================================================="
echo " MaoWrt Builder :: ${DEV_NAME} (${DEV_SLUG})"
echo " Source Group   :: ${DEV_SOURCE_GROUP} -> ${SRC_DIR}"
echo " Repo / Branch  :: ${DEV_REPO} @ ${DEV_BRANCH} (${DEV_COMMIT:-HEAD})"
echo " Profile        :: ${DEV_TARGET}/${DEV_SUBTARGET} :: ${DEV_DEVICE_PROFILE}"
echo " USB Lite       :: ${DEV_USB_LITE}"
echo "=================================================================="

# Optional disk cleanup of other source groups when free space on WORKDIR < 38 GiB
FREE_KB="$(df -Pk "$WORKDIR" | awk 'NR==2 {print $4}')"
FREE_GIB="$((FREE_KB / 1024 / 1024))"
echo "[DISK] Available on $WORKDIR: ${FREE_GIB} GiB"
if [ "$CLEAN_OTHER" = "1" ] || [ "$FREE_GIB" -lt 26 ]; then
  SRC_REAL="$(realpath -m "$SRC_DIR" 2>/dev/null || echo "$SRC_DIR")"
  for d in "$WORKDIR"/src-*; do
    [ -e "$d" ] || [ -L "$d" ] || continue
    D_REAL="$(realpath -m "$d" 2>/dev/null || echo "$d")"
    if [ "$d" != "$SRC_DIR" ] && [ "$D_REAL" != "$SRC_REAL" ]; then
      echo "[DISK] Freeing space from inactive source tree: $d"
      rm -rf "$d"
    fi
  done
  command -v fstrim >/dev/null 2>&1 && sudo -n fstrim -av 2>/dev/null || true
  FREE_KB="$(df -Pk "$WORKDIR" | awk 'NR==2 {print $4}')"
  echo "[DISK] Available after cleanup: $((FREE_KB / 1024 / 1024)) GiB"
fi

# 1. Clone or update upstream OpenWrt/ImmortalWrt source tree
if [ ! -d "$SRC_DIR/.git" ]; then
  echo "[1/7] Cloning ${DEV_REPO} (${DEV_BRANCH})..."
  git clone --branch "$DEV_BRANCH" --single-branch --filter=blob:none "$DEV_REPO" "$SRC_DIR"
else
  echo "[1/7] Reusing existing source tree ${SRC_DIR}..."
  git -C "$SRC_DIR" checkout -- target/linux package/base-files package/network/config/wifi-scripts package/emortal package/boot package/mtk package/kernel/linux feeds.conf.default include/ 2>/dev/null || true
fi
SRC_DIR="$(cd -P "$SRC_DIR" && pwd)"

if [ -n "$DEV_COMMIT" ]; then
  CURRENT_HEAD="$(git -C "$SRC_DIR" rev-parse HEAD)"
  if [ "$CURRENT_HEAD" != "$DEV_COMMIT" ]; then
    git -C "$SRC_DIR" fetch --filter=blob:none origin "$DEV_COMMIT"
    git -C "$SRC_DIR" checkout --detach "$DEV_COMMIT"
  fi
fi
SRC_REV="$(git -C "$SRC_DIR" rev-parse --short=9 HEAD)"
echo "[SOURCE] Checked out revision: ${SRC_REV}"

# Link shared persistent dl/ directory AFTER preserving any git-tracked proprietary SDK tarballs in dl/
if [ -d "$SRC_DIR/dl" ] && [ ! -L "$SRC_DIR/dl" ]; then
  cp -a "$SRC_DIR/dl/." "$DL_CACHE_DIR/" 2>/dev/null || true
  rm -rf "$SRC_DIR/dl"
fi
if [ ! -L "$SRC_DIR/dl" ]; then
  ln -s "$DL_CACHE_DIR" "$SRC_DIR/dl"
fi
if git -C "$SRC_DIR" ls-tree -d HEAD dl >/dev/null 2>&1; then
  rm -rf /tmp/maowrt-git-dl
  mkdir -p /tmp/maowrt-git-dl
  if git -C "$SRC_DIR" archive HEAD dl 2>/dev/null | tar -x -C /tmp/maowrt-git-dl 2>/dev/null; then
    [ -d /tmp/maowrt-git-dl/dl ] && cp -an /tmp/maowrt-git-dl/dl/. "$DL_CACHE_DIR/" 2>/dev/null || true
  fi
  rm -rf /tmp/maowrt-git-dl
fi

# 2. Configure feeds (add official iStore feed) & update/install feeds
cd "$SRC_DIR"
if [ "$SKIP_FEEDS" = "1" ] && [ -d "$SRC_DIR/feeds/packages" ] && [ -d "$SRC_DIR/package/maofan/luci-theme-maofan" ]; then
  echo "[2/7 & 3/7] SKIP_FEEDS=1: Reusing already-prepared feeds & MaoFan packages..."
else
  echo "[2/7] Updating & installing feeds (including iStore)..."
  grep -q '^src-git istore ' feeds.conf.default || \
    echo 'src-git istore https://github.com/linkease/istore.git;main' >> feeds.conf.default

  ./scripts/feeds update -a
  if [ -f feeds/packages/lang/rust/Makefile ]; then
    sed -i 's/ci-llvm=true/ci-llvm=false/g' feeds/packages/lang/rust/Makefile || true
  fi
  if [ -f feeds/packages/libs/gnutls/Makefile ] && ! grep -q -- '--without-tpm2' feeds/packages/libs/gnutls/Makefile; then
    sed -i '/package.mk/a CONFIGURE_ARGS += --without-tpm2' feeds/packages/libs/gnutls/Makefile || true
  fi
  if [ -d feeds/luci/collections ]; then
    find feeds/luci/collections -type f -name "Makefile" -exec sed -i "/attendedsysupgrade/d" {} + 2>/dev/null || true
  fi
  ./scripts/feeds install -a

  # Backport luci-app-filemanager from upstream LuCI if missing in current branch's LuCI feed
  if [ ! -d feeds/luci/applications/luci-app-filemanager ] && [ ! -d package/luci-app-filemanager ]; then
    echo "[FEEDS] Fetching lightweight luci-app-filemanager from upstream openwrt/luci..."
    rm -rf /tmp/luci-filemanager-sparse
    git clone --depth=1 --filter=blob:none --sparse https://github.com/openwrt/luci.git /tmp/luci-filemanager-sparse
    git -C /tmp/luci-filemanager-sparse sparse-checkout set applications/luci-app-filemanager
    cp -a /tmp/luci-filemanager-sparse/applications/luci-app-filemanager package/luci-app-filemanager
    rm -rf /tmp/luci-filemanager-sparse
  fi

  # 3. Integrate latest MaoFan Core Ecosystem (Theme + Dashboard + STUN + Gateway + Quark Lite)
  echo "[3/7] Pulling latest MaoFan Core Ecosystem packages..."
  rm -rf package/maofan /tmp/maofan-pkgs
  mkdir -p package/maofan /tmp/maofan-pkgs

  git clone --depth=1 https://github.com/huladabang/luci-theme-maofan.git /tmp/maofan-pkgs/luci-theme-maofan
  cp -a /tmp/maofan-pkgs/luci-theme-maofan/packages/luci-theme-maofan package/maofan/
  cp -a /tmp/maofan-pkgs/luci-theme-maofan/packages/luci-app-maofan package/maofan/
  cp -a /tmp/maofan-pkgs/luci-theme-maofan/packages/maofan-data package/maofan/
  cp -a /tmp/maofan-pkgs/luci-theme-maofan/packages/maofan-stun package/maofan/

  git clone --depth=1 https://github.com/huladabang/luci-app-device-gateway.git /tmp/maofan-pkgs/luci-app-device-gateway
  cp -a /tmp/maofan-pkgs/luci-app-device-gateway package/maofan/luci-app-device-gateway

  git clone --depth=1 https://github.com/huladabang/openlist-quark-lite.git /tmp/maofan-pkgs/openlist-quark-lite
  cp -a /tmp/maofan-pkgs/openlist-quark-lite/quark-webdav-lite package/maofan/quark-webdav-lite

  rm -rf /tmp/maofan-pkgs
fi

# Ensure Tokisaki-Galaxy/luci-app-tailscale-community is integrated without colliding with upstream feeds
if [ -d feeds/luci/applications/luci-app-tailscale-community ]; then
  echo "[FEEDS] Using upstream feeds/luci/applications/luci-app-tailscale-community..."
  rm -rf package/custom/luci-app-tailscale-community
  [ -L package/feeds/luci/luci-app-tailscale-community ] || ./scripts/feeds install luci-app-tailscale-community
elif [ ! -d package/custom/luci-app-tailscale-community ] || ! grep -q '^PKG_VERSION:=' package/custom/luci-app-tailscale-community/Makefile; then
  echo "[FEEDS] Cloning Tokisaki-Galaxy/luci-app-tailscale-community (master) -> package/custom/luci-app-tailscale-community..."
  rm -rf /tmp/luci-tailscale-community package/custom/luci-app-tailscale-community
  git clone --depth=1 --branch master https://github.com/Tokisaki-Galaxy/luci-app-tailscale-community.git /tmp/luci-tailscale-community
  TS_EPOCH="$(git -C /tmp/luci-tailscale-community log -1 --format=%ct)"
  TS_SHA="$(git -C /tmp/luci-tailscale-community rev-parse --short=7 HEAD)"
  TS_VER="$(date -u -d "@${TS_EPOCH}" +'%Y.%m.%d')~${TS_SHA}"
  mkdir -p package/custom
  cp -a /tmp/luci-tailscale-community/luci-app-tailscale-community package/custom/luci-app-tailscale-community
  sed -i "/^LUCI_PKGARCH:=all/a PKG_VERSION:=${TS_VER}\nPKG_RELEASE:=1\nPKG_BUILD_DEPENDS:=luci-base/host" package/custom/luci-app-tailscale-community/Makefile
  rm -rf /tmp/luci-tailscale-community
fi

# Ensure package/emortal/autosamba is present (for forks like VIKINGYFY that omit autosamba from package/emortal)
if [ ! -d package/emortal/autosamba ]; then
  echo "[FEEDS] Fetching lightweight package/emortal/autosamba from official immortalwrt/immortalwrt..."
  mkdir -p package/emortal/autosamba/files
  curl -fsSL "https://raw.githubusercontent.com/immortalwrt/immortalwrt/master/package/emortal/autosamba/Makefile" -o package/emortal/autosamba/Makefile
  curl -fsSL "https://raw.githubusercontent.com/immortalwrt/immortalwrt/master/package/emortal/autosamba/files/20-smb" -o package/emortal/autosamba/files/20-smb
  chmod 0755 package/emortal/autosamba/files/20-smb
fi
# Prevent upstream autosamba 20-smb from blocking procd hotplug queue (26 x 30s sleep on internal eMMC mmcblk* partitions!)
if [ -f package/emortal/autosamba/files/20-smb ]; then
  sed -i '/mmcblk\*);;/d; /^[[:space:]]*wait_for_init[[:space:]]*$/d' package/emortal/autosamba/files/20-smb
fi

# 4. Apply targeted upstream slimming & device cleanups
echo "[4/7] Applying MaoWrt slimming & platform fixups..."
# Prevent interactive Kconfig stdin hang when u-boot.mk runs 'make oldconfig' after UBOOT_CUSTOMIZE_CONFIG (e.g. uboot-airoha DM_RNG -> CMD_RNG)
if [ -f include/u-boot.mk ]; then
  sed -i 's/ oldconfig)$/ olddefconfig)/' include/u-boot.mk
fi
# Always enable subdir.mk rebuild_check so Step 8 hollowed dirs (marked with .autoremove) auto-clean & unpack
# whenever subpackage flags or TARGET_DEPENDENT bin/targets/*/*/packages paths change, without toggling CONFIG_AUTOREMOVE
if [ -f include/subdir.mk ]; then
  sed -i 's/^ifdef CONFIG_AUTOREMOVE$/ifneq (1,0)/' include/subdir.mk
fi

# Remove dead +e2fsprogs and +kmod-usb-storage-extras dependencies from emortal/automount (and migrate +kmod-fs-ntfs -> +kmod-fs-ntfs3 for Linux 6.18+)
if [ -f package/emortal/automount/Makefile ]; then
  sed -i '/+e2fsprogs/d; /kmod-usb-storage-extras/d; s/+kmod-fs-ntfs$/+kmod-fs-ntfs3/' package/emortal/automount/Makefile
fi

# Remove unnecessary +kmod-fs-btrfs dependency from 237's luci-app-turboacc-mtk (~1MB saved)
if [ -f package/mtk/applications/luci-app-turboacc-mtk/Makefile ]; then
  sed -i 's/+kmod-fs-btrfs //g' package/mtk/applications/luci-app-turboacc-mtk/Makefile
fi

# On 237 openwrt-24.10-6.6, apply Oray X1 Pro board support, clean conflicting open-source mt76 packages,
# and fix TR3000/X1Pro nand_do_upgrade in platform.sh
if [ "$DEV_SOURCE_GROUP" = "237-2410-6.6" ] && [ -f target/linux/mediatek/image/filogic.mk ]; then
  python3 "$MAOWRT_ROOT/patches/237-2410-6.6/apply_237_fixes.py" "$MAOWRT_ROOT"
fi

# On 237 mt798x-mt799x-6.6-mtwifi, add Tenda BE7200 Ultra / BE12 Pro (MT7987A + MT7992E closed-source Wi-Fi 7)
if [ "$DEV_SOURCE_GROUP" = "237-mtwifi7-6.6" ] && [ -f target/linux/mediatek/image/filogic.mk ]; then
  python3 "$MAOWRT_ROOT/patches/237-mtwifi7-6.6/apply_237_mtwifi7_fixes.py" "$MAOWRT_ROOT"
fi

# On VIKINGYFY Airoha PON (AN7581 / AN7583), fix nand_find_volume empty-stdout exit-0 bypass in
# airoha_require_ubi_layout() and run layout validation in both platform_check_image and platform_do_upgrade
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-airoha-pon" ] && [ -d target/linux/airoha ]; then
  python3 "$MAOWRT_ROOT/patches/vikingyfy-airoha-pon/apply_vikingyfy_airoha_pon_fixes.py"
fi

# On VIKINGYFY MediaTek OpenWrt 2026 (mt7622 / filogic), apply e2fsprogs slimming & dual-stage UBI/eMMC layout guards
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-mtk-owrt" ] && [ -d target/linux/mediatek ]; then
  python3 "$MAOWRT_ROOT/patches/vikingyfy-mtk-owrt/apply_vikingyfy_mtk_owrt_fixes.py"
fi

# On VIKINGYFY Disk/SD/eMMC OpenWrt 2026 (x86/64 UEFI & rockchip/armv8), harden disk writers, partition checks, & dual-stage Fail-Closed guards
if { [ "$DEV_SOURCE_GROUP" = "vikingyfy-x86-owrt" ] || [ "$DEV_SOURCE_GROUP" = "vikingyfy-rockchip-owrt" ]; } && [ -f package/base-files/files/lib/upgrade/legacy-sdcard.sh ]; then
  python3 "$MAOWRT_ROOT/patches/vikingyfy-disk-owrt/apply_vikingyfy_disk_owrt_fixes.py"
fi

# On VIKINGYFY Qualcomm IPQ50xx OpenWrt 2026 (owrt), enforce strict board_name isolation & dual-stage Fail-Closed layout guards
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-qualcommax-owrt" ] && [ -d target/linux/qualcommax/ipq50xx ]; then
  python3 "$MAOWRT_ROOT/patches/vikingyfy-qualcommax-owrt/apply_vikingyfy_qualcommax_owrt_fixes.py"
fi

# On VIKINGYFY qualcommax (IPQ60xx / IPQ807x / IPQ50xx ath11k + nss_offload=1), fix open Wi-Fi
# (encryption='none') peer authorization in NSS wifili on IEEE80211_STA_AUTHORIZED transitions,
# auto-detect active UBI MTD slot (rootfs vs rootfs_1) on ipq60xx NAND boards (Redmi AX5 / 360 V6),
# and restrict 991_set-network.sh IPv6/ULA initialization strictly to brand-new clean installs
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-qualcommax" ] && [ -d package/kernel/mac80211/patches/nss/ath11k ]; then
  python3 "$MAOWRT_ROOT/patches/vikingyfy-qualcommax/apply_vikingyfy_qualcommax_fixes.py" "$MAOWRT_ROOT"
  python3 - <<'PY'
from pathlib import Path

p = Path("target/linux/qualcommax/ipq60xx/base-files/lib/upgrade/platform.sh")
if p.is_file():
    txt = p.read_text(encoding="utf-8")
    old_tail = "\tnetgear,wax214|\\\n\tqihoo,360v6)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;"
    slot_detect = (
        "\tnetgear,wax214|\\\n\tqihoo,360v6)\n"
        "\t\tif [ -e /sys/class/ubi/ubi0/mtd_num ]; then\n"
        "\t\t\tactive_mtd=\"$(cat /sys/class/ubi/ubi0/mtd_num 2>/dev/null)\"\n"
        "\t\t\tactive_name=\"$(cat /sys/class/mtd/mtd${active_mtd}/name 2>/dev/null)\"\n"
        "\t\t\tcase \"$active_name\" in\n"
        "\t\t\t\trootfs|rootfs_1) CI_UBIPART=\"$active_name\" ;;\n"
        "\t\t\tesac\n"
        "\t\tfi\n"
        "\t\tnand_do_upgrade \"$1\"\n\t\t;;"
    )
    if "active_mtd=" not in txt and old_tail in txt:
        p.write_text(txt.replace(old_tail, slot_detect, 1), encoding="utf-8")

net_init = Path("target/linux/qualcommax/base-files/etc/uci-defaults/991_set-network.sh")
if net_init.is_file():
    ntxt = net_init.read_text(encoding="utf-8")
    guard = (
        "# Only apply fresh IPv6/ULA defaults when creating a brand-new configuration\n"
        "if [ ! -f /tmp/maowrt/fresh_install ] || [ -f /tmp/maowrt/restored_from_sysupgrade ]; then\n"
        "\texit 0\n"
        "fi\n"
    )
    if "/tmp/maowrt/fresh_install" not in ntxt:
        ntxt = ntxt.replace("#!/bin/sh\n", "#!/bin/sh\n\n" + guard, 1)
        net_init.write_text(ntxt, encoding="utf-8")
PY
fi

# 7DR7299 CPU frequency display polish
if [ "$DEV_SLUG" = "7dr7299" ] && [ -f package/emortal/autocore/files/generic/cpuinfo ]; then
  grep -q 'filogic_a73' package/emortal/autocore/files/generic/cpuinfo || \
    sed -i '/"mediatek"\/\*|"mvebu"\/\*)/i "mediatek/filogic_a73")\n\tcpu_freq="1.8GHz" ;;' \
      package/emortal/autocore/files/generic/cpuinfo
fi

# Base-files LAN IP 192.168.6.1, empty initial root password, & exact preinit fresh-vs-restored markers
sed -i 's/192\.168\.[0-9]*\.[0-9]*/192.168.6.1/g' package/base-files/files/bin/config_generate
sed -i -E 's|^root:[^:]*:|root::|' package/base-files/files/etc/shadow
python3 - <<'PY'
from pathlib import Path

mount_root = Path("package/base-files/files/lib/preinit/80_mount_root")
if mount_root.is_file():
    mtxt = mount_root.read_text(encoding="utf-8")
    anchor = 'echo "- config restore -"\n'
    marker_cmd = '\t\tmkdir -p /tmp/maowrt && echo 1 > /tmp/maowrt/restored_from_sysupgrade\n'
    if anchor in mtxt and "/tmp/maowrt/restored_from_sysupgrade" not in mtxt:
        mount_root.write_text(mtxt.replace(anchor, anchor + marker_cmd, 1), encoding="utf-8")

cfg_gen = Path("package/base-files/files/bin/config_generate")
if cfg_gen.is_file():
    ctxt = cfg_gen.read_text(encoding="utf-8")
    anchor = "[ -s /etc/config/network -a -s /etc/config/system ] && exit 0\n"
    fresh_blk = (
        "if [ ! -f /tmp/maowrt/restored_from_sysupgrade ] && [ ! -f /etc/maowrt_initialized ]; then\n"
        "\tmkdir -p /tmp/maowrt\n"
        "\techo 1 > /tmp/maowrt/fresh_install\n"
        "fi\n"
    )
    if anchor in ctxt and "/tmp/maowrt/fresh_install" not in ctxt:
        cfg_gen.write_text(ctxt.replace(anchor, anchor + fresh_blk, 1), encoding="utf-8")

sysupg_conf = Path("package/base-files/files/etc/sysupgrade.conf")
if sysupg_conf.is_file():
    stxt = sysupg_conf.read_text(encoding="utf-8")
    if "/etc/maowrt_initialized" not in stxt.splitlines():
        if not stxt.endswith("\n"):
            stxt += "\n"
        sysupg_conf.write_text(stxt + "/etc/maowrt_initialized\n", encoding="utf-8")
PY

# Default Wi-Fi SSIDs -> MaoWrt-2.4G / MaoWrt-5G (/ MaoWrt-6G), open by default:
# 1) 237 proprietary mtwifi-cfg (MT7981 / MT7986 / MT7988+MT7992)
if [ -f package/mtk/applications/mtwifi-cfg/files/mtwifi.sh ]; then
  sed -i \
    -e 's/ImmortalWrt-2\.4G/MaoWrt-2.4G/g' \
    -e 's/ImmortalWrt-5G/MaoWrt-5G/g' \
    -e 's/ImmortalWrt-6G/MaoWrt-6G/g' \
    -e 's/OpenWrt-2\.4G/MaoWrt-2.4G/g' \
    -e 's/OpenWrt-5G/MaoWrt-5G/g' \
    package/mtk/applications/mtwifi-cfg/files/mtwifi.sh
fi
# On VIKINGYFY qualcommbe (ipq95xx / ipq53xx), auto-detect active UBI MTD slot (rootfs vs rootfs_1)
# so in-system LuCI sysupgrade works on BOTH dual-slot NAND and expanded single-slot U-Boot,
# and align GL-BE6500 sysupgrade-tar BOARD_NAME with its DTB compatible[0] ('gl.inet,gl-be6500')
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-qualcommbe" ]; then
  python3 - <<'PY'
from pathlib import Path

ipq53_mk = Path("target/linux/qualcommbe/image/ipq53xx.mk")
if ipq53_mk.is_file():
    mk_txt = ipq53_mk.read_text(encoding="utf-8")
    target_gl = "\tDEVICE_MODEL := GL-BE6500\n"
    if target_gl in mk_txt and "BOARD_NAME := gl.inet_gl-be6500" not in mk_txt:
        ipq53_mk.write_text(
            mk_txt.replace(target_gl, target_gl + "\tBOARD_NAME := gl.inet_gl-be6500\n", 1),
            encoding="utf-8",
        )

slot_detect = (
    "\t\tif [ -e /sys/class/ubi/ubi0/mtd_num ]; then\n"
    "\t\t\tactive_mtd=\"$(cat /sys/class/ubi/ubi0/mtd_num 2>/dev/null)\"\n"
    "\t\t\tactive_name=\"$(cat /sys/class/mtd/mtd${active_mtd}/name 2>/dev/null)\"\n"
    "\t\t\tcase \"$active_name\" in\n"
    "\t\t\t\trootfs|rootfs_1) CI_UBIPART=\"$active_name\" ;;\n"
    "\t\t\tesac\n"
    "\t\tfi\n"
)

for rel, old_blk, head in [
    (
        "target/linux/qualcommbe/ipq95xx/base-files/lib/upgrade/platform.sh",
        "\txiaomi,be10000|\\\n\txiaomi,be10000-es)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;",
        "\txiaomi,be10000|\\\n\txiaomi,be10000-es)\n",
    ),
    (
        "target/linux/qualcommbe/ipq53xx/base-files/lib/upgrade/platform.sh",
        "\txiaomi,be6500|\\\n\txiaomi,be3600-pro-wired-*)\n\t\tnand_do_upgrade \"$1\"\n\t\t;;",
        "\txiaomi,be6500|\\\n\txiaomi,be3600-pro-wired-*)\n",
    ),
]:
    p = Path(rel)
    if p.is_file():
        txt = p.read_text(encoding="utf-8")
        if "active_mtd=" not in txt and old_blk in txt:
            p.write_text(txt.replace(old_blk, head + slot_detect + "\t\tnand_do_upgrade \"$1\"\n\t\t;;"), encoding="utf-8")
PY
fi

# 2) Mainline mac80211 wifi-scripts (immortalwrt/master & VIKINGYFY qualcommax/qualcommbe)
if [ -f package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc ]; then
  python3 - "$DEV_SOURCE_GROUP" "$DEV_SLUG" <<'PY'
import sys
from pathlib import Path

src_group = sys.argv[1]
dev_slug = sys.argv[2]
has_vht_iot = dev_slug in ("xiaomi-ax3600", "xiaomi-ax9000", "xiaomi-ax6000")
p = Path("package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc")
txt = p.read_text(encoding="utf-8")
# 2a) Legacy stdout-UCI mac80211.uc (immortalwrt/master & VIKINGYFY main)
# On Xiaomi Wi-Fi 6 boards with an auxiliary 1x1 ath10k VHT AIoT radio (AX3600/AX9000 QCA9887)
# park auxiliary VHT AIoT radio as MaoWrt-IoT (disabled='1' by default so clients never drop to 1x1 Wi-Fi 5);
# on full tri-band routers like Linksys MX5300 (4x4 QCA9984 VHT) or MX4200 (dual-5G HE), name the second 5G MaoWrt-5.8G enabled.
if "let idx = 0;" in txt and "let seen_5g_main = 0;" not in txt:
    txt = txt.replace("let idx = 0;\n", "let idx = 0;\nlet seen_5g_main = 0;\n", 1)
is_qca_ax = "true" if has_vht_iot else "false"
new_expr = (
    'band_name == "2g" ? "MaoWrt-2.4G" : '
    f'(band_name == "5g" ? (({is_qca_ax} && substr(htmode, 0, 3) == "VHT") ? "MaoWrt-IoT" : (seen_5g_main++ == 0 ? "MaoWrt-5G" : "MaoWrt-5.8G")) : '
    '(band_name == "6g" ? "MaoWrt-6G" : "MaoWrt"))'
)
for old_lit in ['"ImmortalWrt"', '"OpenWrt"', "'ImmortalWrt'", "'OpenWrt'", "'OWRT'", '"OWRT"']:
    target = f"defaults?.ssid || {old_lit}"
    if target in txt:
        txt = txt.replace(target, f"defaults?.ssid || ({new_expr})")
old_enc_block = "set ${si}.encryption='${defaults?.encryption || 'psk2+ccmp'}'\nset ${si}.key='${defaults?.key || '12345678'}'"
if old_enc_block in txt:
    txt = txt.replace(old_enc_block, "set ${si}.encryption='${defaults?.encryption || encryption}'\nset ${si}.key='${defaults?.key || ''}'")
if has_vht_iot and "set ${si}.disabled='0'" in txt:
    txt = txt.replace(
        "set ${si}.disabled='0'",
        "set ${si}.disabled='${(band_name == \"5g\" && substr(htmode, 0, 3) == \"VHT\") ? \"1\" : \"0\"}'",
    )
# 2b) Direct-ucode-UCI mac80211.uc (VIKINGYFY owrt / OpenWrt 2026+, including Tri-band 2.4G + 5.2G + 5.8G/6G
# and auxiliary 1x1 VHT AIoT radio parking ONLY on Xiaomi AX6000)
if "function default_ssid(band, first_channel)" in txt:
    iot_cond = "true" if has_vht_iot else "false"
    if "let seen_5g_owrt = 0;" not in txt:
        txt = txt.replace(
            "function default_ssid(band, first_channel) {\n",
            "let seen_5g_owrt = 0;\n\tfunction default_ssid(band, first_channel, cur_htmode) {\n"
            "\t\tif (!preset) {\n"
            f"\t\t\tif ({iot_cond} && band == '5G' && substr(cur_htmode || '', 0, 3) == 'VHT')\n"
            "\t\t\t\treturn 'MaoWrt-IoT';\n"
            "\t\t\treturn band == '2G' ? 'MaoWrt-2.4G' : (band == '5G' ? (seen_5g_owrt++ == 0 ? 'MaoWrt-5G' : 'MaoWrt-5.8G') : (band == '6G' ? 'MaoWrt-6G' : 'MaoWrt'));\n"
            "\t\t}\n",
        )
    txt = txt.replace(
        "default_ssid(band_name, rband.default_channel ?? band.default_channel)",
        "default_ssid(band_name, rband.default_channel ?? band.default_channel, htmode)",
    )
    txt = txt.replace("uc(configured_country || 'US')", "uc(configured_country || 'CN')")
    txt = txt.replace(
        "encryption: defaults?.encryption || (sae ? 'sae+ccmp' : 'psk2+ccmp'),",
        "encryption: defaults?.encryption || (sae ? (preset?.key ? 'sae+ccmp' : 'owe') : (preset?.key ? 'psk2+ccmp' : 'none')),",
    )
    txt = txt.replace(
        "key: defaults?.key || (ap_defaults && preset ? preset.key : '12345678'),",
        "key: defaults?.key || (ap_defaults && preset?.key ? preset.key : null),",
    )
    if has_vht_iot:
        txt = txt.replace(
            "disabled: needs_country ? '1' : '0'",
            "disabled: (needs_country || (band_name == '5G' && substr(htmode || '', 0, 3) == 'VHT')) ? '1' : '0'",
        )
    txt = txt.replace("'OWRT'", "'MaoWrt'").replace('"OWRT"', '"MaoWrt"')
p.write_text(txt, encoding="utf-8")
PY
fi

# Inject custom files/ (99-maowrt-defaults, banner, release branding, USB WAN hotplug)
rm -rf "$SRC_DIR/files"
mkdir -p "$SRC_DIR/files/etc/uci-defaults"
cp -a "$MAOWRT_ROOT/files/etc/uci-defaults/99-maowrt-defaults" "$SRC_DIR/files/etc/uci-defaults/99-maowrt-defaults"
chmod 0755 "$SRC_DIR/files/etc/uci-defaults/99-maowrt-defaults"

if [ "$DEV_USB_LITE" = "1" ]; then
  mkdir -p "$SRC_DIR/files/etc/hotplug.d/net"
  cp -a "$MAOWRT_ROOT/files/etc/hotplug.d/net/99-maowrt-usbwan" "$SRC_DIR/files/etc/hotplug.d/net/99-maowrt-usbwan"
  chmod 0755 "$SRC_DIR/files/etc/hotplug.d/net/99-maowrt-usbwan"
fi

# Align Tenda BE7200 Ultra closed-source MT7992 init dat with verified stable profile (no experimental MloSyncTx/RED flags)
if [ "$DEV_SLUG" = "tenda-be7200-ultra" ]; then
  mkdir -p "$SRC_DIR/files/etc/wireless/mediatek"
  cat > "$SRC_DIR/files/etc/wireless/mediatek/mt7992.1.dat" <<'EOF'
#The word of "Default" must not be removed
Default
BN0_profile_path=/etc/wireless/mediatek/mt7992.b0.dat
BN1_profile_path=/etc/wireless/mediatek/mt7992.b1.dat
E2pAccessMode=2
TestModeEn=0
WHNAT=1
EOF
fi

cat > "$SRC_DIR/files/etc/banner" <<EOF
  __  __             __        __     _
 |  \/  | __ _  ___  \ \      / /_ __| |_
 | |\/| |/ _\` |/ _ \  \ \ /\ / /| '__| __|
 | |  | | (_| | (_) |  \ V  V / | |  | |_
 |_|  |_|\__,_|\___/    \_/\_/  |_|   \__|
 -----------------------------------------------------
  MaoWrt ${MAOWRT_VER} (${DEV_NAME} · ${SRC_REV})
  Build Date : ${BUILD_STAMP} (Asia/Shanghai)
  Powered by : 猫点饭 https://mao.fan
 -----------------------------------------------------
EOF

cat > "$SRC_DIR/files/etc/uci-defaults/98-maowrt-release" <<EOF
#!/bin/sh
if [ -f /etc/openwrt_release ]; then
	sed -i "s|^DISTRIB_ID=.*|DISTRIB_ID='MaoWrt'|" /etc/openwrt_release
	sed -i "s|^DISTRIB_DESCRIPTION=.*|DISTRIB_DESCRIPTION='MaoWrt ${MAOWRT_VER} (${SRC_REV} · mao.fan)'|" /etc/openwrt_release
fi
if [ -f /usr/lib/os-release ]; then
	sed -i 's|^NAME=.*|NAME="MaoWrt"|' /usr/lib/os-release
	sed -i 's|^PRETTY_NAME=.*|PRETTY_NAME="MaoWrt ${MAOWRT_VER} (mao.fan)"|' /usr/lib/os-release
fi
exit 0
EOF
chmod 0755 "$SRC_DIR/files/etc/uci-defaults/98-maowrt-release"

# 5. Compose layered .config
echo "[5/7] Composing layered .config..."
rm -f .config
if [ -n "$DEV_BASE_DEFCONFIG" ] && [ -f "$DEV_BASE_DEFCONFIG" ]; then
  # Strip multi-profile target lines, proxy bloat, and ip-tiny from upstream defconfig before applying single-device layers
  grep -vE '^(CONFIG_TARGET_mediatek|CONFIG_TARGET_MULTI_PROFILE|CONFIG_TARGET_PER_DEVICE_ROOTFS|CONFIG_TARGET_DEVICE_|CONFIG_PACKAGE_luci-app-ssr-plus|CONFIG_PACKAGE_luci-app-passwall|CONFIG_PACKAGE_luci-app-vssr|CONFIG_PACKAGE_luci-app-wrtbwmon|CONFIG_PACKAGE_tcpdump|CONFIG_PACKAGE_ip-tiny)' \
    "$DEV_BASE_DEFCONFIG" > .config
else
  touch .config
fi

cat "$MAOWRT_ROOT/$DEV_DEVICE_CONFIG" >> .config
cat "$MAOWRT_ROOT/$DEV_PLATFORM_CONFIG" >> .config
cat "$MAOWRT_ROOT/configs/common.config" >> .config
if [ "$DEV_USB_LITE" = "1" ]; then
  cat "$MAOWRT_ROOT/configs/usb-lite.config" >> .config
else
  cat "$MAOWRT_ROOT/configs/no-usb.config" >> .config
fi
# Re-apply device config after usb-lite/no-usb so per-device requirements (e.g. eMMC mkf2fs/f2fsck) win
cat "$MAOWRT_ROOT/$DEV_DEVICE_CONFIG" >> .config

# Enable host ccache, external Go bootstrap (required on linux/arm64 & speeds up x86_64 CI), & fast CDN localmirror
mkdir -p "$WORKDIR/.gocache"
cat >> .config <<EOF
CONFIG_CCACHE=y
CONFIG_CCACHE_DIR="${CCACHE_DIR}"
CONFIG_DEVEL=y
CONFIG_LOCALMIRROR="https://sources.cdn.openwrt.org"
CONFIG_GOLANG_BUILD_CACHE_DIR="${WORKDIR}/.gocache"
EOF
if [ -x /usr/local/go/bin/go ]; then
  echo 'CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="/usr/local/go"' >> .config
elif command -v go >/dev/null 2>&1; then
  echo "CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT=\"$(go env GOROOT)\"" >> .config
fi

make defconfig

# Re-apply explicit exclusions once more in case any default dependency selected an unwanted tool,
# followed by device-specific overrides (highest precedence), then finalize defconfig
cat "$MAOWRT_ROOT/configs/common.config" >> .config
if [ "$DEV_USB_LITE" = "1" ]; then
  cat "$MAOWRT_ROOT/configs/usb-lite.config" >> .config
else
  cat "$MAOWRT_ROOT/configs/no-usb.config" >> .config
fi
cat "$MAOWRT_ROOT/$DEV_PLATFORM_CONFIG" >> .config
cat "$MAOWRT_ROOT/$DEV_DEVICE_CONFIG" >> .config
make defconfig

echo "[PRE-CHECK] Verifying target & key packages in resolved .config..."
grep -E "^CONFIG_TARGET_.*DEVICE_${DEV_DEVICE_PROFILE}=y$" .config
REQUIRED_PKGS=(luci-theme-maofan luci-app-maofan maofan-data maofan-stun luci-app-device-gateway quark-webdav-lite luci-app-store tailscale luci-app-tailscale-community luci-i18n-tailscale-community-zh-cn ip-full kmod-tun)
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-airoha-pon" ]; then
  if [ "$DEV_SUBTARGET" = "an7583" ]; then
    REQUIRED_PKGS+=(airoha-an7583-npu-firmware)
  else
    REQUIRED_PKGS+=(airoha-en7581-npu-firmware)
  fi
  REQUIRED_PKGS+=(kmod-airoha-pon-frontend kmod-airoha-xpon airoha-ponctl airoha-pond luci-app-pon luci-i18n-pon-zh-cn luci-app-iptv luci-i18n-iptv-zh-cn bridger fullconenat-sonic)
fi
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-mtk-owrt" ]; then
  REQUIRED_PKGS+=(bridger firewall4 kmod-nft-offload fullconenat-sonic fitblk uboot-envtools)
  if [[ "${DEV_WIFI:-}" != 无\ Wi-Fi* ]]; then
    if [[ "${DEV_WIFI:-}" == *Wi-Fi\ 7* ]] || [[ "${DEV_WIFI:-}" == *BE* ]]; then
      REQUIRED_PKGS+=(kmod-mt7996e wpad-openssl wifi-scripts iwinfo)
    else
      REQUIRED_PKGS+=(kmod-mt7915e wpad-openssl wifi-scripts iwinfo)
    fi
  fi
fi
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-x86-owrt" ]; then
  REQUIRED_PKGS+=(firewall4 kmod-nft-offload fullconenat-sonic autocore ethtool kmod-fs-vfat kmod-fs-f2fs mkf2fs f2fsck e2fsprogs partx-utils losetup grub2-bios-setup grub2-efi intel-microcode amd64-microcode qemu-ga kmod-igc kmod-ixgbe kmod-i40e kmod-mlx4-core kmod-mlx5-core kmod-atlantic kmod-r8125 kmod-r8126 kmod-r8168)
fi
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-rockchip-owrt" ]; then
  REQUIRED_PKGS+=(firewall4 kmod-nft-offload fullconenat-sonic autocore uboot-envtools kmod-fs-ext4 kmod-fs-f2fs mkf2fs f2fsck e2fsprogs partx-utils losetup)
  if [[ "${DEV_WIFI:-}" != 无\ Wi-Fi* ]]; then
    REQUIRED_PKGS+=(kmod-rtw88-8822ce rtl8822ce-firmware wpad-openssl wifi-scripts iwinfo)
  fi
fi
if [ "${DEV_STORAGE_TYPE:-nand}" = "emmc" ]; then
  REQUIRED_PKGS+=(kmod-fs-f2fs mkf2fs f2fsck)
  if [ "$DEV_TARGET" = "mediatek" ]; then
    REQUIRED_PKGS+=(kmod-mmc)
  fi
fi
for req in "${REQUIRED_PKGS[@]}"; do
  if ! grep -q "^CONFIG_PACKAGE_${req}=y$" .config; then
    echo "[FATAL] Required package CONFIG_PACKAGE_${req}=y was not resolved in .config!" >&2
    exit 1
  fi
done
for ban in luci-app-openclash luci-app-passwall luci-app-homeproxy luci-app-ssr-plus luci-app-daed ruby ip-tiny; do
  if grep -q "^CONFIG_PACKAGE_${ban}=y$" .config; then
    echo "[FATAL] Banned/conflicting package CONFIG_PACKAGE_${ban}=y found in .config!" >&2
    exit 1
  fi
done
if grep -qE '^CONFIG_FEED_istore=[ym]$' .config; then
  echo "[FATAL] CONFIG_FEED_istore must be disabled in .config so distfeeds.conf/distfeeds.list contains no 404 /istore URL!" >&2
  exit 1
fi
if [ "$DEV_SOURCE_GROUP" = "vikingyfy-airoha-pon" ]; then
  if grep -rq 'if ! nand_find_volume' target/linux/airoha/*/base-files/lib/upgrade/platform.sh 2>/dev/null; then
    echo "[FATAL] Unpatched 'if ! nand_find_volume' found in target/linux/airoha platform.sh (allows missing UBI volumes)!" >&2
    exit 1
  fi
fi
if grep -q '^CONFIG_PACKAGE_kmod-ath11k=y$' .config && { grep -qE '^CONFIG_ATH11K_NSS_SUPPORT=y$' .config || grep -q 'MODPARAMS\.ath11k:=.*nss_offload=1' package/kernel/mac80211/ath.mk 2>/dev/null; }; then
  if ! grep -rqE 'ath11k_nss_set_peer_auth_flag|nss_wifi_peer_authorize' package/kernel/mac80211/patches/ 2>/dev/null; then
    echo "[FATAL] ath11k NSS offload is enabled, but mac80211 patches lack STA_AUTHORIZED NSS peer authorization (open Wi-Fi encryption='none' will drop 100% RX/DHCP packets)!" >&2
    exit 1
  fi
fi

# 6. Download sources & compile firmware
echo "[6/7] Downloading package tarballs to persistent dl/..."
make download -j8
find "$DL_CACHE_DIR" -maxdepth 1 -type f -size 0 -print -delete || true

echo "[6/7] Cleaning target rootfs staging & top-level target images for clean profile switch..."
rm -rf "$SRC_DIR"/staging_dir/target-*/root-* "$SRC_DIR"/build_dir/target-*/root-*
for fw_glob in "$SRC_DIR"/build_dir/target-*/ipq-wifi-* \
               "$SRC_DIR"/build_dir/target-*/linux-firmware-* \
               "$SRC_DIR"/build_dir/target-*/ath11k-firmware-* \
               "$SRC_DIR"/build_dir/target-*/ath10k-firmware-*; do
  [ -d "$fw_glob" ] && [ -f "$fw_glob/.autoremove" ] && rm -rf "$fw_glob"
done
[ -d "$SRC_DIR/bin/targets" ] && find "$SRC_DIR/bin/targets" -maxdepth 3 -type f -delete 2>/dev/null || true
if [ -d "$SRC_DIR/package/mtk/drivers" ]; then
  for mtk_drv in mt_wifi mt_hwifi mt_wifi7 warp conninfra wifi-profile; do
    [ -d "$SRC_DIR/package/mtk/drivers/$mtk_drv" ] && make "package/mtk/drivers/$mtk_drv/clean" >/dev/null 2>&1 || true
  done
fi
[ -d "$SRC_DIR/package/mtk/applications/mtwifi-cfg" ] && make "package/mtk/applications/mtwifi-cfg/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/network/config/wifi-scripts" ] && make "package/network/config/wifi-scripts/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/emortal/autocore" ] && make "package/emortal/autocore/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/viking/autocore" ] && make "package/viking/autocore/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/base-files" ] && make "package/base-files/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/utils/fitblk" ] && make "package/utils/fitblk/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/boot/uboot-envtools" ] && make "package/boot/uboot-envtools/clean" >/dev/null 2>&1 || true
[ -d "$SRC_DIR/package/kernel/linux" ] && make "package/kernel/linux/clean" >/dev/null 2>&1 || true
rm -rf "$SRC_DIR"/staging_dir/packages/* "$SRC_DIR"/staging_dir/target-*/pkginfo/linux.* 2>/dev/null || true

echo "[6/7] Compiling MaoWrt for ${DEV_NAME} with $(nproc) threads..."
export CCACHE_DIR
[ -d /usr/x86_64-linux-gnu ] && export QEMU_LD_PREFIX="/usr/x86_64-linux-gnu"
export PATH="$SRC_DIR/staging_dir/hostpkg/bin:$SRC_DIR/staging_dir/host/bin:$PATH"
if ! make -j"$(nproc)" < /dev/null; then
  echo "[RETRY] Multi-threaded compile hit an error; retrying single-threaded with V=s..."
  make -j1 V=s < /dev/null
fi

# 7. Collect artifacts, normalize filenames to maowrt-*, & run strict self-check report
echo "[7/7] Collecting firmware artifacts, normalizing to maowrt-* naming & running self-check..."
BIN_DIR="$SRC_DIR/bin/targets/${DEV_TARGET}/${DEV_SUBTARGET}"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

cp -f "$SRC_DIR/.config" "$OUT_DIR/build.config"
for meta_f in profiles.json version.buildinfo; do
  [ -f "$BIN_DIR/$meta_f" ] && cp -f "$BIN_DIR/$meta_f" "$OUT_DIR/$meta_f"
done

# Copy & rename sysupgrade / combined-efi / factory / initramfs / manifest so zero "immortalwrt-*" filenames remain
SYSUPG_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f \( \
  -name "*${DEV_DEVICE_PROFILE}-squashfs-sysupgrade.bin" \
  -o -name "*${DEV_DEVICE_PROFILE}-squashfs-sysupgrade.itb" \
  -o -name "*${DEV_DEVICE_PROFILE}-squashfs-sysupgrade.img.gz" \
  -o -name "*${DEV_DEVICE_PROFILE}-squashfs-combined-efi.img.gz" \
\) | sort | head -n1 || true)"
if [ -z "$SYSUPG_RAW" ]; then
  echo "[FATAL] Expected sysupgrade image for ${DEV_DEVICE_PROFILE} not found in ${BIN_DIR}!" >&2
  ls -la "$BIN_DIR" >&2 || true
  exit 1
fi
if [[ "$SYSUPG_RAW" == *-squashfs-combined-efi.img.gz ]]; then
  cp -f "$SYSUPG_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-squashfs-combined-efi.img.gz"
elif [[ "$SYSUPG_RAW" == *.img.gz ]]; then
  cp -f "$SYSUPG_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-squashfs-sysupgrade.img.gz"
elif [[ "$SYSUPG_RAW" == *.itb ]]; then
  cp -f "$SYSUPG_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-squashfs-sysupgrade.itb"
else
  cp -f "$SYSUPG_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-squashfs-sysupgrade.bin"
fi

# MaoWrt single-firmware packaging policy: only keep extra factory/initramfs/bootloader artifacts when KEEP_EXTRA_IMAGES=1
if [ "${KEEP_EXTRA_IMAGES:-0}" = "1" ]; then
  FACTORY_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f \( -name "*${DEV_DEVICE_PROFILE}-squashfs-factory.bin" -o -name "*${DEV_DEVICE_PROFILE}-factory.bin" \) | sort | head -n1 || true)"
  if [ -n "$FACTORY_RAW" ]; then
    cp -f "$FACTORY_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-squashfs-factory.bin"
  fi

  FACTORY_UBI_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f \( -name "*${DEV_DEVICE_PROFILE}-squashfs-factory.ubi" -o -name "*${DEV_DEVICE_PROFILE}-factory.ubi" \) | sort | head -n1 || true)"
  if [ -n "$FACTORY_UBI_RAW" ]; then
    cp -f "$FACTORY_UBI_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-squashfs-factory.ubi"
  fi

  INITRAMFS_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f \( -name "*${DEV_DEVICE_PROFILE}-initramfs-*" -o -name "*${DEV_DEVICE_PROFILE}-recovery.itb" \) | sort | head -n1 || true)"
  if [ -n "$INITRAMFS_RAW" ]; then
    INIT_SUFFIX="${INITRAMFS_RAW##*${DEV_DEVICE_PROFILE}-}"
    cp -f "$INITRAMFS_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-${INIT_SUFFIX}"
  fi

  for boot_art in bl31-uboot.fip preloader.bin; do
    BOOT_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*${DEV_DEVICE_PROFILE}-${boot_art}" | sort | head -n1 || true)"
    if [ -n "$BOOT_RAW" ]; then
      cp -f "$BOOT_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}-${boot_art}"
    fi
  done
fi

MANIFEST_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*${DEV_DEVICE_PROFILE}.manifest" | sort | head -n1 || true)"
if [ -z "$MANIFEST_RAW" ]; then
  MANIFEST_RAW="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*.manifest" | sort | head -n1 || true)"
fi
if [ -n "$MANIFEST_RAW" ]; then
  cp -f "$MANIFEST_RAW" "$OUT_DIR/maowrt-${MAOWRT_VER}-${DEV_SLUG}.manifest"
fi

# Locate raw rootfs squashfs & kernel image in build_dir for exact partition sizing
KDIR="$(find "$SRC_DIR/build_dir/target-"* -maxdepth 2 -type d -name "linux-${DEV_TARGET}_${DEV_SUBTARGET}" | head -n1 || true)"
ROOTFS_SQFS=""
KERNEL_BIN=""
if [ -n "$KDIR" ]; then
  ROOTFS_SQFS="$(find "$KDIR" -maxdepth 2 -name "root.squashfs*" | sort | head -n1 || true)"
  KERNEL_BIN="$(find "$KDIR" -maxdepth 1 \( -name "*${DEV_DEVICE_PROFILE}*-kernel.bin" -o -name "*${DEV_DEVICE_PROFILE}*-uImage.itb" -o -name "bzImage" \) ! -name "*initramfs*" | sort | head -n1 || true)"
fi

python3 "$MAOWRT_ROOT/scripts/verify_build.py" \
  --devices-json "$DEVICES_JSON" \
  --slug "$DEV_SLUG" \
  --output-dir "$OUT_DIR" \
  --rootfs-squashfs "$ROOTFS_SQFS" \
  --kernel-bin "$KERNEL_BIN"

(cd "$OUT_DIR" && shasum -a 256 maowrt-* REPORT.md manifest-entry.json > SHA256SUMS.txt 2>/dev/null || sha256sum maowrt-* REPORT.md manifest-entry.json > SHA256SUMS.txt)

# 8. Mandatory post-build intermediate cleanup & VM sparse disk reclamation (256GB Mac Mini rule)
if [ "${SKIP_POST_CLEAN:-0}" != "1" ]; then
  echo "[CLEANUP] Reclaiming intermediate build_dir objects (preserving stamps, staging_dir & hot kernel tree)..."
  hollow_completed_dir() {
    local d="$1"
    [ -d "$d" ] && [ -f "$d/.built" ] || return 0
    touch -r "$d/.built" "$d/.autoremove" 2>/dev/null || true
    find "$d" -mindepth 1 -maxdepth 1 \
      ! -name ".*" \
      ! -name "version.date" \
      -exec rm -rf {} +
  }

  for parent in "$SRC_DIR"/build_dir/host "$SRC_DIR"/build_dir/hostpkg "$SRC_DIR"/build_dir/toolchain-* "$SRC_DIR"/build_dir/target-*/host; do
    [ -d "$parent" ] || continue
    for pkgd in "$parent"/*; do
      [ -d "$pkgd" ] && hollow_completed_dir "$pkgd"
    done
  done

  for tdir in "$SRC_DIR"/build_dir/target-*; do
    [ -d "$tdir" ] || continue
    for pkgd in "$tdir"/*; do
      [ -d "$pkgd" ] || continue
      case "$(basename "$pkgd")" in
        linux-*|host|root*|stamp*|pkginfo*|ipq-wifi-*|ath11k-firmware-*|ath10k-firmware-*) continue ;;
      esac
      hollow_completed_dir "$pkgd"
    done
  done

  rm -rf "$SRC_DIR"/staging_dir/target-*/root-* \
         "$SRC_DIR"/build_dir/target-*/root-* \
         "$SRC_DIR"/tmp/stage-* \
         /tmp/maofan-* /tmp/luci-* /tmp/audit-* /tmp/sq-* 2>/dev/null || true
  find "$DL_CACHE_DIR" -maxdepth 1 -type f \( -size 0 -o -name "*.dl" \) -delete 2>/dev/null || true

  if command -v fstrim >/dev/null 2>&1; then
    echo "[CLEANUP] Running fstrim to return freed sparse blocks to host SSD..."
    sudo -n fstrim -av 2>/dev/null || true
  fi
  POST_FREE_KB="$(df -Pk "$WORKDIR" | awk 'NR==2 {print $4}')"
  echo "[CLEANUP] Available on $WORKDIR after post-build trim: $((POST_FREE_KB / 1024 / 1024)) GiB"
fi

echo "[DONE] MaoWrt-named artifacts & self-check report saved to: $OUT_DIR"
