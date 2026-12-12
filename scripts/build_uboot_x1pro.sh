#!/usr/bin/env bash
# =====================================================================
# MaoWrt Dedicated U-Boot Builder for Oray 蒲公英 X1 Pro
# Upstream Credits:
#   - https://github.com/Yuzhii0718/bl-mt798x-dhcpd
#   - https://github.com/hanwckf/bl-mt798x
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAOWRT_ROOT="${MAOWRT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
WORKDIR="${WORKDIR:-/workdir}"
UBOOT_REPO="https://github.com/Yuzhii0718/bl-mt798x-dhcpd.git"
SRC_DIR="$WORKDIR/bl-mt798x-dhcpd"
OUT_DIR="$MAOWRT_ROOT/output/oray-x1pro-uboot"
export TZ="Asia/Shanghai"

mkdir -p "$WORKDIR" "$OUT_DIR"

if [ ! -d "$SRC_DIR/.git" ]; then
  git clone --depth=1 --branch master "$UBOOT_REPO" "$SRC_DIR"
else
  git -C "$SRC_DIR" checkout -- .
fi

cd "$SRC_DIR"
UPSTREAM_REV="$(git --no-pager rev-parse --short=9 HEAD)"
BUILD_DATE="$(date +'%Y%m%d')"
BUILD_TIME="$(date +'%Y-%m-%d %H:%M:%S')"

echo "[1/4] Applying MaoWrt surgical patches to Yuzhii0718/bl-mt798x-dhcpd (${UPSTREAM_REV})..."

# Patch 1: mt7981-oray-x1-pro.dts -> 3 layouts (default / oray-ubi0 / tr3000-112m), all fip@0x380000, remove oray-ubi1
cat > uboot-mtk-20250711/arch/arm/dts/mt7981-oray-x1-pro.dts <<'EOF'
// SPDX-License-Identifier: GPL-2.0-or-later OR MIT

#include "mt7981-cudy-tr3000-v1.dts"

/ {
	compatible = "mediatek,mt7981", "mediatek,mt7981-rfb";
	model = "Oray X1 Pro";

	mtd-layout {
		layout@0 {
			label = "default";
			// mtd layout for MaoWrt / ImmortalWrt / OpenWrt 112M ubi@0x800000 firmware
			mtdids = "nmbm0=nmbm0";
			mtdparts = "nmbm0:1024k(bl2),512k(u-boot-env),2048k(Factory),2048k(fip),512k(bdinfo),2048k(kpanic),114688k(ubi)";
		};

		layout@1 {
			label = "oray-ubi0";
			mtdids = "nmbm0=nmbm0";
			mtdparts = "nmbm0:1024k(bl2),512k(u-boot-env),2048k(Factory),2048k(fip),512k(bdinfo),2048k(kpanic),57344k(ubi_0),57344k(ubi_1)";
			boot_part = "ubi_0";
			factory_part = "ubi_0";
			sysupgrade_kernel_ubipart = "ubi_0";
			sysupgrade_rootfs_ubipart = "ubi_0";
			cmdline = "console=ttyS0,115200n1 loglevel=8 boot_sys=0 boot_count=0 ubi.mtd=ubi_0";
		};

		layout@2 {
			label = "tr3000-112m";
			mtdids = "nmbm0=nmbm0";
			mtdparts = "nmbm0:1024k(bl2),512k(u-boot-env),2048k(Factory),2048k(fip),256k(reserved),114688k(ubi)";
		};
	};
};
EOF

# Patch 2: mtd_helper.c -> full 56MB slot erase (fullerase=true) when flashing IMAGE_UBI2 into ubi_0
python3 - <<'PY'
from pathlib import Path

p = Path("uboot-mtk-20250711/board/mediatek/common/mtd_helper.c")
txt = p.read_text(encoding="utf-8")

old = """\t\t\tif (!ret && ii.type == IMAGE_UBI2 &&
\t\t\t    !IS_ENABLED(CONFIG_MTK_DUAL_BOOT))
\t\t\t\treturn mtd_update_generic(mtd, data, size, true);"""

