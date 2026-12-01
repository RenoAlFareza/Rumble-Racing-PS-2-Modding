"""ISO9660 + MODE2/2352 disc auditing, extraction, patching, and 1:1 verification."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import sys

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import iso_edit  # noqa: E402

SECTOR = iso_edit.SECTOR
UDATA = iso_edit.UDATA
USIZE = iso_edit.USIZE


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str, chunk_size: int = 4 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_files(disc: iso_edit.EditableDisc):
    """Yield dicts {'path', 'lba', 'size', 'dir_lba', 'rec_off'} for every file."""
    pvd = disc.user(16)
    root_lba = struct.unpack_from("<I", pvd, 156 + 2)[0]
    root_size = struct.unpack_from("<I", pvd, 156 + 10)[0]

    def _walk(lba: int, size: int, prefix: str):
        ents, _ = disc._dir_entries(lba, size)
        for e in ents:
            nm = e["name"]
            if nm in (b"\x00", b"\x01"):
                continue
            clean = nm.decode("latin-1").split(";")[0]
            full = f"{prefix}/{clean}"
            if e["flags"] & 2:
                yield from _walk(e["lba"], e["size"], full)
            else:
                yield {
                    "path": full.lstrip("/"),
                    "lba": e["lba"],
                    "size": e["size"],
                    "dir_lba": lba,
                    "rec_off": e["rec_off"],
                }

    yield from _walk(root_lba, root_size, "")


def audit_disc(bin_path: str) -> dict:
    """Inspect SYSTEM.CNF, PVD, file inventory, and key hashes."""
    disc = iso_edit.EditableDisc(bin_path)
    pvd = disc.user(16)
    vol_space = struct.unpack_from("<I", pvd, 80)[0]
    vol_id = pvd[40:72].decode("latin-1", errors="replace").strip()

    files = list(iter_files(disc))
    by_path = {f["path"].upper(): f for f in files}

    sys_cnf = b""
    if "SYSTEM.CNF" in by_path:
        sys_cnf = disc.read_file(by_path["SYSTEM.CNF"])

    boot_exe = ""
    vmode = ""
    for line in sys_cnf.decode("latin-1", errors="replace").splitlines():
        if line.strip().startswith("BOOT2"):
            boot_exe = line.split("=", 1)[1].strip()
        elif line.strip().startswith("VMODE"):
            vmode = line.split("=", 1)[1].strip()

    exe_name = boot_exe.replace("cdrom0:\\", "").split(";")[0].upper()
    key_hashes = {}
    for target in ("SYSTEM.CNF", exe_name, "GLBLDATA.PS2"):
        if target and target in by_path:
            key_hashes[target] = sha256_bytes(disc.read_file(by_path[target]))

    trks = [f for f in files if f["path"].upper().endswith(".TRK")]
    return {
        "bin_path": bin_path,
        "size_bytes": disc.size,
        "sectors": disc.sectors,
        "pvd_volume_space": vol_space,
        "volume_id": vol_id,
        "boot2": boot_exe,
        "vmode": vmode,
        "exe_name": exe_name,
        "file_count": len(files),
        "trk_count": len(trks),
        "trks": trks,
        "key_hashes": key_hashes,
        "files": files,
    }


def extract_files(
    bin_path: str,
    out_dir: str,
    paths: list[str] | None = None,
) -> dict[str, str]:
    """Extract specified disc paths (or all files if paths is None) into out_dir."""
    disc = iso_edit.EditableDisc(bin_path)
    wanted = {p.lstrip("/").split(";")[0].upper() for p in paths} if paths else None
    extracted: dict[str, str] = {}
    for entry in iter_files(disc):
        norm = entry["path"].upper()
        if wanted is not None and norm not in wanted:
            continue
        dst = os.path.join(out_dir, entry["path"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        data = disc.read_file(entry)
        with open(dst, "wb") as f:
            f.write(data)
        extracted[entry["path"]] = dst
    return extracted


def write_cue(bin_path: str, cue_path: str | None = None) -> str:
    """Write a valid MODE2/2352 single-track CUE sheet next to bin_path."""
    if cue_path is None:
        cue_path = os.path.splitext(bin_path)[0] + ".cue"
    bin_name = os.path.basename(bin_path)
    cue_text = (
        f'FILE "{bin_name}" BINARY\n'
        f"  TRACK 01 MODE2/2352\n"
        f"    INDEX 01 00:00:00\n"
    )
    with open(cue_path, "w", encoding="ascii", newline="\n") as f:
        f.write(cue_text)
    return cue_path


def patch_files(
    src_bin: str,
    dst_bin: str,
    replacements: dict[str, bytes],
    force_relocate: bool = False,
) -> dict[str, dict]:
    """Copy src_bin -> dst_bin and replace disc files safely.

    - Exact same size: overwrites user data in place (preserves original sectors).
    - Smaller size (not force_relocate): rewrites MODE2/Form1 sectors with 0x89 EOF
      marker and updates ISO9660 directory record size.
    - Larger size or force_relocate: appends fresh MODE2/Form1 sectors and updates
      ISO9660 directory record (LE+BE) and PVD volume space.
    """
    os.makedirs(os.path.dirname(os.path.abspath(dst_bin)), exist_ok=True)
    if os.path.abspath(src_bin) != os.path.abspath(dst_bin):
        shutil.copyfile(src_bin, dst_bin)

    disc = iso_edit.EditableDisc(dst_bin)
    results: dict[str, dict] = {}
    for disc_path, new_data in replacements.items():
        clean_path = disc_path.lstrip("/")
        if ";" not in clean_path:
            clean_path += ";1"
        ent = disc.find(clean_path)
        if not ent:
            dir_path, fname = clean_path.rsplit("/", 1) if "/" in clean_path else ("", clean_path)
            new_lba = disc.add_file(dir_path, fname, new_data)
            disc = iso_edit.EditableDisc(dst_bin)
            results[disc_path] = {
                "mode": "added",
                "old_lba": 0,
                "new_lba": new_lba,
                "old_size": 0,
                "new_size": len(new_data),
            }
            continue

        old_lba = ent["lba"]
        old_size = ent["size"]
        new_size = len(new_data)

        if not force_relocate and new_size == old_size:
            disc.write_user(old_lba, new_data)
            new_lba = old_lba
            mode = "in-place-exact"
        elif not force_relocate and new_size < old_size:
            disc.write_file(old_lba, new_data)
            disc.patch_extent(ent["dir_lba"], ent["rec_off"], old_lba, new_size)
            new_lba = old_lba
            mode = "in-place-shrunk"
        else:
            new_lba = iso_edit.relocate(dst_bin, clean_path, new_data=new_data)
            disc = iso_edit.EditableDisc(dst_bin)
            mode = "relocated"

        results[disc_path] = {
            "mode": mode,
            "old_lba": old_lba,
            "new_lba": new_lba,
            "old_size": old_size,
            "new_size": new_size,
        }

    write_cue(dst_bin)
    return results


def verify_1to1(bin_path: str, tmp_bin: str) -> bool:
    """Verify 1:1 in-place rebuild of SYSTEM.CNF + EXE matches master SHA-256."""
    info = audit_disc(bin_path)
    disc = iso_edit.EditableDisc(bin_path)
    by_path = {f["path"].upper(): f for f in info["files"]}
    repl = {}
    for key in ("SYSTEM.CNF", info["exe_name"]):
        if key in by_path:
            repl[key] = disc.read_file(by_path[key])
    patch_files(bin_path, tmp_bin, repl)
    src_hash = sha256_file(bin_path)
    dst_hash = sha256_file(tmp_bin)
    return src_hash == dst_hash


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rumble Racing PS2 ISO9660/MODE2 tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_aud = sub.add_parser("audit", help="Audit master BIN/ISO structure")
    p_aud.add_argument("bin_path")

    p_ext = sub.add_parser("extract", help="Extract files from BIN")
    p_ext.add_argument("bin_path")
    p_ext.add_argument("out_dir")
    p_ext.add_argument("paths", nargs="*", help="Optional disc paths to extract")

    p_v = sub.add_parser("verify-1to1", help="Verify 1:1 copy+patch matches SHA-256")
    p_v.add_argument("bin_path")
    p_v.add_argument("--tmp", default="extracted/_verify_1to1.bin")

    p_pat = sub.add_parser("patch", help="Patch one or more disc files")
    p_pat.add_argument("src_bin")
    p_pat.add_argument("dst_bin")
    p_pat.add_argument("pairs", nargs="+", help="DISC_PATH=LOCAL_FILE")

    args = ap.parse_args(argv)

    if args.cmd == "audit":
        info = audit_disc(args.bin_path)
        print(f"Disc       : {info['bin_path']}")
        print(f"Size       : {info['size_bytes']:,} bytes ({info['sectors']:,} sectors)")
        print(f"PVD Space  : {info['pvd_volume_space']:,} sectors | Volume ID: {info['volume_id']!r}")
        print(f"BOOT2      : {info['boot2']} | VMODE: {info['vmode']}")
        print(f"Files      : {info['file_count']} total, {info['trk_count']} .TRK files")
        print("Key SHA-256:")
        for k, v in info["key_hashes"].items():
            print(f"  {k:<16} {v}")
        print(".TRK Inventory:")
        for t in info["trks"]:
            print(f"  LBA {t['lba']:<7d} {t['size']:>10,} b  /{t['path']}")
        return 0

    if args.cmd == "extract":
        got = extract_files(args.bin_path, args.out_dir, args.paths or None)
        print(f"Extracted {len(got)} files to {args.out_dir}")
        for k, v in got.items():
            print(f"  /{k} -> {v}")
        return 0

    if args.cmd == "verify-1to1":
        os.makedirs(os.path.dirname(os.path.abspath(args.tmp)), exist_ok=True)
        try:
            ok = verify_1to1(args.bin_path, args.tmp)
            print(f"1:1 rebuild verification: {'PASS' if ok else 'FAIL'}")
            return 0 if ok else 1
        finally:
            for ext in ("", ".cue"):
                p = os.path.splitext(args.tmp)[0] + ext if ext else args.tmp
                if os.path.exists(p):
                    os.remove(p)

    if args.cmd == "patch":
        repl = {}
        for pair in args.pairs:
            disc_p, local_p = pair.split("=", 1)
            with open(local_p, "rb") as f:
                repl[disc_p] = f.read()
        res = patch_files(args.src_bin, args.dst_bin, repl)
        for k, v in res.items():
            print(f"  {k}: {v['mode']} LBA {v['old_lba']}->{v['new_lba']} ({v['old_size']:,} -> {v['new_size']:,} b)")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
