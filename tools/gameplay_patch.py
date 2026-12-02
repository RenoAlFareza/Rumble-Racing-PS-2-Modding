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
V_UPDATE_ALL_CARS_CALL = 0x001662BC
V_UPDATE_ALL_CARS_FN = 0x0017B680
V_PLAY_3D_SOUND = 0x001AD060
V_CREATE_AI_TAIL = 0x0017A6A8
V_AI_UPDATE_PATH = 0x00178970
V_AI_COMPUTE_CTRL = 0x001794C0
V_AI_CTRL_LOOP_BODY = 0x00176910

V_MOD_FRAME_TICK = 0x001104F0
V_MOD_FRAME_CAVE_END = 0x001107D8
V_V03_DATA_STUB = 0x00110AE0
V_V03_DATA_BASE = 0x00110AF0
V_V03_DATA_CAVE_END = 0x00110D70

V_P1_POWERUP_TICK_CALL = 0x0017B884
V_CAR_POWERUP_TICK_FN = 0x0017FFC0
V_FIRE_POWERUP_CALL = 0x001802DC
V_FIRE_POWERUP_FN = 0x0017FD30
V_RAND_FN = 0x00127EE0
V_ATTACH_CAR_FX_FN = 0x00146440

V_V03_PU_DATA_STUB = 0x0010D578
V_V03_PU_DATA_BASE = 0x0010D580
V_V03_PU_DATA_END = 0x0010D760
V_PU_ACTIVATE = 0x0010D3D0
V_PU_ACTIVATE_END = 0x0010D578
V_P1_PU_AUTOFIRE = 0x0010D760
V_PU_FIRE_HOOK = 0x0010D790
V_PU_CAVE_END = 0x0010D9A0
V_PU_FRAME_TICK = 0x0011FB10
V_PU_FRAME_END = 0x0011FD08
V_PU_TICK_EXT = 0x0010CF30
V_PU_TICK_EXT_END = 0x0010D0F0
V_PU_ACTIVATE_EXT = 0x0010E0A0
V_PU_ACTIVATE_EXT_END = 0x0010E18C
V_PU_TICK_ID3 = 0x00117C98
V_PU_TICK_ID3_END = 0x00117D78
V_PU_TICK_ID4 = 0x00110D70
V_PU_TICK_ID4_END = 0x00110E40
V_PU_TICK_ID4_POST = 0x00110E40
V_PU_TICK_ID4_POST_END = 0x00110EEC
V_PU_TICK_ID5 = 0x00120088
V_PU_TICK_ID5_END = 0x00120114
V_PU_GHOST_COLLIDE_HOOK = 0x0010AD70
V_PU_GHOST_COLLIDE_HOOK_END = 0x0010AE38
V_QUEUE_COLLIDE_FN = 0x00152DA0
V_QUEUE_COLLIDE_CALL_1 = 0x0014AF98
V_QUEUE_COLLIDE_CALL_2 = 0x0016D674
V_TOUGE_DRIFT_TICK = 0x0010E190
V_TOUGE_DRIFT_END = 0x0010E26C

# --- v0.4 Ticket B: native HUD countdown sync ---------------------------------
# Free dead cave immediately before V_V03_DATA_STUB (verified: 0 incoming jal,
# 0 pointer literals). Byte 0 of the cave is retail prologue 0x27BDFF90, so it is
# guarded with _expect_u32 like every other v0.3 cave.
V_HUD_SYNC_CAVE = 0x001109A0
V_HUD_SYNC_CAVE_END = 0x00110AE0
V_HUD_SYNC_GUARD = 0x27BDFF90
# Sub-function layout inside the cave. V_HUD_SYNC_ADD sits at the cave base (fixed, so
# the shims can emit its jal target); the two shims are placed after it at build time.
V_HUD_SYNC_ADD = V_HUD_SYNC_CAVE
V_HUD_SYNC_ADD_SIZE_HINT = 84               # bytes, re-checked in apply_gameplay
# HUD event entry points (see docs/HANDOFF_TECHNICAL.md section 5)
V_HUD_ON_FIRE_FN = 0x001D6710
V_HUD_ON_ACTIVE_EXPIRE_FN = 0x001D6580
# Car struct fields used by the sync
CAR_OFF_ACTIVE_MASK = 0x120
CAR_OFF_ACTIVE_COUNT = 0x136
CAR_OFF_ACTIVE_IDS = 0x138          # s8, stride 8
CAR_OFF_ACTIVE_TICKS = 0x13C         # i32, stride 8
CAR_OFF_PLAYER_PTR = 0x158
CAR_OFF_VEHICLE_TYPE = 0x0C6
CAR_MAX_ACTIVE = 8
CAR_PU_STATE_OFF = 0x80             # CarPuState array base inside V03_PU_Data
PU_TICKS_PER_FRAME = 20             # 1200 engine ticks per second / 60 fps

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