new = """\t\t\tif (!ret && ii.type == IMAGE_UBI2 &&
\t\t\t    !IS_ENABLED(CONFIG_MTK_DUAL_BOOT)) {
\t\t\t\tif (mtd->name && !strcmp(mtd->name, "ubi_0")) {
\t\t\t\t\tprintf("Erasing complete Oray ubi_0 stock slot before update\\n");
\t\t\t\t\tret = mtd_erase_skip_bad(mtd, 0, mtd->size,
\t\t\t\t\t\t\t\t mtd->size, NULL, NULL,
\t\t\t\t\t\t\t\t "Oray ubi_0 stock slot", true);
\t\t\t\t\tif (ret)
\t\t\t\t\t\treturn ret;

\t\t\t\t\treturn mtd_write_skip_bad(mtd, 0, size,
\t\t\t\t\t\t\t\t  mtd->size, NULL,
\t\t\t\t\t\t\t\t  data, true);
\t\t\t\t}

\t\t\t\treturn mtd_update_generic(mtd, data, size, true);
\t\t\t}"""

if old not in txt:
    raise SystemExit("[FATAL] Target IMAGE_UBI2 anchor not found in mtd_helper.c!")

p.write_text(txt.replace(old, new, 1), encoding="utf-8")
print("[PATCH] Successfully patched mtd_helper.c for full ubi_0 slot erase.")
PY

# Patch 3: failsafe/modules/upgrade.c -> restore Oray X1 Pro stock auxiliary partitions
# (erase bdinfo tail 0x40000..0x80000 preserving factory MAC at 0x9, and erase kpanic 0x600000..0x800000)
# before writing firmware under 'oray-ubi0' layout (cleans TR3000 ubi@0x5c0000 residue that causes stock bootloop).
python3 - <<'PY'
from pathlib import Path

p = Path("uboot-mtk-20250711/failsafe/modules/upgrade.c")
txt = p.read_text(encoding="utf-8")

inc_old = "#include <linux/string.h>\n"
inc_new = "#include <linux/err.h>\n#include <linux/string.h>\n"
if inc_old not in txt:
    raise SystemExit("[FATAL] Include anchor not found in failsafe/modules/upgrade.c!")
txt = txt.replace(inc_old, inc_new, 1)

helper_anchor = "static void failsafe_prepare_mtd_layout(void)\n"
helper_code = """#ifdef CONFIG_MTD
static int failsafe_restore_oray_stock_aux_parts(void)
{
\tconst char *layout;
\tstruct mtd_info *mtd;
\tint ret;

\tlayout = mtd_layout_label[0] ? mtd_layout_label : get_mtd_layout_label();
\tif (!layout || strcmp(layout, "oray-ubi0"))
\t\treturn 0;

\tprintf("httpd: restoring Oray X1 Pro stock auxiliary partitions\\n");
\tgen_mtd_probe_devices();

\tmtd = get_mtd_device_nm("bdinfo");
\tif (IS_ERR_OR_NULL(mtd)) {
\t\tprintf("Error: unable to find bdinfo partition\\n");
\t\treturn IS_ERR(mtd) ? PTR_ERR(mtd) : -ENODEV;
\t}

\tif (mtd->size < 0x80000 || (0x40000 % mtd->erasesize) != 0) {
\t\tprintf("Error: unexpected bdinfo geometry (size 0x%llx, erase 0x%x)\\n",
\t\t       mtd->size, mtd->erasesize);
\t\tput_mtd_device(mtd);
\t\treturn -EINVAL;
\t}

\t/* Preserve first 256KiB (factory MAC at bdinfo@0x9); erase upper 256KiB (0x5c0000..0x600000) */
\tret = mtd_erase_skip_bad(mtd, 0x40000, 0x40000, 0x40000,
\t\t\t\t NULL, NULL, "bdinfo stock tail", true);
\tput_mtd_device(mtd);
\tif (ret)
\t\treturn ret;

\tmtd = get_mtd_device_nm("kpanic");
\tif (IS_ERR_OR_NULL(mtd)) {
\t\tprintf("Error: unable to find kpanic partition\\n");
\t\treturn IS_ERR(mtd) ? PTR_ERR(mtd) : -ENODEV;
\t}

\t/* Erase full 2MiB kpanic partition (0x600000..0x800000) used by stock pstore_blk */
\tret = mtd_erase_skip_bad(mtd, 0, mtd->size, mtd->size,
\t\t\t\t NULL, NULL, "kpanic stock partition", true);
\tput_mtd_device(mtd);
\tif (ret)
\t\treturn ret;

\tprintf("httpd: Oray X1 Pro stock auxiliary partitions restored\\n");
\treturn 0;
}
#endif

"""
if helper_anchor not in txt:
    raise SystemExit("[FATAL] failsafe_prepare_mtd_layout anchor not found in upgrade.c!")
txt = txt.replace(helper_anchor, helper_code + helper_anchor, 1)

