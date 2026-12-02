# Panduan Handoff & Prompt Siap-Pakai untuk Agent Berikutnya (`DeepSeek v4.1 Flash`)

Dokumen ini berisi ringkasan teknis dalam Bahasa Indonesia agar kamu bisa memindahkan pekerjaan mod **Rumble Racing PS2 (`v0.3.0` -> `v0.4.0`)** ke model **DeepSeek v4.1 Flash** dengan konteks penuh, pendekatan kerja yang sama, dan sistem **background auto-testing PCSX2** yang tetap berjalan otomatis.

---

## 1. Apa yang Sudah Beres (`v0.3.0` — Verified Clean on `main`)

Seluruh milestone **v0.3** (Issues `#2`–`#10`) sudah selesai, terverifikasi full 3-lap race di PCSX2, dan tersinkron di `origin/main`:
- **Pipeline Non-Destruktif (`tools/build.py`):** Membangun `dist/rumble_mod_test.bin` + `.cue` + `dist/rumble_mod.rrmpatch` dari `01_master/` tanpa merusak disc asli.
- **5 Custom Power-Ups (`IDs 1..5`, `mask=0x1f`):**
  1. *Slipstream Grapple* (`ID 1`)
  2. *Gravity Slam* (`ID 2`)
  3. *Stunt Overclock* (`ID 3`)
  4. *Turbo Leech* (`ID 4`)
  5. *Phase Ghost* (`ID 5`)
- **Solid Obstacles (`16` objek)** & **Trek Baru *Midnight Touge Drift* (`DA4.TRK`)** lengkap dengan physics drift boost.
- **Launcher Windows 1-Klik:** `play_mod.ps1` / `play_mod.bat` sudah diperbaiki & diverifikasi.

---

## 2. Fokus Berikutnya (`v0.4.0`)

