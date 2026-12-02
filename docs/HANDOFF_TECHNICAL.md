# Technical Handoff & Architecture Reference (`v0.3.0` -> `v0.4.0`)

Deep engineering reference for continuing **Rumble Racing PS2 (`SLES-50120` PAL)** mod development, preserving the automated background PCSX2 testing workflow, and implementing **v0.4** (HUD countdown timer + per-power-up visuals).

---

## 1. End-to-End Build Pipeline (`tools/build.py --verify`)

```text
01_master/Rumble Racing (Europe) (En,Fr,De).bin   (Read-only PAL master, 296,757 sectors)
  ├─ iso_tool.py ──▶ Extract SLES_501.20, GLBLDATA.PS2, DA2.TRK, DA4.TRK -> extracted/build_tmp/
  ├─ car_stats.py ──▶ Patch car/archetype physics & UI stats (mods/cars/balance.yaml)
  ├─ gameplay_patch.py ──▶ Assemble MIPS R5900 code caves & YAML constants (mods/gameplay.yaml)
  ├─ glbldata.py + ps2_tex.py ──▶ Repack livery PNGs into TXF #10000/#10027/#10066 (PSMT8 + PSMCT16 + 4 mips)
  ├─ track_remix.py ──▶ Rebuild DA2.TRK (Gauntlet Chaos) & DA4.TRK (Midnight Touge) with SHOC Rdat/SDAT
  └─ iso_edit.py ──▶ Repack/relocate modified files into dist/rumble_mod_test.bin (+ .cue, .rrmpatch, manifest)
```

- **Strict ELF Invariant:** `SLES_501.20` is always `998,120` bytes (`file_offset = 0x100 + (vaddr - 0x00100000)`), `$gp = 0x001F60F0`.
- **Verification Gate (`--verify`):**
  - Verifies extracted `SLES_501.20` size, re-parses all modified `.TRK` (`fourcc.py` chunk round-trip on every non-`FILL` chunk), checks `GLBLDATA.PS2` `SWVR` `0x6000` alignment + `Ctos` seek table, validates `dist/rumble_mod.rrmpatch` (`create_rrmpatch` -> re-apply onto `01_master/` matches `.bin` SHA-256).

---

## 2. Engineering Methodology (Why This Project Stays Reliable)

