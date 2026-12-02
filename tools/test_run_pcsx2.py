"""Automated PCSX2 launch, live EE RAM verifier, full-race telemetry monitor, and native F8 GPU capture."""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

import numpy as np
import yaml
from PIL import Image, ImageFile

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_TOOLS_DIR)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import live_mem  # noqa: E402
import step  # noqa: E402
import winfocus  # noqa: E402

EXE = r"C:\Program Files\PCSX2\pcsx2-qt.exe"
EMULOG = r"C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt"
SNAPS_DIR = r"C:\Users\renoa\OneDrive\Dokumen\PCSX2\snaps"
DEFAULT_IMAGE = os.path.join(_ROOT_DIR, "dist", "rumble_mod_test.bin")
OUT_SHOTS = os.path.join(_ROOT_DIR, "dist", "test_shots")
OUT_RACE_SHOTS = os.path.join(_ROOT_DIR, "dist", "race_shots")

VADDR_THE_BANGER = 0x001EB3F8
VADDR_VORTEX = 0x001EB5D8
VADDR_ARCH_PHYS = 0x001EFF50
VADDR_ARCH_UI = 0x001F0830
VADDR_CHAMP_AI = 0x001F0770
VADDR_CAR_UNLOCK = 0x001A616C
VADDR_TRK_UNLOCK = 0x001A6170
VADDR_SR_NOMERCY = 0x001896F8
VADDR_P1_AUTODRIVE_HOOK = 0x00175608
VADDR_MOD_FRAME_HOOK = 0x001662BC
VADDR_V03_DATA = 0x00110AF0
VADDR_P1_PU_HOOK = 0x0017B884
VADDR_FIRE_PU_HOOK = 0x001802DC
VADDR_PU_DATA = 0x0010D580
VADDR_PU_TELEM = 0x0010D5C0
VADDR_LANG_SELECT = 0x00168520
VADDR_LANG_WAIT = 0x001686D4
VADDR_INTRO_FMV_BRANCH = 0x001654D0
VADDR_STATE100_CALL = 0x001847FC
# v0.4 Ticket B: native HUD countdown sync (see docs/HANDOFF_TECHNICAL.md 5.D.6)
VADDR_HUD_SYNC_CAVE = 0x001109A0

# Live runtime globals / FE / slot addresses ($gp = 0x001f60f0)
VADDR_GP_SLOTS = 0x001F6A10       # 2336($gp): [count, pad, car_id, class, ..., flags(+7)], stride 8
VADDR_GAME_STATE = 0x001F6A84     # 2452($gp): 11=FE, 4=Racing, 13=Post-Finish
VADDR_P1_CAR_PTR = 0x001F6B40     # 2640($gp): live Player 1 Car object pointer
VADDR_FE_CTX_PTR = 0x001F719C     # 4268($gp): pointer to FE context (i16 +0 = current state)
VADDR_IS_DEMO = 0x0022CF22        # -12510($1) off 0x00230000
VADDR_TRACK_GROUP = 0x0022D0B1    # -12111($1)
VADDR_TRACK_INDEX = 0x0022D0B2    # -12110($1)
VADDR_SHOWCASE_FLAG = 0x00167F58  # One-shot flag written by State 100 trampoline

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_F8 = 0x77
PW_RENDERFULLCONTENT = 2

DA2_LBA_START = 296757
DA2_LBA_END = 298485
GLBLDATA_LBA_START = 282543
GLBLDATA_LBA_END = 282543 + 14064

FATAL_PATTERNS = ("TLB Miss", "Unhandled", "Panic", "Crash", "Startup Error")

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def _ensure_alive(proc: subprocess.Popen) -> None:
    rc = proc.poll()
    if rc is not None:
        raise RuntimeError(f"PCSX2 exited unexpectedly with code {rc}")


def _find_ee_base(live: live_mem.Live) -> int:
    needle = b"The Banger\x00"
    for reg_base, reg_size in live.regions(min_size=live_mem.EE_SIZE):
        off = 0
        while off < reg_size:
            n = min(0x400000, reg_size - off)
            buf = live.read_host(reg_base + off, n)
            if buf:
                pos = 0
                while True:
                    idx = buf.find(needle, pos)
                    if idx < 0:
                        break
                    host_hit = reg_base + off + idx
                    cand_base = host_hit - VADDR_THE_BANGER
                    if live.read_host(cand_base + VADDR_VORTEX, 7) == b"Vortex\x00":
                        return cand_base
                    pos = idx + 1
            off += max(1, n - len(needle))
    raise RuntimeError("Could not locate SLES_501.20 car table in live 32 MB EE RAM")