Saat ini seluruh 5 power-up kustom bekerja secara mekanis, tetapi **belum memiliki tampilan HUD countdown kanan atas & efek visual bodi mobil yang unik per power-up**:
- Target v0.4 ada di [v04_hud_and_visuals_spec.md](file:///c:/Users/renoa/dev/Projects/Fun%20Project%20Modding/docs/v04_hud_and_visuals_spec.md):
  1. Menyinkronkan durasi aktif power-up kustom ke **cincin 12-titik + angka timer kanan atas HUD** (`1200 ticks = 1 detik`, renderer di `0x001D6580..0x001D9000`).
  2. Memberi **warna/ikon HUD berbeda** (`0x001EE828` / `-0x29C0($gp)`) dan **efek 3D bodi mobil berbeda** (`AttachCarFX 0x00146440` + cleanup wajib `DetachCarFX 0x00146950`) untuk masing-masing dari 5 power-up kustom.

---

## 3. Kenapa Background Auto-Testing PCSX2 Bisa Berjalan Mulus (Jangan Sampai Hilang!)

Salah satu hal paling penting yang harus dipertahankan agent berikutnya adalah script [test_run_pcsx2.py](file:///c:/Users/renoa/dev/Projects/Fun%20Project%20Modding/tools/test_run_pcsx2.py):
1. **Tanpa input manual:** ELF patch otomatis skip pilihan bahasa & FMV (`fast_boot`), masuk balapan Single Race otomatis (`auto_race_showcase` di `0x00167CD0`), dan menyerahkan setir Player 1 + pemakaian power-up ke AI bawaan engine (`V_P1_AUTODRIVE_FN` + `V_P1_PU_AUTOFIRE`).
2. **Verifikasi EE RAM Langsung (`live_mem.py`):** Script membaca memori 32 MB PS2 langsung dari proses `pcsx2-qt.exe` di Windows via `ReadProcessMemory` — membuktikan patch kode & data benar-benar aktif di RAM tanpa freeze emulator.
3. **Telemetry Nyata + Target Power-Up:** Memantau lap, ranking, tabrakan obstacle, serta counter fire/tick kelima power-up (`0x0010D5C0`). Fitur `--require-pu grapple` (atau sementara menyetel `enabled_mask` ke 1 bit di `mods/gameplay.yaml`) memungkinkan pengujian 1 power-up secara cepat tanpa menunggu RNG lama.
4. **Screenshot GPU Otomatis (`winfocus.py`):** Mengambil fokus PCSX2 sebentar dengan `AttachThreadInput` untuk memicu snapshot GPU `F8` di milestone balapan, memverifikasi layar tidak hitam, dan menyimpan PNG ke `dist/race_shots/` agar agent bisa mengecek hasil visualnya sendiri.

---

## 4. Prompt Copy-Paste untuk `DeepSeek v4.1 Flash`

Copy dan tempel seluruh isi blok di bawah ini saat memulai sesi baru dengan **DeepSeek v4.1 Flash** di workspace yang sama:

````markdown
Kamu melanjutkan proyek modding **Rumble Racing PS2 (`SLES-50120` PAL)** di workspace Windows lokal ini (`c:\Users\renoa\dev\Projects\Fun Project Modding`).

Sebelum menyentuh file apa pun, WAJIB baca 3 dokumen utama ini berurutan:
1. `AGENTS.md` (aturan shell PowerShell 5.1, git IPv4 `-4`, dan daftar **file kanonik vs 120+ script legacy** yang harus diabaikan)
2. `docs/HANDOFF_TECHNICAL.md` (arsitektur pipeline, cara kerja background PCSX2 auto-testing, peta lengkap code cave v0.3, sisa dead cave, serta hasil reverse-engineering HUD timer `0x001D6580..0x001D9000` & `AttachCarFX/DetachCarFX`)
3. `docs/v04_hud_and_visuals_spec.md` (rencana teknis & breakdown tiket v0.4: sinkronisasi HUD countdown kanan atas + visual/tint & 3D FX berbeda untuk 5 custom power-up)

Aturan kerja wajib yang harus kamu ikuti:
1. **Hanya edit file kanonik** (`mods/*.yaml`, `tools/build.py`, `tools/gameplay_patch.py`, `tools/test_run_pcsx2.py`, dll.). Jangan pakai script riset lama di `tools/`.
2. **Jangan pernah mengarang alamat/offset ELF atau hasil test:** kalau butuh memeriksa instruksi MIPS di luar yang sudah tercatat di `docs/HANDOFF_TECHNICAL.md`, tulis script `.py` sementara menggunakan `capstone` terhadap `02_derived/raw/SLES_501.20` (`file_offset = 0x100 + (vaddr - 0x00100000)`). Pastikan setiap cave di `tools/gameplay_patch.py` memiliki `_expect_u32()` guard dan assert batas ukuran cave, serta `SLES_501.20` tetap tepat `998,120` bytes.
3. **Wajib jalankan background PCSX2 verification setiap selesai 1 irisan perubahan:**
   - `python tools/build.py --verify`
   - `python tools/test_run_pcsx2.py --full-race --timeout 400 --close` (bisa pakai `--require-pu <nama>` atau test cepat 1 bit di `mods/gameplay.yaml` saat menguji per-powerup, lalu kembalikan `enabled_mask: 0x1f` di akhir).
   - Buka dan cek langsung screenshot PNG hasil tangkapan di `dist/race_shots/` sebelum menyatakan visual sudah beres.
4. **Komunikasi ke user pakai Bahasa Indonesia** yang ringkas dan mudah di-scan, sedangkan komentar kode & dokumentasi teknis tetap Bahasa Inggris.

Tugas pertamamu sekarang:
Konfirmasi kamu sudah membaca ketiga dokumen di atas, rangkum singkat pemahamanmu soal batas cave yang tersisa + arsitektur HUD timer `0x001D6580..0x001D9000`, lalu tanyakan apakah kita langsung membuat issue GitHub untuk v0.4 (`Ticket A..E`) dan mulai dari **Ticket A** (verifikasi live offset HUD widget & `fx[0..10]` di PCSX2).
````