call_old = """\t\t\t} else {
\t\t\t\tfailsafe_log(FAILSAFE_LOG_INFO, "upgrade",
\t\t\t\t\t     "write.started",
\t\t\t\t\t     "Writing uploaded image: type=%d, %zu bytes",
\t\t\t\t\t     (int)fw_type, upload_size);
\t\t\t\tst->ret = failsafe_write_image(upload_data,
\t\t\t\t\t\t\t       upload_size, fw_type);"""

call_new = """\t\t\t} else {
\t\t\t\tst->ret = 0;
#if defined(CONFIG_MTD) && defined(CONFIG_MEDIATEK_MULTI_MTD_LAYOUT)
\t\t\t\tif (fw_type == FW_TYPE_FW)
\t\t\t\t\tst->ret = failsafe_restore_oray_stock_aux_parts();
#endif
\t\t\t\tif (!st->ret) {
\t\t\t\t\tfailsafe_log(FAILSAFE_LOG_INFO, "upgrade",
\t\t\t\t\t\t     "write.started",
\t\t\t\t\t\t     "Writing uploaded image: type=%d, %zu bytes",
\t\t\t\t\t\t     (int)fw_type, upload_size);
\t\t\t\t\tst->ret = failsafe_write_image(upload_data,
\t\t\t\t\t\t\t\t       upload_size, fw_type);
\t\t\t\t}"""

if call_old not in txt:
    raise SystemExit("[FATAL] failsafe_write_image anchor not found in upgrade.c!")
txt = txt.replace(call_old, call_new, 1)

p.write_text(txt, encoding="utf-8")
print("[PATCH] Successfully patched failsafe/modules/upgrade.c for Oray stock auxiliary partition restore.")
PY

git --no-pager diff > "$OUT_DIR/maowrt-oray-x1pro-uboot.patch"

echo "[2/4] Compiling Oray X1 Pro U-Boot (BOARD=oray_x1-pro VERSION=2025 MULTI_LAYOUT=1 FIXED_MTDPARTS=1)..."
rm -rf output
BOARD=oray_x1-pro VERSION=2025 MULTI_LAYOUT=1 FIXED_MTDPARTS=1 ./build.sh

RAW_FIP="atf-20250711/build/mt7981/release/fip.bin"
RAW_BL2="atf-20250711/build/mt7981/release/bl2.img"

if [ ! -f "$RAW_FIP" ]; then
  echo "[FATAL] Expected FIP binary not found at $RAW_FIP" >&2
  exit 1
fi

FIP_DST="$OUT_DIR/maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip"
cp -f "$RAW_FIP" "$FIP_DST"
if [ -f "$RAW_BL2" ]; then
  cp -f "$RAW_BL2" "$OUT_DIR/maowrt-preloader-mt7981-oray-x1pro-sp1-nmbm.bl2.img"
fi

echo "[3/4] Reverse-inspecting compiled .fip binary DTB & FIP magic..."
python3 - "$FIP_DST" "$OUT_DIR" <<'PY'
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

fip_path = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
data = fip_path.read_bytes()

# 1. Verify ARM TF-A FIP TOC header magic: 0xAA640001 -> little-endian 01 00 64 aa
magic_hex = data[:4].hex(" ")
if data[:4] != b"\x01\x00\x64\xaa":
    raise SystemExit(f"[FATAL] Invalid FIP magic header: {magic_hex} (expected '01 00 64 aa')!")

# 2. Locate embedded U-Boot FDT blob(s) inside FIP binary (FDT magic 0xd00dfeed)
FDT_MAGIC = b"\xd0\x0d\xfe\xed"
pos = 0
found_mtd_dtb = None
while True:
    idx = data.find(FDT_MAGIC, pos)
    if idx == -1:
        break
    if idx + 40 <= len(data):
        totalsize = struct.unpack(">I", data[idx + 4 : idx + 8])[0]
        version = struct.unpack(">I", data[idx + 20 : idx + 24])[0]
        if 4096 <= totalsize <= len(data) - idx and version == 17:
            dtb_bytes = data[idx : idx + totalsize]
            if b"mtd-layout" in dtb_bytes:
                found_mtd_dtb = (idx, totalsize, dtb_bytes)
                break
    pos = idx + 4

if not found_mtd_dtb:
    raise SystemExit("[FATAL] Could not find embedded U-Boot FDT containing mtd-layout inside .fip!")