def verify_live_ee_ram(pid: int) -> dict:
    """Read live 32 MB EE RAM from PCSX2 and assert v0.2 patches are active."""
    live = live_mem.Live(pid)
    try:
        ee_base = _find_ee_base(live)
        phys_raw = live.read_host(ee_base + VADDR_ARCH_PHYS, 14 * 56)
        ui_raw = live.read_host(ee_base + VADDR_ARCH_UI, 14 * 12)

        def get_phys(aid: int) -> tuple[float, ...]:
            return struct.unpack_from("<14f", phys_raw, aid * 56)

        def get_ui(aid: int) -> tuple[float, ...]:
            return struct.unpack_from("<3f", ui_raw, aid * 12)

        a3_p, a3_u = get_phys(3), get_ui(3)
        a6_p, a6_u = get_phys(6), get_ui(6)
        a11_p, a11_u = get_phys(11), get_ui(11)

        assert abs(a3_p[2] - 0.388) < 1e-4, f"arch[3] accel_mult={a3_p[2]}"
        assert abs(a3_p[6] - 0.072) < 1e-4, f"arch[3] air_pitch={a3_p[6]}"
        assert abs(a3_p[7] - 0.215) < 1e-4, f"arch[3] air_roll={a3_p[7]}"
        assert all(abs(x - y) < 1e-4 for x, y in zip(a3_u, (0.82, 0.84, 0.93)))

        assert abs(a6_p[0] - 0.041) < 1e-4, f"arch[6] drag={a6_p[0]}"
        assert abs(a6_p[8] - 3280.0) < 1e-2, f"arch[6] mass_lbs={a6_p[8]}"
        assert all(abs(x - y) < 1e-4 for x, y in zip(a6_u, (0.72, 0.72, 0.78)))

        assert abs(a11_p[6] - 0.164) < 1e-3, f"arch[11] air_pitch={a11_p[6]}"
        assert all(abs(x - y) < 1e-4 for x, y in zip(a11_u, (0.80, 0.90, 0.86)))

        w_car_ul = struct.unpack("<I", live.read_host(ee_base + VADDR_CAR_UNLOCK, 4))[0]
        w_trk_ul = struct.unpack("<I", live.read_host(ee_base + VADDR_TRK_UNLOCK + 0x04, 4))[0]
        w_sr_nm = struct.unpack("<I", live.read_host(ee_base + VADDR_SR_NOMERCY, 4))[0]
        w_p1_hook = struct.unpack("<I", live.read_host(ee_base + VADDR_P1_AUTODRIVE_HOOK, 4))[0]
        w_frame_hook = struct.unpack("<I", live.read_host(ee_base + VADDR_MOD_FRAME_HOOK, 4))[0]
        v03_obs_count = struct.unpack("<I", live.read_host(ee_base + VADDR_V03_DATA, 4))[0]
        w_p1_pu_hook = struct.unpack("<I", live.read_host(ee_base + VADDR_P1_PU_HOOK, 4))[0]
        w_fire_pu_hook = struct.unpack("<I", live.read_host(ee_base + VADDR_FIRE_PU_HOOK, 4))[0]
        v03_pu_mask = struct.unpack("<I", live.read_host(ee_base + VADDR_PU_DATA, 4))[0]
        w_lang_sel = struct.unpack("<I", live.read_host(ee_base + VADDR_LANG_SELECT, 4))[0]
        w_lang = struct.unpack("<I", live.read_host(ee_base + VADDR_LANG_WAIT, 4))[0]
        w_intro = struct.unpack("<I", live.read_host(ee_base + VADDR_INTRO_FMV_BRANCH, 4))[0]
        w_s100 = struct.unpack("<I", live.read_host(ee_base + VADDR_STATE100_CALL, 4))[0]
        champ_nm = struct.unpack("<13f", live.read_host(ee_base + VADDR_CHAMP_AI + 2 * 52, 52))

        assert w_car_ul == 0x24020001, f"car unlock word=0x{w_car_ul:08x}"
        assert w_trk_ul == 0x24020001, f"track unlock word=0x{w_trk_ul:08x}"
        assert w_sr_nm == 0x3C023F97, f"SR NoMercy lui=0x{w_sr_nm:08x}"
        assert w_p1_hook == 0x0C059F80, f"P1 autodrive hook=0x{w_p1_hook:08x}"
        assert w_frame_hook == 0x0C04413C, f"Mod_Frame_Tick hook=0x{w_frame_hook:08x}"
        assert v03_obs_count == 16, f"Expected 16 solid obstacles (8 DA2 + 8 DA4), got {v03_obs_count}"
        assert w_p1_pu_hook == 0x0C0435D8, f"P1 PU autofire hook=0x{w_p1_pu_hook:08x}"
        assert w_fire_pu_hook == 0x0C0435E4, f"FirePowerUp hook=0x{w_fire_pu_hook:08x}"
        assert v03_pu_mask >= 1, f"Expected custom_powerups mask >= 1, got 0x{v03_pu_mask:02x}"
        assert abs(champ_nm[0] - 1.06) < 1e-3 and abs(champ_nm[-1] - 1.22) < 1e-3

        showcase_live = (
            w_lang_sel == 0x00000000
            and w_lang == 0x00000000
            and w_s100 == 0x0C059F34
        )

        return {
            "ee_base_int": ee_base,
            "ee_base": hex(ee_base),
            "arch3_accel": round(a3_p[2], 4),
            "arch3_air": (round(a3_p[6], 4), round(a3_p[7], 4)),
            "arch3_ui": [round(x, 2) for x in a3_u],
            "arch6_drag": round(a6_p[0], 4),
            "arch6_mass": round(a6_p[8], 1),
            "arch6_ui": [round(x, 2) for x in a6_u],
            "arch11_air_pitch": round(a11_p[6], 4),
            "arch11_ui": [round(x, 2) for x in a11_u],
            "total_unlock_live": True,
            "nightmare_ai_champ": (round(champ_nm[0], 2), round(champ_nm[-1], 2)),
            "p1_autopilot_live": True,
            "showcase_live": showcase_live,
            "fast_boot_live": (w_intro == 0x10000004),
            "solid_obstacles_live": v03_obs_count,
            "custom_pu_mask_live": hex(v03_pu_mask),
            "lang_select_word": hex(w_lang_sel),
            "lang_word": hex(w_lang),
            "state100_word": hex(w_s100),
        }
    finally:
        live_mem.k32.CloseHandle(live.h)


