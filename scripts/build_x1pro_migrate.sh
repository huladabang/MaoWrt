#!/usr/bin/env bash
# =====================================================================
# MaoWrt Task 3: Minimal Legacy TR3000 U-Boot Migration Firmware Builder
# Output: output/oray-x1pro-migrate/oray_x1pro-migrate-uboot.bin
# Reuses prepared /workdir/src-237-2410-6.6 after building oray-x1pro
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAOWRT_ROOT="${MAOWRT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
WORKDIR="${WORKDIR:-/workdir}"
SRC_DIR="$WORKDIR/src-237-2410-6.6"
OUT_DIR="$MAOWRT_ROOT/output/oray-x1pro-migrate"
CCACHE_DIR="${CCACHE_DIR:-$WORKDIR/.ccache}"
export TZ="Asia/Shanghai"

if [ ! -d "$SRC_DIR/.git" ]; then
  echo "[FATAL] Expected prepared source tree at $SRC_DIR (run build.sh oray-x1pro first)" >&2
  exit 1
fi

cd "$SRC_DIR"
SRC_REV="$(git --no-pager rev-parse --short=9 HEAD)"
BUILD_STAMP="$(date +'%Y.%m.%d-%H%M')"
BUILD_TIME="$(date +'%Y-%m-%d %H:%M:%S')"

echo "=================================================================="
echo " MaoWrt Migration Firmware Builder :: oray_x1pro-migrate-uboot.bin"
echo " Layout :: bl2@0x0 | env@0x100000 | Factory@0x180000 | fip@0x380000(2M)"
echo "           bdinfo@0x580000(256K) | ubi@0x5c0000(112M) [NMBM + mtd-rw]"
echo "=================================================================="

# Ensure 237 fixes & standalone migration DTS are up to date
python3 "$MAOWRT_ROOT/patches/237-2410-6.6/apply_237_fixes.py" "$MAOWRT_ROOT"

