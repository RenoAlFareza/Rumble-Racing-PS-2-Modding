> [!NOTE]
> **Adaptasi Workspace Aktif (`PAL SLES-50120`):**
> Proyek ini disesuaikan dari target awal NTSC-U (`SLUS-20174`) ke disc master yang tersedia di workspace ini:
> - **Target Game:** *Rumble Racing* (EA Redwood Shores, 2001) — **PS2 PAL Europe (`SLES-50120`, En/Fr/De)** (`BOOT2 = cdrom0:\SLES_501.20;1`, `VMODE = PAL`).
> - **Master Disc Image:** `01_master/Rumble Racing (Europe) (En,Fr,De).bin` (MODE2/2352, 697,972,464 bytes, 296,757 sectors) + `.cue`.
> - **Integrasi Workspace:** Mempertahankan folder riset `01_master/`, `02_derived/`, `03_lab/rumble-racing-re/`, dan script riset lama di `tools/`, sambil menambahkan pipeline builder bersih (`iso_tool.py`, `fourcc.py`, `ps2_tex.py`, `glbldata.py`, `car_stats.py`, `build.py`), folder `mods/`, `docs/`, `dist/`, dan `.gitignore`.

---

# 🏁 Master Plan Modding: *Rumble Racing* PS2 (`SLES-50120` PAL / Ref: `SLUS-20174`)

Dokumen ini adalah blueprint lengkap untuk membangun proyek modding **Rumble Racing (2001)** versi PS2 secara bertahap, terstruktur, dan non-destruktif—menjaga esensi arcade klasik game aslinya sambil membuka jalan menuju map dan mobil custom penuh.

---

## 1. Konteks Proyek & Keputusan Terkunci

- **Target Game:** *Rumble Racing* (EA Redwood Shores, 2001) — **PS2 PAL (`SLES-50120`)** di workspace ini (referensi lintas versi: NTSC-U `SLUS-20174`).
- **Status Awal:** Sudah memiliki image `.bin`/`.cue` bersih di `01_master/` beserta riset awal `.TRK` & ELF di `tools/` dan `03_lab/rumble-racing-re/`.
- **Target Platform (Hybrid):** *Develop & debug* cepat di **PCSX2**, namun hasil akhir berupa disc image dan patch valid yang tetap kompatibel dengan **hardware PS2 asli (OPL)** maupun emulator PC/Android (wajib patuh batas **32 MB EE RAM** dan **4 MB GS VRAM**).
- **Guardrail Esensi Utama (*Feel Arcade & Stunt-to-Boost*):** Handling drift ringan, kontrol *flip/roll* di udara, serta ritme lompatan besar untuk mengisi turbo tidak boleh rusak oleh perubahan stat mobil maupun desain lintasan baru.
- **Filosofi Rebalance (*Vanilla+ Balance*):** Karakter mobil ikonik (*Vortex*, *Interceptor*, *Gamecus*, dll.) tetap dipertahankan; mobil yang kurang terpakai di-buff agar kelas **Rookie / Pro / Elite** lebih kompetitif; varian atau mobil baru mendapat peran unik (misalnya spesialis *stunt* atau *drift*).
- **Tech Stack:** **1 Runtime Python** (`rumble-mod-builder` di `tools/`) untuk unpack/repack container FourCC (`.TRK`, `GLBLDATA.PS2`), konversi tekstur PS2, patch stat, helper Blender, serta rebuild disc & patch distribusi. Source `03_lab/rumble-racing-re` (Go) dipakai sebagai referensi & *cross-validator* format biner.
- **Asset Workflow (Hybrid):** Modeling & layout 3D di **Blender (`glTF`)** + edit tekstur **PNG**, dibantu script Python untuk generasi ramp, validasi collision, dan konversi format PS2.
- **Build & Distribusi (Non-Destructive):** Repo Git bersih tanpa file disc/aset berhak cipta. Satu perintah build (`python tools/build.py`) menghasilkan **disc image tes lokal (`dist/rumble_mod_test.bin/.cue`)** sekaligus patch distribusi (`.xdelta` jika `xdelta3` tersedia, atau `.rrmpatch` lossless).