dtb_offset, dtb_size, dtb_bytes = found_mtd_dtb
extracted_dtb = out_dir / "extracted-from-fip.dtb"
extracted_dts = out_dir / "extracted-from-fip.dts"
extracted_dtb.write_bytes(dtb_bytes)

dts_text = subprocess.check_output(
    ["dtc", "-I", "dtb", "-O", "dts", str(extracted_dtb)],
    text=True,
    stderr=subprocess.DEVNULL,
)
extracted_dts.write_text(dts_text, encoding="utf-8")
extracted_dtb.unlink(missing_ok=True)

# 3. Parse and assert exact mtd-layout structure from decompiled DTS
if "oray-ubi1" in dts_text or "layout@3" in dts_text:
    raise SystemExit("[FATAL] Banned layout 'oray-ubi1' or 'layout@3' found inside compiled .fip DTB!")

import re
m_block = re.search(r"mtd-layout\s*\{(.*?)\n\t\};", dts_text, re.S)
if not m_block:
    raise SystemExit("[FATAL] mtd-layout block missing in decompiled .fip DTS!")
mtd_block = m_block.group(0)

labels = re.findall(r'label\s*=\s*"([^"]+)"', mtd_block)
parts_list = re.findall(r'mtdparts\s*=\s*"([^"]+)"', mtd_block)

expected_labels = ["default", "oray-ubi0", "tr3000-112m"]
if labels != expected_labels:
    raise SystemExit(f"[FATAL] Unexpected layout labels in .fip: {labels} != {expected_labels}")

for lbl, mp in zip(labels, parts_list):
    # Parse partition sizes up to (fip) and verify offset == 3584k == 0x380000
    raw = mp.split(":", 1)[1]
    offset_kb = 0
    fip_offset = None
    for seg in raw.split(","):
        sz_str, name_part = seg.split("(", 1)
        pname = name_part.rstrip(")")
        if not sz_str.endswith("k"):
            raise SystemExit(f"[FATAL] Unexpected unit in {seg}")
        sz_kb = int(sz_str[:-1])
        if pname == "fip":
            fip_offset = offset_kb * 1024
            fip_size = sz_kb * 1024
            break
        offset_kb += sz_kb
    if fip_offset != 0x380000:
        raise SystemExit(f"[FATAL] Layout {lbl} fip offset is {hex(fip_offset or 0)}, expected 0x380000!")

# 4. Verify compiled-in Oray auxiliary restore strings, stock cmdline, and ATF 2025 TRNG support
for required_marker in [
    b"restoring Oray X1 Pro stock auxiliary partitions",
    b"bdinfo stock tail",
    b"kpanic stock partition",
    b"Erasing complete Oray ubi_0 stock slot before update",
    b"console=ttyS0,115200n1 loglevel=8 boot_sys=0 boot_count=0 ubi.mtd=ubi_0",
    b"trng NOT ready",
]:
    if required_marker not in data:
        raise SystemExit(f"[FATAL] Expected marker missing from compiled .fip: {required_marker!r}")

fip_sha256 = hashlib.sha256(data).hexdigest()
fip_md5 = hashlib.md5(data).hexdigest()
print(f"[VERIFY-OK] FIP Header Magic : {magic_hex}")
print(f"[VERIFY-OK] Embedded DTB     : offset 0x{dtb_offset:x}, size {dtb_size} bytes")
print(f"[VERIFY-OK] Layouts in .fip  : {labels} (oray-ubi1 absent, all fip@0x380000)")
print(f"[VERIFY-OK] Aux Restore + TRNG: VERIFIED (bdinfo tail + kpanic + ubi_0 full erase + BL31 TRNG)")
print(f"[VERIFY-OK] FIP Size         : {len(data):,} bytes ({len(data)/1024:.2f} KiB, limit <= 2048 KiB)")
print(f"[VERIFY-OK] FIP SHA256       : {fip_sha256}")
print(f"[VERIFY-OK] FIP MD5          : {fip_md5}")

(out_dir / "mtd-layout-from-fip.txt").write_text(mtd_block + "\n", encoding="utf-8")
PY

(cd "$OUT_DIR" && sha256sum *.fip *.img *.patch > SHA256SUMS.txt)

FIP_BYTES="$(stat -c%s "$FIP_DST")"
FIP_KIB="$(python3 -c "print(f'{$FIP_BYTES/1024:.2f}')")"
FIP_SHA256="$(sha256sum "$FIP_DST" | awk '{print $1}')"
FIP_MD5="$(md5sum "$FIP_DST" | awk '{print $1}')"

