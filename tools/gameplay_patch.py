"""SLES_501.20 MIPS ELF patcher for Total Unlock, Nightmare AI, and Player 1 AI Autopilot."""

from __future__ import annotations

import argparse
import os
import struct
import sys

import yaml

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import car_stats  # noqa: E402

ELF_SIZE = car_stats.ELF_SIZE
CHAMP_AI_TABLE_OFF = 0x0F0870  # vaddr 0x001f0770, 3 rows x 13 f32

# Verified MIPS virtual addresses in SLES_501.20
V_CAR_UNLOCK_RET = 0x001A616C
V_TRACK_UNLOCK_FN = 0x001A6170

V_SR_NOMERCY_LUI1 = 0x001896B8
V_SR_INTENSE_LUI1 = 0x001896C4
V_SR_INTENSE_LUI2 = 0x001896E4
V_SR_INTENSE_ORI = 0x001896E8
V_SR_NOMERCY_LUI2 = 0x001896F8
V_SR_NOMERCY_ORI = 0x001896FC

V_P1_INPUT_HOOK = 0x00175608
V_CREATE_AI_TAIL = 0x0017A6A8
V_AI_UPDATE_PATH = 0x00178970
V_AI_COMPUTE_CTRL = 0x001794C0
V_AI_CTRL_LOOP_BODY = 0x00176910

V_LANG_SELECT_WAIT = 0x00168520
V_LANG_SEL_WAIT = 0x001686D4
V_INTRO_FMV_BRANCH = 0x001654D0
V_STATE100_CALL = 0x001847FC
V_STATE100_TARGET = 0x0018A230
V_RACE_SETUP = 0x001880B0
V_SHOWCASE_STUB = 0x00167CC0
V_SHOWCASE_CAVE = 0x00167CD0
V_P1_AI_INIT_HELPER = 0x00167DB0
V_P1_AI_CTRLS_HELPER = 0x00167DD0
V_P1_AUTODRIVE_FN = 0x00167E00
V_P1_AI_CAR_SLOT = 0x00167F50
V_P1_AI_PTR_SLOT = 0x00167F54
V_SHOWCASE_FLAG = 0x00167F58
MIPS_DIV_S_F0_F1_F0 = 0x46000803


def _mips_lui(rt: int, imm16: int) -> int:
    return (0x0F << 26) | (rt << 16) | (imm16 & 0xFFFF)


def _mips_addiu(rt: int, rs: int, simm16: int) -> int:
    return (0x09 << 26) | (rs << 21) | (rt << 16) | (simm16 & 0xFFFF)


def _mips_ori(rt: int, rs: int, imm16: int) -> int:
    return (0x0D << 26) | (rs << 21) | (rt << 16) | (imm16 & 0xFFFF)