def _mips_subu(rd: int, rs: int, rt: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x23


def _mips_sllv(rd: int, rt: int, rs: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x04


def _mips_and(rd: int, rs: int, rt: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x24


def _mips_nor(rd: int, rs: int, rt: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x27


def _mips_lb(rt: int, offset: int, rs: int) -> int:
    return (0x20 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_lbu(rt: int, offset: int, rs: int) -> int:
    return (0x24 << 26) | (rs << 21) | (rt << 16) | (offset & 0xFFFF)


def _mips_srl(rd: int, rt: int, sa: int) -> int:
    return (rt << 16) | (rd << 11) | ((sa & 31) << 6) | 0x02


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


def _mips_jalr(rs: int) -> int:
    """jalr $ra, $rs  (rd = 31). Used by the shared v0.4 trampoline."""
    return (rs << 21) | (31 << 11) | 0x09


def _mips_sll(rd: int, rt: int, sa: int) -> int:
    return (rt << 16) | (rd << 11) | ((sa & 31) << 6) | 0x00


def _mips_srlv(rd: int, rt: int, rs: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x06


def _mips_andi(rt: int, rs: int, imm16: int) -> int:
    return (0x0C << 26) | (rs << 21) | (rt << 16) | (imm16 & 0xFFFF)


def _mips_or(rd: int, rs: int, rt: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x25


def _mips_slt(rd: int, rs: int, rt: int) -> int:
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x2A


def _mips_slti(rt: int, rs: int, imm16: int) -> int:
    return (0x0A << 26) | (rs << 21) | (rt << 16) | (imm16 & 0xFFFF)


def _mips_add_s(fd: int, fs: int, ft: int) -> int:
    return (0x11 << 26) | (0x10 << 21) | (ft << 16) | (fs << 11) | (fd << 6) | 0x00


def _mips_sub_s(fd: int, fs: int, ft: int) -> int:
    return (0x11 << 26) | (0x10 << 21) | (ft << 16) | (fs << 11) | (fd << 6) | 0x01


def _mips_mul_s(fd: int, fs: int, ft: int) -> int:
    return (0x11 << 26) | (0x10 << 21) | (ft << 16) | (fs << 11) | (fd << 6) | 0x02


def _mips_neg_s(fd: int, fs: int) -> int:
    return (0x11 << 26) | (0x10 << 21) | (fs << 11) | (fd << 6) | 0x07


def _mips_rsqrt_s(fd: int, fs: int, ft: int) -> int:
    # R5900 EE FPU computes fs / sqrt(ft) in one instruction
    return (0x11 << 26) | (0x10 << 21) | (ft << 16) | (fs << 11) | (fd << 6) | 0x16


def _mips_c_le_s(fs: int, ft: int) -> int:
    return (0x11 << 26) | (0x10 << 21) | (ft << 16) | (fs << 11) | 0x36


def _mips_bc1f(offset: int) -> int:
    return (0x11 << 26) | (0x08 << 21) | (0x00 << 16) | (offset & 0xFFFF)


def _mips_bc1t(offset: int) -> int:
    return (0x11 << 26) | (0x08 << 21) | (0x01 << 16) | (offset & 0xFFFF)


def _mips_mtc1(rt: int, fs: int) -> int:
    return (0x11 << 26) | (0x04 << 21) | (rt << 16) | (fs << 11)


def _build_mod_frame_tick(run_pu_tick: bool = False) -> list[int]:
    """Build per-frame car-vs-spiked-log collision and bounce/spin-out resolver."""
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

    # Prologue (128 bytes stack frame, 16-byte aligned)
    emit(_mips_addiu(29, 29, -128))
    emit(_mips_sq(31, 0x70, 29))
    emit(_mips_sq(22, 0x60, 29))
    emit(_mips_sq(21, 0x50, 29))
    emit(_mips_sq(20, 0x40, 29))
    emit(_mips_sq(19, 0x30, 29))
    emit(_mips_sq(18, 0x20, 29))
    emit(_mips_sq(17, 0x10, 29))
    emit(_mips_sq(16, 0x00, 29))

    # Call retail UpdateAllCars(dt_ms = $a0) first
    emit(_mips_jal(V_UPDATE_ALL_CARS_FN))
    emit(0)

    # $21 ($s5) = V_V03_DATA_BASE (0x00110AF0)
    emit(_mips_lui(21, (V_V03_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(21, 21, V_V03_DATA_BASE & 0xFFFF))

    # Only run during active racing (game_state == 4); clear Phase Ghost mask outside race
    emit(_mips_lbu(2, 2452, 28))
    emit(_mips_addiu(3, 0, 4))
    branch("beq", 2, 3, "in_race_obs")
    emit(0)
    emit(_mips_sw(0, 0x20, 21))
    branch("beq", 0, 0, "epilogue")
    emit(0)
    labels["in_race_obs"] = len(words)

    # $16 ($s0) = obstacle_count
    emit(_mips_lw(16, 0x00, 21))
    branch("beq", 16, 0, "epilogue")
    emit(0)

    # $17 ($s1) = track_key = (track_group << 8) | track_index
    emit(_mips_lui(2, 0x0023))
    emit(_mips_lbu(3, -12111, 2))
    emit(_mips_lbu(4, -12110, 2))
    emit(_mips_sll(3, 3, 8))
    emit(_mips_or(17, 3, 4))

    # $18 ($s2) = num_cars clamped to [0, 8] (matches 2592($gp) / 2608($gp) all-cars loop)
    emit(_mips_lw(18, 2592, 28))
    branch("beq", 18, 0, "epilogue")
    emit(_mips_slti(2, 18, 9))
    branch("bne", 2, 0, "cars_ok")
    emit(0)
    emit(_mips_addiu(18, 0, 8))

    labels["cars_ok"] = len(words)
    emit(_mips_addiu(19, 0, 0))  # $19 ($s3) = car_idx = 0

    labels["car_loop"] = len(words)
    branch("beq", 19, 18, "epilogue")
    emit(_mips_sll(2, 19, 2))

    # $11 ($t3) = V_V03_DATA_BASE + car_idx * 4 (slot base for cooldown/last_obs/grace)
    emit(_mips_addu(11, 21, 2))
    emit(_mips_lw(3, 0x200, 11))
    branch("beq", 3, 0, "grace_done")
    emit(0)
    emit(_mips_addiu(3, 3, -1))
    emit(_mips_sw(3, 0x200, 11))

    labels["grace_done"] = len(words)
    # Check/decrement global cooldown[car_idx] (+0x40)
    emit(_mips_lw(3, 0x40, 11))
    branch("beq", 3, 0, "cd_ready")
    emit(0)
    emit(_mips_addiu(3, 3, -1))
    branch("beq", 0, 0, "next_car")
    emit(_mips_sw(3, 0x40, 11))

    labels["cd_ready"] = len(words)
    # Skip cars currently shielded by Phase Ghost bitmask (+0x20)
    emit(_mips_lw(3, 0x20, 21))
    emit(_mips_srlv(3, 3, 19))
    emit(_mips_andi(3, 3, 1))
    branch("bne", 3, 0, "next_car")
    emit(0)

    # $20 ($s4) = g_car_ptrs[car_idx] (2608($gp), covers Player + AI)
    emit(_mips_addu(3, 28, 2))
    emit(_mips_lw(20, 2608, 3))
    branch("beq", 20, 0, "next_car")
    emit(0)

    # Skip finished cars (car->finish_time != 0)
    emit(_mips_lw(3, 268, 20))
    branch("bne", 3, 0, "next_car")
    emit(0)

    # $22 ($s6) = CarPhysics* (car->236); $24 = RigidBody* (phys->12)
    emit(_mips_lw(22, 236, 20))
    branch("beq", 22, 0, "next_car")
    emit(0)
    emit(_mips_lw(24, 12, 22))
    branch("beq", 24, 0, "next_car")
    emit(0)

    # Load car pos ($f4=x, $f5=y, $f6=z) & squared thresholds ($f10=r2, $f11=dy2)
    emit(_mips_lwc1(4, 64, 20))
    emit(_mips_lwc1(5, 68, 20))
    emit(_mips_lwc1(6, 72, 20))
    emit(_mips_lwc1(10, 0x04, 21))
    emit(_mips_lwc1(11, 0x08, 21))

    emit(_mips_addiu(8, 0, 0))      # $8 = obs_idx = 0
    emit(_mips_addiu(9, 21, 0x60))  # $9 = &obs[0]

    labels["obs_loop"] = len(words)
    branch("beq", 8, 16, "next_car")
    emit(0)

    # Match track_key
    emit(_mips_lw(3, 12, 9))
    branch("bne", 3, 17, "next_obs")
    emit(0)

    # Skip same obstacle during per-car recovery grace window
    emit(_mips_lw(3, 0x200, 11))
    branch("beq", 3, 0, "obs_check_dist")
    emit(0)
    emit(_mips_lw(3, 0x1E0, 11))
    branch("beq", 3, 8, "next_obs")
    emit(0)

    labels["obs_check_dist"] = len(words)
    # dx^2 + dz^2 <= hit_radius_sq
    emit(_mips_lwc1(0, 0, 9))
    emit(_mips_sub_s(0, 4, 0))
    emit(_mips_mul_s(0, 0, 0))
    emit(_mips_lwc1(1, 8, 9))
    emit(_mips_sub_s(1, 6, 1))
    emit(_mips_mul_s(1, 1, 1))
    emit(_mips_add_s(0, 0, 1))
    emit(_mips_c_le_s(0, 10))
    emit(0)
    branch("bc1f", 0, 0, "next_obs")
    emit(0)

    # dy^2 <= hit_dy_sq
    emit(_mips_lwc1(2, 4, 9))
    emit(_mips_sub_s(2, 5, 2))
    emit(_mips_mul_s(2, 2, 2))
    emit(_mips_c_le_s(2, 11))
    emit(0)
    branch("bc1f", 0, 0, "next_obs")
    emit(0)

    # --- HIT CONFIRMED ---
    emit(_mips_lw(3, 0x3C, 21))
    emit(_mips_sw(3, 0x40, 11))      # cooldown[car_idx] = cooldown_frames
    emit(_mips_sw(8, 0x1E0, 11))      # last_obs[car_idx] = obs_idx
    emit(_mips_lw(3, 0x220, 21))
    emit(_mips_sw(3, 0x200, 11))      # same_obs_grace[car_idx] = same_obs_grace_frames
    emit(_mips_lw(10, 0x24, 21))
    emit(_mips_addiu(10, 10, 1))
    emit(_mips_sw(10, 0x24, 21))   # total_hits++
    emit(_mips_sw(19, 0x30, 21))   # last_hit_car_idx

    # Increment p1_hits (+0x28) vs ai_hits (+0x2C)
    emit(_mips_lbu(3, 198, 20))
    emit(_mips_addiu(4, 0, 1))
    branch("bne", 3, 4, "inc_ai_hit")
    emit(0)
    emit(_mips_lw(3, 0x28, 21))
    emit(_mips_addiu(3, 3, 1))
    branch("beq", 0, 0, "apply_bounce")
    emit(_mips_sw(3, 0x28, 21))

    labels["inc_ai_hit"] = len(words)
    emit(_mips_lw(3, 0x2C, 21))
    emit(_mips_addiu(3, 3, 1))
    emit(_mips_sw(3, 0x2C, 21))

    labels["apply_bounce"] = len(words)
    # World velocity reversal + upward pop: rb+96, 100, 104
    emit(_mips_lwc1(7, 0x0C, 21))  # bounce_scale (-0.60)
    emit(_mips_lwc1(8, 0x10, 21))  # pop_vy (5.5)
    emit(_mips_lwc1(0, 96, 24))
    emit(_mips_swc1(0, 0x34, 21))  # last_hit_vx_before
    emit(_mips_mul_s(0, 0, 7))
    emit(_mips_swc1(0, 0x38, 21))  # last_hit_vx_after
    emit(_mips_swc1(0, 96, 24))
    emit(_mips_lwc1(1, 100, 24))
    emit(_mips_add_s(1, 1, 8))
    emit(_mips_swc1(1, 100, 24))
    emit(_mips_lwc1(2, 104, 24))
    emit(_mips_mul_s(2, 2, 7))
    emit(_mips_swc1(2, 104, 24))

    # Local velocity reversal: rb+112, 116, 120
    emit(_mips_lwc1(0, 112, 24))
    emit(_mips_mul_s(0, 0, 7))
    emit(_mips_swc1(0, 112, 24))
    emit(_mips_lwc1(2, 120, 24))
    emit(_mips_mul_s(2, 2, 7))
    emit(_mips_swc1(2, 120, 24))

    # Spin-out angular velocity: wx -> rb+128, wy -> rb+132, wz -> rb+136
    emit(_mips_lwc1(0, 0x18, 21))  # spin_wx
    emit(_mips_lwc1(1, 0x14, 21))  # spin_wy
    emit(_mips_lwc1(2, 0x1C, 21))  # spin_wz
    emit(_mips_andi(3, 10, 1))
    branch("beq", 3, 0, "spin_pos")
    emit(0)
    emit(_mips_neg_s(1, 1))
    emit(_mips_neg_s(2, 2))
    labels["spin_pos"] = len(words)
    emit(_mips_swc1(0, 128, 24))
    emit(_mips_swc1(1, 132, 24))
    emit(_mips_swc1(2, 136, 24))

    # Retail spin-out state flag: CarPhysics+2544 = -1.0f
    emit(_mips_lui(3, 0xBF80))
    emit(_mips_sw(3, 2544, 22))

    # Play 3D impact sound (sfx=289, &car->pos, vol=1.0, pitch=1.0)
    emit(_mips_addiu(4, 0, 289))
    emit(_mips_addiu(5, 20, 64))
    emit(_mips_lui(2, 0x3F80))
    emit(_mips_mtc1(2, 12))
    emit(_mips_mtc1(2, 13))
    emit(_mips_jal(V_PLAY_3D_SOUND))
    emit(0)
    branch("beq", 0, 0, "next_car")
    emit(0)

    labels["next_obs"] = len(words)
    emit(_mips_addiu(8, 8, 1))
    branch("beq", 0, 0, "obs_loop")
    emit(_mips_addiu(9, 9, 16))

    labels["next_car"] = len(words)
    emit(_mips_addiu(19, 19, 1))
    branch("beq", 0, 0, "car_loop")
    emit(0)

    labels["epilogue"] = len(words)
    if run_pu_tick:
        emit(_mips_jal(V_PU_FRAME_TICK))
        emit(0)
    emit(_mips_lq(31, 0x70, 29))
    emit(_mips_lq(22, 0x60, 29))
    emit(_mips_lq(21, 0x50, 29))
    emit(_mips_lq(20, 0x40, 29))
    emit(_mips_lq(19, 0x30, 29))
    emit(_mips_lq(18, 0x20, 29))
    emit(_mips_lq(17, 0x10, 29))
    emit(_mips_lq(16, 0x00, 29))
    emit(_mips_jr(31))
    emit(_mips_addiu(29, 29, 128))

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1f":
            words[idx] = _mips_bc1f(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_MOD_FRAME_TICK + len(words) * 4 > V_MOD_FRAME_CAVE_END:
        raise ValueError(
            f"Mod_Frame_Tick ({len(words) * 4} B) overflows 0x{V_MOD_FRAME_CAVE_END:08x}"
        )
    return words


def _build_p1_pu_autofire() -> list[int]:
    """Auto-trigger Player 1 picked-up power-up slots during P1 AI autopilot."""
    words: list[int] = [
        _mips_lb(8, 308, 4),          # $8 = car->slot0
        _mips_slti(9, 8, 0),          # $9 = 1 if empty (<0)
        _mips_bne(9, 0, 2),           # skip ori if empty
        0,
        _mips_ori(6, 6, 1),           # $a2 |= 1
        _mips_lb(8, 309, 4),          # $8 = car->slot1
        _mips_slti(9, 8, 0),
        _mips_bne(9, 0, 2),
        0,
        _mips_ori(6, 6, 2),           # $a2 |= 2
        _mips_j(V_CAR_POWERUP_TICK_FN),
        0,
    ]
    if V_P1_PU_AUTOFIRE + len(words) * 4 > V_PU_FIRE_HOOK:
        raise ValueError("P1 power-up autofire overlaps V_PU_FIRE_HOOK")
    return words


def _build_pu_weight_tables(enabled_mask: int) -> tuple[bytes, bytes]:
    """Build 16-entry rank-weighted custom power-up ID tables (leader, trailing)."""
    enabled_ids = [bit + 1 for bit in range(5) if enabled_mask & (1 << bit)]
    if not enabled_ids:
        return bytes(16), bytes(16)

    weights = {
        1: (5, 9),    # Slipstream Grapple
        2: (11, 7),   # Gravity Slam
        3: (6, 6),    # Stunt Overclock
        4: (5, 9),    # Turbo Leech
        5: (6, 5),    # Phase Ghost
    }

    def fill_table(is_leader: bool) -> bytes:
        w_sum = sum(weights[i][0 if is_leader else 1] for i in enabled_ids)
        counts: dict[int, int] = {}
        assigned = 0
        for idx_i, pid in enumerate(enabled_ids):
            w = weights[pid][0 if is_leader else 1]
            c = (16 - assigned) if idx_i == len(enabled_ids) - 1 else max(1, round(16 * w / w_sum))
            c = min(c, 16 - assigned)
            counts[pid] = c
            assigned += c
        # Smoothly interleave slots across 0..15 via error diffusion (avoids clustered rolls)
        acc = {pid: 0.0 for pid in enabled_ids}
        slots: list[int] = []
        for _ in range(16):
            for pid in enabled_ids:
                acc[pid] += counts[pid]
            best = max(enabled_ids, key=lambda p: (acc[p], -p))
            acc[best] -= 16.0
            slots.append(best)
        return bytes(slots)

    return fill_table(True), fill_table(False)


def _build_pu_activate() -> list[int]:
    """Activate a rolled custom power-up: V_PU_ACTIVATE(Car* $a0, car_idx $a1, custom_id $a2, data_base $a3)."""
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

    # Leaf function: uses only $t0..$t7 ($8..$15) and $v0/$v1 ($2/$3)
    emit(_mips_sll(12, 5, 5))
    emit(_mips_addu(12, 7, 12))
    emit(_mips_addiu(12, 12, 0x80))  # $12 = CarPuState*
    emit(_mips_sw(0, 0x00, 12))      # clear any prior active custom slot
    emit(_mips_sw(0, 0x04, 12))

    emit(_mips_addiu(2, 0, 1))
    branch("bne", 6, 2, "check_id2")
    emit(_mips_addiu(2, 0, 2))

    # --- ID 1: Slipstream Grapple ($6 == 1) ---
    emit(_mips_lw(2, 0x50, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x50, 7))

    emit(_mips_lb(9, 240, 4))       # rank = car->rank
    branch("bne", 9, 0, "grapple_trailing")
    emit(_mips_addiu(9, 9, -1))      # target_rank = rank - 1 (unused if rank==0)

    emit(_mips_lw(2, 0x5C, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x5C, 7))
    emit(_mips_lwc1(4, 0x20, 7))     # first_place_boost
    branch("beq", 0, 0, "apply_boost")
    emit(_mips_lui(15, 0x3F40))      # 0.75f exhaust flame

    labels["grapple_trailing"] = len(words)
    emit(_mips_lw(11, 2592, 28))     # num_cars (already validated in 1..8)
    emit(_mips_addiu(10, 0, 0))
    labels["scan_loop"] = len(words)
    emit(_mips_sll(2, 10, 2))
    emit(_mips_addu(2, 28, 2))
    emit(_mips_lw(13, 2608, 2))
    branch("beq", 13, 0, "scan_next")
    emit(0)
    emit(_mips_lb(14, 240, 13))
    branch("beq", 14, 9, "target_found")
    emit(0)
    labels["scan_next"] = len(words)
    emit(_mips_addiu(10, 10, 1))
    branch("bne", 10, 11, "scan_loop")
    emit(0)
    branch("beq", 0, 0, "done")
    emit(0)

    labels["target_found"] = len(words)
    emit(_mips_sw(6, 0x00, 12))      # active_id = 1
    emit(_mips_lw(2, 0x0C, 7))
    emit(_mips_sw(2, 0x04, 12))      # timer_frames
    branch("beq", 0, 0, "done")
    emit(_mips_sw(13, 0x08, 12))     # target_car_ptr

    # --- ID 2: Gravity Slam ($6 == 2) ---
    labels["check_id2"] = len(words)
    branch("bne", 6, 2, "done")
    emit(0)
    emit(_mips_lw(2, 0x60, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x60, 7))
    emit(_mips_lw(8, 236, 4))
    branch("beq", 8, 0, "done")
    emit(0)
    emit(_mips_lw(9, 12, 8))
    branch("beq", 9, 0, "done")
    emit(0)
    emit(_mips_lbu(10, 2583, 8))     # CarPhysics+0xA17 is_airborne: 0=grounded, !=0=airborne
    branch("bne", 10, 0, "slam_airborne")
    emit(0)

    # Grounded fallback: mild traction pulse
    emit(_mips_lw(2, 0x68, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x68, 7))
    emit(_mips_lwc1(4, 0x30, 7))     # ground_boost
    branch("beq", 0, 0, "apply_boost_rb")
    emit(_mips_lui(15, 0x3F00))      # 0.50f exhaust pulse

    labels["slam_airborne"] = len(words)
    emit(_mips_lw(2, 0x64, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x64, 7))
    emit(_mips_sw(6, 0x00, 12))      # active_id = 2
    emit(_mips_lw(2, 0x24, 7))
    emit(_mips_sw(2, 0x04, 12))      # slam_max_frames
    emit(_mips_lwc1(0, 0x28, 7))     # slam_down_vy
    emit(_mips_swc1(0, 100, 9))      # rb->vy
    emit(_mips_lwc1(1, 0x34, 7))     # level_damp
    emit(_mips_lwc1(2, 128, 9))
    emit(_mips_mul_s(2, 2, 1))
    emit(_mips_swc1(2, 128, 9))
    emit(_mips_lwc1(3, 136, 9))
    emit(_mips_mul_s(3, 3, 1))
    emit(_mips_swc1(3, 136, 9))
    emit(_mips_lui(2, 0x3EB3))       # ~0.35f exhaust visual
    branch("beq", 0, 0, "done")
    emit(_mips_sw(2, 2616, 8))

    # Shared safe forward boost ($f4 = delta_v, $15 = CarPhysics+2616 float bits)
    labels["apply_boost"] = len(words)
    emit(_mips_lw(8, 236, 4))
    branch("beq", 8, 0, "done")
    emit(0)
    emit(_mips_lw(9, 12, 8))
    branch("beq", 9, 0, "done")
    emit(0)
    labels["apply_boost_rb"] = len(words)
    emit(_mips_lwc1(0, 96, 9))
    emit(_mips_lwc1(1, 104, 9))
    emit(_mips_mul_s(2, 0, 0))
    emit(_mips_mul_s(3, 1, 1))
    emit(_mips_add_s(2, 2, 3))
    emit(_mips_lwc1(3, 0x14, 7))     # max_speed_sq
    emit(_mips_c_le_s(3, 2))
    emit(0)
    branch("bc1t", 0, 0, "done")
    emit(0)
    emit(_mips_lwc1(2, 192, 9))
    emit(_mips_mul_s(2, 2, 4))
    emit(_mips_add_s(0, 0, 2))
    emit(_mips_swc1(0, 96, 9))
    emit(_mips_lwc1(2, 200, 9))
    emit(_mips_mul_s(2, 2, 4))
    emit(_mips_add_s(1, 1, 2))
    emit(_mips_swc1(1, 104, 9))
    emit(_mips_sw(15, 2616, 8))

    labels["done"] = len(words)
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1t":
            words[idx] = _mips_bc1t(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_PU_ACTIVATE + len(words) * 4 > V_PU_ACTIVATE_END:
        raise ValueError(
            f"PU_Activate ({len(words) * 4} B) overflows 0x{V_PU_ACTIVATE_END:08x}"
        )
    return words


def _build_pu_fire_hook(activate_target: int | None = None,
                        activate_ext_target: int | None = None) -> list[int]:
    """Build FirePowerUp intercept for position-weighted custom power-up selection.

    `activate_target` / `activate_ext_target` allow the v0.4 HUD-sync trampolines to be
    used instead of the raw v0.3 caves; when omitted the original addresses are used.
    """
    if activate_target is None:
        activate_target = V_PU_ACTIVATE
    if activate_ext_target is None:
        activate_ext_target = V_PU_ACTIVATE_EXT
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

    # Prologue: save $ra, $s0..$s5 (112 bytes, 16-byte aligned)
    emit(_mips_addiu(29, 29, -112))
    emit(_mips_sq(31, 0x60, 29))
    emit(_mips_sq(21, 0x50, 29))
    emit(_mips_sq(20, 0x40, 29))
    emit(_mips_sq(19, 0x30, 29))
    emit(_mips_sq(18, 0x20, 29))
    emit(_mips_sq(17, 0x10, 29))
    emit(_mips_sq(16, 0x00, 29))

    emit(_mips_addu(16, 4, 0))  # $s0 = Car*
    emit(_mips_addu(17, 5, 0))  # $s1 = retail pu_id
    emit(_mips_addu(18, 6, 0))  # $s2 = arg2
    emit(_mips_addu(19, 7, 0))  # $s3 = charge_ms

    # $s4 = V_V03_PU_DATA_BASE
    emit(_mips_lui(20, (V_V03_PU_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(20, 20, V_V03_PU_DATA_BASE & 0xFFFF))

    # Active race check (game_state == 4) and custom enabled_mask != 0
    emit(_mips_lbu(2, 2452, 28))
    emit(_mips_addiu(3, 0, 4))
    branch("bne", 2, 3, "do_retail")
    emit(0)
    emit(_mips_lw(2, 0x00, 20))
    branch("beq", 2, 0, "do_retail")
    emit(0)

    # Map $s0 (Car*) -> $s5 (car_idx in 0..num_cars-1)
    emit(_mips_lw(3, 2592, 28))
    branch("beq", 3, 0, "do_retail")
    emit(_mips_slti(2, 3, 9))
    branch("bne", 2, 0, "nc_ok")
    emit(0)
    emit(_mips_addiu(3, 0, 8))
    labels["nc_ok"] = len(words)
    emit(_mips_addiu(21, 0, 0))
    labels["find_car"] = len(words)
    branch("beq", 21, 3, "do_retail")
    emit(_mips_sll(8, 21, 2))
    emit(_mips_addu(8, 28, 8))
    emit(_mips_lw(9, 2608, 8))
    branch("beq", 9, 16, "found_car")
    emit(0)
    branch("beq", 0, 0, "find_car")
    emit(_mips_addiu(21, 21, 1))

    labels["found_car"] = len(words)
    # Position-weighted roll: bits 0..6 = retail vs custom %, (bits 8..11 + counter) & 0x0F = table index
    emit(_mips_jal(V_RAND_FN))
    emit(0)
    emit(_mips_andi(8, 2, 0x7F))
    emit(_mips_srl(12, 2, 8))
    emit(_mips_lw(13, 0x44, 20))
    emit(_mips_addu(12, 12, 13))
    emit(_mips_andi(12, 12, 0x0F))
    emit(_mips_lb(9, 240, 16))
    branch("bne", 9, 0, "load_trailing")
    emit(0)
    branch("beq", 0, 0, "check_roll")
    emit(_mips_lw(10, 0x08, 20))  # chance_leader_128
    labels["load_trailing"] = len(words)
    emit(_mips_lw(10, 0x04, 20))  # chance_trailing_128
    labels["check_roll"] = len(words)
    emit(_mips_slt(11, 8, 10))
    branch("beq", 11, 0, "do_retail")
    emit(0)

    # Custom roll won: $s2 ($18) can be overwritten safely with selected custom_id
    emit(_mips_addu(8, 20, 12))
    branch("bne", 9, 0, "pick_trailing")
    emit(0)
    branch("beq", 0, 0, "inc_custom_tel")
    emit(_mips_lbu(18, 0x180, 8))  # table_leader[roll_idx]
    labels["pick_trailing"] = len(words)
    emit(_mips_lbu(18, 0x190, 8))  # table_trailing[roll_idx]

    labels["inc_custom_tel"] = len(words)

    # Custom power-up telemetry + FX + SFX
    emit(_mips_lw(2, 0x44, 20))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x44, 20))
    branch("bne", 21, 0, "inc_ai_pu")
    emit(0)
    emit(_mips_lw(2, 0x48, 20))
    emit(_mips_addiu(2, 2, 1))
    branch("beq", 0, 0, "do_fx")
    emit(_mips_sw(2, 0x48, 20))
    labels["inc_ai_pu"] = len(words)
    emit(_mips_lw(2, 0x4C, 20))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x4C, 20))

    labels["do_fx"] = len(words)
    # AttachCarFX(Car*, 9) shockwave energy pulse on car body
    emit(_mips_addu(4, 16, 0))
    emit(_mips_jal(V_ATTACH_CAR_FX_FN))
    emit(_mips_addiu(5, 0, 9))

    # Play distinct 3D cue per custom_id
    emit(_mips_addiu(2, 0, 1))
    branch("bne", 18, 2, "chk_sfx2")
    emit(_mips_addiu(2, 0, 2))
    emit(_mips_addiu(4, 0, 292))
    emit(_mips_lui(2, 0x3F99))
    branch("beq", 0, 0, "play_sfx")
    emit(_mips_ori(2, 2, 0x999A))   # pitch 1.2f
    labels["chk_sfx2"] = len(words)
    branch("bne", 18, 2, "chk_sfx3")
    emit(_mips_addiu(2, 0, 3))
    emit(_mips_addiu(4, 0, 293))
    emit(_mips_lui(2, 0x3F59))
    branch("beq", 0, 0, "play_sfx")
    emit(_mips_ori(2, 2, 0x999A))   # pitch 0.85f
    labels["chk_sfx3"] = len(words)
    branch("bne", 18, 2, "sfx_leech")
    emit(0)
    emit(_mips_addiu(4, 0, 289))
    emit(_mips_lui(2, 0x3FB9))
    branch("beq", 0, 0, "play_sfx")
    emit(_mips_ori(2, 2, 0x999A))   # pitch 1.45f
    labels["sfx_leech"] = len(words)
    emit(_mips_addiu(4, 0, 292))
    emit(_mips_lui(2, 0x3FCC))
    emit(_mips_ori(2, 2, 0xCCCD))   # pitch 1.60f
    labels["play_sfx"] = len(words)
    emit(_mips_mtc1(2, 13))
    emit(_mips_lui(2, 0x3F80))
    emit(_mips_mtc1(2, 12))
    emit(_mips_jal(V_PLAY_3D_SOUND))
    emit(_mips_addiu(5, 16, 64))

    # Dispatch IDs 1..2 -> V_PU_ACTIVATE, IDs 3..5 -> V_PU_ACTIVATE_EXT
    emit(_mips_slti(2, 18, 3))
    branch("beq", 2, 0, "act_ext")
    emit(_mips_addu(4, 16, 0))
    emit(_mips_addu(5, 21, 0))
    emit(_mips_addu(6, 18, 0))
    emit(_mips_jal(activate_target))
    emit(_mips_addu(7, 20, 0))
    branch("beq", 0, 0, "epilogue")
    emit(0)
    labels["act_ext"] = len(words)
    emit(_mips_addu(5, 21, 0))
    emit(_mips_addu(6, 18, 0))
    emit(_mips_jal(activate_ext_target))
    emit(_mips_addu(7, 20, 0))
    branch("beq", 0, 0, "epilogue")
    emit(0)

    labels["do_retail"] = len(words)
    emit(_mips_lw(2, 0x40, 20))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x40, 20))
    emit(_mips_addu(4, 16, 0))
    emit(_mips_addu(5, 17, 0))
    emit(_mips_addu(6, 18, 0))
    emit(_mips_jal(V_FIRE_POWERUP_FN))
    emit(_mips_addu(7, 19, 0))

    labels["epilogue"] = len(words)
    emit(_mips_lq(31, 0x60, 29))
    emit(_mips_lq(21, 0x50, 29))
    emit(_mips_lq(20, 0x40, 29))
    emit(_mips_lq(19, 0x30, 29))
    emit(_mips_lq(18, 0x20, 29))
    emit(_mips_lq(17, 0x10, 29))
    emit(_mips_lq(16, 0x00, 29))
    emit(_mips_jr(31))
    emit(_mips_addiu(29, 29, 112))

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        words[idx] = _mips_beq(rs, rt, off) if op_kind == "beq" else _mips_bne(rs, rt, off)

    if V_PU_FIRE_HOOK + len(words) * 4 > V_PU_CAVE_END:
        raise ValueError(
            f"PU_Fire_Hook ({len(words) * 4} B) overflows 0x{V_PU_CAVE_END:08x}"
        )
    return words


def _build_pu_frame_tick() -> list[int]:
    """Build per-frame updater for active custom power-ups (ID 1: Slipstream Grapple)."""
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

    # Prologue: save $ra, $s0..$s3 (80 bytes, 16-byte aligned)
    emit(_mips_addiu(29, 29, -80))
    emit(_mips_sq(31, 0x40, 29))
    emit(_mips_sq(19, 0x30, 29))
    emit(_mips_sq(18, 0x20, 29))
    emit(_mips_sq(17, 0x10, 29))
    emit(_mips_sq(16, 0x00, 29))

    emit(_mips_lui(16, (V_V03_PU_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(16, 16, V_V03_PU_DATA_BASE & 0xFFFF))

    # Clear custom power-up states whenever outside active racing (game_state != 4)
    emit(_mips_lbu(2, 2452, 28))
    emit(_mips_addiu(3, 0, 4))
    branch("beq", 2, 3, "in_race")
    emit(_mips_addiu(9, 0, 8))
    emit(_mips_addiu(8, 16, 0x80))
    labels["clear_all_loop"] = len(words)
    emit(_mips_sw(0, 0x00, 8))
    emit(_mips_sw(0, 0x04, 8))
    emit(_mips_addiu(9, 9, -1))
    branch("bne", 9, 0, "clear_all_loop")
    emit(_mips_addiu(8, 8, 32))
    branch("beq", 0, 0, "epilogue")
    emit(0)

    labels["in_race"] = len(words)
    emit(_mips_lw(18, 2592, 28))
    branch("beq", 18, 0, "epilogue")
    emit(_mips_slti(2, 18, 9))
    branch("bne", 2, 0, "cars_ok")
    emit(_mips_addiu(17, 0, 0))  # $s1 = car_idx
    emit(_mips_addiu(18, 0, 8))
    labels["cars_ok"] = len(words)

    labels["car_loop"] = len(words)
    branch("beq", 17, 18, "touge_drift")
    emit(_mips_sll(2, 17, 5))
    emit(_mips_addu(19, 16, 2))
    emit(_mips_addiu(19, 19, 0x80))  # $s3 = CarPuState*

    emit(_mips_lw(8, 0x00, 19))     # active_id
    emit(_mips_lw(9, 0x04, 19))     # timer_frames
    branch("beq", 8, 0, "next_car")
    emit(0)
    branch("beq", 9, 0, "clear_state")
    emit(0)

    emit(_mips_addiu(9, 9, -1))
    emit(_mips_sw(9, 0x04, 19))

    emit(_mips_addiu(2, 0, 1))
    branch("bne", 8, 2, "dispatch_ext")
    emit(_mips_sll(2, 17, 2))

    # Load car & target pointers
    emit(_mips_addu(2, 28, 2))
    emit(_mips_lw(10, 2608, 2))     # car
    emit(_mips_lw(11, 0x08, 19))    # target
    branch("beq", 10, 0, "clear_state")
    emit(0)
    branch("beq", 11, 0, "clear_state")
    emit(0)
    emit(_mips_lw(2, 268, 10))      # car->finish_time
    branch("bne", 2, 0, "clear_state")
    emit(0)
    emit(_mips_lw(13, 236, 10))     # CarPhysics*
    branch("beq", 13, 0, "clear_state")
    emit(0)
    emit(_mips_lw(12, 12, 13))      # RigidBody*
    branch("beq", 12, 0, "clear_state")
    emit(0)

    # dx = target.x - car.x ($f0), dz = target.z - car.z ($f1), dist_sq ($f2)
    emit(_mips_lwc1(4, 64, 10))
    emit(_mips_lwc1(5, 64, 11))
    emit(_mips_sub_s(0, 5, 4))
    emit(_mips_mul_s(2, 0, 0))
    emit(_mips_lwc1(4, 72, 10))
    emit(_mips_lwc1(5, 72, 11))
    emit(_mips_sub_s(1, 5, 4))
    emit(_mips_mul_s(3, 1, 1))
    emit(_mips_add_s(2, 2, 3))

    # Disengage cleanly once pulled alongside (dist_sq <= disengage_sq)
    emit(_mips_lwc1(10, 0x18, 16))
    emit(_mips_c_le_s(2, 10))
    emit(0)
    branch("bc1t", 0, 0, "disengage_grapple")
    emit(0)

    # Abort cleanly if target > max_dist_m away (max_dist_sq <= dist_sq)
    emit(_mips_lwc1(11, 0x1C, 16))
    emit(_mips_c_le_s(11, 2))
    emit(0)
    branch("bc1t", 0, 0, "clear_state_with_cp")
    emit(0)

    # scale = pull_accel / sqrt(dist_sq)
    emit(_mips_lwc1(8, 0x10, 16))
    emit(_mips_rsqrt_s(6, 8, 2))

    # Check horizontal speed cap (vx^2 + vz^2 < max_speed_sq)
    emit(_mips_lwc1(4, 96, 12))
    emit(_mips_lwc1(5, 104, 12))
    emit(_mips_mul_s(14, 4, 4))
    emit(_mips_mul_s(15, 5, 5))
    emit(_mips_add_s(14, 14, 15))
    emit(_mips_lwc1(15, 0x14, 16))
    emit(_mips_c_le_s(15, 14))
    emit(0)
    branch("bc1t", 0, 0, "skip_accel")
    emit(0)

    emit(_mips_mul_s(14, 0, 6))
    emit(_mips_add_s(4, 4, 14))
    emit(_mips_swc1(4, 96, 12))
    emit(_mips_mul_s(15, 1, 6))
    emit(_mips_add_s(5, 5, 15))
    emit(_mips_swc1(5, 104, 12))

    labels["skip_accel"] = len(words)
    emit(_mips_lw(2, 0x54, 16))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x54, 16))
    branch("beq", 9, 0, "clear_state_with_cp")
    emit(0)
    emit(_mips_lui(2, 0x3E80))  # 0.25f active pull exhaust visual
    branch("beq", 0, 0, "next_car")
    emit(_mips_sw(2, 2616, 13))

    labels["disengage_grapple"] = len(words)
    emit(_mips_lw(2, 0x58, 16))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x58, 16))

    labels["clear_state_with_cp"] = len(words)
    emit(_mips_sw(0, 2616, 13))

    labels["clear_state"] = len(words)
    emit(_mips_sw(0, 0x00, 19))
    branch("beq", 0, 0, "next_car")
    emit(_mips_sw(0, 0x04, 19))

    labels["dispatch_ext"] = len(words)
    emit(_mips_addu(4, 17, 0))
    emit(_mips_addu(5, 19, 0))
    emit(_mips_addu(6, 16, 0))
    emit(_mips_jal(V_PU_TICK_EXT))
    emit(_mips_addu(7, 9, 0))

    labels["next_car"] = len(words)
    emit(_mips_addiu(17, 17, 1))
    branch("beq", 0, 0, "car_loop")
    emit(0)

    labels["touge_drift"] = len(words)
    emit(_mips_jal(V_TOUGE_DRIFT_TICK))
    emit(0)

    labels["epilogue"] = len(words)
    emit(_mips_lq(31, 0x40, 29))
    emit(_mips_lq(19, 0x30, 29))
    emit(_mips_lq(18, 0x20, 29))
    emit(_mips_lq(17, 0x10, 29))
    emit(_mips_lq(16, 0x00, 29))
    emit(_mips_jr(31))
    emit(_mips_addiu(29, 29, 80))

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1t":
            words[idx] = _mips_bc1t(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_PU_FRAME_TICK + len(words) * 4 > V_PU_FRAME_END:
        raise ValueError(
            f"PU_Frame_Tick ({len(words) * 4} B) overflows 0x{V_PU_FRAME_END:08x}"
        )
    return words


def _build_pu_tick_ext() -> list[int]:
    """Handle extended custom power-up per-frame ticks (ID 2: Gravity Slam) at V_PU_TICK_EXT."""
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

    # Prologue: save $ra, $s0..$s5 (112 bytes, 16-byte aligned)
    emit(_mips_addiu(29, 29, -112))
    emit(_mips_sq(31, 0x60, 29))
    emit(_mips_sq(21, 0x50, 29))
    emit(_mips_sq(20, 0x40, 29))
    emit(_mips_sq(19, 0x30, 29))
    emit(_mips_sq(18, 0x20, 29))
    emit(_mips_sq(17, 0x10, 29))
    emit(_mips_sq(16, 0x00, 29))

    emit(_mips_addu(16, 4, 0))  # $s0 = car_idx
    emit(_mips_addu(17, 5, 0))  # $s1 = CarPuState*
    emit(_mips_addu(18, 6, 0))  # $s2 = data_base
    emit(_mips_addu(19, 7, 0))  # $s3 = remaining_timer

    emit(_mips_lw(8, 0x00, 17))
    emit(_mips_slti(2, 8, 2))
    branch("bne", 2, 0, "epilogue")
    emit(0)

    emit(_mips_sll(2, 16, 2))
    emit(_mips_addu(2, 28, 2))
    emit(_mips_lw(20, 2608, 2))      # $s4 = car
    branch("beq", 20, 0, "clear_state")
    emit(0)
    emit(_mips_lw(2, 268, 20))
    branch("bne", 2, 0, "clear_state")
    emit(0)
    emit(_mips_lw(21, 236, 20))      # $s5 = CarPhysics*
    branch("beq", 21, 0, "clear_state")
    emit(0)
    emit(_mips_lw(12, 12, 21))       # $12 = RigidBody*
    branch("beq", 12, 0, "clear_state")
    emit(0)

    emit(_mips_addiu(2, 0, 2))
    branch("beq", 8, 2, "do_id2_slam")
    emit(0)
    emit(_mips_addu(4, 17, 0))
    emit(_mips_addu(5, 18, 0))
    emit(_mips_addu(6, 20, 0))       # $a2 = car
    emit(_mips_jal(V_PU_TICK_ID3))
    emit(_mips_addu(7, 12, 0))
    branch("beq", 0, 0, "tick_timer_check")
    emit(0)

    labels["do_id2_slam"] = len(words)
    emit(_mips_lbu(8, 2583, 21))     # CarPhysics+0xA17 is_airborne: 0=touchdown, !=0=airborne
    branch("beq", 8, 0, "touchdown")
    emit(0)

    # Still airborne: push downward and damp pitch/roll wobble
    emit(_mips_lwc1(0, 0x28, 18))    # slam_down_vy
    emit(_mips_swc1(0, 100, 12))
    emit(_mips_lwc1(1, 0x34, 18))    # level_damp
    emit(_mips_lwc1(2, 128, 12))
    emit(_mips_mul_s(2, 2, 1))
    emit(_mips_swc1(2, 128, 12))
    emit(_mips_lwc1(3, 136, 12))
    emit(_mips_mul_s(3, 3, 1))
    emit(_mips_swc1(3, 136, 12))
    labels["tick_timer_check"] = len(words)
    branch("beq", 19, 0, "clear_state_with_cp")
    emit(0)
    emit(_mips_lui(2, 0x3E80))       # 0.25f exhaust visual
    branch("beq", 0, 0, "epilogue")
    emit(_mips_sw(2, 2616, 21))

    labels["touchdown"] = len(words)
    emit(_mips_lw(2, 0x6C, 18))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x6C, 18))      # id2_slam_touchdowns++
    emit(_mips_sw(0, 128, 12))
    emit(_mips_sw(0, 136, 12))

    # Touchdown speed burst if under speed cap
    emit(_mips_lwc1(0, 96, 12))
    emit(_mips_lwc1(1, 104, 12))
    emit(_mips_mul_s(2, 0, 0))
    emit(_mips_mul_s(3, 1, 1))
    emit(_mips_add_s(2, 2, 3))
    emit(_mips_lwc1(3, 0x14, 18))    # max_speed_sq
    emit(_mips_c_le_s(3, 2))
    emit(0)
    branch("bc1t", 0, 0, "td_fx")
    emit(0)
    emit(_mips_lwc1(4, 0x2C, 18))    # touchdown_boost
    emit(_mips_lwc1(2, 192, 12))
    emit(_mips_mul_s(2, 2, 4))
    emit(_mips_add_s(0, 0, 2))
    emit(_mips_swc1(0, 96, 12))
    emit(_mips_lwc1(2, 200, 12))
    emit(_mips_mul_s(2, 2, 4))
    emit(_mips_add_s(1, 1, 2))
    emit(_mips_swc1(1, 104, 12))

    labels["td_fx"] = len(words)
    emit(_mips_lui(2, 0x3F40))
    emit(_mips_sw(2, 2616, 21))      # 0.75f touchdown burst visual
    emit(_mips_sw(0, 0x00, 17))
    emit(_mips_sw(0, 0x04, 17))
    emit(_mips_addu(4, 20, 0))
    emit(_mips_jal(V_ATTACH_CAR_FX_FN))
    emit(_mips_addiu(5, 0, 9))
    emit(_mips_lui(2, 0x3F80))
    emit(_mips_mtc1(2, 12))
    emit(_mips_lui(2, 0x3F40))
    emit(_mips_mtc1(2, 13))
    emit(_mips_addiu(4, 0, 289))
    emit(_mips_jal(V_PLAY_3D_SOUND))
    emit(_mips_addiu(5, 20, 64))
    branch("beq", 0, 0, "epilogue")
    emit(0)

    labels["clear_state_with_cp"] = len(words)
    emit(_mips_sw(0, 2616, 21))

    labels["clear_state"] = len(words)
    emit(_mips_sw(0, 0x00, 17))
    emit(_mips_sw(0, 0x04, 17))

    labels["epilogue"] = len(words)
    emit(_mips_lq(31, 0x60, 29))
    emit(_mips_lq(21, 0x50, 29))
    emit(_mips_lq(20, 0x40, 29))
    emit(_mips_lq(19, 0x30, 29))
    emit(_mips_lq(18, 0x20, 29))
    emit(_mips_lq(17, 0x10, 29))
    emit(_mips_lq(16, 0x00, 29))
    emit(_mips_jr(31))
    emit(_mips_addiu(29, 29, 112))

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1t":
            words[idx] = _mips_bc1t(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_PU_TICK_EXT + len(words) * 4 > V_PU_TICK_EXT_END:
        raise ValueError(
            f"PU_Tick_Ext ({len(words) * 4} B) overflows 0x{V_PU_TICK_EXT_END:08x}"
        )
    return words


def _build_pu_activate_ext() -> list[int]:
    """Activate custom power-ups IDs 3..5: V_PU_ACTIVATE_EXT(Car* $a0, car_idx $a1, custom_id $a2, data_base $a3)."""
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

    # Leaf function: uses only $t0..$t4, $v0/$v1
    emit(_mips_sll(12, 5, 5))
    emit(_mips_addu(12, 7, 12))
    emit(_mips_addiu(12, 12, 0x80))  # $12 = CarPuState*
    emit(_mips_sw(0, 0x00, 12))
    emit(_mips_sw(0, 0x04, 12))
    emit(_mips_sw(0, 0x0C, 12))

    # Clear this car's phase_ghost_mask bit first so overwriting ID 5 drops immunity cleanly
    emit(_mips_lui(8, (V_V03_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(8, 8, V_V03_DATA_BASE & 0xFFFF))
    emit(_mips_addiu(9, 0, 1))
    emit(_mips_sllv(9, 9, 5))
    emit(_mips_lw(10, 0x20, 8))
    emit(_mips_nor(9, 9, 0))
    emit(_mips_and(10, 10, 9))
    emit(_mips_sw(10, 0x20, 8))

    emit(_mips_addiu(2, 0, 3))
    branch("beq", 6, 2, "do_id3")
    emit(_mips_addiu(2, 0, 4))
    branch("beq", 6, 2, "do_id4")
    emit(_mips_addiu(2, 0, 5))
    branch("bne", 6, 2, "done")
    emit(0)

    # ID 5: Phase Ghost (4s solid obstacle + rival car pass-through, zero speed boost)
    emit(_mips_lw(2, 0x1C8, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x1C8, 7))
    emit(_mips_sw(6, 0x00, 12))      # active_id = 5
    emit(_mips_addiu(9, 0, 1))
    emit(_mips_sllv(9, 9, 5))
    emit(_mips_lw(10, 0x20, 8))
    emit(_mips_or(10, 10, 9))
    emit(_mips_sw(10, 0x20, 8))      # phase_ghost_mask |= (1 << car_idx)
    emit(_mips_lw(2, 0x1C4, 7))
    branch("beq", 0, 0, "set_glow")
    emit(_mips_sw(2, 0x04, 12))      # duration_frames

    # ID 4: Turbo Leech (3s close-proximity speed siphon)
    labels["do_id4"] = len(words)
    emit(_mips_lw(2, 0x7C, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x7C, 7))
    emit(_mips_sw(6, 0x00, 12))      # active_id = 4
    emit(_mips_lw(2, 0x1AC, 7))
    branch("beq", 0, 0, "set_glow")
    emit(_mips_sw(2, 0x04, 12))      # duration_frames

    # ID 3: Stunt Overclock (6s jump lift + air spin overclock)
    labels["do_id3"] = len(words)
    emit(_mips_lw(2, 0x70, 7))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x70, 7))
    emit(_mips_sw(6, 0x00, 12))      # active_id = 3
    emit(_mips_lw(2, 0x38, 7))
    emit(_mips_sw(2, 0x04, 12))      # duration_frames

    labels["set_glow"] = len(words)
    emit(_mips_lw(8, 236, 4))
    branch("beq", 8, 0, "done")
    emit(0)
    emit(_mips_lui(2, 0x3E80))       # 0.25f active custom power-up visual
    emit(_mips_sw(2, 2616, 8))

    labels["done"] = len(words)
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        words[idx] = _mips_beq(rs, rt, off) if op_kind == "beq" else _mips_bne(rs, rt, off)

    if V_PU_ACTIVATE_EXT + len(words) * 4 > V_PU_ACTIVATE_EXT_END:
        raise ValueError(
            f"PU_Activate_Ext ({len(words) * 4} B) overflows 0x{V_PU_ACTIVATE_EXT_END:08x}"
        )
    return words


def _build_hud_sync_add() -> list[int]:
    """Push a proxy entry into the Car's NATIVE active power-up list.

    V_HUD_SYNC_ADD(Car* $a0, pu_id $a1, duration_ticks $a2)

    Why this shape
    --------------
    Retail `AddActivePowerUp` (0x001805E0) appends `(pu_id, duration_ticks)` to
    `Car+0x138/+0x13C`, sets `Car+0x120 |= 1 << id` and calls `AttachCarFX`. Retail
    expiry then calls `DetachCarFX` and `HUD_OnActiveExpire` for us. So pushing a proxy
    entry makes the top-right countdown ring/digit appear AND tear itself down with no
    manual cleanup - the v0.3 sticky-FX class of bug cannot occur.

    We write the four fields directly instead of calling AddActivePowerUp: that routine
    expects a full caller frame and returns the duration in $v0, and we do not need its
    SFX/FX side effects (v0.3 already handles those).

    Guards
    ------
    * `Car+0x0C6 == 1` (player car only) - AI cars must never get HUD state.
    * `Car+0x136 < 8` - never overflow the fixed 8-entry array.

    Leaf function: clobbers $t0..$t5, $v0, $v1 only; no stack use.
    """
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

    # --- guard 1: player car only (Car+0x0C6 == 1)
    emit(_mips_lbu(2, CAR_OFF_VEHICLE_TYPE, 4))
    emit(_mips_addiu(3, 0, 1))
    branch("bne", 2, 3, "done")
    emit(0)

    # --- guard 2: free slot available (Car+0x136 < 8)
    emit(_mips_lbu(2, CAR_OFF_ACTIVE_COUNT, 4))
    emit(_mips_slti(8, 2, CAR_MAX_ACTIVE))
    branch("beq", 8, 0, "done")
    emit(0)

    # --- entry base = Car + count*8 ; ids[count] = pu_id ; ticks[count] = duration
    emit(_mips_sll(9, 2, 3))                     # $9 = count * 8
    emit(_mips_addu(9, 9, 4))                    # $9 = Car + count*8
    emit(_mips_sb(5, CAR_OFF_ACTIVE_IDS, 9))
    emit(_mips_sw(6, CAR_OFF_ACTIVE_TICKS, 9))

    # --- Car+0x136 = count + 1
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sb(2, CAR_OFF_ACTIVE_COUNT, 4))

    # --- Car+0x120 |= (1 << pu_id)
    emit(_mips_addiu(3, 0, 1))
    emit(_mips_sllv(3, 3, 5))
    emit(_mips_lw(8, CAR_OFF_ACTIVE_MASK, 4))
    emit(_mips_or(8, 8, 3))
    emit(_mips_sw(8, CAR_OFF_ACTIVE_MASK, 4))

    labels["done"] = len(words)
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        words[idx] = _mips_beq(rs, rt, off) if op_kind == "beq" else _mips_bne(rs, rt, off)

    if V_HUD_SYNC_CAVE + len(words) * 4 > V_HUD_SYNC_CAVE_END:
        raise ValueError(
            f"HUD_Sync_Add ({len(words) * 4} B) overflows 0x{V_HUD_SYNC_CAVE_END:08x}"
        )
    return words


def _build_pu_activate_shim() -> list[int]:
    """Shared trampoline for V_PU_ACTIVATE and V_PU_ACTIVATE_EXT.

    BUG-COMPATIBLE ENTRY: the caller jumps here with the original v0.3 arguments
    (Car* $a0, car_idx $a1, custom_id $a2, data_base $a3). The real routine to call is
    passed in $t9 by the thin per-target prefix, so one shim body serves both.

    Steps:
      1. call the real v0.3 activation (sets CarPuState.active_id + duration_frames,
         plays SFX, applies the immediate physics side effects);
      2. read back CarPuState.active_id / .timer_frames;
      3. push one proxy entry into the Car's native active list so the retail top-right
         HUD countdown appears with the same duration.

    Because the proxy duration comes from the very same timer_frames the custom effect
    uses, both run out together and retail expiry performs DetachCarFX +
    HUD_OnActiveExpire - no manual teardown, no sticky FX.

    Trampoline rather than an in-place edit because the v0.3 caves are full
    (4 B / 24 B free) while the new dead cave has 320 B.
    """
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

    # Prologue: save $ra, $s0..$s2 (64 B frame, 16-byte aligned)
    emit(_mips_addiu(29, 29, -64))
    emit(_mips_sq(31, 0x30, 29))
    emit(_mips_sq(18, 0x20, 29))
    emit(_mips_sq(17, 0x10, 29))
    emit(_mips_sq(16, 0x00, 29))

    emit(_mips_addu(16, 4, 0))     # $s0 = Car*
    emit(_mips_addu(17, 5, 0))     # $s1 = car_idx
    emit(_mips_addu(18, 7, 0))     # $s2 = data_base

    # --- 1. run the real activation ($t9 = target address, set by the prefix)
    emit(_mips_jalr(25))
    emit(0)                        # delay slot

    # --- 2. $t0 = CarPuState* = data_base + car_idx*0x20 + 0x80
    emit(_mips_sll(9, 17, 5))      # $9 = car_idx * 0x20
    emit(_mips_addu(9, 9, 18))     # $9 += data_base
    emit(_mips_addiu(9, 9, CAR_PU_STATE_OFF))  # $9 += 0x80

    # --- 3. skip if the activation did not take (active_id == 0 or no duration)
    emit(_mips_lw(5, 0x00, 9))     # $5 = active_id (1..5)
    branch("beq", 5, 0, "done")
    emit(_mips_lw(6, 0x04, 9))     # $6 = duration_frames
    branch("beq", 6, 0, "done")
    emit(0)

    # --- 4. duration_ticks = duration_frames * 20   (1200 ticks/s / 60 fps)
    emit(_mips_sll(2, 6, 4))       # $2 = frames * 16
    emit(_mips_sll(8, 6, 2))       # $8 = frames * 4
    emit(_mips_addu(6, 2, 8))      # $6 = frames * 20

    # --- 5. HUD_Sync_Add(Car*, pu_id, duration_ticks)
    emit(_mips_addu(4, 16, 0))     # $4 = Car*
    emit(_mips_jal(V_HUD_SYNC_ADD))
    emit(0)                        # delay slot

    labels["done"] = len(words)
    emit(_mips_lq(31, 0x30, 29))
    emit(_mips_lq(18, 0x20, 29))
    emit(_mips_lq(17, 0x10, 29))
    emit(_mips_lq(16, 0x00, 29))
    emit(_mips_jr(31))
    emit(_mips_addiu(29, 29, 64))

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        words[idx] = _mips_beq(rs, rt, off) if op_kind == "beq" else _mips_bne(rs, rt, off)
    return words


def _build_pu_tick_id3() -> list[int]:
    """Dispatch ID 3 (Stunt Overclock) and ID 4 (Turbo Leech): V_PU_TICK_ID3(CarPuState* $a0, data_base $a1, car $a2, rb $a3)."""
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

    # Leaf dispatcher: $4=CarPuState*, $5=data_base, $6=car, $7=rb
    emit(_mips_lw(2, 0x00, 4))       # active_id
    emit(_mips_addiu(3, 0, 4))
    branch("bne", 2, 3, "chk_id5")
    emit(_mips_addiu(3, 0, 5))
    emit(_mips_j(V_PU_TICK_ID4))
    emit(0)
    labels["chk_id5"] = len(words)
    branch("bne", 2, 3, "chk_id3")
    emit(_mips_addiu(3, 0, 3))
    emit(_mips_j(V_PU_TICK_ID5))
    emit(0)
    labels["chk_id3"] = len(words)
    branch("bne", 2, 3, "done")
    emit(_mips_lw(10, 236, 6))       # $10 = cp = car->236

    emit(_mips_lbu(8, 2583, 10))     # air = cp->0xA17
    emit(_mips_lw(9, 0x0C, 4))       # prev_air
    branch("beq", 8, 0, "done")
    emit(_mips_sw(8, 0x0C, 4))       # delay slot: update prev_air

    emit(_mips_lw(2, 0x78, 5))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x78, 5))       # id3_stunt_air_ticks++

    branch("bne", 9, 0, "skip_lift")
    emit(0)
    emit(_mips_lwc1(0, 100, 7))      # rb->vy
    emit(_mips_lwc1(1, 0x1A8, 5))    # min_lift_vy (0.5f)
    emit(_mips_c_le_s(1, 0))
    emit(0)
    branch("bc1f", 0, 0, "skip_lift")
    emit(0)
    emit(_mips_lwc1(2, 0x3C, 5))     # lift_mult (1.25f)
    emit(_mips_mul_s(0, 0, 2))
    emit(_mips_swc1(0, 100, 7))
    emit(_mips_lw(2, 0x74, 5))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x74, 5))       # id3_stunt_lifts++

    labels["skip_lift"] = len(words)
    emit(_mips_lwc1(0, 128, 7))      # wx
    emit(_mips_lwc1(1, 136, 7))      # wz
    emit(_mips_mul_s(2, 0, 0))
    emit(_mips_mul_s(3, 1, 1))
    emit(_mips_add_s(2, 2, 3))
    emit(_mips_lwc1(3, 0x1A4, 5))    # max_omega_sq
    emit(_mips_c_le_s(3, 2))
    emit(0)
    branch("bc1t", 0, 0, "done")
    emit(0)
    emit(_mips_lwc1(3, 0x1A0, 5))    # spin_rate_mult (1.035f)
    emit(_mips_mul_s(0, 0, 3))
    emit(_mips_swc1(0, 128, 7))
    emit(_mips_mul_s(1, 1, 3))
    emit(_mips_swc1(1, 136, 7))

    labels["done"] = len(words)
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1f":
            words[idx] = _mips_bc1f(off)
        elif op_kind == "bc1t":
            words[idx] = _mips_bc1t(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_PU_TICK_ID3 + len(words) * 4 > V_PU_TICK_ID3_END:
        raise ValueError(
            f"PU_Tick_ID3 ({len(words) * 4} B) overflows 0x{V_PU_TICK_ID3_END:08x}"
        )
    return words


def _build_pu_tick_id4() -> tuple[list[int], list[int]]:
    """Handle per-frame Turbo Leech proximity siphon: V_PU_TICK_ID4(CarPuState* $a0, data_base $a1, car $a2, rb $a3)."""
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

    # Rival proximity scan & drain loop ($6 = user car, $7 = user rb, $5 = data_base)
    emit(_mips_lw(8, 2592, 28))      # num_cars
    emit(_mips_slti(2, 8, 9))
    branch("bne", 2, 0, "num_ok")
    emit(_mips_lwc1(0, 64, 7))       # delay: user x
    emit(_mips_addiu(8, 0, 8))
    labels["num_ok"] = len(words)
    emit(_mips_lwc1(1, 72, 7))       # user z
    emit(_mips_lwc1(8, 0x1B0, 5))    # leech_radius_sq
    emit(_mips_lwc1(9, 0x1B4, 5))    # leech_drain_mult
    emit(_mips_addiu(9, 28, 2608))   # &all_cars[0]
    emit(_mips_addiu(15, 0, 0))      # siphoned_any = 0

    labels["loop"] = len(words)
    branch("beq", 8, 0, "after_loop")
    emit(_mips_addiu(8, 8, -1))
    emit(_mips_lw(10, 0, 9))         # rcar
    branch("beq", 10, 0, "loop")
    emit(_mips_addiu(9, 9, 4))
    branch("beq", 10, 6, "loop")     # skip self
    emit(_mips_lw(2, 268, 10))       # finished / dead
    branch("bne", 2, 0, "loop")
    emit(_mips_lw(11, 236, 10))      # rcp
    branch("beq", 11, 0, "loop")
    emit(0)
    emit(_mips_lw(12, 12, 11))       # rrb
    branch("beq", 12, 0, "loop")
    emit(0)

    # dist_sq = (rx - ux)^2 + (rz - uz)^2
    emit(_mips_lwc1(2, 64, 12))
    emit(_mips_sub_s(2, 2, 0))
    emit(_mips_mul_s(2, 2, 2))
    emit(_mips_lwc1(3, 72, 12))
    emit(_mips_sub_s(3, 3, 1))
    emit(_mips_mul_s(3, 3, 3))
    emit(_mips_add_s(2, 2, 3))
    emit(_mips_c_le_s(2, 8))
    emit(0)
    branch("bc1f", 0, 0, "loop")
    emit(_mips_lwc1(4, 96, 12))      # delay: rrb->vx (safe since $12 != 0)
    emit(_mips_mul_s(4, 4, 9))
    emit(_mips_swc1(4, 96, 12))
    emit(_mips_lwc1(5, 104, 12))     # rrb->vz
    emit(_mips_mul_s(5, 5, 9))
    emit(_mips_swc1(5, 104, 12))
    branch("beq", 0, 0, "loop")
    emit(_mips_addiu(15, 0, 1))

    labels["after_loop"] = len(words)
    branch("beq", 15, 0, "done_head")
    emit(0)
    emit(_mips_j(V_PU_TICK_ID4_POST))
    emit(0)
    labels["done_head"] = len(words)
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1f":
            words[idx] = _mips_bc1f(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_PU_TICK_ID4 + len(words) * 4 > V_PU_TICK_ID4_END:
        raise ValueError(
            f"PU_Tick_ID4 ({len(words) * 4} B) overflows 0x{V_PU_TICK_ID4_END:08x}"
        )

    post_words: list[int] = []
    post_labels: dict[str, int] = {}
    post_fixups: list[tuple[int, str, str]] = []

    def pemit(w: int) -> int:
        idx = len(post_words)
        post_words.append(w)
        return idx

    def pbranch(op_kind: str, target: str) -> None:
        idx = pemit(0)
        post_fixups.append((idx, op_kind, target))

    # User siphon telemetry & speed-capped horizontal boost ($5=data_base, $7=user rb)
    pemit(_mips_lw(2, 0x1C0, 5))
    pemit(_mips_addiu(2, 2, 1))
    pemit(_mips_sw(2, 0x1C0, 5))      # id4_leech_siphon_ticks++
    pemit(_mips_lwc1(2, 96, 7))
    pemit(_mips_lwc1(3, 104, 7))
    pemit(_mips_mul_s(4, 2, 2))
    pemit(_mips_mul_s(5, 3, 3))
    pemit(_mips_add_s(4, 4, 5))
    pemit(_mips_lwc1(6, 0x1BC, 5))    # leech_max_spd_sq
    pemit(_mips_c_le_s(6, 4))
    pemit(_mips_lwc1(7, 0x1B8, 5))    # delay: leech_gain_mult
    pbranch("bc1t", "done_post")
    pemit(_mips_mul_s(2, 2, 7))
    pemit(_mips_swc1(2, 96, 7))
    pemit(_mips_mul_s(3, 3, 7))
    pemit(_mips_swc1(3, 104, 7))
    post_labels["done_post"] = len(post_words)
    pemit(_mips_jr(31))
    pemit(0)

    for idx, op_kind, target in post_fixups:
        off = post_labels[target] - (idx + 1)
        if op_kind == "bc1t":
            post_words[idx] = _mips_bc1t(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_PU_TICK_ID4_POST + len(post_words) * 4 > V_PU_TICK_ID4_POST_END:
        raise ValueError(
            f"PU_Tick_ID4_Post ({len(post_words) * 4} B) overflows 0x{V_PU_TICK_ID4_POST_END:08x}"
        )
    return words, post_words


def _build_pu_tick_id5() -> list[int]:
    """Maintain phase_ghost_mask bit & telemetry per tick: V_PU_TICK_ID5(CarPuState* $a0, data_base $a1, car $a2, rb $a3)."""
    words: list[int] = []
    labels: dict[str, int] = {}
    fixups: list[tuple[int, str, int, int]] = []

    def emit(w: int) -> int:
        idx = len(words)
        words.append(w)
        return idx

    def branch_beq(rs: int, rt: int, target: str) -> None:
        idx = emit(0)
        fixups.append((idx, target, rs, rt))

    # Recover car_idx = (($a0 - $a1 - 0x80) >> 5), bit = 1 << car_idx
    emit(_mips_subu(8, 4, 5))
    emit(_mips_addiu(8, 8, -0x80))
    emit(_mips_srl(8, 8, 5))
    emit(_mips_addiu(9, 0, 1))
    emit(_mips_sllv(9, 9, 8))
    emit(_mips_lui(10, (V_V03_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(10, 10, V_V03_DATA_BASE & 0xFFFF))
    emit(_mips_lw(11, 0x20, 10))
    emit(_mips_lw(2, 0x04, 4))       # remaining_timer
    branch_beq(2, 0, "clear_mask")
    emit(0)
    emit(_mips_or(11, 11, 9))
    emit(_mips_sw(11, 0x20, 10))
    emit(_mips_lw(2, 0x1CC, 5))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x1CC, 5))      # id5_ghost_ticks++
    emit(_mips_jr(31))
    emit(0)

    labels["clear_mask"] = len(words)
    emit(_mips_nor(9, 9, 0))
    emit(_mips_and(11, 11, 9))
    emit(_mips_sw(11, 0x20, 10))
    emit(_mips_jr(31))
    emit(0)

    for idx, target, rs, rt in fixups:
        words[idx] = _mips_beq(rs, rt, labels[target] - (idx + 1))

    if V_PU_TICK_ID5 + len(words) * 4 > V_PU_TICK_ID5_END:
        raise ValueError(
            f"PU_Tick_ID5 ({len(words) * 4} B) overflows 0x{V_PU_TICK_ID5_END:08x}"
        )
    return words


def _build_pu_ghost_collide_hook() -> list[int]:
    """Skip QueueCarCollisionPair(bodyA $a0, bodyB $a1) when either car has Phase Ghost active."""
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

    emit(_mips_lui(8, (V_V03_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(8, 8, V_V03_DATA_BASE & 0xFFFF))
    emit(_mips_lw(9, 0x20, 8))       # phase_ghost_mask
    branch("beq", 9, 0, "pass")
    emit(_mips_lw(10, 2592, 28))     # num_cars
    branch("beq", 10, 0, "pass")
    emit(_mips_slti(2, 10, 9))
    branch("bne", 2, 0, "nc_ok")
    emit(_mips_addiu(11, 28, 2608))  # &all_cars[0]
    emit(_mips_addiu(10, 0, 8))
    labels["nc_ok"] = len(words)
    emit(_mips_addiu(12, 0, 1))

    labels["car_loop"] = len(words)
    emit(_mips_and(2, 9, 12))
    branch("beq", 2, 0, "next_car")
    emit(_mips_lw(13, 0, 11))        # all_cars[i]
    branch("beq", 13, 0, "next_car")
    emit(0)
    emit(_mips_lw(14, 0xA8, 13))     # car->physics/collider body*
    branch("beq", 14, 4, "phased")
    emit(0)
    branch("beq", 14, 5, "phased")
    emit(0)

    labels["next_car"] = len(words)
    emit(_mips_sll(12, 12, 1))
    emit(_mips_addiu(10, 10, -1))
    branch("bne", 10, 0, "car_loop")
    emit(_mips_addiu(11, 11, 4))

    labels["pass"] = len(words)
    emit(_mips_j(V_QUEUE_COLLIDE_FN))
    emit(0)

    labels["phased"] = len(words)
    emit(_mips_lui(8, (V_V03_PU_DATA_BASE >> 16) & 0xFFFF))
    emit(_mips_ori(8, 8, V_V03_PU_DATA_BASE & 0xFFFF))
    emit(_mips_lw(2, 0x1D0, 8))
    emit(_mips_addiu(2, 2, 1))
    emit(_mips_sw(2, 0x1D0, 8))
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        words[idx] = _mips_beq(rs, rt, off) if op_kind == "beq" else _mips_bne(rs, rt, off)

    if V_PU_GHOST_COLLIDE_HOOK + len(words) * 4 > V_PU_GHOST_COLLIDE_HOOK_END:
        raise ValueError(
            f"PU_Ghost_Collide_Hook ({len(words) * 4} B) overflows 0x{V_PU_GHOST_COLLIDE_HOOK_END:08x}"
        )
    return words


def _build_touge_drift_tick() -> list[int]:
    """Boost sustained yaw angular momentum slightly on DA4.TRK (Midnight Touge Drift) corners."""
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

    # Track check: track_group == 7 && track_index == 1 && game_state == 4
    emit(_mips_lui(2, 0x0023))
    emit(_mips_lbu(3, -12111, 2))
    emit(_mips_addiu(4, 0, 7))
    branch("bne", 3, 4, "ret")
    emit(_mips_lbu(3, -12110, 2))
    emit(_mips_addiu(4, 0, 1))
    branch("bne", 3, 4, "ret")
    emit(_mips_lbu(3, 2452, 28))
    emit(_mips_addiu(4, 0, 4))
    branch("bne", 3, 4, "ret")
    emit(_mips_lw(8, 2592, 28))      # num_cars
    branch("beq", 8, 0, "ret")
    emit(_mips_slti(2, 8, 9))
    branch("bne", 2, 0, "nc_ok")
    emit(_mips_addiu(9, 28, 2608))   # &all_cars[0]
    emit(_mips_addiu(8, 0, 8))

    labels["nc_ok"] = len(words)
    emit(_mips_lui(4, 0x3E80))       # 0.25f min wy^2 (|wy| >= 0.5 rad/s, real corners only)
    emit(_mips_mtc1(4, 8))
    emit(_mips_lui(4, 0x3FC0))       # 1.50f max wy^2 (|wy| <= 1.22 rad/s, prevents spin-outs)
    emit(_mips_mtc1(4, 9))
    emit(_mips_lui(4, 0x3F80))       # 1.00390625f gentle sustained drift gain
    emit(_mips_ori(4, 4, 0x8000))
    emit(_mips_mtc1(4, 10))

    labels["loop"] = len(words)
    branch("beq", 8, 0, "ret")
    emit(_mips_addiu(8, 8, -1))
    emit(_mips_lw(10, 0, 9))
    branch("beq", 10, 0, "loop")
    emit(_mips_addiu(9, 9, 4))
    emit(_mips_lw(11, 236, 10))      # cp = car->236
    branch("beq", 11, 0, "loop")
    emit(0)
    emit(_mips_lbu(2, 2583, 11))     # grounded check (cp->0xA17 == 0)
    branch("bne", 2, 0, "loop")
    emit(_mips_lw(12, 12, 11))       # rb = cp->12
    branch("beq", 12, 0, "loop")
    emit(0)

    emit(_mips_lwc1(0, 132, 12))     # wy
    emit(_mips_mul_s(2, 0, 0))       # wy^2
    emit(_mips_c_le_s(8, 2))
    emit(0)
    branch("bc1f", 0, 0, "loop")
    emit(0)
    emit(_mips_c_le_s(2, 9))
    emit(0)
    branch("bc1f", 0, 0, "loop")
    emit(0)
    emit(_mips_mul_s(0, 0, 10))
    branch("beq", 0, 0, "loop")
    emit(_mips_swc1(0, 132, 12))

    labels["ret"] = len(words)
    emit(_mips_jr(31))
    emit(0)

    for idx, op_kind, target, rs, rt in fixups:
        off = labels[target] - (idx + 1)
        if op_kind == "beq":
            words[idx] = _mips_beq(rs, rt, off)
        elif op_kind == "bne":
            words[idx] = _mips_bne(rs, rt, off)
        elif op_kind == "bc1f":
            words[idx] = _mips_bc1f(off)
        else:
            raise ValueError(f"Unknown branch op: {op_kind}")

    if V_TOUGE_DRIFT_TICK + len(words) * 4 > V_TOUGE_DRIFT_END:
        raise ValueError(
            f"Touge_Drift_Tick ({len(words) * 4} B) overflows 0x{V_TOUGE_DRIFT_END:08x}"
        )
    return words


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


def apply_gameplay(
    src_elf: str,
    dst_elf: str,
    gameplay_yaml: str,
    solid_obstacles: list[dict] | None = None,
) -> dict:
    """Apply Total Unlock, Nightmare AI, P1 AI, Showcase, Fast Boot & Solid Obstacles to SLES_501.20."""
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
            # Unlock all 16 tracks (including DA4 slot 16) & all 4 cups
            _write_u32(elf, V_TRACK_UNLOCK_FN, 0x03E00008)      # jr $31
            _write_u32(elf, V_TRACK_UNLOCK_FN + 4, 0x24020001)  # addiu $2, $0, 1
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

    # 6. Solid Spiked-Log Collision + Frame Tick Runtime Table
    so_cfg = cfg.get("solid_obstacles") or {}
    pu_cfg = cfg.get("custom_powerups") or {}
    so_enabled = bool(so_cfg.get("enabled", False))
    pu_enabled = bool(pu_cfg.get("enabled", False))
    obs_list = list(solid_obstacles or [])
    if len(obs_list) > 24:
        raise ValueError(f"solid_obstacles ({len(obs_list)}) exceeds 24-entry table cap")
    if so_enabled or pu_enabled:
        _expect_u32(elf, V_UPDATE_ALL_CARS_CALL, 0x0C05EDA0, "UpdateAllCars hook")
        _expect_u32(elf, V_V03_DATA_STUB, 0x27BDFF80, "v0.3 data cave guard stub")
        _write_u32(elf, V_V03_DATA_STUB, 0x03E00008)      # jr $31
        _write_u32(elf, V_V03_DATA_STUB + 4, 0x00000000)  # nop
        base_off = car_stats.vaddr_to_file(V_V03_DATA_BASE)
        if V_V03_DATA_BASE + 0x224 > V_V03_DATA_CAVE_END:
            raise ValueError("v0.3 data table overflows dead cave")
        elf[base_off : base_off + 0x224] = b"\x00" * 0x224
        if so_enabled:
            hit_r = float(so_cfg.get("hit_radius_m", 1.85))
            hit_h = float(so_cfg.get("hit_height_m", 2.20))
            struct.pack_into(
                "<IfffffffIIIIIffI",
                elf,
                base_off,
                len(obs_list),
                hit_r * hit_r,
                hit_h * hit_h,
                float(so_cfg.get("bounce_scale", -0.50)),
                float(so_cfg.get("pop_vy", 4.5)),
                float(so_cfg.get("spin_wy", 3.4)),
                float(so_cfg.get("spin_wx", 1.8)),
                float(so_cfg.get("spin_wz", 2.0)),
                0,  # phase_ghost_mask
                0,  # total_hits
                0,  # p1_hits
                0,  # ai_hits
                0,  # last_hit_car_idx
                0.0,  # last_hit_vx_before
                0.0,  # last_hit_vx_after
                int(so_cfg.get("cooldown_frames", 60)),
            )
            struct.pack_into("<8I", elf, base_off + 0x1E0, *([0xFFFFFFFF] * 8))
            struct.pack_into("<I", elf, base_off + 0x220, int(so_cfg.get("same_obs_grace_frames", 480)))
            for idx_o, ob in enumerate(obs_list):
                tkey = ((int(ob.get("track_group", 0)) & 0xFF) << 8) | (int(ob.get("track_index", 1)) & 0xFF)
                struct.pack_into(
                    "<fffI",
                    elf,
                    base_off + 0x60 + idx_o * 16,
                    float(ob["x"]),
                    float(ob["y"]),
                    float(ob["z"]),
                    tkey,
                )
            applied.append(f"solid_obstacles({len(obs_list)})")

        tick_words = _build_mod_frame_tick(run_pu_tick=pu_enabled)
        for idx_w, word in enumerate(tick_words):
            _write_u32(elf, V_MOD_FRAME_TICK + idx_w * 4, word)
        _write_u32(elf, V_UPDATE_ALL_CARS_CALL, _mips_jal(V_MOD_FRAME_TICK))

    # 7. Position-Weighted Custom Power-Up Pool + Grapple + Slam + Stunt Overclock + Turbo Leech + Phase Ghost
    if pu_enabled:
        _expect_u32(elf, V_FIRE_POWERUP_CALL, 0x0C05FF4C, "FirePowerUp hook")
        _expect_u32(elf, V_PU_TICK_EXT, 0x27BDFF20, "v0.3 power-up tick_ext cave guard")
        _expect_u32(elf, V_PU_ACTIVATE, 0x27BDFF60, "v0.3 power-up activate cave guard")
        _expect_u32(elf, V_PU_ACTIVATE_EXT, 0x27BDFFA0, "v0.3 power-up activate_ext cave guard")
        _expect_u32(elf, V_PU_TICK_ID3, 0x27BDFFD0, "v0.3 power-up tick_id3 cave guard")
        _expect_u32(elf, V_PU_TICK_ID4, 0x27BDFFB0, "v0.3 power-up tick_id4 cave guard")
        _expect_u32(elf, V_PU_TICK_ID4_POST, 0x27BDFFC0, "v0.3 power-up tick_id4_post cave guard")
        _expect_u32(elf, V_PU_TICK_ID5, 0x27BDFFD0, "v0.3 power-up tick_id5 cave guard")
        _expect_u32(elf, V_PU_GHOST_COLLIDE_HOOK, 0x27BDFFF0, "v0.3 ghost collide hook cave guard")
        _expect_u32(elf, V_QUEUE_COLLIDE_CALL_1, 0x0C054B68, "QueueCarCollisionPair call 1")
        _expect_u32(elf, V_QUEUE_COLLIDE_CALL_2, 0x0C054B68, "QueueCarCollisionPair call 2")
        _expect_u32(elf, V_TOUGE_DRIFT_TICK, 0x27BDFFB0, "v0.3 touge drift cave guard")
        _expect_u32(elf, V_V03_PU_DATA_STUB, 0x27BDFF50, "v0.3 power-up data guard stub")
        _expect_u32(elf, V_P1_PU_AUTOFIRE, 0x27BDFF70, "v0.3 power-up cave guard")
        _expect_u32(elf, V_PU_FRAME_TICK, 0x27BDFFA0, "v0.3 power-up tick cave guard")

        _write_u32(elf, V_V03_PU_DATA_STUB, 0x03E00008)      # jr $31
        _write_u32(elf, V_V03_PU_DATA_STUB + 4, 0x00000000)  # nop

        pu_off = car_stats.vaddr_to_file(V_V03_PU_DATA_BASE)
        pu_size = V_V03_PU_DATA_END - V_V03_PU_DATA_BASE
        elf[pu_off : pu_off + pu_size] = b"\x00" * pu_size

        enabled_mask = int(pu_cfg.get("enabled_mask", 0x07))
        ch_trail_pct = float(pu_cfg.get("chance_trailing_pct", 50))
        ch_lead_pct = float(pu_cfg.get("chance_leader_pct", 25))
        ch_trail_128 = max(0, min(128, round(ch_trail_pct * 128.0 / 100.0)))
        ch_lead_128 = max(0, min(128, round(ch_lead_pct * 128.0 / 100.0)))

        sg = pu_cfg.get("slipstream_grapple") or {}
        sg_dur = int(sg.get("duration_frames", 240))
        sg_accel = float(sg.get("pull_accel", 0.42))
        sg_max_spd = float(sg.get("max_pull_speed", 58.0))
        sg_dis = float(sg.get("disengage_dist_m", 7.5))
        sg_max_d = float(sg.get("max_pull_dist_m", 120.0))
        sg_boost = float(sg.get("first_place_boost", 3.5))

        gs = pu_cfg.get("gravity_slam") or {}
        gs_frames = int(gs.get("max_frames", 90))
        gs_vy = float(gs.get("down_vy", -14.0))
        gs_td_boost = float(gs.get("touchdown_boost", 5.5))
        gs_gnd_boost = float(gs.get("ground_boost", 2.8))
        gs_damp = float(gs.get("level_damp", 0.35))

        so_pu = pu_cfg.get("stunt_overclock") or {}
        st_dur = int(so_pu.get("duration_frames", 360))
        st_lift = float(so_pu.get("lift_mult", 1.25))
        st_spin = float(so_pu.get("spin_rate_mult", 1.035))
        st_omega = float(so_pu.get("max_omega", 7.5))
        st_min_vy = float(so_pu.get("min_lift_vy", 0.5))

        struct.pack_into(
            "<IIIIfffffIffffIf",
            elf,
            pu_off,
            enabled_mask,
            ch_trail_128,
            ch_lead_128,
            sg_dur,
            sg_accel,
            sg_max_spd * sg_max_spd,
            sg_dis * sg_dis,
            sg_max_d * sg_max_d,
            sg_boost,
            gs_frames,
            gs_vy,
            gs_td_boost,
            gs_gnd_boost,
            gs_damp,
            st_dur,
            st_lift,
        )
        struct.pack_into("<fff", elf, pu_off + 0x1A0, st_spin, st_omega * st_omega, st_min_vy)
        tl = pu_cfg.get("turbo_leech") or {}
        tl_dur = int(tl.get("duration_frames", 180))
        tl_rad = float(tl.get("radius_m", 18.0))
        tl_drain = float(tl.get("drain_mult", 0.992))
        tl_gain = float(tl.get("gain_mult", 1.008))
        tl_max_spd = float(tl.get("max_speed", 60.0))
        struct.pack_into(
            "<Iffff",
            elf,
            pu_off + 0x1AC,
            tl_dur,
            tl_rad * tl_rad,
            tl_drain,
            tl_gain,
            tl_max_spd * tl_max_spd,
        )
        pg = pu_cfg.get("phase_ghost") or {}
        pg_dur = int(pg.get("duration_frames", 240))
        struct.pack_into("<I", elf, pu_off + 0x1C4, pg_dur)
        t_lead, t_trail = _build_pu_weight_tables(enabled_mask)
        elf[pu_off + 0x180 : pu_off + 0x190] = t_lead
        elf[pu_off + 0x190 : pu_off + 0x1A0] = t_trail

        if ap_cfg.get("enabled", False):
            _expect_u32(elf, V_P1_POWERUP_TICK_CALL, 0x0C05FFF0, "P1 CarPowerUpTick hook")
            autofire_words = _build_p1_pu_autofire()
            for idx_w, word in enumerate(autofire_words):
                _write_u32(elf, V_P1_PU_AUTOFIRE + idx_w * 4, word)
            _write_u32(elf, V_P1_POWERUP_TICK_CALL, _mips_jal(V_P1_PU_AUTOFIRE))

        activate_words = _build_pu_activate()
        for idx_w, word in enumerate(activate_words):
            _write_u32(elf, V_PU_ACTIVATE + idx_w * 4, word)

        activate_ext_words = _build_pu_activate_ext()
        for idx_w, word in enumerate(activate_ext_words):
            _write_u32(elf, V_PU_ACTIVATE_EXT + idx_w * 4, word)

        # --- v0.4 Ticket B: native HUD countdown sync -----------------------------
        # Lay the cave out explicitly so every sub-function address is known up front:
        #   base + 0x00 : HUD_Sync_Add        (leaf, pushes a proxy native entry)
        #   base + 0x54 : shared activate shim (calls $t9, then HUD_Sync_Add)
        #   base + 0xCC : prefix for V_PU_ACTIVATE      (lui/ori $t9 ; j shim)
        #   base + 0xD4 : prefix for V_PU_ACTIVATE_EXT  (lui/ori $t9 ; j shim)
        _expect_u32(elf, V_HUD_SYNC_CAVE, V_HUD_SYNC_GUARD, "v0.4 HUD sync cave guard")

        hud_add_words = _build_hud_sync_add()
        hud_shim_words = _build_pu_activate_shim()

        hud_add_va = V_HUD_SYNC_CAVE
        shim_va = hud_add_va + len(hud_add_words) * 4
        prefix_a_va = shim_va + len(hud_shim_words) * 4
        prefix_size = 16                         # lui, ori, j, nop
        prefix_e_va = prefix_a_va + prefix_size
        hud_end_va = prefix_e_va + prefix_size
        if hud_end_va > V_HUD_SYNC_CAVE_END:
            raise ValueError(
                f"v0.4 HUD sync cave ({hud_end_va - V_HUD_SYNC_CAVE} B) overflows "
                f"0x{V_HUD_SYNC_CAVE_END:08X}"
            )

        def _hud_prefix(target_fn: int) -> list[int]:
            """lui/ori $t9, <real routine> ; j shim ; nop  -- enters the shared shim."""
            hi = (target_fn >> 16) & 0xFFFF
            lo = target_fn & 0xFFFF
            return [
                _mips_lui(25, hi),
                _mips_ori(25, 25, lo),
                (0x02 << 26) | ((shim_va >> 2) & 0x03FFFFFF),  # j shim
                0x00000000,                                     # nop (delay)
            ]

        for idx_w, word in enumerate(hud_add_words):
            _write_u32(elf, hud_add_va + idx_w * 4, word)
        for idx_w, word in enumerate(hud_shim_words):
            _write_u32(elf, shim_va + idx_w * 4, word)
        for idx_w, word in enumerate(_hud_prefix(V_PU_ACTIVATE)):
            _write_u32(elf, prefix_a_va + idx_w * 4, word)
        for idx_w, word in enumerate(_hud_prefix(V_PU_ACTIVATE_EXT)):
            _write_u32(elf, prefix_e_va + idx_w * 4, word)

        # The two `jal PU_Activate*` live inside our own PU_Fire_Hook cave, so the hook
        # builder must target the trampolines instead. Rebuild it with those addresses.
        fire_words = _build_pu_fire_hook(prefix_a_va, prefix_e_va)
        for idx_w, word in enumerate(fire_words):
            _write_u32(elf, V_PU_FIRE_HOOK + idx_w * 4, word)
        _write_u32(elf, V_FIRE_POWERUP_CALL, _mips_jal(V_PU_FIRE_HOOK))

        pu_tick_words = _build_pu_frame_tick()
        for idx_w, word in enumerate(pu_tick_words):
            _write_u32(elf, V_PU_FRAME_TICK + idx_w * 4, word)

        pu_ext_words = _build_pu_tick_ext()
        for idx_w, word in enumerate(pu_ext_words):
            _write_u32(elf, V_PU_TICK_EXT + idx_w * 4, word)

        pu_id3_words = _build_pu_tick_id3()
        for idx_w, word in enumerate(pu_id3_words):
            _write_u32(elf, V_PU_TICK_ID3 + idx_w * 4, word)

        pu_id4_head, pu_id4_post = _build_pu_tick_id4()
        for idx_w, word in enumerate(pu_id4_head):
            _write_u32(elf, V_PU_TICK_ID4 + idx_w * 4, word)
        for idx_w, word in enumerate(pu_id4_post):
            _write_u32(elf, V_PU_TICK_ID4_POST + idx_w * 4, word)

        pu_id5_words = _build_pu_tick_id5()
        for idx_w, word in enumerate(pu_id5_words):
            _write_u32(elf, V_PU_TICK_ID5 + idx_w * 4, word)

        ghost_hook_words = _build_pu_ghost_collide_hook()
        for idx_w, word in enumerate(ghost_hook_words):
            _write_u32(elf, V_PU_GHOST_COLLIDE_HOOK + idx_w * 4, word)
        _write_u32(elf, V_QUEUE_COLLIDE_CALL_1, _mips_jal(V_PU_GHOST_COLLIDE_HOOK))
        _write_u32(elf, V_QUEUE_COLLIDE_CALL_2, _mips_jal(V_PU_GHOST_COLLIDE_HOOK))

        touge_words = _build_touge_drift_tick()
        for idx_w, word in enumerate(touge_words):
            _write_u32(elf, V_TOUGE_DRIFT_TICK + idx_w * 4, word)

        applied.append(f"custom_powerups(mask=0x{enabled_mask:02x})")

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

