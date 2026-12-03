# Technical Handoff & Architecture Reference (`v0.3.0` -> `v0.4.0`)

Deep engineering reference for continuing **Rumble Racing PS2 (`SLES-50120` PAL)** mod development, preserving the automated background PCSX2 testing workflow, and implementing **v0.4** (HUD countdown timer + per-power-up visuals).

---

## 1. End-to-End Build Pipeline (`tools/build.py --verify`)

```text
01_master/Rumble Racing (Europe) (En,Fr,De).bin   (Read-only PAL master, 296,757 sectors)
  â”œâ”€ iso_tool.py â”€â”€â–¶ Extract SLES_501.20, GLBLDATA.PS2, DA2.TRK, DA4.TRK -> extracted/build_tmp/
  â”œâ”€ car_stats.py â”€â”€â–¶ Patch car/archetype physics & UI stats (mods/cars/balance.yaml)
  â”œâ”€ gameplay_patch.py â”€â”€â–¶ Assemble MIPS R5900 code caves & YAML constants (mods/gameplay.yaml)
  â”œâ”€ glbldata.py + ps2_tex.py â”€â”€â–¶ Repack livery PNGs into TXF #10000/#10027/#10066 (PSMT8 + PSMCT16 + 4 mips)
  â”œâ”€ track_remix.py â”€â”€â–¶ Rebuild DA2.TRK (Gauntlet Chaos) & DA4.TRK (Midnight Touge) with SHOC Rdat/SDAT
  â””â”€ iso_edit.py â”€â”€â–¶ Repack/relocate modified files into dist/rumble_mod_test.bin (+ .cue, .rrmpatch, manifest)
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
   - Polls `game_state` (`0x001F6A84`), `fe_state`, `track` (`0x0022D0B1`/`B2`), `P1` car pointer (`0x001F6B40`), lap/rank/finish time, solid-obstacle hits (`0x00110B14`), and all 5 custom power-up fire/tick counters (`0x0010D5C0..0x0010D754`) every ~0.2â€“5s.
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
| Unlock Cars/Tracks | `0x001A616C`, `0x001A6170` | *(inline)* | â€” | Unlocks 36 cars + 15 tracks |
| Nightmare AI | `0x001896B8..0x001896FC`, `0x001F0770` | *(inline / table)* | â€” | Single Race + Championship tables |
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
- `0x001109A0..0x00110AE0` (**320 B**) â€” right before `V_V03_DATA_STUB`!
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
  - `+0x0C6` (`u8`): vehicle type (`1`=player/normal car, `7`=bot/special? â€” check `0x00180040`, `0x0018130C`).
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
  - `0x001D6740(player_idx, pu_id)` â€” **On Pickup:** reads `0x001EE828` (`-0x78C8($gp)`) + `pu_id * 128`, checks `mode = u8[+0]`, dispatches to **`0x001D5A30`** (`mode == 0`) or **`0x001D5C70`** (`mode in {1,2,3}`).
  - `0x001D67E0(player_idx, slot, pu_id)` â€” **On Slot Assign**
  - `0x001D6710(player_idx)` â€” **On Fire** (transitions ring into active countdown mode!)
  - `0x001D6580(player_idx, pu_id)` â€” **On Active Expire**
  - `0x001D6690(player_idx, slot)` â€” **On Held Timeout**
  - `0x001D6600(player_idx)` â€” **Clear All HUD Rings**
- **12-Bead Ring & Orb Draw (`0x001D6F00..0x001D7100`):**
  - `0x001D6F90..0x001D7024`: Loops `i = 0..11` (`slti $v1, $a0, 0xc`), rotating 12 beads via VU0 (`0x3DAAAAAB` = `1/12` turn = 30 deg).
  - `0x001D7060`: Computes GS texture UVs / sprite lookup for the center icon.
- **Countdown Digit & Color Draw (`0x001D8C40..0x001D9000`):**
  - Draws drop-shadow text (`jal 0x0012B410`) + colored digit using float RGBA table at **`-0x29C0($gp)`** (`0x001F3730`), with tick-to-second division via `0x001D5D44` / `0x001D5F74`.
- **HUD Visual Descriptor Table â€” CORRECTED IN TICKET A:** `0x001EE828` is **wrong** (0 literal u32 references in the whole ELF). The real table is **`0x001E8738`** (`lui 0x1f ; addiu -0x78c8`), `128 B` stride, `mode` at `+0x00`. Full dump in Â§5.D.
- **HUD widget base — CORRECTED IN TICKET A:** `*(-0x29D0($gp))` is `0x001F3720` and **is** the HUD manager, but the per-player stride is **`0xD20`** (not `0xEA0`) and the active-count field is **`+0xC40`** (not `+0xC3C`). Colour index `+0x624`, icon descriptor pointer `+0x604`. See §5.D.6.

### C. Car 3D Visual FX (`AttachCarFX` `0x00146440` & `DetachCarFX` `0x00146950`)
Jump table @ **`0x001EB3A0`** (`fx[0..10]`):
- `fx[0]` (`0x0014679C`), `fx[1]` (`0x001468E8`: `CarPhys+0x9F4 |= 8`, glowing aura/trail + `0x00146240`), `fx[2]` (`0x00146530`: `CarPhys+0x9F4 |= 0x80` + wheel/chassis glow `0x135e40`), `fx[3..5]` (`0x0014692C` noop), `fx[6]` (`0x001466E0`), `fx[7]` (`0x001465F8`: wheel scale/effect `0x628 |= 1`, `0x3c = 1.0f`), `fx[8]` (`0x00146484`: allocates FX object `0x1cece0` -> `CarPhys+0xA34`, `CarPhys+0x9F4 |= 0x2000`), `fx[9]` (`0x0014683C`: particle emitter `0x1aab20`), `fx[10]` (`0x0014651C`: `CarPhys+0x9F4 |= 4`).
- **CRITICAL STICKY-BIT BUG TO AVOID:** `AttachCarFX` sets persistent bits in `CarPhys+0x9F4` (and `+0xA34` / `+0x914` / `+0x1C` bit `0x10000`). In v0.3, `DetachCarFX` (`0x00146950`) was NOT called when custom power-up timers expired unless `Car+0x120 / 0x138 / 0x13C` managed them! In v0.4, ALWAYS pair custom `AttachCarFX` with `DetachCarFX($a0=car, $a1=1 << fx_id)` on expiry (`Timer -> 0`) or route through native active slots.
- **Bonus Polish Item (`DA4` Track Name):** In FE, `DA4.TRK` displays `"Unknown"` because `DA4` was a leftover disc slot lacking a localized string entry. Trace references to `0x001EC5F8` (`"DA4.TRK"`) or FE track-name tables to display `"Midnight Touge"` if scope permits.

---

## 5.D Ticket A Results â€” Verified FX Bitmap Map, HUD Widget Offsets, and Doc Corrections

Everything below was re-derived from `02_derived/raw/SLES_501.20` with Capstone
(`CS_MODE_MIPS64 | CS_MODE_LITTLE_ENDIAN`, instruction-by-instruction) plus **read-only**
live PCSX2 EE-RAM probes. Items marked **[LIVE]** were confirmed against a running race;
items marked **[STATIC]** are disassembly-only; items marked **[UNVERIFIED]** are
deliberately flagged rather than guessed.

### D.1 `AttachCarFX` (`0x00146440`) â€” exact signature and FX bitmap

```asm
0x00146440  addiu   $sp, $sp, -0xd0
0x00146458  sltiu   $at, $a1, 0xb        ; $a1 = fx_id, valid 0..10
0x00146460  beqz    $at, 0x14692c        ; out of range -> jump to epilogue (no-op)
0x00146464  ...delay...
0x00146468  lui     $a0, 0x1f
0x0014646C  addiu   $a0, $a0, -0x4c60    ; $a0 = 0x001EB3A0  (jump table base)
0x00146470  sll     $v1, $a1, 2
0x00146474  addu    $v1, $v1, $a0
0x00146478  lw      $v1, ($v1)
0x0014647C  jr      $v1                 ; dispatch
0x00146480  nop     (delay slot)
0x0014692c  <epilogue>  jr $ra ; addiu $sp, $sp, 0xd0
```

So the **only** FX-related argument is `$a1 = fx_id`. `$s3` holds the `Car*`
(moved into `$s3` in the caller-save prologue at `0x00146464/0x00146474`, confirmed
by `8E6300EC  lw $v1, 0xec($s3)` in every case body). There is no second mask argument.

### D.2 FX bitmap truth table (`CarPhys+0x9F4`) â€” **[STATIC]**

Derived directly from the `ori ... ,0x9f4` words in each jump-table case body:

| fx_id | Entry | `CarPhys+0x9F4` effect | Other side effects |
| ---: | :--- | :--- | :--- |
| 0 | `0x0014679C` | `\|= 0x40` | per-submodel `+0x90/+0x94/+0x98/+0x9C` overrides on every `+0x960` submodel |
| 1 | `0x001468E8` | `\|= 0x08` | `CarPhys+0x1C \|= 0x10000`; `jal 0x00146240` (aura, `f12=0.5, f13=0.0, f14=1.875`) |
| 2 | `0x00146530` | `\|= 0x80` | `jal 0x00135E40` -> `CarPhys+0x914`; `CarPhys+0xB14 = 3.0f`; `+0x1C \|= 0x10000`; wheel glow |
| 3, 4, 5 | `0x0014692C` | **no-op** | jump straight to epilogue |
| 6 | `0x001466E0` | `\|= 0x20` | `CarPhys+0x9E0 = 1.0f`; `jal 0x001203A0` copying `0x001E3720` -> `CarPhys+0x974` |
| 7 | `0x001465F8` | `\|= 0x10` | for each of 4 wheels at `+0x8F4`: `+0x628 \|= 1`, `+0x3C = 1.0f` |
| 8 | `0x00146484` | `\|= 0x2000` | allocates FX object via `jal 0x001CECE0` -> `CarPhys+0xA34`; `CarPhys+0x1C \|= 0x10000` |
| 9 | `0x0014683C` | **none** | `jal 0x001AAB20` particle emitter; `jal 0x00146240` with `f12=1.0, f13=0.0, f14=1.9375` |
| 10 | `0x0014651C` | `\|= 0x04` | nothing else |

**Key correction to the old planning table:** the spec's "distinct bitmask per power-up"
premise is only partly usable. `fx[3..5]` are true no-ops, `fx[9]` sets **no bit at all**
(pure particle emission), and `fx[0]`/`fx[6]`/`fx[10]` set `0x40`/`0x20`/`0x04`. Distinct
per-power-up bits therefore exist for `fx[1,2,6,7,8,10]` only.

### D.3 `DetachCarFX` (`0x00146950`) â€” exact mask table **[STATIC]**

`DetachCarFX(Car* $a0, u32 mask $a1)`. `$s4 = $a1` (the mask). Each block is
independently guarded by `andi $v1, $s4, <bit>; beqz`, i.e. **the mask is `1 << fx_id`,
exactly mirroring the attach side**:

| Mask bit | `CarPhys+0x9F4` clear | Pointer / auxiliary cleared |
| --- | --- | --- |
| `0x400` | `&= ~0x04` | â€” |
| `0x002` | `&= ~0x08` | `CarPhys+0x1C &= ~0x10000` |
| `0x004` | `&= ~0x80` | `CarPhys+0x914` freed (flag `0x2000`), then `+0x914 = 0`; submodel loops + `+0x78 &= ~8` |
| `0x080` | `&= ~0x10` | per-wheel `+0x628 &= ~1`, `+0x3C = 0.5f` |
| `0x040` | `&= ~0x20` | `CarPhys+0x9E0 = 0`; `jal 0x001203A0` restoring `0x001E4420` |
| `0x001` | `&= ~0x40` | per-submodel `+0x90` reset |
| `0x100` | `&= ~0x2000` | `CarPhys+0x1C &= ~0x10000`; `jal 0x001CF150` frees the FX object; `+0xA34 = 0` |

**Round-trip rules (use these verbatim in v0.4):**

- `fx[1]` -> attach `1<<1` (`=0x002`), detach `0x002` âœ”
- `fx[2]` -> attach `1<<2` (`=0x004`), detach `0x004` âœ”
- `fx[7]` -> attach `1<<7` (`=0x080`), detach `0x080` âœ”
- `fx[8]` -> attach `1<<8` (`=0x100`), detach `0x100` âœ”
- `fx[6]` -> attach `1<<6` (`=0x040`), detach `0x040` âœ”
- `fx[10]` -> attach `1<<10` (`=0x400`), detach `0x400` âœ”
- `fx[0]` -> attach `1<<0` (`=0x001`), detach `0x001` âœ”
- `fx[9]` -> **cannot be detached by bit** â€” it never sets one; it only emits particles.
  Do **not** call `DetachCarFX(car, 1<<9)` expecting cleanup (`0x200` is not a case).

### D.4 `AttachCarFX` / `DetachCarFX` â€” the only three call sites in the whole ELF **[STATIC]**

`jal` encodings scanned file-wide (no function-pointer table references exist):

| Site | Call | Meaning |
| --- | --- | --- |
| `0x0017FE9C` | `jal 0x00146440` / delay `addiu $a1,$zero,9` | `CarPowerUpTick` FX path; hardcoded `fx_id = 9` |
| `0x00180A30` | `jal 0x00146440` / delay `sll $v0,$s0,3` then `addu $v0,$v0,$s4` | `AddActivePowerUp`; **the id comes from the frame the caller just pushed** |
| `0x0018055C` | `jal 0x00146950` / delay `sw $v0,0x120($s5)` | expiry; mask built just above as the `1 << id` set being removed |

This is the important structural result: **the retail engine already calls
`AttachCarFX` from `AddActivePowerUp` and `DetachCarFX` from expiry, both keyed on the
native active entry.** That is why Ticket B's "push a proxy entry into
`Car+0x136/0x138/0x13C`" approach is the correct one â€” teardown becomes automatic and
the sticky-bit class of bug disappears by construction, with **zero extra cave bytes**.

### D.5 Confirmed live: the native active array and its tick rate **[LIVE]**

`tools/live_mem.py` read-only sampling of `P1 Car*` during a real race:

- `Car+0x136` (`n_active`) goes `0 -> 1 -> 0` and `Car+0x138[i*8]` carries the retail id
  (observed ids `6` and `7`; ~`0x40`/`0x80` masks, matching `1 << id`).
- `Car+0x13C[i*8]` decrements by **exactly 100 ticks per 83.3 ms**, i.e. **1200 ticks/s**
  (measured median `~1200 ticks/s` over hundreds of paired samples). The handoff's
  `1200 ticks = 1 s` is confirmed.
- Durations observed: id 6 started at `28728` ticks (`~23.9 s`), id 7 at `~7152`.
- Expiry is clean: `n_active` returns to `0`, `Car+0x120` returns to `0`,
  `CarPhys+0x9F4` drops back to its resting value. **No sticky FX observed in retail.**

`Car+0x158` is a **pointer** to a `Player*`; `Player+0x00` (`u8`) is `player_idx`.
(Old notes read `Car+0x158` as the idx directly â€” it must be dereferenced once.)

### D.6 HUD widget â€” **[VERIFIED, all 3 items closed]** (a) bead count, (b) tint index, (c) icon UV

The old note in this file (`*(-0x29D0($gp)) + player_idx*0xEA0 + 0x640`, descriptor
table `0x001EE828`) was **wrong in two places**. The corrected, empirically verified
layout is below. Base derivation from retail code (`0x001D6690`, `0x001D6710`,
`0x001D6740`, `0x001D67E0`, `0x001D6884` all agree):

```
sll  $v0, $a0, 4        ; idx * 16
subu $a0, $v0, $a0      ; idx * 15
sll  $v0, $a0, 3        ; idx * 120
subu $v0, $v0, $a0      ; idx * 105
sll  $v1, $v0, 5        ; idx * 3360  == idx * 0xD20

