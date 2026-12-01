# Format Specification — Rumble Racing PS2 (`SLES-50120`)

Dokumen ini merangkum seluruh spesifikasi biner yang telah diverifikasi terhadap master image PAL `01_master/Rumble Racing (Europe) (En,Fr,De).bin` dan referensi `03_lab/rumble-racing-re/`.

---

## 1. Disc Image (`MODE2/2352` `.bin`/`.cue`) & ISO9660

- **Master Image:** `Rumble Racing (Europe) (En,Fr,De).bin`
  - **Ukuran:** `697,972,464` bytes (`296,757` sektor × `2,352` bytes/sektor)
  - **SHA-256:** `33cf628a074e531f49a58097d82146d5f832e0205299018b45085bd37d63f5c6`
- **Layout 1 Sektor `MODE2/Form1` (2,352 bytes):**
  - `0x000..0x00B` (12 B): Sync pattern (`00 FF*10 00`)
  - `0x00C..0x00E` (3 B): BCD MSF (`minutes, seconds, frames`) dengan offset lead-in `+150` sektor (`lba + 150`)
  - `0x00F` (1 B): Mode byte (`0x02`)
  - `0x010..0x017` (8 B): Subheader (`00 00 08 00 00 00 08 00` untuk sektor normal; `00 00 89 00 00 00 89 00` EOR+EOF pada sektor terakhir file)
  - `0x018..0x817` (2,048 B): User data
  - `0x818..0x92F` (280 B): EDC/ECC tail
- **ISO9660 Directory Record & PVD:**
  - Setiap field multi-byte disimpan dua kali: **little-endian lalu big-endian** (`lba` di `+2..+9`, `size` di `+10..+17`).
  - PVD terletak di **LBA 16**: root directory record di `+156`, total volume space sectors (LE+BE) di `+80`.
  - **Status LBA vs ISO9660:** Terverifikasi oleh `tools/iso_edit.py` + `tools/reloc_probe.py` — game membaca file melalui path ISO9660 standar selama sektor relokasi memiliki header MODE2/Form1 + flag `0x89` yang valid dan PVD volume space diperbarui.

---

## 2. Container EA FourCC (`.TRK`, `FE2*.TRK`, `GLBLDATA.PS2`)

### 2.1 Chunk Top-Level & Grid `0x6000`
- **Header Chunk (8 bytes):** `[tag:4 ASCII reversed][total_size:u32 LE]` (termasuk 8 byte header), diikuti `[payload: total_size - 8]`.
- **Aturan Grid `0x6000` (24,576 bytes):**
  - Tidak ada chunk yang boleh melintasi batas `0x6000`.
  - `FILL` digunakan untuk mem-pad sisa ruang hingga kelipatan `0x6000`:
    - Jika `rem == 4`: hanya `4` byte bare tag `LLIF` (`FILL`) tanpa field size.
    - Jika `rem >= 8`: `LLIF` + `u32(rem)` + `rem - 8` byte padding.
    - *Catatan:* Di file retail `GLBLDATA.PS2`, `FE2*.TRK`, dan sebagian chunk `FILL` terdapat sisa byte buffer allocator (non-zero); validator round-trip membandingkan seluruh **chunk non-FILL** `(tag, offset, total, payload)`.
  - File selalu berakhir tepat di kelipatan `0x6000`.

### 2.2 Sub-chunk `SHOC` & Kompresi EA LZ
- **SHOC Payload:** `[8B unknown/zero][subtag:4 ASCII reversed][subdata...]`
  - **`SHDR`:** `unk:u32`, `assetFourCC:4 reversed`, `assetIndex:u32`, `totalDataSize:u32`, `tail:24B` (total 40B subdata).
  - **`SDAT`:** Raw uncompressed bytes (maksimum total chunk `8192` bytes, kelipatan 4).
  - **`Rdat`:** `outBufferSize:u32` + stream terkompresi EA LZ (maksimum total chunk `8192` bytes, kelipatan 4).

### 2.3 Multi-Stream Container (`GLBLDATA.PS2` & `FE2*.TRK`)
- `GLBLDATA.PS2` (`28,803,072` bytes) terbagi menjadi **112 grup `CTRL`**:
  - **Group 0 (`0x0000000..0x0114000`):** Aset global bersama — `RPNS`, `RLst #1`, audio (`Cshd`, `Cvkh`, `Cvkb`, `Ceng`), font (`sfn`), tabel seek (`Ctos`), `txf #0` (112 tekstur UI/efek bersama), `o3d` bersama, dan `Cctr`.
  - **Groups 1..111 (`SWVR` + `CTRL`):** Setiap stream mobil (37 mobil × 3 LOD/varian `A, B, C`) diawali oleh chunk **`SWVR`** yang **wajib berada tepat di offset kelipatan `0x6000`** (`offset % 0x6000 == 0`).
- **Struktur `Ctos` (`tTOS`) di Group 0:**
  - Header (16 bytes): `magic = b'SOTt'`, `size = u32` (`1348`), `ver = u32` (`1`), `count = u32` (`111`).
  - Entries (`111 × 12` bytes): `(offset_rel_to_G001: u32, stream_size_bytes: u32, unk: u32)`.
  - Setiap entri `i` wajib memenuhi `SWVR[i].offset == G001_base + Ctos[i].offset` dan ukuran total stream ke-`i` (hingga `SWVR[i+1]` atau EOF, selalu kelipatan `0x6000`) == `Ctos[i].stream_size_bytes`.
- **Struktur `RLst`:**
  - `count:u32`, diikuti `count × 32` bytes: `tag:4 reversed`, `resourceIndex:u32`, `name:24B null-padded ASCII`.