def _read_race_telemetry(live: live_mem.Live, ee_base: int) -> dict:
    game_state = live.read_host(ee_base + VADDR_GAME_STATE, 1)[0]
    is_demo = live.read_host(ee_base + VADDR_IS_DEMO, 1)[0]
    track_group = live.read_host(ee_base + VADDR_TRACK_GROUP, 1)[0]
    track_index = live.read_host(ee_base + VADDR_TRACK_INDEX, 1)[0]
    showcase_flag = live.read_host(ee_base + VADDR_SHOWCASE_FLAG, 1)[0]
    slots_raw = live.read_host(ee_base + VADDR_GP_SLOTS, 64)
    fe_ptr = struct.unpack("<I", live.read_host(ee_base + VADDR_FE_CTX_PTR, 4))[0]
    fe_state = None
    if 0x00100000 <= fe_ptr < 0x01FE0000:
        fe_state = struct.unpack("<h", live.read_host(ee_base + fe_ptr, 2))[0]

    p1_car_ptr = struct.unpack("<I", live.read_host(ee_base + VADDR_P1_CAR_PTR, 4))[0]
    p1_rank = None
    p1_lap = None
    p1_finish_t = 0
    if 0x00100000 <= p1_car_ptr < 0x01FE0000:
        car_slice = live.read_host(ee_base + p1_car_ptr + 240, 32)
        p1_rank = struct.unpack_from("<b", car_slice, 0)[0] + 1
        p1_lap = struct.unpack_from("<h", car_slice, 2)[0] + 1
        p1_finish_t = struct.unpack_from("<I", car_slice, 28)[0]

    obs_raw = live.read_host(ee_base + VADDR_V03_DATA + 0x24, 24)
    obs_hits, obs_p1_hits, obs_ai_hits, obs_last_car, obs_vx_before, obs_vx_after = struct.unpack(
        "<IIIIff", obs_raw
    )
    pu_raw = live.read_host(ee_base + VADDR_PU_TELEM, 64)
    (
        pu_retail,
        pu_custom,
        pu_p1,
        pu_ai,
        pu_grapple_fires,
        pu_grapple_ticks,
        pu_grapple_disengages,
        pu_grapple_first,
        pu_slam_fires,
        pu_slam_air,
        pu_slam_ground,
        pu_slam_touchdowns,
        pu_stunt_fires,
        pu_stunt_lifts,
        pu_stunt_air_ticks,
        pu_leech_fires,
    ) = struct.unpack("<16I", pu_raw)
    pu_ext_raw = live.read_host(ee_base + VADDR_PU_DATA + 0x1C0, 20)
    (
        pu_leech_ticks,
        _ghost_dur,
        pu_ghost_fires,
        pu_ghost_ticks,
        pu_ghost_car_phases,
    ) = struct.unpack("<5I", pu_ext_raw)

    return {
        "game_state": game_state,
        "fe_state": fe_state,
        "showcase": showcase_flag,
        "is_demo": is_demo,
        "track": (track_group, track_index),
        "p1_car": (slots_raw[2], slots_raw[3]),
        "slot1_car": (slots_raw[10], slots_raw[11]),
        "slot2_car": (slots_raw[18], slots_raw[19]),
        "num_cars": slots_raw[0],
        "p1_lap": p1_lap,
        "p1_rank": p1_rank,
        "p1_finish_t": p1_finish_t,
        "obs_hits": obs_hits,
        "obs_p1_hits": obs_p1_hits,
        "obs_ai_hits": obs_ai_hits,
        "obs_last_car": obs_last_car,
        "obs_vx_before": round(obs_vx_before, 2),
        "obs_vx_after": round(obs_vx_after, 2),
        "pu_retail": pu_retail,
        "pu_custom": pu_custom,
        "pu_p1": pu_p1,
        "pu_ai": pu_ai,
        "pu_grapple_fires": pu_grapple_fires,
        "pu_grapple_ticks": pu_grapple_ticks,
        "pu_grapple_disengages": pu_grapple_disengages,
        "pu_grapple_first": pu_grapple_first,
        "pu_slam_fires": pu_slam_fires,
        "pu_slam_air": pu_slam_air,
        "pu_slam_ground": pu_slam_ground,
        "pu_slam_touchdowns": pu_slam_touchdowns,
        "pu_stunt_fires": pu_stunt_fires,
        "pu_stunt_lifts": pu_stunt_lifts,
        "pu_stunt_air_ticks": pu_stunt_air_ticks,
        "pu_leech_fires": pu_leech_fires,
        "pu_leech_ticks": pu_leech_ticks,
        "pu_ghost_fires": pu_ghost_fires,
        "pu_ghost_ticks": pu_ghost_ticks,
        "pu_ghost_car_phases": pu_ghost_car_phases,
    }