mgr    = *(u32*)0x001F3720          ; GP-0x29D0. Live value: 0x0024D760 (valid EE VA)
widget = mgr + player_idx * 0xD20 + 0x640
```

`player_idx = *(u8*)(*(u32*)(Car + 0x158))`. For P1 this is `0`, giving
`widget = 0x0024DDA0` **[LIVE]**.

#### Verified widget field map

| Offset | Type | Meaning | Evidence |
| :--- | :--- | :--- | :--- |
| `+0x540` | â€” | draw-list / quad workspace base (used by `0x001D73B0`) | [STATIC] |
| `+0x5D0`, `+0x5E0` | vec4 | bead-ring VU0 source vectors (`0x001D6F90` `lq`/`sq`) | [STATIC] |
| `+0x5F0` | f32 | ring angle/scale written by icon-UV compute | [STATIC] |
| `+0x604` | u32 | **icon descriptor POINTER** â€” `*(widget+0x604)` points into the model/atlas entry; consumer `0x001D6B30` reads `lb 0x30`, `lh 0x8`, `lb 0x42`, `lb 0x43`, `lb 0x44`, `lb 0x47` off it | [STATIC] |
| `+0x610` | u8 | widget **mode**: `0`=idle, `1`=active countdown, `2`/`3`/`4`=other retail states (`0x001D775C`, `0x001D7774`) | [STATIC] |
| `+0x614`, `+0x618` | f32 | total duration / elapsed ratio helper | [STATIC] |
| `+0x61C` | f32 | elapsed accumulator (zeroed at `0x001D6A38`, `0x001D79B8`) | [STATIC] |
| `+0x620` | f32 | running countdown clock | [STATIC] |
| `+0x624` | **u32** | **(b) COUNTDOWN COLOUR INDEX** into `0x001F3730 + idx*16` | [STATIC] 4 stores |
| `+0x628` | u32 | bead counter / ring fill state (compared `slti $at, $a1, 2` at `0x001D6A68`) | [STATIC] |
| `+0x62C`, `+0x630`, `+0x634`, `+0x638` | f32/u32 | digit draw position + text ptr | [STATIC] |
| `+0x63C` | f32 | digit scale | [STATIC] |
| `+0xBB0 + slot*8` | `u8 id, pad, u32 handle` | held-slot entries (`0x001D58D4` `lbu 0xbb0`) | [STATIC] |
| `+0xC3C` | u32 | **"rings still to clear"** counter â€” reset to 0 by `HUD_ClearAll` `0x001D6670`; NOT the active count | [STATIC] |
| `+0xC40` | **u32** | **(a) ACTIVE POWER-UP COUNT â€” `== Car+0x136`** | **[LIVE] 1606/1606** |
| `+0xC46` | u8 | retail HUD colour index used by the *other* (non-countdown) draw path | [STATIC] |

#### (a) Active count â€” how it was proven **[LIVE]**

Probe v6 sampled `widget+0x640`â€¦`+0x1440` under both conditions:

| Condition | Samples | `widget+0xC40` |
| :--- | ---: | :--- |
| `Car+0x136 == 0` (idle) | 988 | **0 in every sample**, byte-stable |
| `Car+0x136 == n > 0` (active) | 1606 | **n in every sample** |

No other offset in the whole `0xE00`-byte region satisfied both conditions. 770 bytes
of the region are animated while idle (rotating bead ring), which is exactly why the
earlier naive scans failed â€” they matched those animated bytes by value.

Bead-ring fill for the native path is `widget+0x628` (counter) with the 12-bead VU0
geometry in `+0x5D0/+0x5E0`, drawn by `0x001D6F90` (`slti $a0, 0xc` loop = 12 beads).

#### (b) Countdown colour index â€” `widget+0x624` **[STATIC]**

The countdown renderer `0x001D7718` computes the colour index and stores it:

```asm
0x001D782C  cvt.w.s $f8, $f0          ; progress ratio -> int
0x001D7830  mfc1    $s1, $f8
0x001D7834  nop
0x001D7838  bgez    $s1, 0x1d784c
0x001D783C  slti    $at, $s1, 0xd     ; clamp: valid 0..12
0x001D7858  addiu   $s1, $zero, 0xc   ; clamp to 12
0x001D7868  sw      $s1, 0x624($s3)   ; <== STORE colour index on widget
```

Four such stores exist: `0x001D7868`, `0x001D7918`, `0x001D7A0C`, `0x001D7B80`
(plus `0x001D7B14` zeroing it). The index is then read back at `0x001D77B4` /
`0x001D79EC`, passed as `$s1` into `0x001D8C40`, which does:

```asm
0x001D8D30  andi $v0, $s1, 0xff       ; colour index
0x001D8D34  sll  $s2, $v0, 4          ; * 16 bytes
0x001D8D38  addiu $v0, $gp, -0x29c0   ; <- 0x001F3730 colour table
```

**Practical v0.4 usage:** to tint the countdown, write a colour index `0..12` into
`widget+0x624` for the frames where a custom power-up is active. Indices `0..5` are the
meaningful ones (see the colour table in D.7); `6+` are all fully transparent.

#### (c) Icon UV selection â€” `widget+0x604` **[STATIC]**

Only **one** call site for `0x001D7060` exists in the whole ELF: `0x001D73D8`.

```asm
0x001D73BC  lui   $v0, 0x3d17 ; ori $v0,$v0,0x8d50   ; f12 = 0.0369...
0x001D73C0  swc1  $f12, 0x63c($a0)                   ; digit scale
0x001D73CC  addiu $a1, $zero, 0x550                  ; U base
0x001D73D0  addiu $a2, $zero, 0x3d0                  ; V base
0x001D73D8  jal   0x1D7060                           ; (widget, 0x550, 0x3D0, f12)
0x001D73DC  sw    $v0, 0x62c($a0)                    ; delay slot: digit pos
```

Inside `0x001D7060` the UV pair is packed and resolved to an atlas entry:

```asm
0x001D7078  sra  $v0, $a1, 4 ; andi $v0,$v0,0x3ff ; sll $a3,$v0,6   ; U bits
0x001D7084  sra  $v0, $a2, 4 ; andi $v1,$v0,0x3f                   ; V bits
0x001D70C8  jal  0x001645A0          ; resolve texture/sprite handle
0x001D70D8  jal  0x00128670          ; packed UV -> atlas entry index
0x001D70E4  sll  $a0, $v0, 3 ; addu $v0,$a0,$v0 ; sll $v0,$v0,3    ; idx * 72
0x001D70F0  addiu $a0, $s2, 0x540                                   ; atlas base
0x001D70F4  addu $v0, $v1, $v0                                      ; entry ptr
0x001D70F8  sw   $v0, 0x604($s2)    ; <== STORE icon descriptor pointer
```

So the icon is selected by the **`$a1`/`$a2` UV base pair passed by the caller**
(`0x550`, `0x3D0` for the countdown digit badge), resolved through
`0x001645A0` then `0x00128670` into an entry `stride 72` (`9 * 8`) off the model's
`+0x540` atlas base stored at `CarPhys+0x00C`. `+0x604` is a **pointer**, never a
small index â€” do not write a `u8` there.

**Practical v0.4 usage for per-power-up icons:** hook `0x001D73D0`/`0x001D73D8` and
substitute `$a1`/`$a2` when `CarPuState.active_id` is `1..5`, or simply overwrite
`widget+0x604` *after* the retail compute with a pointer to the icon entry you want
(safest: pre-resolve the entry once at activation, then `sw` it each frame while active).

#### Why the earlier attempts failed (kept for the next agent)

1. `mgr + idx*0xEA0 + 0x640` (original doc) â€” wrong stride.
2. `mgr + idx*0xEE0 + 0x640` â€” mis-derived stride.
3. `mgr + idx*0xD20 + 0x640` but reading `+0xC3C` as the count â€” that field is
   "rings to clear", so it read `0`.
4. Brute-force absolute scans over 32 MB â€” 16,192 false hits, because 770 bytes of the
   widget are animated every frame.
5. Differential *single* baseline vs active snapshot â€” animated bytes swamp the signal.

**What finally worked:** many-sample *statistical* differential (988 idle / 1606 busy)
requiring a byte to be stable-zero in **all** idle samples and equal to the live value
in **all** busy samples, plus static caller-tracing of the draw routines.
### D.7 HUD tables that ARE nailed down **[STATIC]**

- **Colour table `0x001F3730`** (`GP-0x29C0`), stride **16 B** (RGBA floats, `*255` then
  truncated to `u8` at `0x001D8D50..0x001D8DC4`), indexed by the byte at `widget+0xC46`:
  | idx | R | G | B | A | Reads as |
  | ---: | --- | --- | --- | --- | :--- |
  | 0 | 0.95 | 0.95 | 0.95 | 0.50 | white / default |
  | 1 | 0.80 | 1.00 | 0.80 | 0.50 | green |
  | 2 | 0.00 | 0.00 | 0.00 | 0.50 | black |
  | 3 | 1.00 | 0.50 | 0.50 | 0.50 | red |
  | 4, 5 | 0 | 0 | 0 | 0.50 | â€” |
  | 6+ | 0 | 0 | 0 | 0.00 | fully transparent (marks the end of the table) |
- **Digit dispatch table `0x001EDFE0`** (`lui 0x1f ; addiu -0x2020`), 9 entries, one per
  glyph `0..8`: `[0]=0x001D8C9C`, `[1]=0x001D91BC`, `[2..5]=0x001D9068`, `[6]=0x001D8F24`,
  `[7]=0x001D9068`, `[8]=0x001D8DE0`. Each body draws font glyph `0x200 + digit` and
  applies the tint from the colour table.
- **Descriptor table `0x001E8738`** (`lui 0x1f ; addiu -0x78c8`), **128 B** stride, indexed
  by `pu_id`, `mode` = `u8[+0]`:
  | pu_id | mode | +0x04 (u32) | +0x08 (f) | +0x0C (f) | +0x74 | +0x78 |
  | ---: | ---: | --- | ---: | ---: | ---: | ---: |
  | 0 | 2 | `0x00000000` | 1.0 | 30.0 | `0x0520` | `0x0300` |
  | 1 | 1 | `0x41600000` (14.0f) | 1.0 | 30.0 | `0x0540` | `0x0300` |
  | 2 | 2 | `0x00000000` | 1.0 | 30.0 | `0x0560` | `0x0300` |
  | 3 | 2 | `0x00000000` | 1.0 | 30.0 | `0x0500` | `0x0320` |
  | 4 | 2 | `0x00000000` | 1.0 | **10.0** | `0x0540` | `0x0320` |
  | 5 | 2 | `0x00000000` | 1.0 | 30.0 | `0x0560` | `0x0320` |
  | 6 | 1 | `0x41000000` (8.0f) | 1.0 | 30.0 | `0x0500` | `0x0340` |
  | 7 | 2 | `0x00000000` | 1.0 | 30.0 | `0x0520` | `0x0340` |
  | 8 | 1 | `0x41200000` (10.0f) | 1.0 | 30.0 | `0x0560` | `0x0340` |
  | 9 | 2 | `0x3F800000` (1.0f) | 1.0 | 30.0 | `0x0520` | `0x0360` |
  | 10 | 1 | `0x41600000` (14.0f) | 1.0 | 30.0 | `0x0560` | `0x0360` |
  | 11 | 2 | `0x00000000` | 1.0 | 30.0 | `0x0560` | `0x0320` |
  | 12â€“15 | 0 | small | 1.0 | 0.0 | â€¦ | â€¦ |

  `mode` selects the draw path: `0` -> `0x001D5A30`, `1/2/3` -> `0x001D5C70`
  (see `HUD_OnPickup` `0x001D6740`). `+0x0C` looks like a seconds cap (`30.0`, or `10.0`
  for id 4), and `+0x74/+0x78` are UV/atlas coordinates.
- **`HUD_OnFire` `0x001D6710`** is not a full function â€” it computes the same
  `idx*0xD20 + 0x640` base and `j 0x001D58B0`, which then reads `lbu $a3, 0xBB0(base + slot*8)`
  (the `pu_id`), loads its descriptor via `pu_id*128` into `0x001E8738`, and switches on
  `mode` (`2` -> `0x001D59E8`, `1` -> `0x001D5940`, `0` -> `0x001D5940`, `3` -> `0x001D5930`).

### D.8 Corrections to previously-documented addresses

| Old claim | Status | Correct value |
| :--- | :--- | :--- |
| HUD descriptor table `0x001EE828` | **WRONG** (0 refs in ELF) | `0x001E8738` |
| HUD manager root `*(u32*)0x001F3720` (`GP-0x29D0`) | **CONFIRMED** (it *is* the manager; `0x0024D760` is a valid EE VA, but it is the arena base, not the widget) | widget = `mgr + idx*0xD20 + 0x640`; see D.6 |
| HUD widget stride `0xEA0` (original doc) | **WRONG** | `0xD20` (live-verified) |
| `widget+0xC3C` = active power-up count | **WRONG** | it is "rings to clear"; the count is `widget+0xC40` |
| HUD countdown colour index | **UNKNOWN** before Ticket A | `widget+0x624` (0..12) into table `0x001F3730` |
| HUD icon UV selection | **UNKNOWN** before Ticket A | `widget+0x604` = descriptor **pointer**, set at `0x001D70F8` |
| `Car+0x158` holds `player_idx` (`u8`) | **WRONG** | it is a `Player*`; idx = `*(u8*)(*(u32*)(Car+0x158))` |
| `DetachCarFX(car, 1 << fx_id)` | **CONFIRMED** | exact, see D.3 |
| "each `fx[N]` gives a distinct bit" | **PARTLY WRONG** | `fx[3..5]` no-op, `fx[9]` sets no bit; see D.2 |
| ELF mapping `file_offset = 0x100 + (vaddr - 0x00100000)` | **CONFIRMED for the loadable image** | PT_LOAD: `va 0x00100000 filesz 0xF3800 off 0x100` and `va 0x0024F800 filesz 0x10 off 0xF3900`. The formula only breaks above `0x0024F800`; **never use it there.** |

---

## 5.E Ticket B Results — Native HUD Countdown Sync (`0x001109A0` cave, trampoline design)

Goal: make custom power-ups (`IDs 1..5`) drive the retail top-right countdown digit and
12-bead ring.

### E.1 Architecture: push a proxy entry, let retail do the teardown

`AddActivePowerUp` (`0x001805E0`) already appends `(pu_id, duration_ticks)` to
`Car+0x138/+0x13C`, sets `Car+0x120 |= 1 << id` and calls `AttachCarFX`. Retail expiry
calls `DetachCarFX` + `HUD_OnActiveExpire`. So if a custom power-up also pushes an entry
into that array, the HUD countdown appears **and tears itself down**, with no manual
cleanup and no sticky-FX risk.

Duration conversion: `duration_frames * 20` ticks (`1200 ticks/s ÷ 60 fps`).

### E.2 Why a trampoline (cave budget)

| Cave | Total | Used before v0.4 | Free |
| :--- | ---: | ---: | ---: |
| `PU_Activate` | 424 B | 420 B | **4 B** |
| `PU_Activate_Ext` | 236 B | 212 B | **24 B** |
| `PU_Frame_Tick` | 504 B | 504 B | **0 B** |
| `PU_Fire_Hook` | 528 B | 528 B | **0 B** |

None can host the sync code. `0x001109A0..0x00110AE0` was documented as "320 B free" —
it is **not zero padding**: it holds real R5900 retail code (first word `0x27BDFF90`),
but it has **0 incoming `jal` and 0 pointer literals**, so it is unreachable dead code,
exactly like every v0.3 cave. Guarded with
`_expect_u32(elf, 0x001109A0, 0x27BDFF90, ...)`.

Cave layout (220 B used of 320 B):

| Offset | Function | Size |
| :--- | :--- | ---: |
| `+0x00` | `HUD_Sync_Add` — leaf, pushes the proxy native entry | 84 B |
| `+0x54` | shared activate shim — calls `$t9`, then `HUD_Sync_Add` | 120 B |
| `+0xCC` | prefix for `V_PU_ACTIVATE` (`lui/ori $t9` ; `j shim`) | 16 B |
| `+0xDC` | prefix for `V_PU_ACTIVATE_EXT` | 16 B |

The two `jal PU_Activate*` sites live **inside our own `PU_Fire_Hook` cave**, so
`_build_pu_fire_hook(activate_target, activate_ext_target)` was parameterised and now
targets the prefixes.

### E.3 Guard behaviour (important)

`HUD_Sync_Add` refuses cars whose `Car+0x0C6 != 1` and cars already holding
8 native entries. **However**, a live capture showed a proxy entry landing on a car whose
`Car+0x0C6` read `7` (the AI/bot vehicle type) at the sampled instant. That means
`Car+0x0C6` is **not a stable "is player" flag for every car every frame** — the
powered car's type byte can transiently differ. Consequences:

- The entry did land and count down correctly (`ids=[6, 2]`, ~1200 ticks/s), so the
  mechanism works.
- The player-only guard is therefore **weaker than assumed**. Before Ticket D/C rely on
  it, replace it with the stable test `Car == *(u32*)0x001F6B40` (the P1 car pointer) or
  drive it from `player_idx < 4`.

### E.4 Verified live

- Native array receives custom entries: `ids=[6, 2]`, `n=2`, ticks counting down
  (`9744 → 9576 → ...`), observed on 315 samples in one run.
- Tick rate measures as alternating `1440/s` and `960/s` across 50 ms samples, i.e.
  exactly **1200/s** on average (sampling alias, not a bug).
- `widget+0xC40` mirrors `Car+0x136` in **1800/1879** retail samples, confirming the
  HUD really reads this array — so a proxy entry does reach the widget.

### E.5 Open items for Ticket C/D

1. Replace the `Car+0x0C6 == 1` guard with an identity check against the P1 car pointer
   (see E.3).
2. `widget+0x610` (HUD mode) read `0` in every captured frame, and `widget+0x624`
   (colour index) held a stale float — the countdown *renderer* path
   (`0x001D7718`, which drives `+0x624` and `+0x610`) was **not observed engaging** for a
   custom id. Ticket C must confirm whether the digit appears for custom entries; if not,
   the missing link is the `HUD_OnFire` (`0x001D6710`) notification, which reads the
   **held-slot** array (`widget+0xBB0`), not the active array.

### E.6 Tooling fix shipped with Ticket B

`_find_pcsx2_windows()` used to filter on `IsWindowVisible` plus a `>200x200` size gate.
PCSX2 loses focus/minimises between race milestones, so ~half the F8 captures failed
with `no PCSX2 window found`. It now enumerates every top-level window of the pid,
restores iconic ones with `SW_RESTORE`, and ranks by title → visibility → area. Result:
**8/8 captures succeeded** in the verification run (previously 4 failures per run).

---

## 5.F Ticket B (round 2) — HUD countdown mechanism fully reverse-engineered

Round 1 pushed a proxy entry into the native active array and could not prove the
countdown. Round 2 found why, and got the widget to count down — but the change is **not
shipped**: it caused a race stall, and the stall turned out to be pre-existing flakiness
rather than a regression, so the work is parked in a git stash pending a cleaner design.

### F.1 The countdown is NOT driven by the active array

The top-right countdown is a small state machine inside the per-player HUD widget, armed
by **`HUD_StartCountdown` @ `0x001D8B90`**, not by `Car+0x136/0x138/0x13C`. Writing that
array makes the ring know something is active but never sets widget mode, which is
exactly what round 1 observed (`mode` stayed `0` for 373 samples).

### F.2 `HUD_StartCountdown` — exact signature (from retail callers)

Retail calls it from the held-slot handlers `0x001D42F8`, `0x001D4358`, `0x001D4408`:

| Register | Meaning | Widget field |
| :--- | :--- | :--- |
| `$a0` | widget pointer | — |
| `$a1` | phase (`1`) | `+0x611` |
| `$f12` | duration, **seconds** | `+0x614` |
| `$f13` | remaining, **seconds** | digit `+0x628`, fraction `+0x618` |
| `$f14` | clock start offset (retail passes `0`) | `+0x61C` |

It also sets `+0x610` = `1` (mode) and `+0x620` = `0`.

**Mistakes that each cost a debug cycle and are worth recording:**
- putting the remaining value in `$f14` instead of `$f13` → digit stuck at `1`;
- putting it in `$f13` while passing a non-zero `$f14` → digit off by one.

### F.3 Two silent-zero encoding bugs

**`cvt.s.w` had the wrong COP1 `fmt`.** COP1 formats are `0x10` = Single and `0x14` =
Word. Using `0x10` assembles `cvt.s.s` (reinterprets integer bits as a float → denormal
≈ 0); using `4` is an invalid format. Correct word for `cvt.s.w $f12,$f12` is
**`0x46806320`** — verified with capstone. This made `duration` and the digit read `0`
and masked progress for several iterations.

### F.4 Widget indexing and the P1 non-firing discovery

- `mgr = *(u32*)0x001F3720`; `widget = mgr + idx*0xD20 + 0x640` — confirmed.
- **`Car+0x158` is not a usable `player_idx` at race time.** Live reads produced indices
  171–244 (garbage). Do not use it.
- `car_idx` — the argument `PU_Activate` already receives — indexes both the `CarPuState`
  array and the HUD widget array, and is what finally drove `widget+0x610` to `1`.
- **Player 1 never fires a custom power-up in the autopilot showcase.** Live measurement:
  **0 of 560** activations involved P1's `cars[]` index (P1 moved between slots 1–5 while
  other indices fired). Gating the HUD write on `Car == *(u32*)0x001F6B40` therefore
  disabled the feature entirely.

### F.5 What was verified live before parking

| Check | Result |
| :--- | :--- |
| Widget reaches countdown mode | `mode == 1` in **2338 / 2338** samples |
| Duration matches config | `4.00 s` for Grapple (240 f / 60), `1.50 s` for Slam (90 f / 60) |
| Digit value | `4` and `2` respectively |
| Trampoline executed | invocation counter increments, `hud_started = 1` |

### F.6 Why it is parked, not shipped

With the direct `HUD_StartCountdown` call installed, the full-race gate stalled at lap 1
(lap/hits static for **157.8 s**). A control run of the **unmodified** build was then
measured and it stalled in the same way (lap 1 → 2 with long static windows) before
recovering and finishing. Conclusion: the stall is **pre-existing autopilot flakiness**,
not caused by the HUD change — but with a flaky gate it is impossible to prove the HUD
change is clean, so it was parked rather than committed.

The mechanism itself is fully understood and reproducible; what remains is a design that
updates widget state **every frame** from `PU_Frame_Tick` instead of arming it once at
activation, because the renderer at `0x001D7A38` does
`sub.s $f1,$f1,$f20` on `+0x614` every frame and never resets the widget. A one-shot arm
leaves the widget in countdown mode indefinitely, which is not acceptable.

The experimental patch is preserved as `git stash "v0.4 Ticket B round2 WIP: direct
HUD_StartCountdown (causes lap1 freeze)"`.

### F.7 Concrete next step for whoever continues

1. Restore the stash (`git stash pop`).
2. Move the widget write out of the activate trampoline into `PU_Frame_Tick`, where the
   custom timer already decrements: each frame write `+0x610=1`, `+0x611=1`,
   `+0x614=duration`, `+0x61C=remaining`, and on timer 0 write `+0x610=0`/`+0x611=0`
   (via `0x001D8C20` semantics) so the renderer stops.
3. Instrument the race gate's stall separately (it is flaky independent of this work) so
   the Ticket B gate is trustworthy.
