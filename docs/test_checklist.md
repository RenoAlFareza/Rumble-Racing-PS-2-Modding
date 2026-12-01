# Test & Regression Checklist — PCSX2 & OPL (PS2 Hardware)

Daftar cek verifikasi untuk setiap build mod (`dist/rumble_mod_test.bin` / `.cue` & patch distribusi).

---

## 1. Automated Pre-Release Gates (`python tools/build.py --verify`)

- [ ] **Master Audit (`iso_tool.py`):** Serial `SLES_501.20`, `VMODE = PAL`, `296,757` sektor, seluruh 15 `.TRK` dan `GLBLDATA.PS2` terverifikasi.
- [ ] **FourCC Round-Trip (`fourcc.py`):** 15/15 trek `.TRK` identik byte-for-byte; `FE2*.TRK` dan `GLBLDATA.PS2` cocok 100% pada seluruh chunk non-FILL + offset `SWVR`/`Ctos`.
- [ ] **Texture & VRAM Check (`ps2_tex.py`):** Swizzle inverse identity lolos, mipmap `0..3` teregenerasi, bit 15 `PSMCT16` = 0, budget VRAM `< 4 MB`.
- [ ] **ELF Size & Guardrail (`car_stats.py`):** Ukuran `SLES_501.20` tetap `998,120` bytes; semua parameter fisika berada dalam batas guardrail arcade.
- [ ] **End-to-End Disc & Patch Round-Trip:** Re-ekstraksi `SLES_501.20` & `GLBLDATA.PS2` dari `dist/rumble_mod_test.bin` identik; apply patch ke master menghasilkan SHA-256 identik dengan `dist/rumble_mod_test.bin`.

---

## 2. Manual Playtest PCSX2 (Quick Smoke & Feel Check)

1. **Boot Disc:** Jalankan `dist/rumble_mod_test.cue` di PCSX2 → pastikan logo EA & layar pemilihan bahasa PAL muncul normal tanpa hang.
2. **Garasi & Livery Mobil Rookie:**
   - Masuk ke pemilihan mobil **Rookie Cup (Class A)**.
   - Cek **Widow Maker** (`txf 10000` — *Apex Cyber Cyan-Crimson*), **The Banger** (`txf 10066` — *Stunt Overdrive Gold-Obsidian*), dan **Gamecus** (`txf 10027` — *Sunset Rally Cobalt-Amber*).
   - Pastikan tekstur tajam dari jarak dekat maupun jauh (mipmaps 0–3 konsisten), tidak bergaris acak (*swizzle error*), dan bagian transparan/kaca tidak rusak.
3. **Stat UI & Feel Balapan (1–3 Lap di *True Grits* / *Flip Out*):**
   - Verifikasi stat bar UI *The Banger* meningkat sesuai `balance.yaml`.
   - Uji akselerasi start, *drift* di tikungan panjang, dan lompatan ramp besar:
     - *Flip/Roll* di udara harus mengisi bar turbo secara normal (*stunt-to-boost* tetap responsif).
     - Tidak ada audio stutter atau crash saat 6 mobil bertabrakan/mengaktifkan power-up.

---

## 3. OPL / Hardware PS2 Real Compatibility Check

- [ ] **File Format:** Konversi `.bin/.cue` ke `.iso` atau taruh di folder `CD/` OPL (atau test via PCSX2 mode hardware/strict timing).
- [ ] **Memory Budget:** Pastikan tidak ada tekstur flicker atau OOM saat 6 mobil tampil bersamaan di layar start & garis finish.
- [ ] **60Hz / PAL Timing:** Pastikan frame pacing stabil di mode PAL 50Hz/60Hz pilihan bahasa.