> [!IMPORTANT]
> **Catatan Fakta Riset (`SLES-50120` / `SLUS-20174`):** Game memiliki **15 trek bawaan playable** (ditambah slot cut `DA4.TRK` yang masih tercantum di tabel ELF). Trek yang langsung terbuka sejak awal adalah 3 trek **Rookie Cup** (*True Grits*, *Flip Out*, *Car Go*), sedangkan *Sun Burn* ada di Pro Cup dan *Circus Minimus* di EA Elite Cup. Karena itu, mod awal & **Stage 1 Remix** diarahkan ke mobil/trek Rookie agar siklus *edit → repack → tes* langsung jalan tanpa perlu save-file unlock.

### Daftar 15 Trek Bawaan

| Cup | Daftar Trek | Status Awal |
| :--- | :--- | :--- |
| **Rookie Cup** | 1. True Grits (`SE1`), 2. Flip Out (`DA1`), 3. Car Go (`MP2`) | Terbuka dari awal |
| **Pro Cup** | 4. So Refined (`BL1`), 5. Passing Through (`MA1`), 6. Sun Burn (`BB1`), 7. Falls Down (`MA2`) | Perlu unlock progresi |
| **Elite Cup** | 8. The Gauntlet (`DA2`), 9. Touch and Go (`MP1`), 10. Surf and Turf (`BB2`), 11. Coal Cuts (`BL2`) | Perlu unlock progresi |
| **EA Elite Cup** | 12. Wild Kingdom (`DA3`), 13. Over Easy (`SE2`), 14. Outer Limits (`JT2`), 15. Circus Minimus (`JT1`) | Perlu unlock progresi |

---

## 2. Struktur Direktori Workspace

```text
Fun Project Modding/
├── .gitignore
├── rumble_racing_mod_plan.md       # Dokumen plan ini
├── 01_master/                      # [GITIGNORED] Master BIN/CUE SLES-50120
├── 02_derived/                     # [GITIGNORED] Ekstrak & hasil riset awal
├── 03_lab/
│   └── rumble-racing-re/           # Referensi parser Go (mattbruv/rumble-racing-re)
├── tools/                          # Package Python builder + script riset
│   ├── iso_tool.py                 # Audit, extract, patch & rebuild MODE2/2352 disc
│   ├── fourcc.py                   # Parser & encoder FourCC EA (.TRK / GLBLDATA.PS2)
│   ├── ps2_tex.py                  # Konverter PNG <-> PS2 TXF (CLUT/Swizzle/Alpha)
│   ├── glbldata.py                 # Asset manager GLBLDATA.PS2 (37 car stream groups)
│   ├── car_stats.py                # Ekstraktor & patcher tabel stat mobil SLES_501.20
│   └── build.py                    # Entrypoint 1-command build (Test BIN/CUE + Patch)
├── mods/
│   ├── cars/
│   │   ├── balance.yaml            # Konfigurasi Vanilla+ stat rebalance
│   │   ├── liveries/               # Tekstur livery PNG baru + manifest.yaml
│   │   └── models/                 # Mesh mobil custom glTF (Fase 3)
│   └── tracks/
│       ├── stage1_remix/           # Definisi remix Stage 1 ("Stunt Overdrive")
│       └── mega_stunt_canyon/      # Aset map 3D custom Stage 2 (Fase 3)
├── docs/
│   ├── format_spec.md              # Dokumentasi struktur biner MODE2, FourCC, .TRK, TXF
│   ├── memory_map.md               # Alamat ELF SLES_501.20, tabel stat, tabel trek, LBA
│   └── test_checklist.md           # Daftar cek regresi PCSX2 & OPL
└── dist/                           # [GITIGNORED kecuali manifest] Test BIN/CUE & Patch
```

---

## 3. Arsitektur Pipeline Build

