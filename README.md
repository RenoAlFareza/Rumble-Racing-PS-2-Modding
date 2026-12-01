# Rumble-Racing-PS-2-Modding

Binary modding suite, texture/track tools, and PCSX2 automation for **Rumble Racing (`SLES-50120` PAL)**.

## Mod v0.2.0 Features
- **Total Unlock:** All 15 tracks and all 36 vehicles unlocked out of the box.
- **Nightmare AI:** Rebalanced Single Race and Championship AI difficulty tiers (above 100% on *No Mercy*).
- **Vanilla+ Car Balance:** Tuned archetype physics and UI stats via `mods/cars/balance.yaml`.
- **Custom Rookie Liveries (Class A):** Custom repacked `TXF` liveries for **Widow Maker**, **The Banger**, and **Gamecus**.
- **The Gauntlet (`DA2.TRK`) Cyber Storm + Chaos Remix:** Midnight neon palette recolor and 76 slalom/obstacle/power-up placements snapped to the collision mesh.
- **Built-in P1 AI Auto-Drive & Auto-Race Showcase:** Skips initial prompts and lets Player 1 race automatically via native engine AI (`mods/gameplay.yaml`).

## Repository Layout
- `docs/` — Reverse-engineered PS2 format specs, ELF memory map, and test checklist.
- `mods/` — Declarative YAML configs (`gameplay.yaml`, `cars/balance.yaml`, `tracks/gauntlet_chaos/config.yaml`) and custom PNG liveries.
- `tools/` — Python toolkit for ISO9660 patching, EA FourCC/LZ handling, PS2 `TXF` textures, MIPS ELF code caves, and live PCSX2 RAM verification.
- `play_mod.bat` / `play_mod.ps1` — 1-click PCSX2 launcher for Windows.

## Quick Start
1. Place your own legal PAL disc dump at:
   `01_master/Rumble Racing (Europe) (En,Fr,De).bin`
2. Build and verify the modded disc image:
   ```powershell
   python tools/build.py --verify
   ```
3. Launch directly in PCSX2 via `play_mod.bat` (or `.\play_mod.ps1 -Vanilla` to compare with the unmodded master).

> **Legal Notice:** No copyrighted retail PS2 game images, binaries, or extracted assets are included in this repository.
