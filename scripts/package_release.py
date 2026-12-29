#!/usr/bin/env python3
"""
MaoWrt Release Packager & Structured manifest.json Generator (for GitHub Releases & mao.fan/rom).

Produces in --dist-dir:
  - maowrt-<tag>-<slug>-squashfs-sysupgrade.<bin|itb|img.gz>
    or maowrt-<tag>-<slug>-squashfs-combined-efi.img.gz (standardized firmware filenames)
  - maowrt-<tag>-<slug>-squashfs-factory.bin           (optional U-Boot factory image when built)
  - maowrt-<tag>-<slug>.manifest                       (installed package list)
  - maowrt-<tag>-flash-guides.tar.gz                   (archived per-device flash guides & reports)
  - manifest.json                                      (structured metadata for https://mao.fan/rom)
  - SHA256SUMS.txt                                     (checksums of all release assets)
  - RELEASE_NOTES.md                                   (GitHub Release markdown body)
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tarfile
import urllib.request
from datetime import datetime
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(url: str, dst: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "MaoWrt-Release-Packager/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, dst.open("wb") as out:
        shutil.copyfileobj(resp, out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--maowrt-root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--output-root", default="")
    ap.add_argument("--dist-dir", required=True)
    ap.add_argument("--release-tag", required=True)
    ap.add_argument("--repo", default="huladabang/MaoWrt")
    ap.add_argument("--require-all", action="store_true")
    ap.add_argument(
        "--merge-from-manifest-url",
        default="",
        help="Optional live manifest.json URL or local file path to carry forward devices not rebuilt in this partial run",
    )
    ap.add_argument(
        "--slugs",
        default="",
        help="Optional comma-separated device slugs to package as an explicit release subset",
    )
    ap.add_argument(
        "--only-built",
        action="store_true",
        help="Package only devices that have local output/<slug>/manifest-entry.json (or merged entries)",
    )
    args = ap.parse_args()

    maowrt_root = Path(args.maowrt_root).resolve()
    output_root = Path(args.output_root).resolve() if args.output_root else (maowrt_root / "output")
    dist_dir = Path(args.dist_dir).resolve()
    tag = args.release_tag.strip()
    repo = args.repo.strip()

    cfg = json.loads((maowrt_root / "devices.json").read_text(encoding="utf-8"))
    if args.slugs.strip():
        wanted_slugs = {s.strip() for s in args.slugs.split(",") if s.strip()}
        unknown_slugs = sorted(wanted_slugs - {d["slug"] for d in cfg["devices"]})
        if unknown_slugs:
            print(f"[FATAL] Unknown --slugs not in devices.json: {unknown_slugs}", file=sys.stderr)
            return 2
        cfg["devices"] = [d for d in cfg["devices"] if d["slug"] in wanted_slugs]

    prev_by_slug: dict[str, dict] = {}
    if args.merge_from_manifest_url.strip():
        m_url = args.merge_from_manifest_url.strip()
        try:
            m_path = Path(m_url)
            if m_path.is_file():
                prev_manifest = json.loads(m_path.read_text(encoding="utf-8"))
            else:
                req = urllib.request.Request(m_url, headers={"User-Agent": "MaoWrt-Release-Packager/1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    prev_manifest = json.loads(resp.read().decode("utf-8"))
            for item in prev_manifest.get("devices", []):
                if item.get("status") == "PASS" and item.get("slug"):
                    prev_by_slug[item["slug"]] = item
            print(f"[MERGE] Loaded {len(prev_by_slug)} existing device(s) from {m_url}")
        except Exception as exc:
            print(f"[WARN] Could not load previous manifest from {m_url}: {exc}", file=sys.stderr)

    if args.only_built:
        cfg["devices"] = [
            d
            for d in cfg["devices"]
            if (output_root / d["slug"] / "manifest-entry.json").is_file() or d["slug"] in prev_by_slug
        ]

    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)
    guides_stage = dist_dir / "_flash_guides_stage"
    guides_stage.mkdir(parents=True, exist_ok=True)

    dl_base = f"https://github.com/{repo}/releases/download/{tag}"
    mirror_prefix = "https://ghfast.top/"

    manifest_devices = []
    missing_slugs = []

    for dev in cfg["devices"]:
        slug = dev["slug"]
        dev_out = output_root / slug
        entry_file = dev_out / "manifest-entry.json"

        dev_guide_dir = guides_stage / slug
        dev_guide_dir.mkdir(parents=True, exist_ok=True)
        guide_rel = dev.get("flash_guide", f"docs/flash-guides/{slug}.md")
        guide_src = maowrt_root / guide_rel
        if guide_src.is_file():
            shutil.copyfile(guide_src, dev_guide_dir / "FLASH-GUIDE.md")
        guide_url = f"https://github.com/{repo}/blob/main/{guide_rel}"

        if entry_file.is_file():
            entry = json.loads(entry_file.read_text(encoding="utf-8"))
            if entry.get("status") != "PASS":
                print(f"[FATAL] Device {slug} did not PASS compliance check!", file=sys.stderr)
                return 2

            orig_fw = dev_out / entry["filename"]
            if not orig_fw.is_file():
                print(f"[FATAL] Firmware file missing: {orig_fw}", file=sys.stderr)
                return 2

            if orig_fw.name.endswith("-squashfs-combined-efi.img.gz"):
                fw_suffix = "-squashfs-combined-efi.img.gz"
            elif orig_fw.name.endswith("-squashfs-sysupgrade.img.gz"):
                fw_suffix = "-squashfs-sysupgrade.img.gz"
            elif orig_fw.name.endswith(".itb"):
                fw_suffix = "-squashfs-sysupgrade.itb"
            else:
                fw_suffix = "-squashfs-sysupgrade.bin"
            m_ver = re.match(
                r"^maowrt-(v[^-]+)-" + re.escape(slug) + r"-squashfs-(?:sysupgrade\.(?:bin|itb|img\.gz)|combined-efi\.img\.gz)$",
                orig_fw.name,
            )
            item_ver = m_ver.group(1) if m_ver else tag
            norm_fw_name = f"maowrt-{item_ver}-{slug}{fw_suffix}"
            norm_fw_dst = dist_dir / norm_fw_name
            shutil.copyfile(orig_fw, norm_fw_dst)

            fw_sha = sha256_file(norm_fw_dst)
            if fw_sha != entry["sha256"]:
                print(f"[FATAL] SHA256 mismatch after copying {orig_fw}!", file=sys.stderr)
                return 2

            # Optional factory.bin (for first-time U-Boot / OEM Web UI flashers)
            orig_factories = sorted(dev_out.glob("*-squashfs-factory.bin")) + sorted(dev_out.glob("*-factory.bin"))
            norm_factory_name = ""
            factory_sha = ""
            if orig_factories:
                norm_factory_name = f"maowrt-{item_ver}-{slug}-squashfs-factory.bin"
                shutil.copyfile(orig_factories[0], dist_dir / norm_factory_name)
                factory_sha = sha256_file(dist_dir / norm_factory_name)

            # Copy .manifest
            orig_manifests = sorted(dev_out.glob("*.manifest"))
            norm_manifest_name = ""
            if orig_manifests:
                norm_manifest_name = f"maowrt-{item_ver}-{slug}.manifest"
                shutil.copyfile(orig_manifests[0], dist_dir / norm_manifest_name)

            report_src = dev_out / "REPORT.md"
            if report_src.is_file():
                shutil.copyfile(report_src, dev_guide_dir / "BUILD-REPORT.md")

            dl_url = f"{dl_base}/{norm_fw_name}"
            manifest_url = f"{dl_base}/{norm_manifest_name}" if norm_manifest_name else ""

            device_record = {
                "slug": slug,
                "web_slug": dev.get("web_slug", slug),
                "device_type": dev.get("device_type", "router"),
                "name": dev["name"],
                "vendor": dev["vendor"],
                "model": dev["model"],
                "soc": dev["soc"],
                "ram": dev["ram"],
                "flash": dev["flash"],
                "storage_type": dev.get("storage_type", "nand"),
                "wifi": dev.get("wifi", ""),
                "ports": dev.get("ports", ""),
                "usb_lite": dev["usb_lite"],
                "branch": dev["branch"],
                "kernel": entry["kernel"],
                "version": item_ver,
                "filename": norm_fw_name,
                "size_bytes": entry["size_bytes"],
                "size_mib": entry["size_mib"],
                "estimated_overlay_mib": entry["estimated_overlay_mib"],
                "sha256": fw_sha,
                "download_url": dl_url,
                "mirror_download_url": f"{mirror_prefix}{dl_url}",
                "package_manifest_url": manifest_url,
                "flash_guide_url": guide_url,
                "article_url": dev.get("article_url", ""),
                "spec_url": dev.get("spec_url", ""),
                "default_lan_ip": cfg.get("default_lan_ip", "192.168.6.1"),
                "default_ssid_2g": entry.get("default_ssid_2g", "MaoWrt-2.4G"),
                "default_ssid_5g": entry.get("default_ssid_5g", "MaoWrt-5G"),
                "tailscale_luci": entry.get("tailscale_luci", ""),
                "supported_devices": entry.get("supported_devices", []),
                "built_at": entry["built_at"],
                "status": "PASS",
            }
            if norm_factory_name:
                fac_url = f"{dl_base}/{norm_factory_name}"
                device_record["factory_filename"] = norm_factory_name
                device_record["factory_sha256"] = factory_sha
                device_record["factory_download_url"] = fac_url
                device_record["mirror_factory_download_url"] = f"{mirror_prefix}{fac_url}"
        elif slug in prev_by_slug:
            prev = prev_by_slug[slug]
            if prev["filename"].endswith("-squashfs-combined-efi.img.gz"):
                fw_suffix = "-squashfs-combined-efi.img.gz"
            elif prev["filename"].endswith("-squashfs-sysupgrade.img.gz"):
                fw_suffix = "-squashfs-sysupgrade.img.gz"
            elif prev["filename"].endswith(".itb"):
                fw_suffix = "-squashfs-sysupgrade.itb"
            else:
                fw_suffix = "-squashfs-sysupgrade.bin"
            m_prev_ver = re.match(
                r"^maowrt-(v[^-]+)-" + re.escape(slug) + r"-squashfs-(?:sysupgrade\.(?:bin|itb|img\.gz)|combined-efi\.img\.gz)$",
                prev["filename"],
            )
            item_ver = (prev.get("version") or "").strip() or (m_prev_ver.group(1) if m_prev_ver else tag)
            norm_fw_name = f"maowrt-{item_ver}-{slug}{fw_suffix}"
            norm_fw_dst = dist_dir / norm_fw_name
            print(f"[MERGE] Carrying forward verified firmware for {slug} ({item_ver}) from {prev['download_url']}...")
            download_file(prev["download_url"], norm_fw_dst)
            fw_sha = sha256_file(norm_fw_dst)
            if fw_sha != prev["sha256"]:
                print(f"[FATAL] SHA256 mismatch on carried-forward {slug}: {fw_sha} != {prev['sha256']}", file=sys.stderr)
                return 2

            norm_manifest_name = ""
            if prev.get("package_manifest_url"):
                norm_manifest_name = f"maowrt-{item_ver}-{slug}.manifest"
                download_file(prev["package_manifest_url"], dist_dir / norm_manifest_name)

            dl_url = f"{dl_base}/{norm_fw_name}"
            manifest_url = f"{dl_base}/{norm_manifest_name}" if norm_manifest_name else ""

            device_record = {
                "slug": slug,
                "web_slug": dev.get("web_slug", slug),
                "device_type": dev.get("device_type", "router"),
                "name": dev["name"],
                "vendor": dev["vendor"],
                "model": dev["model"],
                "soc": dev["soc"],
                "ram": dev["ram"],
                "flash": dev["flash"],
                "storage_type": dev.get("storage_type", "nand"),
                "wifi": dev.get("wifi", ""),
                "ports": dev.get("ports", ""),
                "usb_lite": dev["usb_lite"],
                "branch": dev["branch"],
                "kernel": prev["kernel"],
                "version": item_ver,
                "filename": norm_fw_name,
                "size_bytes": prev["size_bytes"],
                "size_mib": prev["size_mib"],
                "estimated_overlay_mib": prev["estimated_overlay_mib"],
                "sha256": fw_sha,
                "download_url": dl_url,
                "mirror_download_url": f"{mirror_prefix}{dl_url}",
                "package_manifest_url": manifest_url,
                "flash_guide_url": guide_url,
                "article_url": dev.get("article_url", ""),
                "spec_url": dev.get("spec_url", ""),
                "default_lan_ip": cfg.get("default_lan_ip", "192.168.6.1"),
                "default_ssid_2g": prev.get("default_ssid_2g", "MaoWrt-2.4G"),
                "default_ssid_5g": prev.get("default_ssid_5g", "MaoWrt-5G"),
                "tailscale_luci": prev.get("tailscale_luci", ""),
                "supported_devices": prev.get("supported_devices", []),
                "built_at": prev["built_at"],
                "status": "PASS",
            }
            if prev.get("factory_download_url"):
                norm_factory_name = f"maowrt-{item_ver}-{slug}-squashfs-factory.bin"
                download_file(prev["factory_download_url"], dist_dir / norm_factory_name)
                fac_sha = sha256_file(dist_dir / norm_factory_name)
                fac_url = f"{dl_base}/{norm_factory_name}"
                device_record["factory_filename"] = norm_factory_name
                device_record["factory_sha256"] = fac_sha
                device_record["factory_download_url"] = fac_url
                device_record["mirror_factory_download_url"] = f"{mirror_prefix}{fac_url}"
        else:
            shutil.rmtree(dev_guide_dir, ignore_errors=True)
            missing_slugs.append(slug)
            continue

        if slug == "oray-x1pro":
            uboot_fip_url = f"https://github.com/{repo}/releases/download/uboot-oray-x1pro-sp1/maowrt-uboot-mt7981-oray-x1pro-sp1-nmbm-multilayout.fip"
            migrate_fw_url = f"https://github.com/{repo}/releases/download/uboot-oray-x1pro-sp1/oray_x1pro-migrate-uboot.bin"
            device_record["companion_uboot_url"] = uboot_fip_url
            device_record["companion_migrate_url"] = migrate_fw_url
        elif slug == "tenda-be7200-ultra":
            device_record["companion_migrate_url"] = (
                f"https://github.com/{repo}/releases/download/transition-tenda-be7200-ultra/tenda_be12-pro-transition.bin"
            )
            device_record["companion_migrate_sha256"] = (
                "3cc9935819f226dec8d4fc98d169ace9aaad4e79f57f5d7c786091c81560e6c5"
            )

        manifest_devices.append(device_record)

    if args.require_all and missing_slugs:
        print(f"[FATAL] Missing built devices for full release: {missing_slugs}", file=sys.stderr)
        return 2
    if not manifest_devices:
        print("[FATAL] No built device outputs found to package!", file=sys.stderr)
        return 2

    # Archive flash guides & reports
    guides_tar_name = f"maowrt-{tag}-flash-guides.tar.gz"
    with tarfile.open(dist_dir / guides_tar_name, "w:gz") as tf:
        for item in sorted(guides_stage.iterdir()):
            tf.add(item, arcname=item.name)
    shutil.rmtree(guides_stage)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    manifest_obj = {
        "schema_version": "1.1",
        "brand": cfg.get("brand", "MaoWrt"),
        "repo": repo,
        "site": cfg.get("site", "https://mao.fan/rom"),
        "release_tag": tag,
        "release_url": f"https://github.com/{repo}/releases/tag/{tag}",
        "latest_manifest_url": f"https://github.com/{repo}/releases/latest/download/manifest.json",
        "sha256sums_url": f"{dl_base}/SHA256SUMS.txt",
        "flash_guides_archive_url": f"{dl_base}/{guides_tar_name}",
        "generated_at": now_str,
        "default_lan_ip": cfg.get("default_lan_ip", "192.168.6.1"),
        "default_user": cfg.get("default_user", "root"),
        "default_ssid_2g": cfg.get("default_ssid_2g", "MaoWrt-2.4G"),
        "default_ssid_5g": cfg.get("default_ssid_5g", "MaoWrt-5G"),
        "default_theme": cfg.get("default_theme", "luci-theme-maofan"),
        "device_count": len(manifest_devices),
        "devices": manifest_devices,
    }
    manifest_path = dist_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Compute SHA256SUMS.txt over all downloadable release assets
    sha_lines = []
    for fpath in sorted(dist_dir.iterdir()):
        if fpath.is_file() and fpath.name not in ("SHA256SUMS.txt", "RELEASE_NOTES.md"):
            sha_lines.append(f"{sha256_file(fpath)}  {fpath.name}")
    (dist_dir / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    # Generate rich Markdown RELEASE_NOTES.md
    notes = [
        f"## MaoWrt `{tag}` 路由器与有线网关社区测试固件（共 {len(manifest_devices)} 款）",
        "",
        "- **固件定位**：猫点饭（[mao.fan/rom](https://mao.fan/rom)）路由器、有线网关与光猫社区测试固件（仅限同板名、同存储介质、同分区布局系统内升级，全链路统一 `maowrt-*` 命名）",
        "- **默认管理地址**：`http://192.168.6.1`（用户名 `root`，**初始密码为空**，请在受控有线环境首次登录后立即修改）",
        "- **默认无线说明**：无线机型默认初始开放无密码（双频机型为 `MaoWrt-2.4G` / `MaoWrt-5G`，三频机型另含 `MaoWrt-5.8G` / `MaoWrt-6G`，纯有线网关与无 Wi-Fi 光猫无无线射频；具体网口与无线参数请以各机型单机升级说明为准）",
        "- **存储与变体隔离**：不同物理闪存容量、介质或分区布局版本（如 `Cudy TR3000 128MB` vs `256MB 版`、`RAX3000M / XR30 eMMC 算力版` vs `128M NAND 普通版`）均提供**独立专版固件**，升级前请严格按单机说明只读核对 `board_name` 与实际分区起点/容量。",
        "- **内置核心生态**：`luci-theme-maofan`（猫点饭仪表盘 + 内置纯 C `maofan-stun` NAT 检测）、`luci-app-device-gateway`（旁路由按设备指定网关）、`quark-webdav-lite`（轻量夸克 WebDAV）、`luci-app-store`（iStore 商店）、`tailscale` + `luci-app-tailscale-community`（`VPN → Tailscale` 中文图形界面）、同源内核 `kmod-tun` / `kmod-nft-tproxy` / `FullCone NAT1`、国内高校智能软件源镜像。",
        "- **纯净合规门禁**：**0 预置代理插件 / 0 Ruby 冗余**，全部机型均通过 RootFS 解包与剩余空间红线硬核验。",
        "",
        "---",
        "",
        f"### 📦 本次发布机型矩阵与校验值（{len(manifest_devices)} 款）",
        "",
        "| 机型 | 芯片 / 规格 | 升级包文件 | 体积 / 预估可用 Overlay | SHA-256 | 刷机说明 |",
        "| :--- | :--- | :--- | :---: | :--- | :---: |",
    ]
    for d in manifest_devices:
        usb_tag = " · USB 轻NAS" if d["usb_lite"] else ""
        notes.append(
            f"| **{d['name']}** | `{d['soc']}` · {d['ram']}/{d['flash']}{usb_tag} | "
            f"`{d['filename']}` | `{d['size_mib']:.2f} MiB` / `~{d['estimated_overlay_mib']:.1f} MiB` | "
            f"`{d['sha256']}` | [查看说明]({d['flash_guide_url']}) |"
        )

    notes.extend([
        "",
        "---",
        "",
        "### 🔗 `mao.fan/rom` 自动化对接端点",
        "",
        f"- **最新版结构化清单 (`manifest.json`)**：`https://github.com/{repo}/releases/latest/download/manifest.json`",
        f"- **本版本校验和 (`SHA256SUMS.txt`)**：`{dl_base}/SHA256SUMS.txt`",
        f"- **贝锐蒲公英 X1 Pro 专用三布局 U-Boot & 旧版免拆迁移套件**：[前往 `uboot-oray-x1pro-sp1` 专版下载](https://github.com/{repo}/releases/tag/uboot-oray-x1pro-sp1)",
        "",
    ])
    (dist_dir / "RELEASE_NOTES.md").write_text("\n".join(notes), encoding="utf-8")

    print(f"[PACKAGE-OK] Packaged {len(manifest_devices)} devices into {dist_dir} for tag {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
