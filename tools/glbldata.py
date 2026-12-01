"""GLBLDATA.PS2 car registry, livery exporter, and manifest-driven TXF repacker."""

from __future__ import annotations

import argparse
import os
import sys

import yaml
from PIL import Image

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import fourcc  # noqa: E402
import ps2_tex  # noqa: E402

# Verified mapping between GLBLDATA.PS2 car_idx (0..36) and SLES_501.20 display names
CAR_REGISTRY = [
    (0, "STOCKCAR_1", "Widow Maker"),
    (1, "STOCKCAR_2", "High Roller"),
    (2, "STOCKCAR_3", "Serpent"),
    (3, "STOCKCAR_4", "Revolution"),
    (4, "STOCKCAR_5", "Cobalt"),
    (5, "STOCKCAR_6", "Dragon"),
    (6, "TRUCK_HOGHOLLOW", "Hog-en-ator"),
    (7, "TRUCK_ACME", "Purple Haze"),
    (8, "TRUCK_EA_SPORTS", "Sporticus"),
    (9, "TRUCK_EA_BIG", "Gamecus"),
    (10, "MANDRAKE", "Mandrake"),
    (11, "MANDRAKE_2", "Stinger"),
    (12, "IMPALA", "El Diablo"),
    (13, "IMPALA_2", "Maniac"),
    (14, "MANTEE", "Mantee"),
    (15, "MANTEE_2", "Malice"),
    (16, "LINCOLN59", "Road Kill"),
    (17, "LINCOLN59CAMO", "Buck Shot"),
    (18, "SUPERBIRD", "Direwolf"),
    (19, "SUPERBIRD_2", "Muscle Car"),
    (20, "COMPACT", "Silver Streak"),
    (21, "COMPACT_2", "Jolly Roger"),
    (22, "MINI", "The Banger"),
    (23, "MINI_2", "Escargot"),
    (24, "SPORTS1", "Tiberius"),
    (25, "SPORTS2", "Cataclysm"),
    (26, "MAELSTROM", "Blue Devil"),
    (27, "MAELSTROM_2", "Maelstrom"),
    (28, "MINIVAN", "Van Go"),
    (29, "MINIVAN_2", "Van Itty"),
    (30, "REDNECK", "Redneck Rocket"),
    (31, "JETCAR", "Thor"),
    (32, "RVEE", "Road Trip"),
    (33, "ROADCAPTAIN", "Interceptor"),
    (34, "ROCKETCAR", "XXS-TOMCAT"),
    (35, "EXTRA1", "Vortex"),
    (36, "EXTRA2", "(Unused Extra 2)"),
]


def resolve_txf_id(target: str) -> int:
    """Resolve '10000' or 'Widow Maker:A' or 'STOCKCAR_1:B' -> integer txf resource ID."""
    if target.isdigit():
        return int(target)
    if ":" in target:
        car_part, cls_part = target.rsplit(":", 1)
    else:
        car_part, cls_part = target, "A"
    cls_map = {"A": 0, "B": 1, "C": 2}
    cls_off = cls_map[cls_part.strip().upper()]
    needle = car_part.strip().lower()
    for car_idx, prefix, display in CAR_REGISTRY:
        if needle in (prefix.lower(), display.lower()):
            return 10000 + car_idx * 3 + cls_off
    raise KeyError(f"Unknown car target: {target!r}")


def export_livery(glbldata_path: str, target: str, out_png: str, mip: int = 0) -> int:
    """Extract a car livery TXF from GLBLDATA.PS2 and save as PNG."""
    txf_id = resolve_txf_id(target)
    buf = open(glbldata_path, "rb").read()
    txf_bytes = fourcc.extract_resource(buf, "txf ", txf_id)
    txf = ps2_tex.TXFContainer.from_bytes(txf_bytes)
    img = txf.decode_texture(mip_level=mip)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    img.save(out_png)
    return txf_id


def apply_liveries(
    src_glbldata: str,
    dst_glbldata: str,
    manifest_path: str,
    lz_level: int = 5,
) -> dict:
    """Apply all liveries listed in manifest.yaml and repack GLBLDATA.PS2."""
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = yaml.safe_load(f) or {}

    liveries = manifest.get("liveries", [])
    manifest_dir = os.path.dirname(os.path.abspath(manifest_path))
    buf = open(src_glbldata, "rb").read()

    replacements: dict[tuple[str, int], bytes] = {}
    applied = []
    txfs_for_vram = [fourcc.extract_resource(buf, "txf ", 0)]

    for entry in liveries:
        txf_id = int(entry["txf_id"])
        png_rel = entry["file"]
        png_path = png_rel if os.path.isabs(png_rel) else os.path.join(manifest_dir, png_rel)
        orig_txf = fourcc.extract_resource(buf, "txf ", txf_id)
        img = Image.open(png_path)
        new_txf = ps2_tex.replace_texture_in_txf(orig_txf, img, tex_id=entry.get("tex_id"))
        replacements[("txf ", txf_id)] = new_txf
        txfs_for_vram.append(new_txf)
        applied.append(
            {
                "txf_id": txf_id,
                "car": entry.get("car", ""),
                "class": entry.get("class", "A"),
                "file": png_rel,
            }
        )

    vram = ps2_tex.estimate_vram_usage(txfs_for_vram)
    if not vram["within_4mb_budget"]:
        raise RuntimeError(
            f"VRAM budget exceeded: {vram['total_vram_bytes']} >= {vram['limit_bytes']}"
        )

    repacked = fourcc.replace_resources(buf, replacements, lz_level=lz_level)
    ctos_info = fourcc.verify_ctos_consistency(repacked)
    os.makedirs(os.path.dirname(os.path.abspath(dst_glbldata)), exist_ok=True)
    with open(dst_glbldata, "wb") as f:
        f.write(repacked)

    return {
        "applied": applied,
        "vram": vram,
        "ctos": ctos_info,
        "src_size": len(buf),
        "dst_size": len(repacked),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="GLBLDATA.PS2 car asset manager")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="List all 37 car model groups and txf IDs")

    p_exp = sub.add_parser("export", help="Export a car livery PNG")
    p_exp.add_argument("glbldata")
    p_exp.add_argument("target", help="txf_id (10000) or Name:Class (Widow Maker:A)")
    p_exp.add_argument("out_png")
    p_exp.add_argument("--mip", type=int, default=0)

    p_app = sub.add_parser("apply", help="Apply liveries manifest into GLBLDATA.PS2")
    p_app.add_argument("src_glbldata")
    p_app.add_argument("dst_glbldata")
    p_app.add_argument("--manifest", default="mods/cars/liveries/manifest.yaml")

    args = ap.parse_args(argv)

    if args.cmd == "list":
        for idx, prefix, display in CAR_REGISTRY:
            base = 10000 + idx * 3
            print(f"  [{idx:2d}] {display:<18} {prefix:<18} txf={base}..{base+2}")
        return 0

    if args.cmd == "export":
        tid = export_livery(args.glbldata, args.target, args.out_png, mip=args.mip)
        print(f"Exported txf {tid} -> {args.out_png}")
        return 0

    if args.cmd == "apply":
        res = apply_liveries(args.src_glbldata, args.dst_glbldata, args.manifest)
        print(
            f"Applied {len(res['applied'])} liveries | "
            f"size {res['src_size']:,} -> {res['dst_size']:,} b | "
            f"VRAM {res['vram']['total_vram_bytes']:,} b"
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
