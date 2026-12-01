"""SLES_501.20 car stat extractor, guardrail validator, and Vanilla+ balance patcher."""

from __future__ import annotations

import argparse
import os
import struct

import yaml

ELF_SIZE = 998120
BASE_VADDR = 0x00100000
SEG_OFFSET = 0x100

CAR_TABLE_OFF = 0x0EF780       # 36 x 28 bytes
DRIVETRAIN_OFF = 0x0EFF60      # 2 x 116 bytes
ARCHETYPE_PHYS_OFF = 0x0F0050  # 14 x 56 bytes (14 f32)
UI_STATS_OFF = 0x0F0930        # 14 x 12 bytes (3 f32)

NUM_CARS = 36
NUM_ARCHETYPES = 14

PHYS_FIELDS = [
    "drag",
    "engine_force",
    "accel_mult",
    "lateral_grip",
    "handling_roll",
    "drift_response",
    "air_pitch",
    "air_roll",
    "mass_lbs",
    "inertia",
    "tail_drift",
    "cog_x",
    "cog_y",
    "jet_thrust",
]

UI_FIELDS = ["speed_bar", "accel_bar", "handling_bar"]

ARCHETYPE_INFO = {
    0: ("Stock Car", ["Widow Maker", "Serpent", "Dragon", "Cobalt", "Revolution", "High Roller", "Redneck Rocket"]),
    1: ("Heavy Pickup", ["Purple Haze", "Gamecus"]),
    2: ("Compact & Sports", ["Silver Streak", "Tiberius", "Maelstrom", "Cataclysm", "Jolly Roger", "Blue Devil"]),
    3: ("Mini Stunt", ["The Banger", "Escargot"]),
    4: ("Muscle Cruiser", ["Maniac", "El Diablo", "Road Kill", "Buck Shot"]),
    5: ("Minivan", ["Van Go", "Van Itty"]),
    6: ("RV Camper", ["Road Trip"]),
    7: ("Rocket Car", ["XXS-TOMCAT"]),
    8: ("Mantee", ["Mantee", "Malice"]),
    9: ("Jet Car", ["Thor"]),
    10: ("Road Captain", ["Interceptor"]),
    11: ("Pro Concept", ["Vortex"]),
    12: ("Sport Truck", ["Hog-en-ator", "Sporticus"]),
    13: ("Super Muscle", ["Muscle Car", "Mandrake", "Direwolf", "Stinger"]),
}

# Safe arcade guardrails protecting drift & stunt-to-boost feel
GUARDRAILS = {
    "drag": (0.015, 0.065),
    "engine_force": (1500.0, 15000.0),
    "accel_mult": (0.18, 0.55),
    "lateral_grip": (1.75, 2.70),
    "handling_roll": (0.10, 0.45),
    "drift_response": (0.30, 0.90),
    "air_pitch": (0.04, 0.22),
    "air_roll": (0.10, 0.36),
    "mass_lbs": (2000.0, 4000.0),
    "inertia": (0.20, 3.00),
    "tail_drift": (0.75, 2.50),
    "cog_x": (-0.25, 0.25),
    "cog_y": (-0.25, 0.25),
    "jet_thrust": (5.0, 1500.0),
    "speed_bar": (0.10, 1.00),
    "accel_bar": (0.10, 1.00),
    "handling_bar": (0.10, 1.00),
}


def vaddr_to_file(vaddr: int) -> int:
    return SEG_OFFSET + (vaddr - BASE_VADDR)


def _read_cstr(elf: bytes, vaddr: int) -> str:
    foff = vaddr_to_file(vaddr)
    end = elf.find(b"\x00", foff)
    return elf[foff:end].decode("latin-1")


def validate_elf(elf: bytes) -> None:
    if len(elf) != ELF_SIZE or elf[:4] != b"\x7fELF":
        raise ValueError(f"Expected SLES_501.20 ({ELF_SIZE} bytes ELF), got {len(elf)} bytes")


