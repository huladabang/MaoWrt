#!/usr/bin/env bash
# =====================================================================
# Publish locally built & verified MaoWrt release-assets/ to GitHub Releases
# Usage: ./scripts/publish_local_release.sh [release-tag] [repo]
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAOWRT_ROOT="${MAOWRT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
TAG="${1:-v$(TZ=Asia/Shanghai date +'%Y.%m.%d')}"
REPO="${2:-huladabang/MaoWrt}"
DIST_DIR="$MAOWRT_ROOT/release-assets"

if ! gh auth status >/dev/null 2>&1; then
  echo "[ERROR] gh CLI is not authenticated on this machine. Run: gh auth login" >&2
  exit 1
fi

if [ ! -f "$DIST_DIR/manifest.json" ] || ! grep -q "\"release_tag\": \"${TAG}\"" "$DIST_DIR/manifest.json"; then
  echo "[PACKAGE] Packaging local output/ into $DIST_DIR for tag $TAG..."
  EXTRA_PKG_ARGS=()
  if [ -n "${RELEASE_SLUGS:-}" ]; then
    EXTRA_PKG_ARGS+=(--slugs "$RELEASE_SLUGS" --require-all)
  elif [ -n "${MERGE_MANIFEST_URL:-}" ]; then
    EXTRA_PKG_ARGS+=(--merge-from-manifest-url "$MERGE_MANIFEST_URL" --require-all)
  elif [ "${REQUIRE_ALL_DEVICES:-0}" = "1" ]; then
    EXTRA_PKG_ARGS+=(--require-all)
  else
    EXTRA_PKG_ARGS+=(--only-built --require-all)
  fi
  python3 "$MAOWRT_ROOT/scripts/package_release.py" \
    --output-root "$MAOWRT_ROOT/output" \
    --dist-dir "$DIST_DIR" \
    --release-tag "$TAG" \
    --repo "$REPO" \
    "${EXTRA_PKG_ARGS[@]}"
fi

echo "[UPLOAD] Uploading companion Oray X1 Pro U-Boot / Migration firmware if present..."
MIGRATE_BIN="$MAOWRT_ROOT/output/oray-x1pro-migrate/oray_x1pro-migrate-uboot.bin"
UBOOT_DIR="$MAOWRT_ROOT/output/oray-x1pro-uboot"
if gh release view "uboot-oray-x1pro-sp1" --repo "$REPO" >/dev/null 2>&1; then
  [ -f "$MIGRATE_BIN" ] && gh release upload "uboot-oray-x1pro-sp1" "$MIGRATE_BIN" --clobber --repo "$REPO"
elif [ -d "$UBOOT_DIR" ]; then
  EXTRA_MIG=()
  [ -f "$MIGRATE_BIN" ] && EXTRA_MIG+=("$MIGRATE_BIN")
  gh release create "uboot-oray-x1pro-sp1" \
    "$UBOOT_DIR"/*.fip \
    "$UBOOT_DIR"/*.img \
    "$UBOOT_DIR"/*.patch \
    "$UBOOT_DIR/SHA256SUMS.txt" \
    "${EXTRA_MIG[@]}" \
    --repo "$REPO" \
    --title "MaoWrt 贝锐蒲公英 X1 Pro 专用三布局 U-Boot (SP1)" \
    --notes-file "$UBOOT_DIR/REPORT.md" \
    --latest=false
fi

echo "[UPLOAD] Publishing official MaoWrt Release ${TAG} -> ${REPO}..."
if gh release view "$TAG" --repo "$REPO" >/dev/null 2>&1; then
  gh release upload "$TAG" \
    "$DIST_DIR"/maowrt-* \
    "$DIST_DIR/manifest.json" \
    "$DIST_DIR/SHA256SUMS.txt" \
    --clobber \
    --repo "$REPO"
  gh release edit "$TAG" \
    --repo "$REPO" \
    --title "MaoWrt ${TAG}" \
    --notes-file "$DIST_DIR/RELEASE_NOTES.md" \
    --latest
else
  gh release create "$TAG" \
    "$DIST_DIR"/maowrt-* \
    "$DIST_DIR/manifest.json" \
    "$DIST_DIR/SHA256SUMS.txt" \
    --repo "$REPO" \
    --title "MaoWrt ${TAG}" \
    --notes-file "$DIST_DIR/RELEASE_NOTES.md" \
    --latest
fi

echo "[DONE] Published https://github.com/${REPO}/releases/tag/${TAG}"
echo "[DONE] Live manifest.json: https://github.com/${REPO}/releases/latest/download/manifest.json"