```mermaid
flowchart LR
    A["Clean BIN (SLES-50120)"] --> B["Audit & Extract"]
    B --> C["Apply Mods (Liveries TXF + Vanilla+ Car Stats)"]
    C --> D["FourCC Repack & Budget Check"]
    D --> E["MODE2/2352 BIN/CUE Patch"]
    E --> F["Test Disc (PCSX2 / OPL)"]
    E --> G["Distribution Patch (.xdelta / .rrmpatch)"]
```

---

## 4. Roadmap Eksekusi Detail (Fase 0 – Fase 4)

### 🔍 Fase 0 — Audit ISO, ELF & Round-Trip Invariance (Selesai Terkonsolidasi)
- Verifikasi `SYSTEM.CNF` (`BOOT2 = cdrom0:\SLES_501.20;1`, `VMODE = PAL`) dan SHA-256 master.
- Inventarisasi seluruh file ISO9660 dan pemetaan 15 `.TRK` + `FE2*.TRK` + `GLBLDATA.PS2`.
- Verifikasi relokasi ISO9660 MODE2/Form1 (`iso_edit.py` + `reloc_probe.py`) dan round-trip FourCC (`fourcc.py`).

### 🎨 Fase 1 — Pipeline Tekstur PS2 + Livery Mobil Baru & Vanilla+ Stat Rebalance
- Parser & encoder FourCC multi-stream (`fourcc.py` dengan alignment `SWVR` `0x6000` & update tabel `Ctos`).
- Konverter bidirectional PNG ↔ PS2 `TXF` (`ps2_tex.py`: `PSMT8`/`PSMT4`, `PSMCT16`/`PSMCT32`, CLUT swizzle, mipmaps `0..3`, alpha `0x00–0x80`, budget VRAM 4 MB).
- Ekstraksi & patcher tabel stat mobil `SLES_501.20` (`car_stats.py` + `mods/cars/balance.yaml`).
- 3 livery baru mobil starter Rookie (*Widow Maker*, *The Banger*, *Gamecus*) + `tools/build.py`.

### 🛣️ Fase 2 — Editor & Repacker `.TRK`: Stage 1 Remix (*"Stunt Overdrive"*)
- Target trek Rookie Cup (*Flip Out* `DA1.TRK` atau *True Grits* `SE1.TRK`).
- Bridge Blender `glTF` ↔ `.TRK` (`blender_bridge.py` + `trk_parser.py`).

### 🏔️ Fase 3 — Compiler 3D Penuh (`glTF` → `.TRK` & `GLBLDATA.PS2`): Map & Mobil Custom
- Map custom *Mega Stunt Canyon / Skyway* + 1–2 mobil 3D custom dengan Pre-Build Validator PS2.

### 🧬 Fase 4 (Stretch Goal) — Patch ELF MIPS (`SLES_501.20`) untuk Slot Map #16+
- Ekspansi tabel trek & slot `DA4.TRK` / slot baru #16+ di menu.

---

## 5. Risk Matrix & Guardrails Teknis PS2

| Risiko | Gejala | Mitigasi Teknis |
| :--- | :--- | :--- |
| **MODE2 Sector Header / Submode** | Emulator menolak membaca sektor hasil relokasi | Selalu tulis 12B sync, BCD MSF (+150), mode 2, subheader `0x08`/`0x89` EOR+EOF (`iso_tool.py`) |
| **`GLBLDATA.PS2` `SWVR` / `Ctos` Desync** | Game hang saat load model mobil | Pastikan tiap `SWVR` rata `0x6000` dan seluruh 111 entri `Ctos` diperbarui otomatis (`fourcc.py`) |
| **PS2 Texture Swizzle & Alpha** | Tekstur bergaris acak atau hitam/transparan | Gunakan `swizzle_clut_psmt8`, bit15=0 pada `PSMCT16`, non-zero opaque clamp, dan re-encode seluruh 4 mipmap |
| **RAM (32 MB) / VRAM (4 MB) Overflow** | Crash di OPL PS2 asli | Cek budget otomatis di `ps2_tex.py` & `build.py` |
| **ELF Physics Guardrail** | Feel drift atau stunt-to-boost rusak | Validasi rentang aman `lateral_grip`, `air_pitch`, `air_roll`, `drag`, `mass_lbs` di `car_stats.py` |
