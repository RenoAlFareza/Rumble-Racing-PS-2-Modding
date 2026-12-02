"""The Gauntlet (DA2.TRK) Chaos & Cyber Storm Visual Remixer."""

from __future__ import annotations

import argparse
import math
import os
import struct
import sys
import tempfile

import numpy as np
import yaml

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import cact  # noqa: E402
import cnet  # noqa: E402
import fourcc  # noqa: E402
import gmd as gmd_mod  # noqa: E402
import ground as ground_mod  # noqa: E402
import ps2_tex  # noqa: E402
from trk import read_chunks  # noqa: E402


def _rgb_to_hsv_vec(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    mx = np.max(rgb, axis=1)
    mn = np.min(rgb, axis=1)
    diff = mx - mn
    h = np.zeros_like(mx)
    m = diff > 1e-6
    rm = (mx == r) & m
    gm = (mx == g) & m
    bm = (mx == b) & m
    h[rm] = ((g[rm] - b[rm]) / diff[rm]) % 6.0
    h[gm] = ((b[gm] - r[gm]) / diff[gm]) + 2.0
    h[bm] = ((r[bm] - g[bm]) / diff[bm]) + 4.0
    h = (h / 6.0) % 1.0
    s = np.where(mx > 1e-6, diff / np.maximum(mx, 1e-6), 0.0)
    return h, s, mx


def _hsv_to_rgb_vec(h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    i = np.floor(h * 6.0).astype(np.int32) % 6
    f = h * 6.0 - np.floor(h * 6.0)
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    r = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [v, q, p, p, t, v])
    g = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [t, v, v, q, p, p])
    b = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=1)


def _recolor_txf_theme(
    txf_bytes: bytes,
    ambient_v_scale: float,
    accent_v_boost: float,
    amb_h: float,
    amb_s_scale: float,
    amb_s_bias: float,
    amb_s_max: float,
    amb_v_max: float,
    warm_h: float,
    cool_h: float,
    warm_s_min: float = 0.65,
    cool_s_min: float = 0.65,
    accent_s_min: float = 0.52,
    accent_v_min: float = 0.42,
) -> bytes:
    """Recolor every CLUT palette in a TXF container in-place, preserving size, alpha, and mipmaps."""
    txf = ps2_tex.TXFContainer.from_bytes(txf_bytes)

    for clhe in txf.clhes:
        n_colors = clhe.size_lookup if clhe.size_lookup in (16, 256) else 256
        px_bytes = 4 if clhe.pixel_fmt == ps2_tex.PSMCT32 else 2
        start = clhe.clda_offset
        end = start + n_colors * px_bytes
        if end > len(txf.clda):
            continue

        raw_chunk = bytes(txf.clda[start:end])
        entries = [raw_chunk[i * px_bytes : (i + 1) * px_bytes] for i in range(n_colors)]
        decoder = ps2_tex.decode_psmct32 if clhe.pixel_fmt == ps2_tex.PSMCT32 else ps2_tex.decode_psmct16
        rgba = np.array([decoder(e) for e in entries], dtype=np.uint8)

        opaque = rgba[:, 3] > 0
        if np.any(opaque):
            rgb_f = rgba[opaque, :3].astype(np.float32) / 255.0
            h, s, v = _rgb_to_hsv_vec(rgb_f)

            is_accent = (s >= accent_s_min) & (v >= accent_v_min)
            is_warm_accent = is_accent & ((h < 0.14) | (h > 0.85))
            is_cool_accent = is_accent & (~is_warm_accent)

            h2 = h.copy()
            s2 = s.copy()
            v2 = v.copy()

            amb = ~is_accent
            h2[amb] = amb_h
            s2[amb] = np.clip(s[amb] * amb_s_scale + amb_s_bias, 0.0, amb_s_max)
            v2[amb] = np.clip(v[amb] * ambient_v_scale, 0.0, amb_v_max)

            h2[is_warm_accent] = warm_h
            s2[is_warm_accent] = np.clip(s[is_warm_accent] * 1.15, warm_s_min, 1.0)
            v2[is_warm_accent] = np.clip(v[is_warm_accent] * accent_v_boost, 0.0, 1.0)

            h2[is_cool_accent] = cool_h
            s2[is_cool_accent] = np.clip(s[is_cool_accent] * 1.15, cool_s_min, 1.0)
            v2[is_cool_accent] = np.clip(v[is_cool_accent] * accent_v_boost, 0.0, 1.0)

            new_rgb = np.clip(_hsv_to_rgb_vec(h2, s2, v2) * 255.0, 0, 255).astype(np.uint8)
            rgba[opaque, :3] = new_rgb

        if clhe.pixel_fmt == ps2_tex.PSMCT32:
            new_entries = [ps2_tex.encode_psmct32(tuple(int(x) for x in c)) for c in rgba]
        else:
            new_entries = [
                ps2_tex.encode_psmct16(tuple(int(x) for x in c), force_transparent=(c[3] == 0))
                for c in rgba
            ]

        txf.clda[start:end] = b"".join(new_entries)

    out = txf.to_bytes()
    if len(out) != len(txf_bytes):
        raise AssertionError(f"TXF size changed ({len(txf_bytes)} -> {len(out)})")
    return out