---

## 3. Format Tekstur PS2 (`TXF`)

Header 8 byte (`b'TXF \x05\x01\x00\x00'`), diikuti sub-chunk bertag `[tag:4 ASCII][size:u32 LE (tidak termasuk header 8B)][data]`:

1. **`HEAD` (16 bytes):**
   - `alloc_bytes:u16`, `total_textures:u16`, `clhe_count:u8`, `zthe_count:u8`, `head_ptr_count:u8`, `unused:u8`, lalu `head_ptr_count × u32` offset `ZTHE` dalam file `TXF`.
2. **`ZTHE` (`4 + tex_count × 0x48` bytes):**
   - `tex_count:u32` diikuti entri `0x48` (72) bytes per tekstur:
     - `+0x00..+0x2F`: 4 slot mipmap header × 12 bytes (`txda_offset:u32, unk:u16, height_px:u16, mem_alloc_res:u16, ram_dest_width:u16`).
     - `+0x30`: `TexelStorageFormat:u8` (`19 = PSMT8` 8bpp, `20 = PSMT4` 4bpp).
     - `+0x31`: `ImageCount:u8` (jumlah mipmap, mis. `4` untuk mobil: `512→256→128→64`, atau `1`).
     - `+0x34`: `TextureId:u16` (`2048` untuk livery utama mobil).
     - `+0x3E`: `BlockWidthPixels:u16` (lebar mip 0; mip `k` adalah `BlockWidthPixels >> k`).
     - `+0x44`: `CLUTHeaderIndex:u8`.
3. **`CLHE` (`N × 12` bytes):**
   - `clda_offset:u32`, `unk2:u16`, `vram_dest:u16`, `clut_size_lookup:u16` (`256` atau `16`), `pixel_format:u16` (`0 = PSMCT32`, `2 = PSMCT16`).
4. **`TXDA` & `CLDA`:**
   - **Livery Mobil (111 TXF, `10000..10110`):** Total `348,832` bytes per TXF, 1 tekstur (`id=2048`, `512×512`, `PSMT8`, `4` mipmaps `512/256/128/64`, `PSMCT16` CLUT 256 warna = 512 bytes).
   - **CLUT Swizzle (`PSMT8`):** 256 warna di-swizzle menggunakan pemetaan GS PS2 8×2 block (`mapLinearIndexToCoord` di `pstm8.go`). `PSMT4` (16 warna) disimpan linear.
   - **Pixel & Alpha:**
     - `PSMCT16`: Little-endian `u16` format `ABGR1555` (`r5 | g5<<5 | b5<<10`). Pada data retail `GLBLDATA.PS2`, **bit 15 selalu `0`** dan `0x0000` merepresentasikan transparan (`AEM`), sehingga piksel opaque gelap tidak boleh bernilai `0x0000`.
     - `PSMCT32`: `4` byte `RGBA` dengan skala alpha PS2 **`0x00..0x80`** (`0..128`) ↔ PNG **`0x00..0xFF`** (`0..255`).
   - **`PSMT4` Packing:** 2 piksel per byte / 8 nibble per `u32` little-endian (`(word >> (4 * (idx % 8))) & 0xF`).

---

## 4. Pemetaan 15 Trek Bawaan + Front-End (`SLES-50120`)

| Kode Internal | Path di Disc | Nama Trek | Cup | Ukuran (bytes) |
| :--- | :--- | :--- | :--- | ---: |
| `SE1` | `/DATA/LOCSE/SE1.TRK` | True Grits | Rookie Cup | 5,873,664 |
| `DA1` | `/DATA/LOCDA/DA1.TRK` | Flip Out | Rookie Cup | 2,899,968 |
| `MP2` | `/DATA/LOCMP/MP2.TRK` | Car Go | Rookie Cup | 3,883,008 |
| `BL1` | `/DATA/LOCBL/BL1.TRK` | So Refined | Pro Cup | 4,915,200 |
| `MA1` | `/DATA/LOCMA/MA1.TRK` | Passing Through | Pro Cup | 4,423,680 |
| `BB1` | `/DATA/LOCBB/BB1.TRK` | Sun Burn | Pro Cup | 3,489,792 |
| `MA2` | `/DATA/LOCMA/MA2.TRK` | Falls Down | Pro Cup | 5,185,536 |
| `DA2` | `/DATA/LOCDA/DA2.TRK` | The Gauntlet | Elite Cup | 3,489,792 |
| `MP1` | `/DATA/LOCMP/MP1.TRK` | Touch and Go | Elite Cup | 4,694,016 |
| `BB2` | `/DATA/LOCBB/BB2.TRK` | Surf and Turf | Elite Cup | 3,416,064 |
| `BL2` | `/DATA/LOCBL/BL2.TRK` | Coal Cuts | Elite Cup | 5,160,960 |
| `DA3` | `/DATA/LOCDA/DA3.TRK` | Wild Kingdom | EA Elite Cup | 2,211,840 |
| `SE2` | `/DATA/LOCSE/SE2.TRK` | Over Easy | EA Elite Cup | 5,332,992 |
| `JT2` | `/DATA/LOCJT/JT2.TRK` | Outer Limits | EA Elite Cup | 2,531,328 |
| `JT1` | `/DATA/LOCJT/JT1.TRK` | Circus Minimus | EA Elite Cup | 2,359,296 |
| `FE2` | `/DATA/FEND/FE2.TRK` (+ `_F`, `_G`) | Front End (EN/FR/DE) | UI / Menu | 37,330,944 |
| `DA4` *(cut)* | *(hanya di tabel ELF)* | Slot tersembunyi ke-16 | Cut content | — |