# Update banner so user has unmistakable visual confirmation on SSH / ttyd login
mkdir -p "$SRC_DIR/files/etc"
cat > "$SRC_DIR/files/etc/banner" <<EOF
  __  __             __        __     _
 |  \/  | __ _  ___  \ \      / /_ __| |_
 | |\/| |/ _\` |/ _ \  \ \ /\ / /| '__| __|
 | |  | | (_| | (_) |  \ V  V / | |  | |_
 |_|  |_|\__,_|\___/    \_/\_/  |_|   \__|
 ---------------------------------------------------------------
  MaoWrt U-Boot Migration Firmware (Oray X1 Pro · ${SRC_REV})
  Build Date : ${BUILD_STAMP} (Asia/Shanghai)
  Partition  : mtd3 = fip@0x380000 (2M) | ubi@0x5c0000 (112M)
  Purpose    : Safe in-system upgrade from TR3000 U-Boot -> X1 Pro U-Boot
 ---------------------------------------------------------------
EOF

# Compose slim migration .config
rm -f .config
grep -vE '^(CONFIG_TARGET_mediatek|CONFIG_TARGET_MULTI_PROFILE|CONFIG_TARGET_PER_DEVICE_ROOTFS|CONFIG_TARGET_DEVICE_|CONFIG_PACKAGE_luci-app-ssr-plus|CONFIG_PACKAGE_luci-app-passwall|CONFIG_PACKAGE_luci-app-vssr|CONFIG_PACKAGE_luci-app-wrtbwmon|CONFIG_PACKAGE_tcpdump)' \
  defconfig/mt7981-ax3000.config > .config

cat "$MAOWRT_ROOT/configs/platforms/237-mt798x-mtwifi.config" >> .config
cat "$MAOWRT_ROOT/configs/common.config" >> .config
cat "$MAOWRT_ROOT/configs/no-usb.config" >> .config
cat "$MAOWRT_ROOT/configs/devices/oray-x1pro-migrate.config" >> .config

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
cat "$MAOWRT_ROOT/configs/no-usb.config" >> .config
cat "$MAOWRT_ROOT/configs/devices/oray-x1pro-migrate.config" >> .config
make defconfig

echo "[PRE-CHECK] Verifying migration target & kmod-mtd-rw..."
grep -q "^CONFIG_TARGET_mediatek_filogic_DEVICE_oray_x1pro-migrate-uboot=y$" .config
grep -q "^CONFIG_PACKAGE_kmod-mtd-rw=y$" .config
grep -q "^CONFIG_PACKAGE_mtd=y$" .config
for ban in luci-app-openclash luci-app-passwall luci-app-homeproxy luci-app-ssr-plus luci-app-daed ruby tailscale samba4-server; do
  if grep -q "^CONFIG_PACKAGE_${ban}=y$" .config; then
    echo "[FATAL] Unwanted package CONFIG_PACKAGE_${ban}=y found in migration .config!" >&2
    exit 1
  fi
done

rm -rf "$SRC_DIR"/staging_dir/target-*/root-* "$SRC_DIR"/build_dir/target-*/root-* "$SRC_DIR"/bin/targets/mediatek/filogic/*oray_x1pro-migrate-uboot*

export CCACHE_DIR
export PATH="$SRC_DIR/staging_dir/hostpkg/bin:$SRC_DIR/staging_dir/host/bin:$PATH"
if ! make -j"$(nproc)"; then
  echo "[RETRY] Multi-threaded compile hit a parallel race; retrying single-threaded with V=s..."
  make -j1 V=s
fi

BIN_DIR="$SRC_DIR/bin/targets/mediatek/filogic"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

SYSUPG_SRC="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*oray_x1pro-migrate-uboot-squashfs-sysupgrade.bin" | head -n1)"
MANIFEST_SRC="$(find "$BIN_DIR" -maxdepth 1 -type f -name "*oray_x1pro-migrate-uboot.manifest" | head -n1)"
if [ -z "$SYSUPG_SRC" ] || [ -z "$MANIFEST_SRC" ]; then
  echo "[FATAL] Migration build output missing in $BIN_DIR" >&2
  exit 1
fi

cp -f "$SYSUPG_SRC" "$OUT_DIR/oray_x1pro-migrate-uboot.bin"
cp -f "$SYSUPG_SRC" "$OUT_DIR/$(basename "$SYSUPG_SRC")"
cp -f "$MANIFEST_SRC" "$OUT_DIR/$(basename "$MANIFEST_SRC")"
cp -f "$SRC_DIR/.config" "$OUT_DIR/build.config"

# Verify compiled DTB partitions & mtd-rw.ko inside SquashFS
KDIR="$(find "$SRC_DIR/build_dir/target-"* -maxdepth 2 -type d -name "linux-mediatek_filogic" | head -n1)"
DTB_FILE="$KDIR/image-mt7981b-oray-x1pro-migrate-uboot.dtb"
if [ ! -f "$DTB_FILE" ]; then
  echo "[FATAL] Compiled migration DTB not found at $DTB_FILE" >&2
  exit 1
fi

dtc -I dtb -O dts "$DTB_FILE" 2>/dev/null > "$OUT_DIR/compiled-migrate.dts"

python3 - "$OUT_DIR/oray_x1pro-migrate-uboot.bin" "$OUT_DIR/$(basename "$MANIFEST_SRC")" "$OUT_DIR/compiled-migrate.dts" "$OUT_DIR/REPORT.md" "$BUILD_TIME" <<'PY'
import hashlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

fw_path = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])
dts_path = Path(sys.argv[3])
report_path = Path(sys.argv[4])
build_time = sys.argv[5]

dts_txt = dts_path.read_text(encoding="utf-8")
if "mediatek,nmbm;" not in dts_txt:
    raise SystemExit("[FATAL] mediatek,nmbm missing in compiled migration DTB!")

# Extract partitions in order from compiled DTB (order-independent property parsing)
actual = []
for m in re.finditer(r"partition@([0-9a-fA-F]+)\s*\{([^{}]*)", dts_txt):
    hdr = m.group(2)
    m_lbl = re.search(r'label\s*=\s*"([^"]+)"', hdr)
    m_reg = re.search(r"reg\s*=\s*<0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)>", hdr)
    if m_lbl and m_reg:
        actual.append((m_lbl.group(1), int(m_reg.group(1), 16), int(m_reg.group(2), 16)))
expected = [
    ("bl2", 0x0, 0x100000),
    ("u-boot-env", 0x100000, 0x80000),
    ("Factory", 0x180000, 0x200000),
    ("fip", 0x380000, 0x200000),
    ("bdinfo", 0x580000, 0x40000),
    ("ubi", 0x5C0000, 0x7000000),
]
if actual != expected:
    raise SystemExit(f"[FATAL] Migration DTB partitions mismatch!\nActual  : {actual}\nExpected: {expected}")

manifest_txt = manifest_path.read_text(encoding="utf-8")
if "kmod-mtd-rw - " not in manifest_txt:
    raise SystemExit("[FATAL] kmod-mtd-rw missing from migration .manifest!")
if "mtd - " not in manifest_txt:
    raise SystemExit("[FATAL] mtd utility missing from migration .manifest!")

# Check SquashFS contains mtd-rw.ko
with tempfile.TemporaryDirectory() as td:
    subprocess.check_call(["tar", "xf", str(fw_path), "-C", td, "sysupgrade-oray_x1pro-migrate-uboot/root"])
    sqfs = Path(td) / "sysupgrade-oray_x1pro-migrate-uboot" / "root"
    listing = subprocess.check_output(["unsquashfs", "-ll", str(sqfs)], text=True)
    if "mtd-rw.ko" not in listing:
        raise SystemExit("[FATAL] mtd-rw.ko not found inside migration root.squashfs!")
    if "/sbin/mtd" not in listing:
        raise SystemExit("[FATAL] /sbin/mtd not found inside migration root.squashfs!")

fw_bytes = fw_path.stat().st_size
fw_mib = fw_bytes / (1024 * 1024)
fw_sha256 = hashlib.sha256(fw_path.read_bytes()).hexdigest()
pkg_count = sum(1 for ln in manifest_txt.splitlines() if " - " in ln)

report = f"""# MaoWrt 旧 TR3000 U-Boot 免拆机迁移过渡固件自检报告

- **自检结论**: **✅ 通过 (PASS)**
- **构建时间**: `{build_time} (Asia/Shanghai)`
- **产物文件名**: `oray_x1pro-migrate-uboot.bin`
- **固件体积**: **`{fw_mib:.2f} MiB`** (`{fw_bytes:,}` bytes，极简精简版，已装包数 `{pkg_count}` 个)
- **SHA256**: `{fw_sha256}`
- **关键解锁组件**: 内置同源内核 `kmod-mtd-rw` (`mtd-rw.ko` 已解包核实) + `/sbin/mtd` + `luci-app-ttyd` + `luci-app-filemanager` + `openssh-sftp-server`

## 一、反编译内核 DTB 实测 MTD 分区表（开启 `mediatek,nmbm`）

| MTD 设备 | 分区名 (`label`) | 起始偏移 (`offset`) | 大小 (`size`) | 迁移用途核对 |
| :---: | :--- | :--- | :--- | :--- |
| `mtd0` | `bl2` | `0x000000` | `0x0100000` (1 MiB) | Preloader 引导区（保持不动） |
| `mtd1` | `u-boot-env` | `0x100000` | `0x0080000` (512 KiB) | 刷完新 FIP 后执行 `mtd erase u-boot-env` 重置环境 |
| `mtd2` | `Factory` | `0x180000` | `0x0200000` (2 MiB) | 无线射频校准 EEPROM（严禁改动） |
| **`mtd3`** | **`fip`** | **`0x380000`** | **`0x0200000` (2 MiB)** | **X1 Pro 真实 FIP 槽位（首 4 字节应为 `01 00 64 aa`）** |
| `mtd4` | `bdinfo` | `0x580000` | `0x0040000` (256 KiB) | 原厂 MAC (`bdinfo@0x9`)，与 `0x5c0000` 无缝衔接 |
| **`mtd5`** | **`ubi`** | **`0x5c0000`** | **`0x7000000` (112 MiB)** | **对齐旧 TR3000 U-Boot `mod-112m` 直接引导开机** |

## 二、免拆机升级 X1 Pro 专用 U-Boot 标准步骤

1. 在旧 TR3000 U-Boot Web 页面（`http://192.168.1.1`）选择 **`112m` (`mod-112m`)** 布局，刷入 `oray_x1pro-migrate-uboot.bin` 并等待开机进入 `http://192.168.6.1`（或 SSH `root@192.168.6.1`，密码为空）。
2. 将任务 1 编译的 `maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip` 上传至 `/tmp/`（可通过 SCP 或 LuCI「文件管理器」上传）。
3. 在终端依次执行以下核对与刷写命令：
   ```sh
   # 1) 确认 mtd3 名称为 "fip" 且起始魔数为 01 00 64 aa
   cat /proc/mtd
   hexdump -C -n 16 /dev/mtd3

   # 2) 校验上传的新 U-Boot FIP SHA256 无误后解锁并刷入
   sha256sum /tmp/maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip
   insmod mtd-rw i_want_a_brick=1
   mtd write /tmp/maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip fip
   mtd erase u-boot-env
   ```
4. **拔掉电源**，按住机身 `Reset` 键插电约 5 秒待红灯闪烁松开，浏览器访问 `http://192.168.1.1` 即可进入全新 **Oray X1 Pro 专用 U-Boot**，保持默认的 **`default`（`ubi@0x800000`）** 布局刷入任务 2 正式版固件！
"""
report_path.write_text(report, encoding="utf-8")
print(report)
PY

(cd "$OUT_DIR" && sha256sum oray_x1pro-migrate-uboot.bin *sysupgrade.bin *.manifest > SHA256SUMS.txt)
echo "[DONE] Migration firmware & report saved to $OUT_DIR"