def _find_pcsx2_windows(pid: int) -> list[int]:
    """Return top-level + child HWNDs belonging to `pid`, main Rumble display first.

    Robustness notes (v0.4 Ticket B): PCSX2 may be minimised or lose focus between the
    race milestones, and a minimised window reports zero size. Filtering on
    `IsWindowVisible` plus a size gate made F8 capture fail with
    "no PCSX2 window found" on ~half the milestones. So: collect every top-level window
    of the pid, restore minimised ones first, and rank by title then area - never
    discard a window purely because it is currently hidden/small.
    """
    SW_RESTORE = 9

    tops: list[tuple[int, str, int, int, bool, bool]] = []

    def enum_top(hwnd, _):
        w_pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(w_pid))
        if w_pid.value != pid:
            return True
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        if not buf.value:
            return True          # skip message-only / unnamed helper windows
        visible = bool(user32.IsWindowVisible(hwnd))
        iconic = bool(user32.IsIconic(hwnd))
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        tops.append((hwnd, buf.value, r.right - r.left, r.bottom - r.top, visible, iconic))
        return True

    user32.EnumWindows(WNDENUMPROC(enum_top), 0)

    # Un-minimise anything that is iconic so GetWindowRect/PrintWindow work again.
    restored: set[int] = set()
    for hwnd, _, _, _, _, iconic in tops:
        if iconic:
            user32.ShowWindow(hwnd, SW_RESTORE)
            restored.add(hwnd)
    if restored:
        time.sleep(0.35)

    # Re-query rects after restore, then rank: title match first, then visible, then area.
    ranked: list[tuple[int, str, int, int, bool]] = []
    for hwnd, title, _, _, _, _ in tops:
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        ranked.append((hwnd, title, r.right - r.left, r.bottom - r.top,
                       bool(user32.IsWindowVisible(hwnd))))
    ranked.sort(key=lambda it: (0 if "Rumble" in it[1] else 1,
                                0 if it[4] else 1,
                                -(it[2] * it[3])))

    hwnds: list[int] = []
    for top_hwnd, _, _, _, _ in ranked:
        hwnds.append(top_hwnd)
        children: list[int] = []

        def enum_child(ch, _):
            children.append(ch)
            return True

        user32.EnumChildWindows(top_hwnd, WNDENUMPROC(enum_child), 0)
        hwnds.extend(children)
    return hwnds


def _wakeup_window(hwnd: int) -> None:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w = max(1, min(64, r.right - r.left))
    h = max(1, min(64, r.bottom - r.top))
    hdc_win = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    gdi32.SelectObject(hdc_mem, hbmp)
    user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_win)


PNG_IEND_TRAILER = b"\x00\x00\x00\x00IEND\xaeB`\x82"


def _validate_stable_png(path: str) -> tuple[tuple[int, int], float, float] | None:
    """Wait up to 10s for PCSX2/OneDrive to finish writing a complete IEND-terminated PNG."""
    for _ in range(40):
        try:
            if os.path.exists(path) and os.path.getsize(path) > 1024:
                with open(path, "rb") as f:
                    f.seek(-12, os.SEEK_END)
                    tail = f.read(12)
                if tail == PNG_IEND_TRAILER:
                    old_flag = ImageFile.LOAD_TRUNCATED_IMAGES
                    ImageFile.LOAD_TRUNCATED_IMAGES = False
                    try:
                        with Image.open(path) as im:
                            im.load()
                            arr = np.asarray(im.convert("RGB"))
                            return im.size, round(float(arr.mean()), 2), round(float(arr.std()), 2)
                    finally:
                        ImageFile.LOAD_TRUNCATED_IMAGES = old_flag
        except Exception:
            pass
        time.sleep(0.25)
    return None


def capture_f8_snap(pid: int, out_png: str) -> dict:
    """Trigger PCSX2 native F8 GPU framebuffer capture and validate the output PNG."""
    os.makedirs(SNAPS_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)

    hwnds = _find_pcsx2_windows(pid)
    if not hwnds:
        return {"ok": False, "error": "no PCSX2 window found"}

    _wakeup_window(hwnds[0])

    for attempt in range(3):
        target_hwnd = hwnds[min(attempt, len(hwnds) - 1)]
        before = set(os.listdir(SNAPS_DIR))
        user32.PostMessageW(target_hwnd, WM_KEYDOWN, VK_F8, 0x00420001)
        time.sleep(0.08)
        user32.PostMessageW(target_hwnd, WM_KEYUP, VK_F8, 0xC0420001)

        deadline = time.time() + (2.5 if attempt < 2 else 8.0)
        cand_path = None
        while time.time() < deadline:
            new_files = sorted(f for f in (set(os.listdir(SNAPS_DIR)) - before) if f.lower().endswith(".png"))
            if new_files:
                cand_path = os.path.join(SNAPS_DIR, new_files[-1])
                break
            time.sleep(0.2)

        if cand_path:
            metrics = _validate_stable_png(cand_path)
            if metrics is not None:
                size, mean_luma, std_luma = metrics
                shutil.copy2(cand_path, out_png)
                return {
                    "ok": True,
                    "path": out_png,
                    "src_snap": os.path.basename(cand_path),
                    "size": size,
                    "mean_luma": mean_luma,
                    "std_luma": std_luma,
                    "non_black": mean_luma > 1.0,
                }
    return {"ok": False, "error": "F8 snap timed out or failed validation"}


