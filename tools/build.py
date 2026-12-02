"""1-command non-destructive mod builder and patcher for Rumble Racing PS2 (SLES-50120)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_TOOLS_DIR)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import car_stats  # noqa: E402
import fourcc  # noqa: E402
import gameplay_patch  # noqa: E402
import glbldata  # noqa: E402
import iso_edit  # noqa: E402
import iso_tool  # noqa: E402
import ps2_tex  # noqa: E402
import track_remix  # noqa: E402

MOD_VERSION = "0.3.0"
DEFAULT_MASTER = os.path.join(_ROOT_DIR, "01_master", "Rumble Racing (Europe) (En,Fr,De).bin")
DEFAULT_BALANCE = os.path.join(_ROOT_DIR, "mods", "cars", "balance.yaml")
DEFAULT_LIVERIES = os.path.join(_ROOT_DIR, "mods", "cars", "liveries", "manifest.yaml")
DEFAULT_GAMEPLAY = os.path.join(_ROOT_DIR, "mods", "gameplay.yaml")
DEFAULT_TRACK_REMIX = os.path.join(_ROOT_DIR, "mods", "tracks", "gauntlet_chaos", "config.yaml")
DEFAULT_DA4_REMIX = os.path.join(_ROOT_DIR, "mods", "tracks", "midnight_touge", "config.yaml")
DEFAULT_DIST = os.path.join(_ROOT_DIR, "dist")
DEFAULT_TMP = os.path.join(_ROOT_DIR, "extracted", "build_tmp")

RRMP_MAGIC = b"RRMP01\x00\x00"


def find_xdelta3() -> str | None:
    """Locate xdelta3 CLI on PATH or tools/bin/."""
    found = shutil.which("xdelta3")
    if found:
        return found
    local = os.path.join(_TOOLS_DIR, "bin", "xdelta3.exe")
    return local if os.path.exists(local) else None


def create_rrmpatch(src_path: str, dst_path: str, patch_path: str, block_size: int = 65536) -> dict:
    """Create a compact lossless delta patch between src_path and dst_path."""
    src_size = os.path.getsize(src_path)
    dst_size = os.path.getsize(dst_path)
    src_h = hashlib.sha256()
    dst_h = hashlib.sha256()

    records: list[tuple[int, bytes]] = []
    with open(src_path, "rb") as fs, open(dst_path, "rb") as fd:
        off = 0
        while off < dst_size:
            sb = fs.read(block_size) if off < src_size else b""
            db = fd.read(block_size)
            if sb:
                src_h.update(sb)
            dst_h.update(db)
            if db != sb:
                comp = zlib.compress(db, level=6)
                records.append((off, comp))
            off += len(db)
        while True:
            rem = fs.read(4 * 1024 * 1024)
            if not rem:
                break
            src_h.update(rem)

    src_sha = src_h.digest()
    dst_sha = dst_h.digest()

    os.makedirs(os.path.dirname(os.path.abspath(patch_path)), exist_ok=True)
    with open(patch_path, "wb") as fp:
        fp.write(RRMP_MAGIC)
        fp.write(struct.pack("<QQI", src_size, dst_size, len(records)))
        fp.write(src_sha)
        fp.write(dst_sha)
        for off, comp in records:
            fp.write(struct.pack("<QI", off, len(comp)))
            fp.write(comp)

    return {
        "format": "rrmpatch",
        "path": patch_path,
        "patch_bytes": os.path.getsize(patch_path),
        "changed_blocks": len(records),
        "src_sha256": src_sha.hex(),
        "dst_sha256": dst_sha.hex(),
    }


def apply_rrmpatch(src_path: str, patch_path: str, out_path: str) -> str:
    """Apply a .rrmpatch delta patch to src_path, writing out_path and verifying SHA-256."""
    with open(patch_path, "rb") as fp:
        magic = fp.read(8)
        if magic != RRMP_MAGIC:
            raise ValueError(f"Invalid patch magic: {magic!r}")
        src_size, dst_size, n_records = struct.unpack("<QQI", fp.read(20))
        expected_src_sha = fp.read(32).hex()
        expected_dst_sha = fp.read(32).hex()

        actual_src_sha = iso_tool.sha256_file(src_path)
        if actual_src_sha != expected_src_sha or os.path.getsize(src_path) != src_size:
            raise ValueError(
                f"Master disc mismatch: expected {expected_src_sha}, got {actual_src_sha}"
            )

        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        shutil.copyfile(src_path, out_path)
        with open(out_path, "r+b") as fout:
            fout.truncate(dst_size)
            for _ in range(n_records):
                off, clen = struct.unpack("<QI", fp.read(12))
                raw_block = zlib.decompress(fp.read(clen))
                fout.seek(off)
                fout.write(raw_block)

    actual_dst_sha = iso_tool.sha256_file(out_path)
    if actual_dst_sha != expected_dst_sha:
        raise AssertionError(
            f"Patched output SHA-256 mismatch: expected {expected_dst_sha}, got {actual_dst_sha}"
        )
    iso_tool.write_cue(out_path)
    return actual_dst_sha


def _ensure_extracted(
    master_bin: str,
    tmp_dir: str,
    audit: dict,
    disc_paths: list[str],
) -> dict[str, str]:
    """Extract clean files into tmp_dir if missing or stale."""
    os.makedirs(tmp_dir, exist_ok=True)
    by_upper = {f["path"].upper(): f for f in audit["files"]}
    disc = iso_edit.EditableDisc(master_bin)
    out: dict[str, str] = {}
    need: list[str] = []

    for dp in disc_paths:
        norm = dp.lstrip("/").upper()
        local_p = os.path.join(tmp_dir, dp.lstrip("/"))
        out[dp] = local_p
        ent = by_upper[norm]
        expected_sha = iso_tool.sha256_bytes(disc.read_file(ent))
        if not os.path.exists(local_p) or iso_tool.sha256_file(local_p) != expected_sha:
            need.append(dp)

    if need:
        iso_tool.extract_files(master_bin, tmp_dir, paths=need)
    return out


def run_build(
    master_bin: str = DEFAULT_MASTER,
    dist_dir: str = DEFAULT_DIST,
    balance_yaml: str = DEFAULT_BALANCE,
    liveries_manifest: str = DEFAULT_LIVERIES,
    gameplay_yaml: str = DEFAULT_GAMEPLAY,
    track_remix_yaml: str = DEFAULT_TRACK_REMIX,
    da4_remix_yaml: str = DEFAULT_DA4_REMIX,
    tmp_dir: str = DEFAULT_TMP,
    verify: bool = False,
) -> dict:
    t0 = time.time()
    print(f"[1/7] Auditing master disc: {master_bin}")
    audit = iso_tool.audit_disc(master_bin)
    if audit["exe_name"] != "SLES_501.20" or audit["vmode"] != "PAL":
        raise RuntimeError(f"Unexpected disc identity: {audit['exe_name']} / {audit['vmode']}")

    print("[2/7] Extracting clean SLES_501.20, GLBLDATA.PS2, DA2.TRK, and BB1.TRK/.LSC")
    extracted = _ensure_extracted(
        master_bin,
        tmp_dir,
        audit,
        [
            "SLES_501.20",
            "GLBLDATA.PS2",
            "DATA/LOCDA/DA2.TRK",
            "DATA/LOCBB/BB1.TRK",
            "DATA/LOCBB/BB1.LSC",
        ],
    )
    clean_elf = extracted["SLES_501.20"]
    clean_glbl = extracted["GLBLDATA.PS2"]
    clean_da2 = extracted["DATA/LOCDA/DA2.TRK"]
    clean_bb1 = extracted["DATA/LOCBB/BB1.TRK"]
    da4_lsc_bytes = open(extracted["DATA/LOCBB/BB1.LSC"], "rb").read()

    print(f"[3/7] Applying Track Remixes (DA2 Cyber Storm + DA4 Midnight Touge Drift)...")
    mod_da2 = os.path.join(tmp_dir, "DA2.TRK.mod")
    da2_res = track_remix.apply_remix(clean_da2, mod_da2, track_remix_yaml)
    da2_solid = da2_res.get("solid_obstacles", []) if da2_res.get("enabled") else []
    if da2_res.get("enabled"):
        print(
            f"      DA2.TRK {da2_res['src_size']:,} -> {da2_res['dst_size']:,} b | "
            f"actors={da2_res['total_placed']} (ground_hits={da2_res['ground_hits']}, solid={len(da2_solid)})"
        )
    mod_da4 = os.path.join(tmp_dir, "DA4.TRK.mod")
    da4_res = track_remix.apply_remix(clean_bb1, mod_da4, da4_remix_yaml)
    da4_solid = da4_res.get("solid_obstacles", []) if da4_res.get("enabled") else []
    if da4_res.get("enabled"):
        print(
            f"      DA4.TRK {da4_res['src_size']:,} -> {da4_res['dst_size']:,} b | "
            f"actors={da4_res['total_placed']} (ground_hits={da4_res['ground_hits']}, solid={len(da4_solid)}, sculpted={da4_res.get('sculpted_verts', 0)})"
        )
    da4_trk_bytes = open(mod_da4 if da4_res.get("enabled") else clean_bb1, "rb").read()
    solid_obstacles = da2_solid + da4_solid

    print(f"[4/7] Applying Vanilla+ stats & Gameplay patches (Unlock / Nightmare AI / P1 AI / Obstacles)")
    mod_elf_step1 = os.path.join(tmp_dir, "SLES_501.20.stats")
    mod_elf = os.path.join(tmp_dir, "SLES_501.20.mod")
    stat_res = car_stats.apply_balance(clean_elf, mod_elf_step1, balance_yaml)
    gp_res = gameplay_patch.apply_gameplay(
        mod_elf_step1, mod_elf, gameplay_yaml, solid_obstacles=solid_obstacles
    )
    print(
        f"      Stats: {len(stat_res['changes'])} fields | "
        f"Gameplay: {', '.join(gp_res['applied'])} (size={gp_res['size']:,} b)"
    )

    print(f"[5/7] Applying custom Rookie liveries: {os.path.relpath(liveries_manifest, _ROOT_DIR)}")
    mod_glbl = os.path.join(tmp_dir, "GLBLDATA.PS2.mod")
    tex_res = glbldata.apply_liveries(clean_glbl, mod_glbl, liveries_manifest)
    vram_bytes = tex_res["vram"]["total_vram_bytes"]
    print(
        f"      Repacked {len(tex_res['applied'])} liveries "
        f"(GLBLDATA {tex_res['src_size']:,} -> {tex_res['dst_size']:,} b | "
        f"VRAM {vram_bytes / (1024 * 1024):.2f} MB / 4.00 MB)"
    )

    print("[6/7] Patching disc image -> dist/rumble_mod_test.bin/.cue")
    os.makedirs(dist_dir, exist_ok=True)
    test_bin = os.path.join(dist_dir, "rumble_mod_test.bin")
    elf_bytes = open(mod_elf, "rb").read()
    glbl_bytes = open(mod_glbl, "rb").read()
    repls = {
        "SLES_501.20": elf_bytes,
        "GLBLDATA.PS2": glbl_bytes,
        "DATA/LOCDA/DA4.TRK": da4_trk_bytes,
        "DATA/LOCDA/DA4.LSC": da4_lsc_bytes,
    }
    da2_bytes = open(mod_da2, "rb").read() if da2_res.get("enabled") else None
    if da2_bytes is not None:
        repls["DATA/LOCDA/DA2.TRK"] = da2_bytes

    patch_ops = iso_tool.patch_files(master_bin, test_bin, repls)
    for k, v in patch_ops.items():
        print(
            f"      {k:<20} {v['mode']:<14} LBA {v['old_lba']}->{v['new_lba']} "
            f"({v['old_size']:,} -> {v['new_size']:,} b)"
        )

    print("[7/7] Generating distribution patch & build_manifest.json")
    rrmp_path = os.path.join(dist_dir, "rumble_mod.rrmpatch")
    patch_info = create_rrmpatch(master_bin, test_bin, rrmp_path)
    print(
        f"      rrmpatch: {os.path.basename(rrmp_path)} "
        f"({patch_info['patch_bytes']:,} b, {patch_info['changed_blocks']} blocks)"
    )

    xdelta_exe = find_xdelta3()
    xdelta_info = None
    if xdelta_exe:
        xd_path = os.path.join(dist_dir, "rumble_mod.xdelta")
        subprocess.run([xdelta_exe, "-e", "-f", "-s", master_bin, test_bin, xd_path], check=True)
        xdelta_info = {"path": xd_path, "patch_bytes": os.path.getsize(xd_path)}
        print(f"      xdelta3 : {os.path.basename(xd_path)} ({xdelta_info['patch_bytes']:,} b)")
    else:
        print("      xdelta3 : not found on PATH (using lossless .rrmpatch)")

    manifest = {
        "mod_version": MOD_VERSION,
        "target_serial": "SLES-50120",
        "target_vmode": "PAL",
        "master_sha256": patch_info["src_sha256"],
        "output_bin": "dist/rumble_mod_test.bin",
        "output_cue": "dist/rumble_mod_test.cue",
        "output_sha256": patch_info["dst_sha256"],
        "output_bytes": os.path.getsize(test_bin),
        "patch_rrmp": {
            "file": "dist/rumble_mod.rrmpatch",
            "bytes": patch_info["patch_bytes"],
            "changed_blocks": patch_info["changed_blocks"],
        },
        "patch_xdelta": (
            {"file": "dist/rumble_mod.xdelta", "bytes": xdelta_info["patch_bytes"]}
            if xdelta_info
            else None
        ),
        "mods": {
            "car_stats": {
                "config": "mods/cars/balance.yaml",
                "changed_fields": len(stat_res["changes"]),
            },
            "gameplay": {
                "config": "mods/gameplay.yaml",
                "applied": gp_res["applied"],
            },
            "liveries": tex_res["applied"],
            "track_remix": {
                "config": "mods/tracks/gauntlet_chaos/config.yaml",
                "enabled": bool(da2_res.get("enabled")),
                "counts": da2_res.get("counts"),
                "ground_hits": da2_res.get("ground_hits"),
            },
            "midnight_touge": {
                "config": "mods/tracks/midnight_touge/config.yaml",
                "enabled": bool(da4_res.get("enabled")),
                "counts": da4_res.get("counts"),
                "ground_hits": da4_res.get("ground_hits"),
                "sculpted_verts": da4_res.get("sculpted_verts", 0),
            },
        },
        "budgets": {
            "elf_bytes": len(elf_bytes),
            "glbldata_bytes": len(glbl_bytes),
            "da2_bytes": len(da2_bytes) if da2_bytes is not None else None,
            "da4_bytes": len(da4_trk_bytes),
            "vram_bytes": vram_bytes,
            "vram_limit_bytes": ps2_tex.GS_VRAM_LIMIT,
        },
        "disc_ops": patch_ops,
    }
    manifest_path = os.path.join(dist_dir, "build_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    if verify:
        _verify_build(
            master_bin,
            test_bin,
            elf_bytes,
            glbl_bytes,
            da2_bytes,
            da4_trk_bytes,
            da4_lsc_bytes,
            rrmp_path,
            manifest,
            tmp_dir,
        )

    print(f"Build completed in {time.time() - t0:.2f}s -> {manifest_path}")
    return manifest


def _verify_build(
    master_bin: str,
    test_bin: str,
    expected_elf: bytes,
    expected_glbl: bytes,
    expected_da2: bytes | None,
    expected_da4_trk: bytes,
    expected_da4_lsc: bytes,
    rrmp_path: str,
    manifest: dict,
    tmp_dir: str,
) -> None:
    print("\n[VERIFY] Running end-to-end disc & patch verification...")
    disc = iso_edit.EditableDisc(test_bin)
    got_elf = disc.read_file(disc.find("SLES_501.20;1"))
    got_glbl = disc.read_file(disc.find("GLBLDATA.PS2;1"))
    got_da4_trk = disc.read_file(disc.find("DATA/LOCDA/DA4.TRK;1"))
    got_da4_lsc = disc.read_file(disc.find("DATA/LOCDA/DA4.LSC;1"))
    assert got_elf == expected_elf, "Re-extracted SLES_501.20 mismatch!"
    assert got_glbl == expected_glbl, "Re-extracted GLBLDATA.PS2 mismatch!"
    assert got_da4_trk == expected_da4_trk, "Re-extracted DATA/LOCDA/DA4.TRK mismatch!"
    assert got_da4_lsc == expected_da4_lsc, "Re-extracted DATA/LOCDA/DA4.LSC mismatch!"
    da4_txf = fourcc.extract_resource(got_da4_trk, "txf ", 1)
    da4_txf_obj = ps2_tex.TXFContainer.from_bytes(da4_txf)
    da4_t0 = da4_txf_obj.textures[0]
    assert da4_txf_obj.decode_texture(da4_t0.tex_id, 0).size == (da4_t0.width, da4_t0.mips[0].height)
    if expected_da2 is not None:
        got_da2 = disc.read_file(disc.find("DATA/LOCDA/DA2.TRK;1"))
        assert got_da2 == expected_da2, "Re-extracted DATA/LOCDA/DA2.TRK mismatch!"
        da2_txf = fourcc.extract_resource(got_da2, "txf ", 1)
        assert ps2_tex.TXFContainer.from_bytes(da2_txf).decode_texture(7168, 0).size == (256, 256)
    test_audit = iso_tool.audit_disc(test_bin)
    assert test_audit["trk_count"] == 19, f"Expected 19 TRK files (15 retail + 3 FE + DA4), got {test_audit['trk_count']}"
    print("  [PASS] Re-extracted SLES_501.20, GLBLDATA.PS2, DA2.TRK & DA4.TRK/.LSC match 100% (19 TRKs intact)")

    fourcc.verify_ctos_consistency(got_glbl)
    print("  [PASS] GLBLDATA.PS2 Ctos + 111 SWVR 0x6000 alignment verified")

    for liv in manifest["mods"]["liveries"]:
        tid = int(liv["txf_id"])
        txf_raw = fourcc.extract_resource(got_glbl, "txf ", tid)
        txf_obj = ps2_tex.TXFContainer.from_bytes(txf_raw)
        im0 = txf_obj.decode_texture(mip_level=0)
        im3 = txf_obj.decode_texture(mip_level=3)
        assert im0.size == (512, 512) and im3.size == (64, 64)
        clda_vals = struct.unpack_from("<256H", txf_obj.clda, 0)
        assert all((v & 0x8000) == 0 for v in clda_vals), f"bit15 set in txf {tid}"
    print(f"  [PASS] All {len(manifest['mods']['liveries'])} liveries decoded (mip0+mip3, bit15=0)")

    tmp_verify_bin = os.path.join(tmp_dir, "_patch_verify.bin")
    tmp_verify_cue = os.path.join(tmp_dir, "_patch_verify.cue")
    try:
        patched_sha = apply_rrmpatch(master_bin, rrmp_path, tmp_verify_bin)
        assert patched_sha == manifest["output_sha256"]
        print(f"  [PASS] .rrmpatch applied to master -> exact SHA-256 ({patched_sha[:16]}...)")
    finally:
        for p in (tmp_verify_bin, tmp_verify_cue):
            if os.path.exists(p):
                os.remove(p)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rumble Racing PS2 mod builder")
    sub = ap.add_subparsers(dest="cmd")

    ap.add_argument("--master", default=DEFAULT_MASTER)
    ap.add_argument("--out-dir", default=DEFAULT_DIST)
    ap.add_argument("--balance", default=DEFAULT_BALANCE)
    ap.add_argument("--liveries", default=DEFAULT_LIVERIES)
    ap.add_argument("--gameplay", default=DEFAULT_GAMEPLAY)
    ap.add_argument("--track-remix", default=DEFAULT_TRACK_REMIX)
    ap.add_argument("--verify", action="store_true")

    p_app = sub.add_parser("apply-patch", help="Apply .rrmpatch or .xdelta to master BIN")
    p_app.add_argument("master_bin")
    p_app.add_argument("patch_file")
    p_app.add_argument("out_bin")

    args = ap.parse_args(argv)

    if args.cmd == "apply-patch":
        if args.patch_file.endswith(".xdelta"):
            xd = find_xdelta3()
            if not xd:
                raise SystemExit("xdelta3 not found on PATH")
            subprocess.run([xd, "-d", "-f", "-s", args.master_bin, args.patch_file, args.out_bin], check=True)
            iso_tool.write_cue(args.out_bin)
            print(f"Applied xdelta3 patch -> {args.out_bin}")
        else:
            sha = apply_rrmpatch(args.master_bin, args.patch_file, args.out_bin)
            print(f"Applied .rrmpatch -> {args.out_bin} (SHA-256: {sha})")
        return 0

    run_build(
        master_bin=args.master,
        dist_dir=args.out_dir,
        balance_yaml=args.balance,
        liveries_manifest=args.liveries,
        gameplay_yaml=args.gameplay,
        track_remix_yaml=args.track_remix,
        verify=args.verify,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