def apply_cyber_storm_theme(
    txf_bytes: bytes,
    ambient_v_scale: float = 0.44,
    accent_v_boost: float = 1.15,
) -> bytes:
    """Recolor every CLUT palette in DA2.TRK's TXF to Midnight Neon / Cyber Storm."""
    return _recolor_txf_theme(
        txf_bytes,
        ambient_v_scale=ambient_v_scale,
        accent_v_boost=accent_v_boost,
        amb_h=0.64,
        amb_s_scale=0.45,
        amb_s_bias=0.18,
        amb_s_max=0.58,
        amb_v_max=0.72,
        warm_h=0.91,
        cool_h=0.515,
    )


def apply_midnight_touge_theme(
    txf_bytes: bytes,
    ambient_v_scale: float = 0.36,
    accent_v_boost: float = 1.25,
) -> bytes:
    """Recolor every CLUT palette in DA4.TRK's TXF to Crimson Red & Electric Purple Midnight Touge."""
    return _recolor_txf_theme(
        txf_bytes,
        ambient_v_scale=ambient_v_scale,
        accent_v_boost=accent_v_boost,
        amb_h=0.76,
        amb_s_scale=0.40,
        amb_s_bias=0.16,
        amb_s_max=0.52,
        amb_v_max=0.68,
        warm_h=0.985,
        cool_h=0.79,
        warm_s_min=0.72,
        cool_s_min=0.70,
        accent_s_min=0.36,
        accent_v_min=0.32,
    )


