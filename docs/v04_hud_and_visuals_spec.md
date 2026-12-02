# v0.4 Spec & Tracer-Bullet Ticket Plan — HUD Countdown Timer & Distinct Power-Up Visuals

> **Status:** Ready for GitHub Issue creation & implementation. (Do **not** open GitHub Issues automatically unless requested by the user.)
> **Goal:** Give all 5 v0.3 custom power-ups (`IDs 1..5`) clear player-facing visual feedback: (1) an authentic top-right HUD countdown timer & ring synchronized with custom durations, and (2) distinct HUD icon tints/indicators and 3D car body FX per power-up with zero sticky-FX leaks.

---

## Architecture Decision: Hybrid Visual Strategy

Instead of rebuilding a custom PS2 GS/DMAC sprite renderer from scratch, **v0.4** leverages the engine's proven native systems (`0x001D6580..0x001D9000` + `0x00146440/0x00146950`):

1. **Top-Right HUD Ring & Countdown Timer (`1200 ticks = 1.0 s`):**
   - Custom power-ups previously stored frame counters (`240f`, `90f`, `360f`, `180f`, `240f`) only in `V_V03_PU_DATA_BASE + 0x80`.
   - In v0.4, activating a custom power-up (`PU_Activate` / `PU_Activate_Ext`) ALSO pushes an active entry `(proxy_or_custom_id, duration_frames * 20)` into the car's native active list (`Car+0x136`, `Car+0x138[i*8]`, `Car+0x13C[i*8]`) and notifies `0x001D6710(player_idx)` (or hooks `0x001805E0`/`0x001D6580`), OR renders/syncs the top-right digit (`0x001D8C40`) + 12-bead ring (`0x001D6F90`) directly from `CarPuState`.
   - Wait for clean teardown: **always** call `DetachCarFX(Car*, mask)` (`0x00146950`) and `HUD_OnActiveExpire(player_idx, id)` (`0x001D6580`) when a custom power-up expires or the race resets!

2. **Distinct Visual Identity Across the 5 Custom Power-Ups (HUD Color/Icon + 3D Car FX):**

| Custom ID | Name | Config Duration (`gameplay.yaml`) | Target HUD Signature (`0x001D8C40` / `0x001EE828`) | Target 3D Car FX (`AttachCarFX 0x00146440`) |
| :---: | :--- | :--- | :--- | :--- |
| `1` | **Slipstream Grapple** | `240` frames (`4.0s` @ 60 / ~`4.8s` PAL) | Cyan / Electric Blue ring & digit tint | `fx[9]` / `fx[8]` (`CarPhys+0xA34` glow + tether surge particles) |
| `2` | **Gravity Slam** | `90` frames (`1.5s` max airborne) | Amber / Deep Orange ring & digit tint | `fx[7]` (`wheel scale + slam flash`) cleared on touchdown |
| `3` | **Stunt Overclock** | `360` frames (`6.0s`) | Emerald Green ring & digit tint | `fx[1]` (`CarPhys+0x9F4 \|= 8` trail aura + golden sparks) |
| `4` | **Turbo Leech** | `180` frames (`3.0s`) | Crimson / Violet ring & digit tint | `fx[2]` (`CarPhys+0x9F4 \|= 0x80` + chassis/wheel siphoning glow) |
| `5` | **Phase Ghost** | `240` frames (`4.0s`) | Translucent Ice White / Silver ring & digit tint | `fx[10]` / translucent alpha chassis flag (`CarPhys+0x1C` / `0x9F4 \|= 4`) |

*(Exact color RGBA values in `-0x29C0($gp)` and exact `fx` case visual fidelity in PCSX2 should be validated per ticket with `F8` GPU screenshots!)*

---

## Suggested Tracer-Bullet Ticket Breakdown (`#11` .. `#15`)

### Ticket A — Reverse-Engineer & Map HUD Widget State + `fx[0..10]` Live Behavior
- **Scope:** Inspect `0x001D5A30..0x001D6580`, `0x001D7100..0x001D8C40`, and `*(-0x29D0($gp)) + player_idx*0xEA0 + 0x640` via static Capstone analysis + `live_mem.py` inspection during a retail power-up pickup.
- **Done When:** Exact offsets for (a) active HUD ring bead count/fill, (b) digit color index (`-0x29C0($gp)`), (c) icon UV selection (`0x001EE828`), and (d) safe `fx[1,2,7,8,9,10]` bitmasks + `DetachCarFX` pairs are documented in `docs/HANDOFF_TECHNICAL.md`.

### Ticket B — Sync Custom Power-Up Timers to Top-Right HUD Countdown (`1..5`)
- **Scope:** Update `tools/gameplay_patch.py` (`PU_Activate` / `PU_Activate_Ext` / `PU_Frame_Tick` + free dead cave `0x001109A0..0x00110AE0` if needed) so custom active power-ups drive the top-right countdown digit & 12-bead drain cleanly without crashing AI cars (`Car+0x0C6 != 1` guard!).
- **Done When:**
  - `python tools/build.py --verify` passes.
  - `test_run_pcsx2.py --full-race --require-pu grapple --close` passes (`0` fatals) AND GPU screenshot crop confirms the top-right digit counts down during an active custom power-up and disappears cleanly on expiry.

### Ticket C — Distinct Per-Power-Up HUD Tint / Icon Mapping
- **Scope:** Hook HUD draw selection (`0x001D8D30` / `0x001D7060` or widget color slot) keyed by `CarPuState.active_id` (`1..5`) so each custom power-up shows a distinct badge color / icon instead of sharing the single retail purple/orange shockwave look.
- **Done When:** Screenshots of active IDs `1`, `3`, `4`, `5` show visibly distinct top-right HUD ring/digit colors.

### Ticket D — Distinct 3D Car Body FX & Zero-Leak `DetachCarFX` Lifecycle
- **Scope:** Wire distinct `AttachCarFX(Car*, fx_id)` visuals for all 5 power-ups (including translucent/ghosted Phase Ghost & Gravity Slam touchdown glow) and enforce symmetric `DetachCarFX(Car*, mask)` on expiry and lap/race reset.
- **Done When:**
  - Live telemetry + sequential F8 screenshots show each power-up's car FX turning ON at fire and returning to normal car appearance immediately when the timer reaches `0`.

### Ticket E — Final v0.4 Integration Race & Optional `DA4` Name Polish
- **Scope:** (Optional stretch) Replace `DA4` FE `"Unknown"` display string with `"Midnight Touge"` if string table fits cleanly; bump `MOD_VERSION` in `tools/build.py` & `play_mod.ps1` to `0.4.0`; run full 3-lap verification on `DA4.TRK` and `DA2.TRK` (`--timeout 400 --close`), update `README.md`, and push cleanly.
- **Done When:** Full 3-lap race passes with all 5 custom power-ups verified active, HUD countdown + visuals confirmed in `dist/race_shots/*.png`, and `.rrmpatch` round-trip passes.