def read_car_table(elf: bytes) -> list[dict]:
    validate_elf(elf)
    cars = []
    for idx in range(NUM_CARS):
        off = CAR_TABLE_OFF + idx * 28
        name_ptr = struct.unpack_from("<I", elf, off)[0]
        tier = elf[off + 4]
        model_idx = elf[off + 6]
        drivetrain_idx = elf[off + 11]
        archetype_id = struct.unpack_from("<I", elf, off + 12)[0]
        tuning = list(elf[off + 20 : off + 23])
        scale_param = struct.unpack_from("<f", elf, off + 24)[0]
        cars.append(
            {
                "car_id": idx,
                "name": _read_cstr(elf, name_ptr),
                "tier": tier,
                "model_idx": model_idx,
                "drivetrain": "jet" if drivetrain_idx else "normal",
                "archetype_id": archetype_id,
                "tuning_abc": tuning,
                "scale_param": round(scale_param, 4),
            }
        )
    return cars


def read_archetypes(elf: bytes) -> dict[int, dict]:
    validate_elf(elf)
    out = {}
    for aid in range(NUM_ARCHETYPES):
        phys_vals = struct.unpack_from("<14f", elf, ARCHETYPE_PHYS_OFF + aid * 56)
        ui_vals = struct.unpack_from("<3f", elf, UI_STATS_OFF + aid * 12)
        label, members = ARCHETYPE_INFO[aid]
        out[aid] = {
            "label": label,
            "cars": members,
            "physics": {k: round(float(v), 4) for k, v in zip(PHYS_FIELDS, phys_vals)},
            "ui_stats": [round(float(v), 3) for v in ui_vals],
        }
    return out


def _check_guardrail(field: str, val: float) -> None:
    if field not in GUARDRAILS:
        raise KeyError(f"Unknown stat field: {field}")
    lo, hi = GUARDRAILS[field]
    if not (lo <= val <= hi):
        raise ValueError(f"Guardrail violation: {field}={val} outside safe range [{lo}, {hi}]")