def capture_window_print(hwnd: int, out_png: str) -> dict:
    """Capture window using PrintWindow(PW_RENDERFULLCONTENT) and check non-black pixels."""
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w = max(1, r.right - r.left)
    h = max(1, r.bottom - r.top)

    hdc_win = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    gdi32.SelectObject(hdc_mem, hbmp)
    ok = bool(user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT))

    bi = step.BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(step.BITMAPINFOHEADER)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    bi.biCompression = 0
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bi), 0)

    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_win)

    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    step.write_png(out_png, w, h, bytes(buf))
    arr = np.asarray(Image.open(out_png).convert("RGB"))
    return {
        "ok": ok,
        "path": out_png,
        "size": (w, h),
        "mean_luma": round(float(arr.mean()), 2),
        "non_black": bool(arr.max() > 0),
    }


def parse_emulog(log_path: str) -> dict:
    if not os.path.exists(log_path):
        return {"exists": False}
    text = open(log_path, "r", encoding="utf-8", errors="replace").read()
    lines = text.splitlines()

    serial_m = re.search(r"Serial:\s*(\S+)", text)
    crc_m = re.search(r"Game CRC\s*=\s*0x?([0-9A-Fa-f]+)", text)
    executing = any("SLES_501.20;1" in ln and "is executing" in ln for ln in lines)
    pal_mode = any("Mode Changed to PAL" in ln for ln in lines)
    cd_sectors = [int(m.group(1)) for m in re.finditer(r"CDRead: Reading Sector (\d+)", text)]
    glbldata_reads = [s for s in cd_sectors if GLBLDATA_LBA_START <= s < GLBLDATA_LBA_END]
    da2_reads = [s for s in cd_sectors if DA2_LBA_START <= s <= DA2_LBA_END]
    fatals = [
        ln.strip()
        for ln in lines
        if any(pat.lower() in ln.lower() for pat in FATAL_PATTERNS)
        and "Registering" not in ln
    ]
    return {
        "exists": True,
        "serial": serial_m.group(1) if serial_m else None,
        "crc": crc_m.group(1) if crc_m else None,
        "elf_executing": executing,
        "pal_mode": pal_mode,
        "cd_reads": len(cd_sectors),
        "glbldata_reads": len(glbldata_reads),
        "da2_reads": len(da2_reads),
        "fatals": fatals,
    }


