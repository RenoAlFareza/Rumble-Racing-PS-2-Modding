# Repository Agent Instructions (`Rumble-Racing-PS-2-Modding`)

Operational rules and canonical file map for AI coding agents continuing work on this **Rumble Racing PS2 (`SLES-50120` PAL)** modding project.

---

## 1. Environment & Shell Constraints (Windows)

- **Workspace root:** `c:\Users\renoa\dev\Projects\Fun Project Modding`
- **OS & Shell:** Windows PowerShell 5.1.
  - Do **NOT** chain commands with `&&` (PowerShell 5.1 rejects `&&`). Run separate commands or `;` with `$LASTEXITCODE` checks.
  - Always quote paths with spaces cleanly in PowerShell/Batch wrappers (e.g. ``"`"$TargetBin`""``).
  - For non-trivial Python one-liners, write a temporary `.py` script instead of fighting PowerShell quote/variable escaping.
- **Git & GitHub IPv4 Workaround:** This machine hits TLS resets on `github.com` / `api.github.com` over IPv6 NAT64 (`64:ff9b::`).
  - Push with: `git push -4 origin main`
  - For GitHub REST calls (`issues`, `comments`), use `curl.exe -4` with `gh auth token` (or Python invoking `curl.exe -4`) instead of bare `gh` commands if `gh` hangs/resets over IPv6.
- **Language Policy:** Write technical specs, code, docs, and ELF notes in **English**. Always respond to the user in **Indonesian** using crisp, scannable markdown (BLUF first, flat bullets, clickable `file:///` links).

---

## 2. Canonical Files vs Legacy Scratch Scripts

> **CRITICAL:** `tools/` contains **141 Python files**, ~120 of which are historical v0.1/v0.2 research or one-off exploration scripts (`walk.py`, `hud.py`, `build_mod.py`, `add_da4.py`, `verify_all.py`, etc.). **DO NOT edit or invoke legacy scripts unless inspecting them read-only.** Edit only the canonical pipeline files below.

### Canonical Configs & Assets (`mods/`)
- `mods/gameplay.yaml` — Declarative config for Total Unlock, Nightmare AI, Fast Boot, Solid Obstacles (`16` objects across `DA2`/`DA4`), `custom_powerups` (`IDs 1..5`), `player_ai_autopilot`, and `auto_race_showcase`.
- `mods/cars/balance.yaml` — Archetype/class physics & UI stats overrides for `SLES_501.20`.
- `mods/cars/liveries/manifest.yaml` — Custom livery PNG → `GLBLDATA.PS2` TXF index mapping (`10000`, `10027`, `10066`).
- `mods/tracks/gauntlet_chaos/config.yaml` — `DA2.TRK` (*The Gauntlet*) Cyber Storm palette & `CAct`/pickup/obstacle placement config.
- `mods/tracks/midnight_touge/config.yaml` — `DA4.TRK` (*Midnight Touge Drift*) custom neon route/palette/props & track physics overrides.

### Canonical Build, Binary & Automation Toolkit (`tools/`)
- `tools/build.py` — 1-command non-destructive disc builder (`--verify` runs round-trip checks & builds `.bin`, `.cue`, `.rrmpatch`, `build_manifest.json`).
- `tools/gameplay_patch.py` — Pure-Python MIPS R5900 assembler & dead-cave ELF patcher for `SLES_501.20` (`998,120` B exact size invariant).
- `tools/car_stats.py` — ELF stats/physics patcher + `vaddr_to_file()` + arcade guardrails.
- `tools/track_remix.py` — `DA2.TRK` & `DA4.TRK` FourCC track rebuilder (geometry, lighting, `CAct` actors, `SHOC` compression).
- `tools/glbldata.py` & `tools/ps2_tex.py` — `GLBLDATA.PS2` multi-stream container & PS2 `TXF` (`PSMT8`/`PSMT4`/`PSMCT16`/`PSMCT32` + GS CLUT swizzle).
- `tools/fourcc.py`, `tools/trk.py`, `tools/cact.py`, `tools/cnet.py`, `tools/gmd.py`, `tools/ground.py`, `tools/grpi.py`, `tools/grvx.py` — EA FourCC & `.TRK` sub-format codecs.
- `tools/iso_edit.py` & `tools/iso_tool.py` — `MODE2/2352` ISO9660 reader/repacker (supports file relocation & PVD update).
- `tools/live_mem.py` — Read-only Windows `ReadProcessMemory` EE RAM reader (`base + ee_addr`).
- `tools/winfocus.py` — `AttachThreadInput` foreground helper for reliable GS/GPU `F8` screenshots.
- `tools/test_run_pcsx2.py` — **Primary background PCSX2 integration runner** (`--full-race`, `--require-pu`, `--close`).
- `tools/locate_hud.py` — Offline PNG connected-component helper for locating bright HUD regions in screenshots.
- `play_mod.ps1` / `play_mod.bat` — Windows 1-click PCSX2 launcher (`-Vanilla` / `-DryRun` supported).

### Documentation (`docs/`)
- `docs/HANDOFF_TECHNICAL.md` — Deep architecture, background PCSX2 workflow, full v0.3 ELF memory map, and reverse-engineered v0.4 HUD timer + FX hooks.
- `docs/v04_hud_and_visuals_spec.md` — Ready-to-execute v0.4 spec & tracer-bullet ticket breakdown (create GitHub issues only when the user asks).
- `docs/NEXT_AGENT_PROMPT.md` — Onboarding prompt & Indonesian guide for handing off to the next agent.
- `docs/format_spec.md`, `docs/memory_map.md`, `docs/test_checklist.md` — Binary format reference and car metadata tables.

---

## 3. Core Engineering Invariants

1. **Non-Destructive Master:** Never modify `01_master/Rumble Racing (Europe) (En,Fr,De).bin` (`296,757` sectors, `697,972,464` bytes, SHA-256 `33cf628a074e531f49a58097d82146d5f832e0205299018b45085bd37d63f5c6`). All build outputs go to `dist/` and temp files to `extracted/`.
2. **Exact ELF Size (`998,120` B):** Never append sections to `SLES_501.20`. All custom code/data MUST fit inside verified dead caves with explicit `_expect_u32()` entry-guard assertions and byte-budget overflow checks (`vaddr -> file_offset = 0x100 + (vaddr - 0x00100000)`).
3. **Verify Before Declaring Done:** Every ticket change requires:
   - Offline gate: `python tools/build.py --verify`
   - Live PCSX2 EE RAM + full-race telemetry + screenshot gate: `python tools/test_run_pcsx2.py --full-race --timeout 400 --close`
   - Visual inspection: read captured PNGs in `dist/race_shots/` directly to confirm zero black/corrupt frames and intended HUD/VFX rendering.
4. **Atomic GitHub & Git Discipline:** Work ticket-by-ticket in tracer-bullet slices, verify offline + live, then commit cleanly with `git push -4 origin main`.
