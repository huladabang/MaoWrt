#!/usr/bin/env bash
# =====================================================================
# MaoWrt Cudy TR3000 128MB (Old + SN>=2544 New Flash) 64M Unlock Firmware Builder
# Output: output/cudy-tr3000-unlock/maowrt-cudy_tr3000-v1-64m-unlock.bin
# Reuses prepared /workdir/src-237-2410-6.6
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAOWRT_ROOT="${MAOWRT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
WORKDIR="${WORKDIR:-/workdir}"
SRC_DIR="$WORKDIR/src-237-2410-6.6"
OUT_DIR="$MAOWRT_ROOT/output/cudy-tr3000-unlock"
CCACHE_DIR="${CCACHE_DIR:-$WORKDIR/.ccache}"
export TZ="Asia/Shanghai"

if [ ! -d "$SRC_DIR/.git" ]; then
  echo "[FATAL] Expected prepared source tree at $SRC_DIR" >&2
  exit 1
fi

cd "$SRC_DIR"
SRC_REV="$(git --no-pager rev-parse --short=9 HEAD)"
BUILD_STAMP="$(date +'%Y.%m.%d-%H%M')"
BUILD_TIME="$(date +'%Y-%m-%d %H:%M:%S')"

echo "=================================================================="
echo " MaoWrt 64M Unlock Firmware Builder :: cudy_tr3000-v1"
echo " Flash Support :: ESMT F50L1G41LB (Old) + F50L1G41LC (SN>=2544 New)"
echo " Layout :: BL2@0x0 | env@0x100000 | Factory@0x180000 | bdinfo@0x380000"
echo "           FIP@0x3c0000(2M) | ubi@0x5c0000(64M) [NMBM + kmod-mtd-rw]"
echo "=================================================================="

python3 "$MAOWRT_ROOT/patches/237-2410-6.6/apply_237_fixes.py" "$MAOWRT_ROOT"

rm -rf "$SRC_DIR/files"
mkdir -p "$SRC_DIR/files/etc/uci-defaults"
cp -a "$MAOWRT_ROOT/files/etc/uci-defaults/99-maowrt-defaults" "$SRC_DIR/files/etc/uci-defaults/99-maowrt-defaults"
chmod 0755 "$SRC_DIR/files/etc/uci-defaults/99-maowrt-defaults"