def run_test(
    image_path: str = DEFAULT_IMAGE,
    close_after: bool = False,
    full_race: bool = False,
    timeout_s: float = 300.0,
    require_pu: str | None = None,
) -> dict:
    if not os.path.exists(EXE):
        raise FileNotFoundError(f"PCSX2 not found: {EXE}")
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Disc image not found: {image_path}")

    print("[1/4] Resetting existing PCSX2 instance (if any)...")
    subprocess.run(["taskkill", "/f", "/im", "pcsx2-qt.exe"], capture_output=True)
    time.sleep(2.0)

    print(f"[2/4] Launching PCSX2 (-batch -fastboot): {image_path}")
    proc = subprocess.Popen([EXE, "-batch", "-fastboot", image_path])

    try:
        print("[3/4] Waiting for ELF boot & verifying live 32 MB EE RAM...")
        ram_info = None
        deadline = time.time() + 45.0
        last_err = None
        while time.time() < deadline:
            _ensure_alive(proc)
            try:
                ram_info = verify_live_ee_ram(proc.pid)
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.0)
        if ram_info is None:
            raise RuntimeError(f"Live EE RAM verification failed: {last_err}")

        race_shots: dict[str, dict] = {}
        telemetry_log: list[dict] = []

        expected_track = (0, 1)
        gp_yaml = os.path.join(_ROOT_DIR, "mods", "gameplay.yaml")
        if os.path.exists(gp_yaml):
            with open(gp_yaml, encoding="utf-8") as fy:
                sc_cfg = (yaml.safe_load(fy) or {}).get("auto_race_showcase") or {}
            expected_track = (int(sc_cfg.get("track_group", 0)), int(sc_cfg.get("track_index", 1)))

        if full_race:
            print(f"[4/4] Monitoring full 3-lap auto-race (timeout={timeout_s:.0f}s)...")
            ee_base = ram_info["ee_base_int"]
            live = live_mem.Live(proc.pid)
            t_boot = time.time()
            saw_showcase = False
            saw_race_load = False
            race_start_t = None
            race_start_elapsed_s = None
            finish_start_t = None
            last_log_t = -10.0
            captured_milestones: set[str] = set()
            results_captured = False
            impact_p1_captured = False
            last_tel: dict | None = None

            try:
                while time.time() - t_boot < timeout_s:
                    _ensure_alive(proc)
                    now = time.time()
                    elapsed = now - t_boot
                    tel = _read_race_telemetry(live, ee_base)
                    last_tel = tel
                    gs = tel["game_state"]
                    fs = tel["fe_state"]

                    if tel["showcase"] == 1 and not saw_showcase:
                        saw_showcase = True
                        print(
                            f"  t={elapsed:5.1f}s SHOWCASE TRIGGERED: fe_state={fs} "
                            f"track={tel['track']} p1={tel['p1_car']} "
                            f"rivals=({tel['slot1_car'][0]}, {tel['slot2_car'][0]})"
                        )

                    # In RunFE game_state==4 while in menus; leaving RunFE sets game_state==11 before RunRace
                    if saw_showcase and (gs in (2, 11) or fs == 1974) and not saw_race_load:
                        saw_race_load = True
                        print(f"  t={elapsed:5.1f}s LOADING RACE TRACK (gs={gs}, fe={fs})...")

                    # In RunRace the FE context pointer is cleared (fe_state None) while gs==4
                    if saw_race_load and gs == 4 and fs is None and race_start_t is None:
                        race_start_t = now
                        race_start_elapsed_s = round(elapsed, 2)
                        assert tel["is_demo"] == 0, f"Unexpected Attract Demo (is_demo={tel['is_demo']})"
                        assert tel["track"] == expected_track, f"Unexpected track {tel['track']} != {expected_track}"
                        if tel["p1_car"] != (2, 0):
                            print(f"  [WARN] slot0 now {tel['p1_car']} (grid may be re-sorted)")
                        print(
                            f"  t={elapsed:5.1f}s RACE STARTED: track={tel['track']} "
                            f"p1={tel['p1_car']} rivals=({tel['slot1_car'][0]}, {tel['slot2_car'][0]}) "
                            f"cars={tel['num_cars']} is_demo={tel['is_demo']}"
                        )
                        if ram_info["fast_boot_live"]:
                            assert race_start_elapsed_s <= 20.0, (
                                f"Fast boot exceeded 20.0s threshold ({race_start_elapsed_s}s)"
                            )

                    if now - last_log_t >= 5.0:
                        last_log_t = now
                        telemetry_log.append({"t": round(elapsed, 1), **tel})
                        print(
                            f"  t={elapsed:5.1f}s gs={gs} fe={fs} sc={tel['showcase']} "
                            f"track={tel['track']} lap={tel['p1_lap']} rank={tel['p1_rank']} "
                            f"fin={tel['p1_finish_t']} hits={tel['obs_hits']}({tel['obs_p1_hits']}/{tel['obs_ai_hits']}) "
                            f"pu=ret:{tel['pu_retail']}/cus:{tel['pu_custom']}(p1={tel['pu_p1']},ai={tel['pu_ai']},grp={tel['pu_grapple_fires']},slm={tel['pu_slam_fires']},stu={tel['pu_stunt_fires']},lch={tel['pu_leech_fires']},ghs={tel['pu_ghost_fires']})"
                        )

                    if race_start_t is not None:
                        race_t = now - race_start_t
                        lap = tel["p1_lap"] or 0
                        fin = tel["p1_finish_t"]

                        if "01_grid_start" not in captured_milestones and gs == 4 and race_t >= 4.0:
                            captured_milestones.add("01_grid_start")
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "01_grid_start.png")
                            )
                            race_shots["01_grid_start"] = shot
                            print(f"  [SHOT] 01_grid_start @ race_t={race_t:.1f}s -> {shot}")

                        if "02_lap1_action" not in captured_milestones and gs == 4 and race_t >= 20.0:
                            captured_milestones.add("02_lap1_action")
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "02_lap1_action.png")
                            )
                            race_shots["02_lap1_action"] = shot
                            print(f"  [SHOT] 02_lap1_action @ race_t={race_t:.1f}s -> {shot}")

                        if (
                            gs == 4
                            and fin == 0
                            and (
                                (tel["obs_p1_hits"] > 0 and not impact_p1_captured)
                                or (
                                    "02b_obstacle_impact" not in captured_milestones
                                    and tel["obs_hits"] > 0
                                    and race_t >= 10.0
                                )
                            )
                        ):
                            captured_milestones.add("02b_obstacle_impact")
                            if tel["obs_p1_hits"] > 0:
                                impact_p1_captured = True
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "02b_obstacle_impact.png")
                            )
                            race_shots["02b_obstacle_impact"] = shot
                            print(
                                f"  [SHOT] 02b_obstacle_impact hits={tel['obs_hits']} "
                                f"p1={tel['obs_p1_hits']} vx={tel['obs_vx_before']}->{tel['obs_vx_after']} -> {shot}"
                            )

                        if (
                            "02c_powerup_action" not in captured_milestones
                            and gs == 4
                            and fin == 0
                            and (tel["pu_p1"] > 0 or tel["pu_grapple_ticks"] > 0)
                        ):
                            captured_milestones.add("02c_powerup_action")
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "02c_powerup_action.png")
                            )
                            race_shots["02c_powerup_action"] = shot
                            print(
                                f"  [SHOT] 02c_powerup_action pu=ret:{tel['pu_retail']}/cus:{tel['pu_custom']} "
                                f"(p1={tel['pu_p1']}, ai={tel['pu_ai']}, ticks={tel['pu_grapple_ticks']}) -> {shot}"
                            )

                        if "03_lap2_action" not in captured_milestones and gs == 4 and fin == 0 and (
                            lap == 2 or race_t >= 70.0
                        ):
                            captured_milestones.add("03_lap2_action")
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "03_lap2_action.png")
                            )
                            race_shots["03_lap2_action"] = shot
                            print(f"  [SHOT] 03_lap2_action (lap={lap}) @ race_t={race_t:.1f}s -> {shot}")

                        if "04_lap3_final" not in captured_milestones and gs == 4 and fin == 0 and (
                            lap == 3 or race_t >= 120.0
                        ):
                            captured_milestones.add("04_lap3_final")
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "04_lap3_final.png")
                            )
                            race_shots["04_lap3_final"] = shot
                            print(f"  [SHOT] 04_lap3_final (lap={lap}) @ race_t={race_t:.1f}s -> {shot}")

                        # Detect finish (p1_finish_t > 0, gs == 13, or post-race Results fs == 1500)
                        if "05_race_finish" not in captured_milestones and (
                            fin > 0 or gs == 13 or (race_t >= 30.0 and fs == 1500)
                        ):
                            captured_milestones.add("05_race_finish")
                            finish_start_t = now
                            time.sleep(1.5)
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "05_race_finish.png")
                            )
                            race_shots["05_race_finish"] = shot
                            print(f"  [SHOT] 05_race_finish (gs={gs}, fs={fs}, fin={fin}, lap={lap}) -> {shot}")

                        if fs == 1500 and not results_captured:
                            results_captured = True
                            if finish_start_t is None:
                                finish_start_t = now
                            time.sleep(1.5)
                            shot = capture_f8_snap(
                                proc.pid, os.path.join(OUT_RACE_SHOTS, "06_results_screen.png")
                            )
                            race_shots["06_results_screen"] = shot
                            print(f"  [SHOT] 06_results_screen -> {shot}")
                            time.sleep(2.0)
                            break

                        if finish_start_t is not None and (now - finish_start_t) >= 15.0:
                            time.sleep(2.0)
                            break

                    time.sleep(1.0)
            finally:
                live_mem.k32.CloseHandle(live.h)

            if race_start_t is None:
                raise RuntimeError("Timed out waiting for game_state == 4 (race start)")
            if "05_race_finish" not in captured_milestones:
                raise RuntimeError("Race did not reach finish state (game_state=13 or fe_state=1500)")
            assert last_tel is not None
            if last_tel["track"] in ((0, 1), (7, 1)):
                assert last_tel["obs_hits"] > 0, (
                    f"Expected obs_hits > 0 during 3-lap race, got {last_tel}"
                )
            assert last_tel["pu_p1"] > 0 and last_tel["pu_ai"] > 0, (
                f"Expected both P1 and AI custom power-up activations > 0, got {last_tel}"
            )
            if require_pu is None:
                assert last_tel["pu_retail"] > 0, (
                    f"Expected retail power-ups > 0 during 3-lap race, got {last_tel}"
                )
                assert last_tel["pu_custom"] > 0, (
                    f"Expected custom power-ups > 0 during 3-lap race, got {last_tel}"
                )
            else:
                pu_field = {
                    "grapple": "pu_grapple_fires",
                    "slam": "pu_slam_fires",
                    "stunt": "pu_stunt_fires",
                    "leech": "pu_leech_fires",
                    "ghost": "pu_ghost_fires",
                }.get(require_pu)
                assert pu_field and last_tel.get(pu_field, 0) > 0, (
                    f"Expected {require_pu} activations ({pu_field}) > 0 during 3-lap race, got {last_tel}"
                )

            frame_info = race_shots.get("01_grid_start") or next(iter(race_shots.values()), None)
        else:
            time.sleep(2.0)
            frame_info = capture_f8_snap(proc.pid, os.path.join(OUT_SHOTS, "live_frame.png"))
            print("[4/4] Inspecting emulog.txt...")

        _ensure_alive(proc)
        log_info = parse_emulog(EMULOG)
        assert log_info.get("serial") == "SLES-50120", f"Unexpected serial: {log_info}"
        assert log_info.get("elf_executing"), "SLES_501.20 not executing in emulog"
        assert not log_info.get("fatals"), f"Fatal errors in emulog: {log_info['fatals']}"
        if full_race:
            assert log_info["da2_reads"] > 0, "Relocated DA2.TRK sectors (296757+) were never read!"
            assert log_info["glbldata_reads"] > 0, "GLBLDATA.PS2 sectors were never read!"

        print("\n=== PCSX2 LIVE MONITOR SUMMARY ===")
        print(f"PID           : {proc.pid} (alive={proc.poll() is None})")
        print(f"Serial / CRC  : {log_info['serial']} / 0x{log_info['crc']} | PAL={log_info['pal_mode']}")
        print(
            f"ELF executing : {log_info['elf_executing']} | CDReads={log_info['cd_reads']} "
            f"(GLBLDATA={log_info['glbldata_reads']}, DA2_reloc={log_info['da2_reads']})"
        )
        print(f"Fatal errors  : {len(log_info['fatals'])}")
        print(f"EE RAM Base   : {ram_info['ee_base']} | Showcase={ram_info['showcase_live']} | FastBoot={ram_info['fast_boot_live']}")
        if full_race:
            print(
                f"Boot -> Race  : {race_start_elapsed_s}s | SolidObs={ram_info['solid_obstacles_live']} "
                f"hits={last_tel['obs_hits']} (p1={last_tel['obs_p1_hits']}, ai={last_tel['obs_ai_hits']}) "
                f"last_car={last_tel['obs_last_car']} vx={last_tel['obs_vx_before']}->{last_tel['obs_vx_after']}"
            )
            print(
                f"PowerUps      : mask={ram_info['custom_pu_mask_live']} retail={last_tel['pu_retail']} "
                f"custom={last_tel['pu_custom']} (p1={last_tel['pu_p1']}, ai={last_tel['pu_ai']}) "
                f"grapple=(fires={last_tel['pu_grapple_fires']}, ticks={last_tel['pu_grapple_ticks']}, "
                f"disengages={last_tel['pu_grapple_disengages']}, first={last_tel['pu_grapple_first']}) "
                f"slam=(fires={last_tel['pu_slam_fires']}, air={last_tel['pu_slam_air']}, "
                f"ground={last_tel['pu_slam_ground']}, td={last_tel['pu_slam_touchdowns']}) "
                f"stunt=(fires={last_tel['pu_stunt_fires']}, lifts={last_tel['pu_stunt_lifts']}, "
                f"air_ticks={last_tel['pu_stunt_air_ticks']}) "
                f"leech=(fires={last_tel['pu_leech_fires']}, siphon_ticks={last_tel['pu_leech_ticks']}) "
                f"ghost=(fires={last_tel['pu_ghost_fires']}, ticks={last_tel['pu_ghost_ticks']}, "
                f"car_phases={last_tel['pu_ghost_car_phases']})"
            )
        print(f"  arch[3] (The Banger) : accel={ram_info['arch3_accel']} air={ram_info['arch3_air']} ui={ram_info['arch3_ui']}")
        print(f"  arch[6] (Road Trip)  : drag={ram_info['arch6_drag']} mass={ram_info['arch6_mass']} ui={ram_info['arch6_ui']}")
        print(f"  arch[11] (Vortex)    : air_pitch={ram_info['arch11_air_pitch']} ui={ram_info['arch11_ui']}")
        print(
            f"  v0.2 Live Patches    : unlock={ram_info['total_unlock_live']} "
            f"nightmare_ai={ram_info['nightmare_ai_champ']} p1_ai={ram_info['p1_autopilot_live']}"
        )
        if full_race:
            os.makedirs(OUT_RACE_SHOTS, exist_ok=True)
            summary_path = os.path.join(OUT_RACE_SHOTS, "race_summary.json")
            with open(summary_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "log": log_info,
                        "ram": ram_info,
                        "race_start_elapsed_s": race_start_elapsed_s,
                        "shots": race_shots,
                        "telemetry": telemetry_log,
                    },
                    f,
                    indent=2,
                )
            print(f"Race shots    : {len(race_shots)} -> {OUT_RACE_SHOTS}")
        elif frame_info:
            print(f"Window frame  : {frame_info}")

        return {
            "pid": proc.pid,
            "log": log_info,
            "ram": ram_info,
            "race_start_elapsed_s": race_start_elapsed_s if full_race else None,
            "frame": frame_info,
            "race_shots": race_shots,
        }
    finally:
        if close_after:
            subprocess.run(["taskkill", "/f", "/im", "pcsx2-qt.exe"], capture_output=True)
            print("PCSX2 closed (--close).")
        elif proc.poll() is None:
            print("PCSX2 left open for live playtest.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run and monitor Rumble Racing Mod in PCSX2")
    ap.add_argument("--image", "--cue", dest="image", default=DEFAULT_IMAGE)
    ap.add_argument("--close", action="store_true", help="Close PCSX2 after verification")
    ap.add_argument("--full-race", action="store_true", help="Monitor full 3-lap auto-race to completion")
    ap.add_argument("--timeout", type=float, default=300.0, help="Timeout in seconds for --full-race")
    ap.add_argument(
        "--require-pu",
        choices=["grapple", "slam", "stunt", "leech", "ghost"],
        default=None,
        help="Require a specific custom power-up to fire > 0 times during --full-race",
    )
    args = ap.parse_args(argv)
    run_test(
        image_path=args.image,
        close_after=args.close,
        full_race=args.full_race,
        timeout_s=args.timeout,
        require_pu=args.require_pu,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