def apply_balance(src_elf: str, dst_elf: str, balance_yaml: str) -> dict:
    """Patch SLES_501.20 archetype physics and UI stat bars from balance.yaml."""
    elf = bytearray(open(src_elf, "rb").read())
    validate_elf(elf)

    with open(balance_yaml, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    arch_patches = cfg.get("archetypes", {})
    changes = []
    for aid_raw, patch in arch_patches.items():
        aid = int(aid_raw)
        if not (0 <= aid < NUM_ARCHETYPES):
            raise ValueError(f"Invalid archetype_id {aid}")

        phys_off = ARCHETYPE_PHYS_OFF + aid * 56
        phys_vals = list(struct.unpack_from("<14f", elf, phys_off))
        for field, new_val in (patch.get("physics") or {}).items():
            fval = float(new_val)
            _check_guardrail(field, fval)
            fidx = PHYS_FIELDS.index(field)
            old_val = phys_vals[fidx]
            if abs(old_val - fval) > 1e-6:
                changes.append((aid, f"physics.{field}", old_val, fval))
            phys_vals[fidx] = fval
        struct.pack_into("<14f", elf, phys_off, *phys_vals)

        if "ui_stats" in patch and patch["ui_stats"] is not None:
            ui_off = UI_STATS_OFF + aid * 12
            old_ui = list(struct.unpack_from("<3f", elf, ui_off))
            new_ui = [float(x) for x in patch["ui_stats"]]
            if len(new_ui) != 3:
                raise ValueError(f"ui_stats for arch {aid} must have 3 floats")
            for ufield, uval in zip(UI_FIELDS, new_ui):
                _check_guardrail(ufield, uval)
            for ufield, ov, nv in zip(UI_FIELDS, old_ui, new_ui):
                if abs(ov - nv) > 1e-6:
                    changes.append((aid, f"ui.{ufield}", ov, nv))
            struct.pack_into("<3f", elf, ui_off, *new_ui)

    out_bytes = bytes(elf)
    validate_elf(out_bytes)
    os.makedirs(os.path.dirname(os.path.abspath(dst_elf)), exist_ok=True)
    with open(dst_elf, "wb") as f:
        f.write(out_bytes)

    return {"size": len(out_bytes), "changes": changes}


def diff_elves(elf_a_path: str, elf_b_path: str) -> list[tuple[int, str, float, float]]:
    a_bytes = open(elf_a_path, "rb").read()
    b_bytes = open(elf_b_path, "rb").read()
    validate_elf(a_bytes)
    validate_elf(b_bytes)

    a_arch = read_archetypes(a_bytes)
    b_arch = read_archetypes(b_bytes)
    diffs = []
    for aid in range(NUM_ARCHETYPES):
        for k in PHYS_FIELDS:
            va, vb = a_arch[aid]["physics"][k], b_arch[aid]["physics"][k]
            if abs(va - vb) > 1e-5:
                diffs.append((aid, f"physics.{k}", va, vb))
        for idx, k in enumerate(UI_FIELDS):
            va, vb = a_arch[aid]["ui_stats"][idx], b_arch[aid]["ui_stats"][idx]
            if abs(va - vb) > 1e-4:
                diffs.append((aid, f"ui.{k}", va, vb))
    return diffs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SLES_501.20 car stat tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_dump = sub.add_parser("dump", help="Dump archetypes and cars from SLES_501.20")
    p_dump.add_argument("elf_path")
    p_dump.add_argument("--yaml", dest="out_yaml", default=None)

    p_app = sub.add_parser("apply", help="Apply balance.yaml to SLES_501.20")
    p_app.add_argument("src_elf")
    p_app.add_argument("dst_elf")
    p_app.add_argument("--balance", default="mods/cars/balance.yaml")

    p_dif = sub.add_parser("diff", help="Show stat differences between two SLES_501.20 files")
    p_dif.add_argument("elf_a")
    p_dif.add_argument("elf_b")

    args = ap.parse_args(argv)

    if args.cmd == "dump":
        elf = open(args.elf_path, "rb").read()
        archs = read_archetypes(elf)
        if args.out_yaml:
            with open(args.out_yaml, "w", encoding="utf-8") as f:
                yaml.safe_dump({"archetypes": archs}, f, sort_keys=False)
            print(f"Dumped {len(archs)} archetypes -> {args.out_yaml}")
        else:
            for aid, info in archs.items():
                p = info["physics"]
                print(
                    f"arch[{aid:2d}] {info['label']:<16} ui={info['ui_stats']} "
                    f"drag={p['drag']:.4f} accel={p['accel_mult']:.3f} grip={p['lateral_grip']:.3f} "
                    f"air=({p['air_pitch']:.3f},{p['air_roll']:.3f}) mass={p['mass_lbs']:.1f}"
                )
        return 0

    if args.cmd == "apply":
        res = apply_balance(args.src_elf, args.dst_elf, args.balance)
        print(f"Patched {args.dst_elf} ({res['size']:,} bytes, {len(res['changes'])} fields changed)")
        return 0

    if args.cmd == "diff":
        a_sz = os.path.getsize(args.elf_a)
        b_sz = os.path.getsize(args.elf_b)
        diffs = diff_elves(args.elf_a, args.elf_b)
        print(f"ELF size check: {a_sz:,} -> {b_sz:,} bytes (exact={a_sz == b_sz == ELF_SIZE})")
        print(f"Changed archetype fields ({len(diffs)}):")
        for aid, key, va, vb in diffs:
            label = ARCHETYPE_INFO[aid][0]
            print(f"  arch[{aid:2d}] {label:<16} {key:<22} {va:.4f} -> {vb:.4f}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
