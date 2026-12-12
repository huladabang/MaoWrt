#!/usr/bin/env python3
"""
Aggregate per-device manifest-entry.json files into output/manifest.json for mao.fan/rom.
"""
import json
import sys
from datetime import datetime
from pathlib import Path


def main() -> int:
    maowrt_root = Path(__file__).resolve().parent.parent
    devices_cfg = json.loads((maowrt_root / "devices.json").read_text(encoding="utf-8"))
    out_root = maowrt_root / "output"

    entries = []
    for dev in devices_cfg["devices"]:
        entry_file = out_root / dev["slug"] / "manifest-entry.json"
        if entry_file.is_file():
            entries.append(json.loads(entry_file.read_text(encoding="utf-8")))

    manifest = {
        "brand": devices_cfg.get("brand", "MaoWrt"),
        "site": "https://mao.fan/rom",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "default_lan_ip": devices_cfg.get("default_lan_ip", "192.168.6.1"),
        "default_user": "root",
        "default_theme": "luci-theme-maofan",
        "device_count": len(entries),
        "devices": entries,
    }

    manifest_path = out_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[MANIFEST] Wrote {len(entries)} devices to {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