1. **Read-Only Disassembly First:** Before hooking anything, disassemble `02_derived/raw/SLES_501.20` using Python + Capstone (`CS_MODE_MIPS64 | CS_MODE_LITTLE_ENDIAN` instruction-by-instruction so R5900 MMI/COP2 opcodes like `lq`/`sq`/`por` don't abort linear decode; `0x00100000`-based VA).
2. **Dead-Cave Hygiene & Guard Assertions:**
   - Every code cave uses a known unreachable/debug routine in `SLES_501.20` (`0x0010xxxx..0x001201xx`).
   - Before writing a cave, check incoming JALs/function-pointer tables across the whole ELF to confirm zero callers.
   - Inside `gameplay_patch.py`, lock the first instruction with `_expect_u32(elf, vaddr, expected_word, label)` so accidental double-patching or wrong offsets fail loudly, and assert `end_vaddr <= CAVE_END`.
3. **Pure-Python MIPS Emitter Pattern:** Write relocatable helpers using `_mips_*` emitters + `labels` + `fixups` dictionaries (see `_build_pu_activate()` and `_build_mod_frame_tick()` in `tools/gameplay_patch.py`), **and watch R5900 branch delay slots + saved registers (`$s0..$s7`, `$ra`) carefully**. Keep helper callees as leaf functions using `$t0..$t7`, `$v0..$v1`, `$f0..$f19` whenever possible.
4. **Live Telemetry Block per Feature:** Every injected feature reserves a clean counter block in EE RAM (`V_V03_DATA_BASE + 0x24..`, `V_V03_PU_DATA_BASE + 0x40..`) so `test_run_pcsx2.py` can prove exact code paths executed without guessing from visuals alone.

---

## 3. Background PCSX2 Auto-Testing Architecture (`tools/test_run_pcsx2.py`)

This is one of the highest-leverage assets of this project: **100% unattended, non-interactive integration testing against real PCSX2 (`pcsx2-qt.exe`) without needing a human to press controller buttons or navigate menus.**

### How Every Stage Works Without Human Input

1. **Headless Emulator Launch (`-batch -fastboot`):**
   - `test_run_pcsx2.py` kills stale `pcsx2-qt.exe`, then launches `pcsx2-qt.exe -batch -fastboot <bin>`.
   - ELF patches (`mods/gameplay.yaml`) skip the PAL language selector (`0x00168520`, `0x001686D4`), skip opening FMVs (`0x001654D0`), and auto-launch Single Race into the configured `auto_race_showcase` track/cars (`V_STATE100_CALL` @ `0x001847FC` -> `V_SHOWCASE_CAVE` @ `0x00167CD0`).
2. **External Zero-Freeze EE RAM Verification (`tools/live_mem.py`):**
   - PCSX2 holds the PS2's 32 MB EE RAM inside a contiguous readable Windows host memory region (`32 MB` `MEM_COMMIT`).
   - `_find_ee_base()` scans PCSX2 process memory via `VirtualQueryEx` + `ReadProcessMemory` for a unique retail anchor (`b"The Banger\x00"` at `0x001EB3F8` or nearby) and derives `host_ptr = ee_base + ee_vaddr`.
   - `verify_live_ee_ram()` immediately asserts that all binary patches landed in live RAM: car names/stats, unlock functions, AI scaling, `P1_AUTODRIVE_HOOK`, `MOD_FRAME_HOOK`, `P1_PU_HOOK`, `FIRE_PU_HOOK`, and `SHOWCASE` activation.
3. **Built-in P1 AI Autopilot & Auto-Fire (`V_P1_AUTODRIVE_FN`, `V_P1_PU_AUTOFIRE`):**
   - Player 1 is driven by the game engine's own AI pathing (`V_P1_INPUT_HOOK` @ `0x00175608` -> `0x00167E00`) and automatically fires picked-up power-ups (including custom IDs `1..5`) so the full 3-lap race plays itself cleanly with zero virtual gamepad flakiness.
4. **Real-Time 3-Lap Telemetry Loop (`--full-race`):**
   - Polls `game_state` (`0x001F6A84`), `fe_state`, `track` (`0x0022D0B1`/`B2`), `P1` car pointer (`0x001F6B40`), lap/rank/finish time, solid-obstacle hits (`0x00110B14`), and all 5 custom power-up fire/tick counters (`0x0010D5C0..0x0010D754`) every ~0.2–5s.
   - Asserts `0` fatal patterns in `emulog.txt` (`TLB Miss`, `Unhandled`, `Panic`, `Crash`).
   - **Targeted Power-Up Stress Testing:** `--require-pu {grapple,slam,stunt,leech,ghost}` (alongside temporarily pinning `enabled_mask` in `mods/gameplay.yaml` if needed) lets you prove a single custom power-up fires cleanly instead of waiting on 1-in-5 RNG!
5. **Foreground GS/GPU `F8` Screenshot Pipeline (`tools/winfocus.py`):**
   - `winfocus.force_foreground(hwnd)` uses Windows `AttachThreadInput` to grab focus reliably at race milestones (`01_grid_start.png` .. `05_results.png`), copies PCSX2's native `snaps/` F8 GPU dump (falling back to `PrintWindow` if needed), and verifies mean luma > 0 (`non_black`) so broken GS draws are caught immediately.

### Recommended Fast Test Commands
```powershell
# Full offline build + FourCC/TXF/ISO/patch round-trip verification
python tools/build.py --verify

# Full 3-lap background PCSX2 verification + telemetry JSON + GPU screenshots (auto-closes PCSX2)
python tools/test_run_pcsx2.py --full-race --timeout 400 --close

# Focused single-powerup smoke test (combine with temporary single-bit enabled_mask if testing 1 power-up fast)
python tools/test_run_pcsx2.py --full-race --timeout 260 --require-pu grapple --close

# Quick Windows 1-click launcher dry-run check
powershell -ExecutionPolicy Bypass -File play_mod.ps1 -DryRun
```

---

## 4. Complete v0.3 ELF Memory & Cave Map (`SLES_501.20`)

### Active Hooks & Code Caves (`tools/gameplay_patch.py`)
| Feature | Hook Address(es) | Cave Range (`VA`) | Budget | Notes |
| :--- | :--- | :--- | ---: | :--- |
| Unlock Cars/Tracks | `0x001A616C`, `0x001A6170` | *(inline)* | — | Unlocks 36 cars + 15 tracks |
| Nightmare AI | `0x001896B8..0x001896FC`, `0x001F0770` | *(inline / table)* | — | Single Race + Championship tables |
| Fast Boot & Showcase | `0x00168520`, `0x001686D4`, `0x001654D0`, `0x001847FC` | `0x00167CD0..0x00167F58` | 648 B | Auto-race launch + P1 AI helpers (`0x00167DB0/DD0/E00`) + `0x00167F58` flag |
| `V03_Data` (Solid Obstacles) | *(data cave, guard `0x00110AE0`)* | `0x00110AF0..0x00110D70` | 640 B | `+0x00` cfg, `+0x24` telemetry (`obs_hits`..`cooldown`), `+0x60` 16 obstacles, `+0x1E0` timers |
| `Mod_Frame_Tick` | `0x001662BC` (`UpdateAllCars`) | `0x001104F0..0x001107D8` | 744 B | Calls `UpdateAllCars` + solid-obstacle AABB/bounce + optional `V_PU_FRAME_TICK` |
| `V03_PU_Data` | *(data cave, guard `0x0010D578`)* | `0x0010D580..0x0010D760` | 480 B | `+0x00` cfg, `+0x40..0x7C` telemetry, `+0x80` 8x`CarPuState` (`32 B`), `+0x180/+0x190` weight tables, `+0x1A0..0x1D0` ext cfg & Ghost telemetry |
| `P1_PU_Autofire` | `0x0017B884` | `0x0010D760..0x0010D790` | 48 B | Triggers held slot for P1 AI autopilot |
| `PU_Fire_Hook` | `0x001802DC` (`FirePowerUp`) | `0x0010D790..0x0010D9A0` | 528 B | Position-weighted roll: retail vs custom IDs `1..5`; calls `PU_Activate` & `PU_Activate_Ext` |
| `PU_Activate` / `Ext` | *(called by `PU_Fire_Hook`)* | `0x0010D3D0..0x0010D578`, `0x0010E0A0..0x0010E18C` | 424 / 236 B | Sets `CarPuState` active ID `1..5` + timer + `AttachCarFX` |
| `PU_Frame_Tick` / `Ext` | *(called by `Mod_Frame_Tick`)* | `0x0011FB10..0x0011FD08`, `0x0010CF30..0x0010D0F0` | 504 / 448 B | Per-frame custom active loops: ID 1 Grapple, ID 2 Slam, dispatches ID 3/4/5 |
| `PU_Tick_Id3` (Stunt Overclock) | *(called by `PU_Tick_Ext`)* | `0x00117C98..0x00117D78` | 224 B | Airborne lift + spin rate boost (`duration_frames=360`) |
| `PU_Tick_Id4` (Turbo Leech) | *(called by `PU_Tick_Ext`)* | `0x00110D70..0x00110E40`, `0x00110E40..0x00110EEC` | 208 + 172 B | `18 m` drain/gain boost (`duration_frames=180`) |
| `PU_Tick_Id5` & `Ghost_Collide` | `0x0014AF98`, `0x0016D674` | `0x00120088..0x00120114`, `0x0010AD70..0x0010AE38` | 140 + 200 B | Phase Ghost collision skip mask (`V_V03_DATA_BASE+0x20`) |
| `Touge_Drift_Tick` | *(called by `PU_Frame_Tick`)* | `0x0010E190..0x0010E26C` | 220 B | `DA4` (`track=(7,1)`) sideways drift assist + boost |

### Verified Unused Dead Caves Ready for v0.4
Confirmed `0` callers/pointer-refs in clean `SLES_501.20` and untouched by `gameplay_patch.py`:
- `0x001109A0..0x00110AE0` (**320 B**) — right before `V_V03_DATA_STUB`!
- `0x0010A238..0x0010A2E0` (**168 B**)
- `0x0010C198..0x0010C220` (**136 B**)
- `0x0010851C..0x001085A0` (**132 B**)
- `0x00104190..0x00104210` (**128 B**)
- `0x0010EE24..0x0010EEA0` (**124 B**)
- `0x0010BB90..0x0010BC00` (**112 B**)
- `0x0010EF44..0x0010EFB0` (**108 B**) & `0x0010FCF4..0x0010FD60` (**108 B**)
- `0x0010F648..0x0010F6B0` (**104 B**) & `0x00105E74..0x00105EC8` (**84 B**)

### Key Engine Struct Offsets & Globals (`$gp = 0x001F60F0`)
- **Globals:**
  - `0x001F6A84` (`2452($gp)`): `game_state` (`11`=FE, `4`=Racing, `13`=Post-Finish).
  - `0x001F6B20` (`2592($gp)`): `num_cars` (`1..8`); `0x001F6B30` (`2608($gp)`): `Car* cars[8]`; `0x001F6B40` (`2624/$a50($gp)`): `P1 Car*`.
  - `0x0022D0B1` / `0x0022D0B2`: `track_group`, `track_index` (`DA2=(1,1)`, `DA4=(7,1)`).
- **`Car` struct (`$s0..$s5`):**
  - `+0x0C6` (`u8`): vehicle type (`1`=player/normal car, `7`=bot/special? — check `0x00180040`, `0x0018130C`).
  - `+0x0EC` (`CarPhysics*`): pointer to physics/visual body struct.
  - `+0x0F0` (`s8`): current race rank (`0`-indexed).
  - `+0x0F2` (`s16`): current lap (`0`-indexed).
  - `+0x10C` (`u32`): finish timestamp (non-zero once finished).
  - `+0x158` (`Player*`): `+(0)` is `player_idx` (`u8`), `+0x74`/`+0x78` are slot HUD timers.
- **`CarPhysics` (`*(Car + 0xEC)`):**
  - `+0x00C`: root body/model ptr, `+0x014`: submodel/wheels, `+0x01C`: visual render flags, `+0x9F4`: active FX bitflags, `+0xA17` (`u8`): `is_airborne`, `+0xA34`: FX particle/glow ptr.

---

## 5. Reverse-Engineered HUD Timer & Visual FX Findings (Foundation for v0.4)

These addresses and structs were directly disassembled from `02_derived/raw/SLES_501.20` at handoff time:

### A. Native Active Power-Up Array & Retail Table
- **`Car` Power-Up Fields:**
  - `Car+0x120` (`u32`): Active power-up bitmask (`1 << pu_id`).
  - `Car+0x124` (`i32`), `Car+0x128` (`i32`): Held Slot 0 / Slot 1 idle expiry ticks (`36000` = `30s`, `12000` = `10s`).
  - `Car+0x12C` (`i32`), `Car+0x130` (`i32`): Slot activation/queue lock timer.
  - `Car+0x134` (`s8`), `Car+0x135` (`s8`): Held Slot 0 / Slot 1 `pu_id` (`-1` = empty).
  - `Car+0x136` (`u8`): Active power-up count (`0..3+`).
  - `Car+0x138[i * 8]` (`s8` at `+0x138 + i*8`): Active entry `i` `pu_id`.
  - `Car+0x13C[i * 8]` (`i32` at `+0x13C + i*8`): Active entry `i` countdown in **engine ticks (`1200 ticks = 1 second`)**.
- **Retail `PowerUp Table` @ `0x001F0264` (`-0x5E8C($gp)`, 12 entries x 12 B `<III`):**
  - Columns: `(slot_hold_ticks, packed_bytes(b0,b1,b2,b3), active_duration_ticks)`.
  - Durations are multiples of `1200` (`0x4B0`): e.g. `pu[1]=9600` (`8s`!), `pu[3]=12000` (`10s`), `pu[6]=7200` (`6s`), `pu[10]=3600` (`3s`).
- **Active Tick & Expiry (`0x001803D4..0x001805D4`):**
  - Loops `i = 0 .. Car+0x136 - 1`, decrements `Car+0x13C[i*8] -= dt_ticks`.
  - On `<= 0`: `memmove`s active array down (`jal 0x001206C0`), decrements `Car+0x136`, clears `Car+0x120 &= ~(1 << id)`, calls **`DetachCarFX(Car* $a0, 1 << id $a1)` @ `0x00146950`**, and for `Car+0x0C6 == 1` notifies **`HUD_OnActiveExpire(player_idx, id)` @ `0x001D6580`**.
- **Native Activation (`AddActivePowerUp` @ `0x001805E0..0x00180A4C`, entry `0x001809D8`):**
  - Sets `Car+0x120 |= (1 << id)`, appends `(id, duration_ticks)` to `Car+0x138 / 0x13C`, increments `Car+0x136`, plays 3D SFX (`0x001AD060`), calls **`AttachCarFX(Car* $a0, id $a1)` @ `0x00146440`**.

### B. Top-Right HUD Power-Up Ring, Orb Icon & Countdown Digit Renderer
The top-right HUD widget (12 rotating silver/blue beads + center icon + white countdown digit `8`) lives in `0x001D5A30..0x001D9300`:
- **HUD Manager Widget:** `*(-0x29D0($gp)) + player_idx * 0xEA0 + 0x640` (per-slot entries around `+0xBB0..+0xC3C` relative to widget or player base).
- **Engine -> HUD Event Entrypoints (`$a0 = player_idx = *(u8*)(Car+0x158)`):**
  - `0x001D6740(player_idx, pu_id)` — **On Pickup:** reads `0x001EE828` (`-0x78C8($gp)`) + `pu_id * 128`, checks `mode = u8[+0]`, dispatches to **`0x001D5A30`** (`mode == 0`) or **`0x001D5C70`** (`mode in {1,2,3}`).
  - `0x001D67E0(player_idx, slot, pu_id)` — **On Slot Assign**
  - `0x001D6710(player_idx)` — **On Fire** (transitions ring into active countdown mode!)
  - `0x001D6580(player_idx, pu_id)` — **On Active Expire**
  - `0x001D6690(player_idx, slot)` — **On Held Timeout**
  - `0x001D6600(player_idx)` — **Clear All HUD Rings**
- **12-Bead Ring & Orb Draw (`0x001D6F00..0x001D7100`):**
  - `0x001D6F90..0x001D7024`: Loops `i = 0..11` (`slti $v1, $a0, 0xc`), rotating 12 beads via VU0 (`0x3DAAAAAB` = `1/12` turn = 30 deg).
  - `0x001D7060`: Computes GS texture UVs / sprite lookup for the center icon.
- **Countdown Digit & Color Draw (`0x001D8C40..0x001D9000`):**
  - Draws drop-shadow text (`jal 0x0012B410`) + colored digit using float RGBA table at **`-0x29C0($gp)`** (`0x001F3730`), with tick-to-second division via `0x001D5D44` / `0x001D5F74`.
- **HUD Visual Descriptor Table @ `0x001EE828` (`128 B` x `11+` retail IDs):**
  - Contains `mode`, UV/tex coords (`w2/w3`), and per-ID rendering parameters (`+64..+127`).

### C. Car 3D Visual FX (`AttachCarFX` `0x00146440` & `DetachCarFX` `0x00146950`)
Jump table @ **`0x001EB3A0`** (`fx[0..10]`):
- `fx[0]` (`0x0014679C`), `fx[1]` (`0x001468E8`: `CarPhys+0x9F4 |= 8`, glowing aura/trail + `0x00146240`), `fx[2]` (`0x00146530`: `CarPhys+0x9F4 |= 0x80` + wheel/chassis glow `0x135e40`), `fx[3..5]` (`0x0014692C` noop), `fx[6]` (`0x001466E0`), `fx[7]` (`0x001465F8`: wheel scale/effect `0x628 |= 1`, `0x3c = 1.0f`), `fx[8]` (`0x00146484`: allocates FX object `0x1cece0` -> `CarPhys+0xA34`, `CarPhys+0x9F4 |= 0x2000`), `fx[9]` (`0x0014683C`: particle emitter `0x1aab20`), `fx[10]` (`0x0014651C`: `CarPhys+0x9F4 |= 4`).
- **CRITICAL STICKY-BIT BUG TO AVOID:** `AttachCarFX` sets persistent bits in `CarPhys+0x9F4` (and `+0xA34` / `+0x914` / `+0x1C` bit `0x10000`). In v0.3, `DetachCarFX` (`0x00146950`) was NOT called when custom power-up timers expired unless `Car+0x120 / 0x138 / 0x13C` managed them! In v0.4, ALWAYS pair custom `AttachCarFX` with `DetachCarFX($a0=car, $a1=1 << fx_id)` on expiry (`Timer -> 0`) or route through native active slots.
- **Bonus Polish Item (`DA4` Track Name):** In FE, `DA4.TRK` displays `"Unknown"` because `DA4` was a leftover disc slot lacking a localized string entry. Trace references to `0x001EC5F8` (`"DA4.TRK"`) or FE track-name tables to display `"Midnight Touge"` if scope permits.
