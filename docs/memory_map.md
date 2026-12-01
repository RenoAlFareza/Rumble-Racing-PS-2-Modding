# Memory & Binary Map — `SLES_501.20` (PAL Europe)

Pemetaan alamat ELF Emotion Engine (MIPS R5900) dan LBA disc image untuk `01_master/Rumble Racing (Europe) (En,Fr,De).bin`.

---

## 1. Header ELF & Relasi Alamat (`SLES_501.20`)

- **Ukuran file ELF:** `998,120` bytes (`SHA-256: e1cb772b6f9f7f300f293f1b64e8d3f8e7c65ec35c42551cb44174651d80805d`)
- **Entry point:** `0x00100008`
- **Segment utama (`PT_LOAD[1]`):** `p_offset = 0x100`, `p_vaddr = 0x00100000`, `p_filesz = 0x0f3800`, `p_memsz = 0x14f800`
- **Register `$gp` (`.reginfo`):** `0x001f60f0`
- **Rumus Konversi Wajib:**
  - `file_offset = 0x100 + (vaddr - 0x00100000)`
  - `vaddr = 0x00100000 + (file_offset - 0x100)`

---

## 2. Tabel Sistem di ELF

| Struktur | File Offset | Virtual Address | Ukuran | Keterangan |
| :--- | :---: | :---: | :---: | :--- |
| **Car Name Strings** | `0x0eb4f8..0x0eb6df` | `0x001eb3f8..0x001eb5df` | — | 36 string nama mobil (`The Banger` .. `Vortex`) |
| **CarArchetypeExtra** | `0x0ebff0` | `0x001ebef0` | `14 × 4 B` | Dibaca getter `0x00176d2c` |
| **36-Car Metadata Table** | `0x0ef780` | `0x001ef680` | `36 × 28 B` | Metadata per mobil (nama, tier, model, archetype, tuning) |
| **CarTuningTable** | `0x0efde0` | `0x001efce0` | `12 × 32 B` | Dibaca di `0x0017f7c4` |
| **CarDrivetrainTable** | `0x0eff60` | `0x001efe60` | `2 × 116 B` | 29 `f32` per drivetrain (`0=Normal`, `1=Jet`); getter `0x0017f870` |
| **CarArchetypePhysics** | `0x0f0050` | `0x001eff50` | `14 × 56 B` | 14 `f32` parameter fisika per arketipe; getter `0x0017f890` |
| **Track Pointer Table** | `0x0f0600` | `0x001f0500` | `8 × 12 B` | 8 grup × 3 pointer (`group`, `trk1`, `trk2`), memuat `DA4.TRK` |
| **CarArchetypeUIStats** | `0x0f0930` | `0x001f0830` | `14 × 12 B` | 3 `f32` bar UI `[speed, accel, handling]`, dibaca di `0x001930c4..d8` |

### Layout Entri `36-Car Metadata Table` (`28 bytes`)
- `+0x00` (`u32`): pointer ke string nama mobil
- `+0x04` (`u8`): grup/tier internal (`1..6`)
- `+0x06` (`u8`): `model_idx` (`0..35` → indeks stream di `GLBLDATA.PS2`)
- `+0x0B` (`u8`): `drivetrain_idx` (`0` = Normal, `1` = Jet/Turbine)
- `+0x0C` (`u32`): `archetype_id` (`0..13` → indeks ke `CarArchetypePhysics` & `CarArchetypeUIStats`)
- `+0x14..+0x16` (`u8[3]`): `tuning_id` untuk kelas `[A/Rookie, B/Pro, C/Elite]`
- `+0x18` (`f32`): parameter skala/bobot tambahan

### Layout `CarArchetypePhysics` (`14 × f32 = 56 bytes`)
| Indeks `f32` | Offset | Nama Parameter | Catatan Nilai Retail |
| :---: | :---: | :--- | :--- |
| `0` | `+0x00` | `drag` | `0.019..0.056` (makin kecil = top speed makin tinggi) |
| `1` | `+0x04` | `engine_force` | `2118..12403` |
| `2` | `+0x08` | `accel_mult` | `0.208..0.480` |
| `3` | `+0x0C` | `lateral_grip` | `1.863..2.511` (pengaruh utama rasa drift) |
| `4` | `+0x10` | `handling_roll` | `0.128..0.390` |
| `5` | `+0x14` | `drift_response` | `0.393..0.783` |
| `6` | `+0x18` | `air_pitch` | `0.049..0.164` (kecepatan flip depan/belakang) |
| `7` | `+0x1C` | `air_roll` | `0.127..0.307` (kecepatan barrel roll) |
| `8` | `+0x20` | `mass_lbs` | `2309.5..3596.7` |
| `9` | `+0x24` | `inertia` | `0.25..2.50` |
| `10` | `+0x28` | `tail_drift` | `0.889..2.209` |
| `11` | `+0x2C` | `cog_x` | `0.0` atau `-0.081` |
| `12` | `+0x30` | `cog_y` | `0.0` atau `-0.021` |
| `13` | `+0x34` | `jet_thrust` | `10.0` (normal), `610.0` (`XXS-TOMCAT`), `1040.0` (`Thor`) |

---

## 3. Pemetaan Lengkap 36 Mobil (+1 Extra Unused di `GLBLDATA.PS2`)

