#!/usr/bin/env python3
"""
Apply MaoWrt targeted fixes onto VIKINGYFY/immortalwrt (main / qualcommax):
1. Install 999-935-ath11k-nss-authorize-peer-on-sta-state.patch into
   package/kernel/mac80211/patches/nss/ath11k/ so open Wi-Fi networks
   (encryption='none', e.g. out-of-the-box MaoWrt-2.4G / MaoWrt-5G and
   guest open SSIDs) properly authorize peers in Qualcomm NSS wifili
   (fixing RX=0 / DHCP failure when nss_offload=1).
2. If the patch file changed or was newly added while an older mac80211
   build_dir already exists, remove build_dir's mac80211-* directory so
   OpenWrt cleanly re-prepares and recompiles ath11k.ko with the patch.
"""
import shutil
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: apply_vikingyfy_qualcommax_fixes.py <MAOWRT_ROOT>", file=sys.stderr)
        return 1

    maowrt_root = Path(sys.argv[1]).resolve()
    src_patch = (
        maowrt_root
        / "patches"
        / "vikingyfy-qualcommax"
        / "999-935-ath11k-nss-authorize-peer-on-sta-state.patch"
    )
    if not src_patch.is_file():
        print(f"[FATAL] Missing patch file: {src_patch}", file=sys.stderr)
        return 1

    dst_dir = Path("package/kernel/mac80211/patches/nss/ath11k")
    if not dst_dir.is_dir():
        print(f"[FATAL] Expected mac80211 NSS patch directory not found: {dst_dir}", file=sys.stderr)
        return 1

    dst_patch = dst_dir / src_patch.name
    src_bytes = src_patch.read_bytes()
    changed = (not dst_patch.is_file()) or (dst_patch.read_bytes() != src_bytes)

    if changed:
        shutil.copyfile(src_patch, dst_patch)
        print(f"[PATCH] Installed {dst_patch}")

    # Also check if an existing mac80211 build_dir lacks the patched string
    needs_mac80211_rebuild = changed
    for mac_c in Path("build_dir").glob("target-*/linux-*/mac80211-*/backports-*/drivers/net/wireless/ath/ath11k/mac.c"):
        txt = mac_c.read_text(encoding="utf-8", errors="replace")
        if "Unable to authorize NSS peer" not in txt:
            needs_mac80211_rebuild = True

    if needs_mac80211_rebuild:
        for mac_build in Path("build_dir").glob("target-*/linux-*/mac80211-*"):
            if mac_build.is_dir():
                print(f"[PATCH] Removing stale mac80211 build dir to force clean patch apply: {mac_build}")
                shutil.rmtree(mac_build)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