def _sculpt_terrain_gmd(
    gmd_raw: bytes,
    pts: list[tuple[float, float, float]],
    frames: list[dict],
    sculpt_cfg: dict,
) -> tuple[bytes, int]:
    """Sculpt banked corners and subtle road undulation directly in GrVx in-place."""
    if not frames or len(frames) < 4:
        return gmd_raw, 0

    ch_map = {t: (o, s) for t, o, s in gmd_mod.chunks(gmd_raw)}
    if "GrVx" not in ch_map:
        return gmd_raw, 0

    grvx_off, grvx_sz = ch_map["GrVx"]
    hdr = 8
    stride = 16
    vert_start = grvx_off + 8 + hdr
    n_verts = (grvx_sz - 8 - hdr) // stride
    if n_verts <= 0:
        return gmd_raw, 0

    radius = float(sculpt_cfg.get("influence_radius_m", 14.0))
    bank_max = float(sculpt_cfg.get("bank_max_m", 0.45))
    bank_scale = float(sculpt_cfg.get("bank_scale", 0.14))
    und_amp = float(sculpt_cfg.get("undulation_amp_m", 0.30))
    wave_period = max(4.0, float(sculpt_cfg.get("wave_period_nodes", 28.0)))

    # Signed curvature at each drivable frame
    fx = np.array([fr["x"] for fr in frames], dtype=np.float32)
    fz = np.array([fr["z"] for fr in frames], dtype=np.float32)
    fnx = np.array([fr["nx"] for fr in frames], dtype=np.float32)
    fnz = np.array([fr["nz"] for fr in frames], dtype=np.float32)
    fnode = np.array([fr["node"] for fr in frames], dtype=np.float32)

    curv = np.zeros(len(frames), dtype=np.float32)
    for idx_f in range(1, len(frames) - 1):
        i_n = frames[idx_f]["node"]
        if i_n <= 0 or i_n + 1 >= len(pts):
            continue
        tx0, tz0 = pts[i_n][0] - pts[i_n - 1][0], pts[i_n][2] - pts[i_n - 1][2]
        tx1, tz1 = pts[i_n + 1][0] - pts[i_n][0], pts[i_n + 1][2] - pts[i_n][2]
        l0, l1 = math.hypot(tx0, tz0), math.hypot(tx1, tz1)
        if l0 > 1.0 and l1 > 1.0:
            tx0, tz0 = tx0 / l0, tz0 / l0
            tx1, tz1 = tx1 / l1, tz1 / l1
            curv[idx_f] = math.atan2(tx0 * tz1 - tz0 * tx1, tx0 * tx1 + tz0 * tz1)

    taper = np.clip(np.minimum(np.arange(len(frames)), len(frames) - 1 - np.arange(len(frames))) / 6.0, 0.0, 1.0)
    wave_y = (und_amp * taper * np.sin(2.0 * math.pi * fnode / wave_period)).astype(np.float32)

    arr = np.frombuffer(gmd_raw, dtype="<f4", offset=vert_start, count=n_verts * 4).reshape(n_verts, 4).copy()
    vx = arr[:, 0]
    vz = arr[:, 2]

    # Nearest drivable frame per vertex (vectorized over NxM; small ~15k x 250)
    dx = vx[:, None] - fx[None, :]
    dz = vz[:, None] - fz[None, :]
    dist2 = dx * dx + dz * dz
    nearest = np.argmin(dist2, axis=1)
    min_d = np.sqrt(dist2[np.arange(n_verts), nearest])

    mask = min_d < radius
    sculpted = int(np.sum(mask))
    if sculpted > 0:
        w = 0.5 * (1.0 + np.cos(math.pi * min_d[mask] / radius))
        ni = nearest[mask]
        lat = (vx[mask] - fx[ni]) * fnx[ni] + (vz[mask] - fz[ni]) * fnz[ni]
        bank_dy = np.clip(curv[ni] * bank_scale * lat * taper[ni], 0.0, bank_max)
        arr[mask, 1] += (bank_dy + wave_y[ni]) * w

    out = bytearray(gmd_raw)
    out[vert_start : vert_start + n_verts * stride] = arr.astype("<f4").tobytes()
    return bytes(out), sculpted


def _patch_cact_xyz(raw_buf: bytes, x: float, y: float, z: float) -> bytes:
    out = bytearray(raw_buf)
    struct.pack_into("<fff", out, 0x10, float(x), float(y), float(z))
    return bytes(out)


def _extract_drivable_frames(
    pts: list[tuple[float, float, float]],
    safe_start_nodes: int,
    max_seg_len: float,
) -> list[dict]:
    """Compute ordered drivable road frames (x, y, z, nx, nz, dtheta) skipping jump gaps."""
    frames = []
    n = len(pts)
    for i in range(safe_start_nodes, n - safe_start_nodes):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[i + 1]
        dx, dz = x1 - x0, z1 - z0
        seg_len = math.hypot(dx, dz)
        if seg_len < 1.0 or seg_len > max_seg_len:
            continue
        tx, tz = dx / seg_len, dz / seg_len
        # Left normal
        nx, nz = tz, -tx

        # Curvature vs previous segment
        px, pz = pts[i][0] - pts[i - 1][0], pts[i][2] - pts[i - 1][2]
        plen = math.hypot(px, pz)
        if plen > 1.0 and plen <= max_seg_len:
            dot = max(-1.0, min(1.0, (tx * (px / plen)) + (tz * (pz / plen))))
            dtheta = math.acos(dot)
        else:
            dtheta = 1.0

        frames.append(
            {
                "node": i,
                "x": x0,
                "y": y0,
                "z": z0,
                "nx": nx,
                "nz": nz,
                "dtheta": dtheta,
            }
        )
    return frames