def _mips_addu(rd: int, rs: int, rt: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x21


def _mips_lbu(rt: int, offset: int, rs: int) -> int:
    return (0x24 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_lw(rt: int, offset: int, rs: int) -> int:
    return (0x23 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_sb(rt: int, offset: int, rs: int) -> int:
    return (0x28 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_sh(rt: int, offset: int, rs: int) -> int:
    return (0x29 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_sw(rt: int, offset: int, rs: int) -> int:
    return (0x2B << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_lwc1(ft: int, offset: int, rs: int) -> int:
    return (0x31 << 26) | (rs << 21) | (ft << 16) | (offset & 0xFFFF)


def _mips_swc1(ft: int, offset: int, rs: int) -> int:
    return (0x39 << 26) | (rs << 21) | (ft << 16) | (offset & 0xFFFF)


def _mips_sq(rt: int, offset: int, rs: int) -> int:
    return (0x1F << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_lq(rt: int, offset: int, rs: int) -> int:
    return (0x1E << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_beq(rs: int, rt: int, offset: int) -> int:
    return (0x04 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_bne(rs: int, rt: int, offset: int) -> int:
    return (0x05 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_j(target: int) -> int:
    return (0x02 << 26) | ((target >> 2) & 0x03FFFFFF)


def _mips_jal(target: int) -> int:
    return (0x03 << 26) | ((target >> 2) & 0x03FFFFFF)


def _mips_jr(rs: int) -> int:
    return (rs << 21) | 0x08


def _build_p1_autodrive() -> tuple[list[int], list[int], list[int]]:
    """Build native P1 AI brain initializer, control-loop bridge, and per-tick controller."""
    init_helper = [
        _mips_addiu(29, 29, -64),
        _mips_sq(31, 0x30, 29),
        _mips_sq(18, 0x20, 29),
        _mips_sq(17, 0x10, 29),
        _mips_sq(16, 0x00, 29),
        _mips_j(V_CREATE_AI_TAIL),
        _mips_addu(18, 4, 0),  # delay slot: $18 = car
    ]

    # Calls into 0x00176910 (AI_ComputeControls inner loop) with $16=car, $20=dt;
    # when car->348 == 0, 0x00177930 exits cleanly after 1 iteration and pops 128 B.
    ctrls_helper = [
        _mips_addiu(29, 29, -128),
        _mips_sq(31, 0x60, 29),
        _mips_sq(20, 0x50, 29),
        _mips_sq(19, 0x40, 29),
        _mips_sq(18, 0x30, 29),
        _mips_sq(17, 0x20, 29),
        _mips_sq(16, 0x10, 29),
        _mips_swc1(21, 4, 29),
        _mips_swc1(20, 0, 29),
        _mips_addu(16, 4, 0),
        _mips_j(V_AI_CTRL_LOOP_BODY),
        _mips_addu(20, 5, 0),  # delay slot: $20 = dt
    ]

    words: list[int] = []
    labels: dict[str, int] = {}
    fixups: list[tuple[int, str, str, int, int]] = []

    def emit(w: int) -> int:
        idx = len(words)
        words.append(w)
        return idx

    def branch(op_kind: str, rs: int, rt: int, target: str) -> None:
        idx = emit(0)
        fixups.append((idx, op_kind, target, rs, rt))

    # Prologue
    emit(_mips_addiu(29, 29, -80))
    emit(_mips_sq(31, 0x40, 29))
    emit(_mips_sq(19, 0x30, 29))
    emit(_mips_sq(18, 0x20, 29))
    emit(_mips_sq(17, 0x10, 29))
    emit(_mips_sq(16, 0x00, 29))

    emit(_mips_addu(16, 4, 0))  # $16 = car
    emit(_mips_addu(17, 6, 0))  # $17 = dt

    # Leave post-finish victory donuts to HumanCarTick once car->finish_time != 0
    emit(_mips_lw(2, 268, 16))
    branch("bne", 2, 0, "done")
    emit(0)

    emit(_mips_lw(18, 344, 16))  # $18 = PlayerStruct*

    # Lazy-init 160-byte AI_Driver_Struct when P1 car pointer changes (per race)
    emit(_mips_lui(2, 0x0016))
    emit(_mips_lw(3, 0x7F50, 2))
    branch("beq", 3, 16, "have_ai")
    emit(_mips_lw(19, 0x7F54, 2))  # delay slot: load cached ai_ptr

    emit(_mips_jal(V_P1_AI_INIT_HELPER))
    emit(_mips_addu(4, 16, 0))  # delay slot: $4 = car
    emit(_mips_lw(19, 344, 16))  # newly allocated ai_ptr
    emit(_mips_sw(0, 348, 16))   # ensure AI_Car_List->next == NULL for 1-car loop
    emit(_mips_lui(2, 0x0016))
    emit(_mips_sw(16, 0x7F50, 2))
    emit(_mips_sw(19, 0x7F54, 2))

    labels["have_ai"] = len(words)
    emit(_mips_sw(19, 344, 16))
    emit(_mips_addiu(2, 0, 7))
    emit(_mips_sb(2, 198, 16))  # temporarily mark AI type 7 for path/control update

    emit(_mips_addu(5, 17, 0))
    emit(_mips_jal(V_AI_UPDATE_PATH))
    emit(_mips_addu(4, 16, 0))

    emit(_mips_addu(5, 17, 0))
    emit(_mips_jal(V_AI_COMPUTE_CTRL))
    emit(_mips_addu(4, 16, 0))

    emit(_mips_addu(5, 17, 0))
    emit(_mips_jal(V_P1_AI_CTRLS_HELPER))
    emit(_mips_addu(4, 16, 0))

    # Copy AI controls ($19 = ai_ptr) -> car->236 ($5 = input struct), matching 0x0017B920..0x0017B9DC
    emit(_mips_lw(5, 236, 16))
    emit(_mips_sb(0, 52, 5))
    emit(_mips_lbu(3, 56, 19))
    branch("beq", 3, 0, "mode_gas")
    emit(_mips_addiu(2, 0, 1))
    branch("beq", 3, 2, "mode_brake")
    emit(_mips_addiu(2, 0, 2))
    branch("beq", 3, 2, "mode_hb")
    emit(0)
    branch("beq", 0, 0, "do_steer")
    emit(0)

    labels["mode_gas"] = len(words)
    emit(_mips_lbu(2, 52, 5))
    emit(_mips_ori(2, 2, 0x8))
    emit(_mips_sb(2, 52, 5))
    emit(_mips_lwc1(0, 52, 19))
    branch("beq", 0, 0, "do_steer")
    emit(_mips_swc1(0, 64, 5))

    labels["mode_brake"] = len(words)
    emit(_mips_lbu(2, 52, 5))
    emit(_mips_ori(2, 2, 0x4))
    emit(_mips_sb(2, 52, 5))
    emit(_mips_lwc1(0, 52, 19))
    branch("beq", 0, 0, "do_steer")
    emit(_mips_swc1(0, 60, 5))

    labels["mode_hb"] = len(words)
    emit(_mips_lbu(2, 52, 5))
    emit(_mips_ori(2, 2, 0x2))
    emit(_mips_sb(2, 52, 5))
    emit(_mips_lwc1(0, 52, 19))
    emit(_mips_swc1(0, 60, 5))

    labels["do_steer"] = len(words)
    emit(_mips_lbu(2, 52, 5))
    emit(_mips_ori(2, 2, 0x1))
    emit(_mips_sb(2, 52, 5))
    emit(_mips_lwc1(1, 44, 19))
    emit(_mips_lwc1(0, 76, 5))
    emit(MIPS_DIV_S_F0_F1_F0)
    emit(_mips_swc1(0, 56, 5))

    # Restore P1 Human identity & PlayerStruct*
    emit(_mips_addiu(2, 0, 1))
    emit(_mips_sb(2, 198, 16))
    emit(_mips_sw(18, 344, 16))

    labels["done"] = len(words)
    emit(_mips_lq(31, 0x40, 29))
    emit(_mips_lq(19, 0x30, 29))
    emit(_mips_lq(18, 0x20, 29))
    emit(_mips_lq(17, 0x10, 29))
    emit(_mips_lq(16, 0x00, 29))
    emit(_mips_jr(31))
    emit(_mips_addiu(29, 29, 80))

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        words[idx] = _mips_beq(rs, rt, off) if op_kind == "beq" else _mips_bne(rs, rt, off)

    if V_P1_AI_INIT_HELPER + len(init_helper) * 4 > V_P1_AI_CTRLS_HELPER:
        raise ValueError("init_helper overlaps V_P1_AI_CTRLS_HELPER")
    if V_P1_AI_CTRLS_HELPER + len(ctrls_helper) * 4 > V_P1_AUTODRIVE_FN:
        raise ValueError("ctrls_helper overlaps V_P1_AUTODRIVE_FN")
    if V_P1_AUTODRIVE_FN + len(words) * 4 > V_P1_AI_CAR_SLOT:
        raise ValueError(f"P1 AutoDrive ({len(words)} words) overflows 0x{V_P1_AI_CAR_SLOT:08x}")

    return init_helper, ctrls_helper, words


def _build_showcase_trampoline(sc: dict) -> list[int]:
    """Build one-shot MIPS trampoline at V_SHOWCASE_CAVE launching a real Single Race."""
    track_group = int(sc.get("track_group", 0))
    track_index = int(sc.get("track_index", 1))
    laps = int(sc.get("laps", 3))
    num_cars = int(sc.get("num_cars", 6))
    difficulty = int(sc.get("difficulty", 2))
    car_id = int(sc.get("player_car_id", 2))
    car_class = int(sc.get("player_class", 0))
    include_rivals = bool(sc.get("include_modded_rivals", True))

    if not (0 <= track_group <= 7 and 0 <= track_index <= 1):
        raise ValueError(f"Invalid showcase track ({track_group}, {track_index})")
    if not (1 <= laps <= 99 and 1 <= num_cars <= 8 and 0 <= difficulty <= 2):
        raise ValueError("Invalid showcase race parameters")
    if not (0 <= car_id <= 35 and 0 <= car_class <= 2):
        raise ValueError(f"Invalid showcase car ({car_id}, class={car_class})")

    # V_SHOWCASE_FLAG (0x00167F58) = 0x00160000 + 0x7F58
    flag_hi = 0x0016
    flag_lo = 0x7F58

    words: list[int] = [
        _mips_lui(2, flag_hi),
        _mips_lbu(3, flag_lo, 2),
        0,  # placeholder for bne $3, $0, run_normal
        0,  # nop delay slot
        _mips_addiu(3, 0, 1),
        _mips_sb(3, flag_lo, 2),
        _mips_addiu(29, 29, -16),
        _mips_sw(31, 0, 29),
        # Globals off $1 = 0x00230000
        _mips_lui(1, 0x0023),
        _mips_sb(0, -12510, 1),  # is_demo = 0
        _mips_sb(0, -12517, 1),  # game_mode = 0 (Single Race)
        _mips_sb(0, -12153, 1),  # not Stunt
        _mips_sb(0, -12152, 1),  # not Championship
        _mips_addiu(2, 0, 1),
        _mips_sb(2, -12518, 1),  # 1 Player
        _mips_addiu(2, 0, difficulty),
        _mips_sb(2, -12171, 1),  # difficulty
        _mips_addiu(2, 0, track_group),
        _mips_sb(2, -12111, 1),  # track_group
        _mips_addiu(2, 0, track_index),
        _mips_sb(2, -12110, 1),  # track_index
        _mips_addiu(2, 0, num_cars),
        _mips_sb(2, -12142, 1),  # num_cars
        _mips_addiu(2, 0, laps),
        _mips_sb(2, -12141, 1),  # laps
        _mips_sb(2, -12516, 1),  # race_laps
        # Configure P1 slot 0 off $28 ($gp = 0x001f60f0)
        _mips_sb(0, 2337, 28),   # player_idx = 0
        _mips_addiu(2, 0, car_id),
        _mips_sb(2, 2338, 28),   # car_id
        _mips_addiu(2, 0, car_class),
        _mips_sb(2, 2339, 28),   # class
        _mips_sb(0, 2340, 28),   # slot[0]+4 = 0 (human slot, NOT randomised by RACE_SETUP)
        _mips_sb(0, 2341, 28),   # slot[0]+5
    ]
    # RACE_SETUP randomises every slot >= #players whose +4 byte == 100 (AI "needs a car").
    # Slots left at 0 get no car object -> NULL deref (TLB Miss) at race load.
    words.append(_mips_addiu(2, 0, 100))
    for slot_idx in range(1, num_cars):
        words.append(_mips_sb(2, 2340 + 8 * slot_idx, 28))
    words.extend([
        # Call RACE_SETUP(0)
        _mips_jal(V_RACE_SETUP),
        _mips_addu(4, 0, 0),     # $4 = 0 (not demo)
    ])

    if include_rivals and num_cars >= 3:
        words.extend([
            _mips_sb(0, 2346, 28),         # slot 1 car_id = 0 (The Banger)
            _mips_sb(0, 2347, 28),         # slot 1 class = 0
            _mips_addiu(2, 0, 28),
            _mips_sb(2, 2354, 28),         # slot 2 car_id = 28 (Gamecus)
            _mips_sb(0, 2355, 28),         # slot 2 class = 0
        ])

    words.extend([
        _mips_lw(2, 4268, 28),             # FE_Context
        _mips_addiu(3, 0, 1974),           # Load Race state
        _mips_sh(3, 4, 2),                 # FE_Context->next_state = 1974
        _mips_lw(31, 0, 29),
        _mips_jr(31),
        _mips_addiu(29, 29, 16),
    ])

    run_normal_idx = len(words)
    words.extend([
        _mips_j(V_STATE100_TARGET),
        0,  # nop
    ])

    bne_idx = 2
    words[bne_idx] = _mips_bne(3, 0, run_normal_idx - (bne_idx + 1))

    if V_SHOWCASE_CAVE + len(words) * 4 > V_SHOWCASE_FLAG:
        raise ValueError(f"Showcase trampoline ({len(words)} words) overflows flag address")
    return words


def _read_u32(elf: bytearray, vaddr: int) -> int:
    return struct.unpack_from("<I", elf, car_stats.vaddr_to_file(vaddr))[0]


def _write_u32(elf: bytearray, vaddr: int, word: int) -> None:
    struct.pack_into("<I", elf, car_stats.vaddr_to_file(vaddr), word)


def _expect_u32(elf: bytearray, vaddr: int, expected: int, label: str) -> None:
    got = _read_u32(elf, vaddr)
    if got != expected:
        raise AssertionError(
            f"ELF mismatch at {label} (0x{vaddr:08x}): expected 0x{expected:08x}, got 0x{got:08x}"
        )


def _float_hi_lo(val: float) -> tuple[int, int]:
    u32 = struct.unpack("<I", struct.pack("<f", float(val)))[0]
    return (u32 >> 16) & 0xFFFF, u32 & 0xFFFF


def apply_gameplay(src_elf: str, dst_elf: str, gameplay_yaml: str) -> dict:
    """Apply Total Unlock, Nightmare AI, and Player 1 AI Autopilot to SLES_501.20."""
    elf = bytearray(open(src_elf, "rb").read())
    car_stats.validate_elf(elf)

    with open(gameplay_yaml, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    applied: list[str] = []

    # 1. Total Unlock
    tu = cfg.get("total_unlock") or {}
    if tu.get("enabled", False):
        if tu.get("unlock_all_cars", True):
            _expect_u32(elf, V_CAR_UNLOCK_RET, 0x90420000, "IsCarUnlocked")
            _write_u32(elf, V_CAR_UNLOCK_RET, 0x24020001)  # addiu $2, $0, 1
            applied.append("total_unlock.cars")

        if tu.get("unlock_all_tracks", True):
            _expect_u32(elf, V_TRACK_UNLOCK_FN, 0x3C010023, "IsTrackUnlocked[0]")
            _expect_u32(elf, V_TRACK_UNLOCK_FN + 4, 0x8023D088, "IsTrackUnlocked[1]")
            # Keep cut DA4 (Single Race, group=7, track=1) hidden while unlocking all 15 tracks & 4 cups
            words = [
                0x3C010023,  # lui   $1, 0x0023
                0x8023D088,  # lb    $3, -12152($1)
                0x14600005,  # bne   $3, $0, +5 -> +0x20 (return 1)
                0x24030007,  # addiu $3, $0, 7
                0x14830003,  # bne   $4, $3, +3 -> +0x20 (return 1)
                0x24030001,  # addiu $3, $0, 1
                0x10A30003,  # beq   $5, $3, +3 -> +0x28 (return 0 for DA4)
                0x00000000,  # nop
                0x03E00008,  # jr    $31
                0x24020001,  # addiu $2, $0, 1
                0x03E00008,  # jr    $31
                0x00001021,  # addu  $2, $0, $0
            ]
            for idx, w in enumerate(words):
                _write_u32(elf, V_TRACK_UNLOCK_FN + idx * 4, w)
            applied.append("total_unlock.tracks_and_cups")

    # 2. Nightmare / Boss AI
    ai = cfg.get("nightmare_ai") or {}
    if ai.get("enabled", False):
        sr = ai.get("single_race") or {}
        sr_intense = float(sr.get("intense", 0.90))
        sr_nomercy = float(sr.get("no_mercy", 1.18))
        for name, v in (("single_race.intense", sr_intense), ("single_race.no_mercy", sr_nomercy)):
            if not (0.0 <= v <= 1.25):
                raise ValueError(f"AI scalar {name}={v} outside safe [0.0, 1.25]")

        _expect_u32(elf, V_SR_INTENSE_LUI1, 0x3C023E99, "SR Intense lui1")
        _expect_u32(elf, V_SR_INTENSE_LUI2, 0x3C023E99, "SR Intense lui2")
        _expect_u32(elf, V_SR_INTENSE_ORI, 0x3442999A, "SR Intense ori")
        hi_i, lo_i = _float_hi_lo(sr_intense)
        _write_u32(elf, V_SR_INTENSE_LUI1, 0x3C020000 | hi_i)
        _write_u32(elf, V_SR_INTENSE_LUI2, 0x3C020000 | hi_i)
        _write_u32(elf, V_SR_INTENSE_ORI, 0x34420000 | lo_i)

        _expect_u32(elf, V_SR_NOMERCY_LUI1, 0x3C023F33, "SR NoMercy lui1")
        _expect_u32(elf, V_SR_NOMERCY_LUI2, 0x3C023F33, "SR NoMercy lui2")
        _expect_u32(elf, V_SR_NOMERCY_ORI, 0x34423333, "SR NoMercy ori")
        hi_n, lo_n = _float_hi_lo(sr_nomercy)
        _write_u32(elf, V_SR_NOMERCY_LUI1, 0x3C020000 | hi_n)
        _write_u32(elf, V_SR_NOMERCY_LUI2, 0x3C020000 | hi_n)
        _write_u32(elf, V_SR_NOMERCY_ORI, 0x34420000 | lo_n)

        champ = ai.get("championship") or {}
        for row_idx, key in enumerate(("forgiving", "intense", "no_mercy")):
            vals = [float(x) for x in champ[key]]
            if len(vals) != 13:
                raise ValueError(f"championship.{key} must have 13 floats")
            for v in vals:
                if not (0.0 <= v <= 1.25):
                    raise ValueError(f"AI scalar championship.{key}={v} outside safe [0.0, 1.25]")
            struct.pack_into("<13f", elf, CHAMP_AI_TABLE_OFF + row_idx * 52, *vals)
        applied.append("nightmare_ai")

    ap_cfg = cfg.get("player_ai_autopilot") or {}
    sc_cfg = cfg.get("auto_race_showcase") or {}
    if ap_cfg.get("enabled", False) or sc_cfg.get("enabled", False):
        _expect_u32(elf, V_SHOWCASE_STUB, 0x27BDFFC0, "LANG_SEL error dialog stub")
        _write_u32(elf, V_SHOWCASE_STUB, 0x03E00008)      # jr $31
        _write_u32(elf, V_SHOWCASE_STUB + 4, 0x00000000)  # nop

    # 3. Native Player 1 AI Autopilot (retains P1 HUD, camera, and lap standings)
    if ap_cfg.get("enabled", False):
        _expect_u32(elf, V_P1_INPUT_HOOK, 0x0C05D1E4, "HumanCarTick input hook")
        init_helper, ctrls_helper, autodrive_words = _build_p1_autodrive()
        for idx, word in enumerate(init_helper):
            _write_u32(elf, V_P1_AI_INIT_HELPER + idx * 4, word)
        for idx, word in enumerate(ctrls_helper):
            _write_u32(elf, V_P1_AI_CTRLS_HELPER + idx * 4, word)
        for idx, word in enumerate(autodrive_words):
            _write_u32(elf, V_P1_AUTODRIVE_FN + idx * 4, word)
        _write_u32(elf, V_P1_AI_CAR_SLOT, 0x00000000)
        _write_u32(elf, V_P1_AI_PTR_SLOT, 0x00000000)
        _write_u32(elf, V_P1_INPUT_HOOK, _mips_jal(V_P1_AUTODRIVE_FN))
        applied.append("player_ai_autopilot")

    # 4. Auto-Race Showcase (auto-skip Language Select + launch real 3-lap race on State 100)
    if sc_cfg.get("enabled", False):
        if sc_cfg.get("skip_language_select", True):
            _expect_u32(elf, V_LANG_SELECT_WAIT, 0x104000C3, "LANG_SELECT Cross wait")
            _write_u32(elf, V_LANG_SELECT_WAIT, 0x00000000)  # nop -> auto-select English
            _expect_u32(elf, V_LANG_SEL_WAIT, 0x10400033, "LANG_SEL input wait")
            _write_u32(elf, V_LANG_SEL_WAIT, 0x00000000)  # nop -> auto-confirm MemCard

        _expect_u32(elf, V_STATE100_CALL, 0x0C06288C, "State 100 menu hook")
        trampoline = _build_showcase_trampoline(sc_cfg)
        if V_SHOWCASE_CAVE + len(trampoline) * 4 > V_P1_AI_INIT_HELPER:
            raise ValueError(
                f"Showcase trampoline ({len(trampoline)} words) overlaps V_P1_AI_INIT_HELPER"
            )
        for idx, word in enumerate(trampoline):
            _write_u32(elf, V_SHOWCASE_CAVE + idx * 4, word)
        _write_u32(elf, V_SHOWCASE_FLAG, 0x00000000)
        _write_u32(elf, V_STATE100_CALL, _mips_jal(V_SHOWCASE_CAVE))
        applied.append("auto_race_showcase")

    # 5. Fast Boot (skip ~70s EA Games + Splash + Intro FMV via native branch at 0x001654D0)
    fb_cfg = cfg.get("fast_boot") or {}
    if fb_cfg.get("enabled", False) and fb_cfg.get("skip_intro_videos", True):
        _expect_u32(elf, V_INTRO_FMV_BRANCH, 0x10400004, "Intro FMV skip branch")
        _write_u32(elf, V_INTRO_FMV_BRANCH, 0x10000004)  # unconditional b +4 over jal 0x00183f80
        applied.append("fast_boot.skip_intro_videos")

    out_bytes = bytes(elf)
    car_stats.validate_elf(out_bytes)
    os.makedirs(os.path.dirname(os.path.abspath(dst_elf)), exist_ok=True)
    with open(dst_elf, "wb") as f:
        f.write(out_bytes)

    return {"size": len(out_bytes), "applied": applied}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Apply gameplay ELF patches to SLES_501.20")
    ap.add_argument("src_elf")
    ap.add_argument("dst_elf")
    ap.add_argument("--config", default="mods/gameplay.yaml")
    args = ap.parse_args(argv)
    res = apply_gameplay(args.src_elf, args.dst_elf, args.config)
    print(f"Patched {args.dst_elf} ({res['size']:,} b): {', '.join(res['applied'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