| ELF Idx | Nama Mobil | `arch` | `GLBLDATA` Prefix | `txf` IDs (A/B/C) |
| :---: | :--- | :---: | :--- | :--- |
| `0` | The Banger | `3` | `MINI` (`car_idx 22`) | `10066, 10067, 10068` |
| `1` | Silver Streak | `2` | `COMPACT` (`car_idx 20`) | `10060, 10061, 10062` |
| `2` | Widow Maker | `0` | `STOCKCAR_1` (`car_idx 0`) | `10000, 10001, 10002` |
| `3` | Serpent | `0` | `STOCKCAR_3` (`car_idx 2`) | `10006, 10007, 10008` |
| `4` | Mantee | `8` | `MANTEE` (`car_idx 14`) | `10042, 10043, 10044` |
| `5` | Muscle Car | `13` | `SUPERBIRD_2` (`car_idx 19`) | `10057, 10058, 10059` |
| `6` | Tiberius | `2` | `SPORTS1` (`car_idx 24`) | `10072, 10073, 10074` |
| `7` | Maniac | `4` | `IMPALA_2` (`car_idx 13`) | `10039, 10040, 10041` |
| `8` | Van Go | `5` | `MINIVAN` (`car_idx 28`) | `10084, 10085, 10086` |
| `9` | Hog-en-ator | `12` | `TRUCK_HOGHOLLOW` (`car_idx 6`) | `10018, 10019, 10020` |
| `10` | Purple Haze | `1` | `TRUCK_ACME` (`car_idx 7`) | `10021, 10022, 10023` |
| `11` | Dragon | `0` | `STOCKCAR_6` (`car_idx 5`) | `10015, 10016, 10017` |
| `12` | Mandrake | `13` | `MANDRAKE` (`car_idx 10`) | `10030, 10031, 10032` |
| `13` | Maelstrom | `2` | `MAELSTROM_2` (`car_idx 27`) | `10081, 10082, 10083` |
| `14` | Cataclysm | `2` | `SPORTS2` (`car_idx 25`) | `10075, 10076, 10077` |
| `15` | Escargot | `3` | `MINI_2` (`car_idx 23`) | `10069, 10070, 10071` |
| `16` | El Diablo | `4` | `IMPALA` (`car_idx 12`) | `10036, 10037, 10038` |
| `17` | Road Kill | `4` | `LINCOLN59` (`car_idx 16`) | `10048, 10049, 10050` |
| `18` | Jolly Roger | `2` | `COMPACT_2` (`car_idx 21`) | `10063, 10064, 10065` |
| `19` | Malice | `8` | `MANTEE_2` (`car_idx 15`) | `10045, 10046, 10047` |
| `20` | Direwolf | `13` | `SUPERBIRD` (`car_idx 18`) | `10054, 10055, 10056` |
| `21` | Blue Devil | `2` | `MAELSTROM` (`car_idx 26`) | `10078, 10079, 10080` |
| `22` | Cobalt | `0` | `STOCKCAR_5` (`car_idx 4`) | `10012, 10013, 10014` |
| `23` | Revolution | `0` | `STOCKCAR_4` (`car_idx 3`) | `10009, 10010, 10011` |
| `24` | High Roller | `0` | `STOCKCAR_2` (`car_idx 1`) | `10003, 10004, 10005` |
| `25` | Stinger | `13` | `MANDRAKE_2` (`car_idx 11`) | `10033, 10034, 10035` |
| `26` | Buck Shot | `4` | `LINCOLN59CAMO` (`car_idx 17`) | `10051, 10052, 10053` |
| `27` | Sporticus | `12` | `TRUCK_EA_SPORTS` (`car_idx 8`) | `10024, 10025, 10026` |
| `28` | Gamecus | `1` | `TRUCK_EA_BIG` (`car_idx 9`) | `10027, 10028, 10029` |
| `29` | Van Itty | `5` | `MINIVAN_2` (`car_idx 29`) | `10087, 10088, 10089` |
| `30` | Redneck Rocket | `0` | `REDNECK` (`car_idx 30`) | `10090, 10091, 10092` |
| `31` | Thor | `9` | `JETCAR` (`car_idx 31`) | `10093, 10094, 10095` |
| `32` | Road Trip | `6` | `RVEE` (`car_idx 32`) | `10096, 10097, 10098` |
| `33` | Interceptor | `10` | `ROADCAPTAIN` (`car_idx 33`) | `10099, 10100, 10101` |
| `34` | XXS-TOMCAT | `7` | `ROCKETCAR` (`car_idx 34`) | `10102, 10103, 10104` |
| `35` | Vortex | `11` | `EXTRA1` (`car_idx 35`) | `10105, 10106, 10107` |
| *(unused)* | *(Extra 2)* | — | `EXTRA2` (`car_idx 36`) | `10108, 10109, 10110` |

---

## 4. LBA File Utama pada Master Disc

| Path Disc | LBA | Ukuran (bytes) | Sektor |
| :--- | ---: | ---: | ---: |
| `/SYSTEM.CNF` | `37` | `56` | `1` |
| `/SLES_501.20` | `38` | `998,120` | `488` |
| `/DATA/LOCSE/SE1.TRK` | `31,678` | `5,873,664` | `2,868` |
| `/DATA/LOCDA/DA1.TRK` | `73,185` | `2,899,968` | `1,416` |
| `/DATA/LOCMP/MP2.TRK` | `111,933` | `3,883,008` | `1,896` |
| `/GLBLDATA.PS2` | `282,543` | `28,803,072` | `14,064` |
