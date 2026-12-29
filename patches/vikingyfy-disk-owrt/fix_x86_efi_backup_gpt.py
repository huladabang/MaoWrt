#!/usr/bin/env python3
"""
Rebuild & strictly verify valid Backup GPT header + partition entry array at the end of
OpenWrt x86_64 combined-efi.img (fixing gen_image_generic.sh's trailing 63-sector zero padding
that overwrote ptgen's backup GPT), while preserving the exact 4-byte MBR disk signature,
hybrid BIOS GRUB boot code, Disk GUID, and all partition contents.
"""
import struct
import subprocess
import sys
import zlib
from pathlib import Path


def verify_gpt(img: bytes) -> None:
    if len(img) % 512 != 0:
        raise AssertionError(f"Image size {len(img)} is not a multiple of 512-byte sectors")
    sectors = len(img) // 512
    entries = img[1024:17408]
    if img[-33 * 512 : -512] != entries:
        raise AssertionError("Backup GPT entry array at LBA (sectors-33..sectors-2) mismatches primary LBA 2..33!")
    for here, other, array_lba in [(1, sectors - 1, 2), (sectors - 1, 1, sectors - 33)]:
        hdr = bytearray(img[here * 512 : here * 512 + 92])
        if hdr[:8] != b"EFI PART":
            raise AssertionError(f"Missing 'EFI PART' signature at LBA {here}")
        if struct.unpack_from("<QQ", hdr, 24) != (here, other):
            raise AssertionError(f"Unexpected my_lba/alternate_lba at LBA {here}: {struct.unpack_from('<QQ', hdr, 24)}")
        if struct.unpack_from("<Q", hdr, 72)[0] != array_lba:
            raise AssertionError(f"Unexpected partition_entry_lba at LBA {here}")
        if struct.unpack_from("<I", hdr, 88)[0] != (zlib.crc32(entries) & 0xFFFFFFFF):
            raise AssertionError(f"Partition entry array CRC32 mismatch at LBA {here}")
        exp_crc = struct.unpack_from("<I", hdr, 16)[0]
        hdr[16:20] = b"\x00\x00\x00\x00"
        if (zlib.crc32(hdr) & 0xFFFFFFFF) != exp_crc:
            raise AssertionError(f"GPT header CRC32 mismatch at LBA {here}")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <combined-efi.img>", file=sys.stderr)
        return 2
    img_path = Path(sys.argv[1])
    orig = img_path.read_bytes()
    orig_boot_and_sig = orig[:444]
    orig_disk_guid = orig[568:584]
    orig_entries = orig[1024:17408]

    subprocess.run(["/usr/sbin/sgdisk", "-e", str(img_path)], check=True, capture_output=True, text=True)

    # Restore exact hybrid GRUB MBR bootstrap (0..439) and 4-byte MBR disk signature (440..443)
    with img_path.open("r+b") as fp:
        fp.seek(0)
        fp.write(orig_boot_and_sig)

    repaired = img_path.read_bytes()
    if len(repaired) != len(orig):
        raise AssertionError(f"Image size changed after sgdisk -e: {len(orig)} -> {len(repaired)}")
    if repaired[:444] != orig_boot_and_sig:
        raise AssertionError("MBR bootstrap / 4-byte disk signature was altered!")
    if repaired[568:584] != orig_disk_guid:
        raise AssertionError("GPT Disk GUID was altered!")
    if repaired[1024:17408] != orig_entries:
        raise AssertionError("Primary GPT partition entries were altered!")

    verify_gpt(repaired)
    v = subprocess.run(["/usr/sbin/sgdisk", "-v", str(img_path)], check=True, capture_output=True, text=True)
    if "No problems found" not in v.stdout:
        raise AssertionError(f"sgdisk -v reported warnings/errors:\n{v.stdout}\n{v.stderr}")

    print(f"[X86-EFI-GPT-OK] Verified primary + backup GPT CRC32 & sgdisk -v on {img_path.name} ({len(repaired) // 512} sectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
