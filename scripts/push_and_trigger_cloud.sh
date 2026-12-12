#!/usr/bin/env bash
# =====================================================================
# Push latest MaoWrt main branch & dispatch cloud GitHub Actions build
# Usage:
#   ./scripts/push_and_trigger_cloud.sh             # build the 17 new MT7981B/MT7986A SKUs & merge into v2026.12.12
#   ./scripts/push_and_trigger_cloud.sh all         # build all 23 SKUs from scratch
# =====================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAOWRT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$MAOWRT_ROOT"

if ! gh auth status >/dev/null 2>&1; then
  echo "[INFO] Logging into GitHub CLI on this machine..."
  gh auth login -h github.com -p https -w -s workflow --insecure-storage
fi

gh auth setup-git
git pull --rebase origin main
git push origin main

DEFAULT_NEW_SLUGS="cudy-tr3000-256m,xiaomi-ax3000t,h3c-nx30-pro,cmcc-rax3000m-emmc,cmcc-rax3000m-nand,glinet-mt3000,xiaomi-wr30u,qihoo-360t7,jcg-q30-pro,redmi-ax6000,ruijie-x60-pro,glinet-mt6000,tplink-xdr6088,tplink-xdr6086,jdcloud-re-cp-03,asus-tuf-ax4200,asus-tuf-ax6000"
TARGET_DEVICES="${1:-$DEFAULT_NEW_SLUGS}"

if [ "$TARGET_DEVICES" = "all" ]; then
  gh workflow run build-maowrt.yml \
    --repo huladabang/MaoWrt \
    -f device=all \
    -f publish_release=true \
    -f merge_existing_release=false
else
  gh workflow run build-maowrt.yml \
    --repo huladabang/MaoWrt \
    -f "device=${TARGET_DEVICES}" \
    -f publish_release=true \
    -f release_tag=v2026.12.12 \
    -f merge_existing_release=true
fi

echo "[OK] Pushed main & triggered cloud matrix build on huladabang/MaoWrt!"
gh run list --repo huladabang/MaoWrt --limit 3