cat > "$SRC_DIR/files/etc/banner" <<EOF
  __  __             __        __     _
 |  \/  | __ _  ___  \ \      / /_ __| |_
 | |\/| |/ _\` |/ _ \  \ \ /\ / /| '__| __|
 | |  | | (_| | (_) |  \ V  V / | |  | |_
 |_|  |_|\__,_|\___/    \_/\_/  |_|   \__|
 ---------------------------------------------------------------
  MaoWrt 64M U-Boot Unlock Firmware (Cudy TR3000 v1 · ${SRC_REV})
  Build Date : ${BUILD_STAMP} (Asia/Shanghai)
  Flash      : ESMT F50L1G41LB & F50L1G41LC (SN>=2544) Supported
  Unlock Cmd : insmod mtd-rw i_want_a_brick=1
 ---------------------------------------------------------------
EOF

rm -f .config
grep -vE '^(CONFIG_TARGET_mediatek|CONFIG_TARGET_MULTI_PROFILE|CONFIG_TARGET_PER_DEVICE_ROOTFS|CONFIG_TARGET_DEVICE_|CONFIG_PACKAGE_luci-app-ssr-plus|CONFIG_PACKAGE_luci-app-passwall|CONFIG_PACKAGE_luci-app-vssr|CONFIG_PACKAGE_luci-app-wrtbwmon|CONFIG_PACKAGE_tcpdump|CONFIG_PACKAGE_ip-tiny)' \
  defconfig/mt7981-ax3000.config > .config

cat "$MAOWRT_ROOT/configs/platforms/237-mt798x-mtwifi.config" >> .config
cat "$MAOWRT_ROOT/configs/common.config" >> .config
cat "$MAOWRT_ROOT/configs/no-usb.config" >> .config
cat "$MAOWRT_ROOT/configs/devices/cudy-tr3000-unlock.config" >> .config

cat >> .config <<EOF
CONFIG_CCACHE=y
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
cat "$MAOWRT_ROOT/configs/common.config" >> .config
cat "$MAOWRT_ROOT/configs/no-usb.config" >> .config
cat "$MAOWRT_ROOT/configs/devices/cudy-tr3000-unlock.config" >> .config
make defconfig

echo "[PRE-CHECK] Verifying cudy_tr3000-v1 target & kmod-mtd-rw..."
grep -q "^CONFIG_TARGET_mediatek_filogic_DEVICE_cudy_tr3000-v1=y$" .config
grep -q "^CONFIG_PACKAGE_kmod-mtd-rw=y$" .config
grep -q "^CONFIG_PACKAGE_mtd=y$" .config
grep -q "^CONFIG_PACKAGE_luci-app-ttyd=y$" .config
grep -q "^CONFIG_PACKAGE_luci-app-filemanager=y$" .config
for ban in luci-app-openclash luci-app-passwall luci-app-homeproxy luci-app-ssr-plus luci-app-daed ruby tailscale samba4-server; do
  if grep -q "^CONFIG_PACKAGE_${ban}=y$" .config; then
    echo "[FATAL] Unwanted package CONFIG_PACKAGE_${ban}=y found in unlock .config!" >&2
    exit 1
  fi
done

rm -rf "$SRC_DIR"/staging_dir/target-*/root-* "$SRC_DIR"/build_dir/target-*/root-* "$SRC_DIR"/bin/targets/mediatek/filogic/*cudy_tr3000-v1*
[ -d "$SRC_DIR/package/base-files" ] && make "package/base-files/clean" >/dev/null 2>&1 || true

export CCACHE_DIR
export PATH="$SRC_DIR/staging_dir/hostpkg/bin:$SRC_DIR/staging_dir/host/bin:$PATH"
if ! make -j"$(nproc)"; then
  echo "[RETRY] Retrying single-threaded with V=s..."
  make -j1 V=s
fi

BIN_DIR="$SRC_DIR/bin/targets/mediatek/filogic"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

SYSUPG_SRC="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*cudy_tr3000-v1-squashfs-sysupgrade.bin" | head -n1)"
MANIFEST_SRC="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*cudy_tr3000-v1.manifest" | head -n1)"
if [ -z "$SYSUPG_SRC" ] || [ -z "$MANIFEST_SRC" ]; then
  echo "[FATAL] Unlock build output missing in $BIN_DIR" >&2
  ls -la "$BIN_DIR" >&2 || true
  exit 1
fi

OUT_BIN="$OUT_DIR/maowrt-cudy_tr3000-v1-64m-unlock.bin"
cp -f "$SYSUPG_SRC" "$OUT_BIN"
cp -f "$MANIFEST_SRC" "$OUT_DIR/$(basename "$MANIFEST_SRC")"
cp -f "$SRC_DIR/.config" "$OUT_DIR/build.config"

# Self-verify mtd-rw.ko, /sbin/mtd, partitions, and supported_devices
python3 - "$OUT_BIN" "$OUT_DIR/$(basename "$MANIFEST_SRC")" "$BUILD_TIME" <<'PY'
import hashlib, json, re, subprocess, sys, tempfile
from pathlib import Path

fw_path = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])
manifest_txt = manifest_path.read_text(encoding="utf-8")
for req in ("kmod-mtd-rw - ", "mtd - ", "luci-app-ttyd - ", "luci-app-filemanager - "):
    if req not in manifest_txt:
        raise SystemExit(f"[FATAL] Missing {req} in unlock .manifest!")

with tempfile.TemporaryDirectory() as td:
    subprocess.check_call(["tar", "xf", str(fw_path), "-C", td, "sysupgrade-cudy_tr3000-v1/root"])
    sqfs = Path(td) / "sysupgrade-cudy_tr3000-v1" / "root"
    listing = subprocess.check_output(["unsquashfs", "-ll", str(sqfs)], text=True)
    if "mtd-rw.ko" not in listing or "/sbin/mtd" not in listing:
        raise SystemExit("[FATAL] mtd-rw.ko or /sbin/mtd missing inside root.squashfs!")

raw = fw_path.read_bytes()
tail = raw[-4096:].decode("utf-8", "ignore")
m = re.search(r'"supported_devices"\s*:\s*(\[[^\]]*\])', tail)
sup = json.loads(m.group(1)) if m else []
if "cudy,tr3000-v1" not in sup or "R47" not in sup:
    raise SystemExit(f"[FATAL] Unexpected supported_devices: {sup}")
print(f"[VERIFIED] {fw_path.name}: {len(raw)/(1024*1024):.2f} MiB, sha256={hashlib.sha256(raw).hexdigest()}, sup={sup}")
PY

(cd "$OUT_DIR" && shasum -a 256 maowrt-cudy_tr3000-v1-64m-unlock.bin *.manifest > SHA256SUMS.txt 2>/dev/null || sha256sum maowrt-cudy_tr3000-v1-64m-unlock.bin *.manifest > SHA256SUMS.txt)
echo "[DONE] Unlock firmware saved to $OUT_BIN"