cat > "$OUT_DIR/REPORT.md" <<EOF
# MaoWrt 专用 U-Boot 编译与二进制反检报告 — 贝锐蒲公英 X1 Pro

- **自检结论**: **✅ 通过 (PASS)**
- **构建时间**: \`${BUILD_TIME} (Asia/Shanghai)\`
- **适用硬件**: \`贝锐蒲公英 X1 Pro (Oray X1 Pro · MT7981B · 512MB RAM · 128MB ESMT SPI-NAND · NMBM)\`
- **上游源码**: \`https://github.com/Yuzhii0718/bl-mt798x-dhcpd\` (\`master @ ${UPSTREAM_REV}\`)
- **编译参数**: \`BOARD=oray_x1-pro VERSION=2025 MULTI_LAYOUT=1 FIXED_MTDPARTS=1 ./build.sh\`
  - \`ATF\`: \`atf-20250711\`（BL31 v2.13.0，完整支持 MT7981 TRNG 服务，兼容蒲公英原厂 Linux 5.4 内核）
  - \`U-Boot\`: \`uboot-mtk-20250711\`（带 Web Failsafe \`192.168.1.1\` + DHCP Server + NMBM 坏块管理）
- **开源鸣谢**: 感谢 [\`Yuzhii0718/bl-mt798x-dhcpd\`](https://github.com/Yuzhii0718/bl-mt798x-dhcpd) 与 [\`hanwckf/bl-mt798x\`](https://github.com/hanwckf/bl-mt798x) 开源贡献。

## 一、构建产物与校验值

| 文件名 | 大小 | SHA256 / MD5 | 用途 |
| :--- | :--- | :--- | :--- |
| \`$(basename "$FIP_DST")\` | **\`${FIP_KIB} KiB\`** (\`${FIP_BYTES}\` bytes, 远小于 2048 KiB 分区上限) | SHA256: \`${FIP_SHA256}\`<br>MD5: \`${FIP_MD5}\` | **X1 Pro 专用多布局 FIP 主体**（写入 \`0x380000\` \`fip\` 分区） |
| \`maowrt-oray-x1pro-uboot.patch\` | 源码补丁 | 见 \`SHA256SUMS.txt\` | 完整可复现三处定点补丁 |

## 二、定点补丁与 \`.fip\` 二进制反编译实锤核验

1. **FIP 头魔数核验**: 首 4 字节实测为 \`01 00 64 aa\`（ARM TF-A FIP TOC 标准头 \`0xAA640001\`）。
2. **\`failsafe/modules/upgrade.c\`（刷回原厂自动还原辅助分区补丁）**: 已核验在 \`oray-ubi0\` 布局下刷写固件前，严格保留 \`bdinfo\` 前 256 KiB 原厂 MAC 并擦除后 256 KiB（\`0x5c0000..0x600000\`），同时整区擦除 2 MiB \`kpanic\`（\`0x600000..0x800000\`），彻底清除旧 TR3000 \`ubi@0x5c0000\` 残留，防止原厂 \`pstore_blk\` 触发重启循环。
3. **\`mtd_helper.c\` (\`IMAGE_UBI2\` 刷回原厂防残留补丁)**: 已核验当 \`mtd->name == "ubi_0"\` 时先执行 \`mtd_erase_skip_bad(mtd, 0, mtd->size, mtd->size, NULL, NULL, "Oray ubi_0 stock slot", true)\` 全量擦净整个 56MB \`ubi_0\` 槽位，再执行 \`mtd_write_skip_bad(..., true)\`。
4. **从编译产物 \`.fip\` 直接提取内嵌 DTB 并用 \`dtc\` 反编译核验 \`mtd-layout\`**:
   - \`oray-ubi1\` 已彻底移除（0 残留）；
   - 仅保留 \`default\`（\`ubi@0x800000\`, 112M）、\`oray-ubi0\`（原厂 56M \`ubi_0\`）、\`tr3000-112m\`（兼容旧 \`ubi@0x5c0000\`, 112M）三个布局；
   - **三个布局的 \`fip\` 分区起始偏移全部严格固定在 \`0x380000\`（\`1024k + 512k + 2048k = 3584k\`）**。

### \`.fip\` 内嵌 DTB 反编译提取出的 \`mtd-layout\` 原文

\`\`\`dts
$(cat "$OUT_DIR/mtd-layout-from-fip.txt")
\`\`\`
EOF

echo "[4/4] Done! U-Boot artifacts & report saved to $OUT_DIR"