def _raycast_point(
    ground: ground_mod.Ground,
    frame: dict,
    lat_offset: float,
    y_offset: float,
) -> tuple[float, float, float, bool]:
    """Place at lateral offset and raycast onto DA2 collision mesh; fallback to centerline."""
    x = frame["x"] + frame["nx"] * lat_offset
    z = frame["z"] + frame["nz"] * lat_offset
    gy = ground.height(x, z)
    if gy is not None and abs(gy - frame["y"]) <= 3.5:
        return x, gy + y_offset, z, True

    # Fallback to centerline ground height
    cx, cz = frame["x"], frame["z"]
    cy = ground.height(cx, cz)
    if cy is not None and abs(cy - frame["y"]) <= 3.5:
        return cx, cy + y_offset, cz, True
    return cx, frame["y"] + y_offset, cz, False


def apply_remix(src_trk: str, dst_trk: str, config_yaml: str) -> dict:
    """Apply Cyber Storm visuals + Zonasi Berirama Chaos actors to DA2.TRK."""
    with open(config_yaml, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    buf = open(src_trk, "rb").read()
    if not cfg.get("enabled", True):
        os.makedirs(os.path.dirname(os.path.abspath(dst_trk)), exist_ok=True)
        with open(dst_trk, "wb") as f:
            f.write(buf)
        return {"enabled": False, "src_size": len(buf), "dst_size": len(buf)}

    chunks = read_chunks(buf)
    shdrs = [c for c in chunks if c.sub == "SHDR"]

    # Extract Cnet #1, gmd #1, txf #1, and Cact actors
    cnet_raw = fourcc.extract_resource(buf, "Cnet", 1)
    net = cnet.parse_buf(cnet_raw)
    pts = [(n["x"], n["y"], n["z"]) for n in net["nodes"]]

    chaos_cfg = cfg.get("chaos_zones") or {}
    frames = _extract_drivable_frames(
        pts,
        safe_start_nodes=int(chaos_cfg.get("safe_start_nodes", 14)),
        max_seg_len=float(chaos_cfg.get("max_segment_len_m", 35.0)),
    )

    replacements: dict[tuple[str, int], bytes] = {}
    gmd_raw = fourcc.extract_resource(buf, "gmd ", 1)
    sculpt_cfg = cfg.get("terrain_sculpt") or {}
    sculpted_verts = 0
    if sculpt_cfg.get("enabled", False):
        gmd_raw, sculpted_verts = _sculpt_terrain_gmd(gmd_raw, pts, frames, sculpt_cfg)
        replacements[("gmd ", 1)] = gmd_raw

    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tf_tmp:
        tf_tmp.write(gmd_raw)
        gmd_tmp_path = tf_tmp.name
    try:
        ground = ground_mod.Ground(gmd_tmp_path)
    finally:
        if os.path.exists(gmd_tmp_path):
            os.remove(gmd_tmp_path)

    # Parse RLst #1 so model filters (e.g. ROLLERSPIKES.O3D vs FINISHFLAG/GSTARTPOLE) stay exact
    rlst_raw = fourcc.extract_resource(buf, "RLst", 1)
    rlst_cnt = struct.unpack_from("<I", rlst_raw, 0)[0]
    model_names: dict[tuple[str, int], str] = {}
    for idx_r in range(rlst_cnt):
        tag_r = rlst_raw[4 + idx_r * 32 : 8 + idx_r * 32][::-1].decode("latin-1", "replace")
        rid_r = struct.unpack_from("<I", rlst_raw, 8 + idx_r * 32)[0]
        nm_r = rlst_raw[12 + idx_r * 32 : 36 + idx_r * 32].split(b"\x00", 1)[0].decode("latin-1", "replace")
        model_names[(tag_r, rid_r)] = nm_r

    # 1. Visual Theme (Cyber Storm / Midnight Touge)
    theme_cfg = cfg.get("visual_theme") or {}
    theme_mode = theme_cfg.get("mode")
    if theme_mode in ("cyber_storm", "midnight_touge"):
        txf_raw = fourcc.extract_resource(buf, "txf ", 1)
        if theme_mode == "midnight_touge":
            new_txf = apply_midnight_touge_theme(
                txf_raw,
                ambient_v_scale=float(theme_cfg.get("ambient_v_scale", 0.38)),
                accent_v_boost=float(theme_cfg.get("accent_v_boost", 1.20)),
            )
        else:
            new_txf = apply_cyber_storm_theme(
                txf_raw,
                ambient_v_scale=float(theme_cfg.get("ambient_v_scale", 0.44)),
                accent_v_boost=float(theme_cfg.get("accent_v_boost", 1.15)),
            )
        replacements[("txf ", 1)] = new_txf

    # 2. Zonasi Berirama Chaos Actor Placement
    straight_frames = [fr for fr in frames if fr["dtheta"] < 0.09]
    if len(straight_frames) < 40:
        straight_frames = frames

    cact_by_type: dict[int, list[tuple[int, bytes, str]]] = {}
    for sh in shdrs:
        if sh.meta["asset"] == "Cact":
            aid = sh.meta["assetIndex"]
            raw = fourcc.extract_resource(buf, "Cact", aid)
            info = cact.parse(raw)
            s0 = info["total"]
            mname = ""
            if len(raw) >= s0 + 20:
                ref_tag = raw[s0 + 12 : s0 + 16][::-1].decode("latin-1", "replace")
                ref_idx = struct.unpack_from("<I", raw, s0 + 16)[0]
                mname = model_names.get((ref_tag, ref_idx), "")
            cact_by_type.setdefault(info["field12"], []).append((aid, raw, mname))

    placements_summary = {"slalom_gates": [], "corridor_props": [], "powerup_surges": []}
    solid_obstacles: list[dict] = []
    ground_hits = 0
    total_placed = 0
    trk_group = int(cfg.get("track_group", 0))
    trk_index = int(cfg.get("track_index", 1))

    # A) Solid Spiked-Log Gates (type 96 filtered to ROLLERSPIKES.O3D; keep GSTARTPOLE & FINISHFLAG intact)
    gate_cfg = chaos_cfg.get("slalom_gates") or {}
    gates = cact_by_type.get(int(gate_cfg.get("actor_type", 96)), [])
    model_filters = [str(x).strip().upper() for x in (gate_cfg.get("model_filters") or []) if str(x).strip()]
    model_filter = str(gate_cfg.get("model_filter", "")).strip().upper()
    if model_filter:
        model_filters.append(model_filter)
    if model_filters:
        gates = [
            (aid, raw, mname)
            for aid, raw, mname in gates
            if any(mname.upper().endswith(mf) for mf in model_filters)
        ]
    max_gates = int(gate_cfg.get("max_gates", 0))
    if max_gates > 0:
        gates = gates[:max_gates]
    g_offs = gate_cfg.get("lateral_offsets", [-2.0, 2.0])
    g_yoff = float(gate_cfg.get("y_offset", 0.10))
    g_solid = bool(gate_cfg.get("solid_collision", True))
    gate_frames = straight_frames if gate_cfg.get("straights_only", False) else frames
    if gates and gate_frames:
        idxs = np.linspace(0, max(0, len(gate_frames) - 4), len(gates), dtype=int)
        for k, ((aid, raw, _mname), fi) in enumerate(zip(gates, idxs)):
            fr = gate_frames[int(fi)]
            lat = float(g_offs[k % len(g_offs)])
            x, y, z, hit = _raycast_point(ground, fr, lat, g_yoff)
            ground_hits += int(hit)
            total_placed += 1
            replacements[("Cact", aid)] = _patch_cact_xyz(raw, x, y, z)
            placements_summary["slalom_gates"].append((round(x, 2), round(y, 2), round(z, 2)))
            if g_solid:
                solid_obstacles.append({"track_group": trk_group, "track_index": trk_index, "x": float(x), "y": float(y), "z": float(z)})

    # B) 30 Corridor Props (type 2) in paired chicanes (+/-4.8m)
    prop_cfg = chaos_cfg.get("corridor_props") or {}
    props = cact_by_type.get(int(prop_cfg.get("actor_type", 2)), [])
    p_offs = prop_cfg.get("lateral_offsets", [-4.8, 4.8])
    p_yoff = float(prop_cfg.get("y_offset", 0.10))
    if prop_cfg.get("enabled", True) and props:
        pairs = max(1, len(props) // len(p_offs))
        idxs = np.linspace(2, len(frames) - 3, pairs, dtype=int)
        for k, (aid, raw, _mname) in enumerate(props):
            fr = frames[int(idxs[(k // len(p_offs)) % len(idxs)])]
            lat = float(p_offs[k % len(p_offs)])
            x, y, z, hit = _raycast_point(ground, fr, lat, p_yoff)
            ground_hits += int(hit)
            total_placed += 1
            replacements[("Cact", aid)] = _patch_cact_xyz(raw, x, y, z)
            placements_summary["corridor_props"].append((round(x, 2), round(y, 2), round(z, 2)))

    # C) 34 Power-Up Surges (type 8) in 3-wide clusters ahead of big sections
    pu_cfg = chaos_cfg.get("powerup_surges") or {}
    powerups = cact_by_type.get(int(pu_cfg.get("actor_type", 8)), [])
    pu_offs = pu_cfg.get("cluster_offsets", [-2.4, 0.0, 2.4])
    pu_yoff = float(pu_cfg.get("y_offset", 1.15))
    if pu_cfg.get("enabled", True) and powerups:
        clusters = max(1, (len(powerups) + len(pu_offs) - 1) // len(pu_offs))
        idxs = np.linspace(4, len(frames) - 5, clusters, dtype=int)
        for k, (aid, raw, _mname) in enumerate(powerups):
            fr = frames[int(idxs[(k // len(pu_offs)) % len(idxs)])]
            lat = float(pu_offs[k % len(pu_offs)])
            x, y, z, hit = _raycast_point(ground, fr, lat, pu_yoff)
            ground_hits += int(hit)
            total_placed += 1
            replacements[("Cact", aid)] = _patch_cact_xyz(raw, x, y, z)
            placements_summary["powerup_surges"].append((round(x, 2), round(y, 2), round(z, 2)))

    repacked = fourcc.replace_resources(buf, replacements, lz_level=5)
    os.makedirs(os.path.dirname(os.path.abspath(dst_trk)), exist_ok=True)
    with open(dst_trk, "wb") as f:
        f.write(repacked)

    return {
        "enabled": True,
        "name": cfg.get("name", "DA2 Remix"),
        "src_size": len(buf),
        "dst_size": len(repacked),
        "total_placed": total_placed,
        "ground_hits": ground_hits,
        "sculpted_verts": sculpted_verts,
        "counts": {k: len(v) for k, v in placements_summary.items()},
        "placements": placements_summary,
        "solid_obstacles": solid_obstacles,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Apply Chaos + Cyber Storm remix to DA2.TRK")
    ap.add_argument("src_trk")
    ap.add_argument("dst_trk")
    ap.add_argument("--config", default="mods/tracks/gauntlet_chaos/config.yaml")
    args = ap.parse_args(argv)
    res = apply_remix(args.src_trk, args.dst_trk, args.config)
    print(
        f"Remixed {args.dst_trk}: {res['src_size']:,} -> {res['dst_size']:,} b | "
        f"actors={res['total_placed']} (ground_hits={res['ground_hits']}) | {res['counts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
