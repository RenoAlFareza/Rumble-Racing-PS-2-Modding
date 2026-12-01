"""Bidirectional PNG <-> PS2 TXF texture converter with CLUT swizzle, alpha scaling, and VRAM checks."""

from __future__ import annotations

import argparse
import os
import struct
import sys
from dataclasses import dataclass

import numpy as np
from PIL import Image

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

# PS2 GS pixel storage modes
PSMCT32 = 0
PSMCT16 = 2
PSMT8 = 19
PSMT4 = 20

GS_VRAM_LIMIT = 4 * 1024 * 1024  # 4 MB PS2 GS VRAM
CAR_VRAM_LIMIT = 512 * 1024      # 512 KB budget per car TXF


def _psmt8_coord(linear_index: int) -> tuple[int, int]:
    """Map linear palette index 0..255 -> (x, y) in 16x16 CLUT block (pstm8.go)."""
    y_major = linear_index >> 6
    i_block = linear_index & 0x3F
    x_major = i_block >> 4
    x = ((x_major & 1) << 3) + (i_block & 0x07)
    y = (y_major << 2) + ((x_major >> 1) << 1) + ((i_block >> 3) & 1)
    return x, y


_PSMT8_PERM = [_psmt8_coord(i)[1] * 16 + _psmt8_coord(i)[0] for i in range(256)]


def swizzle_clut_psmt8(raw_entries: list[bytes]) -> list[bytes]:
    """Decode raw CLDA order -> logical palette index order (0..255)."""
    if len(raw_entries) != 256:
        raise ValueError(f"PSMT8 CLUT requires 256 entries, got {len(raw_entries)}")
    out = [b""] * 256
    for i, entry in enumerate(raw_entries):
        out[_PSMT8_PERM[i]] = entry
    return out


def unswizzle_clut_psmt8(logical_entries: list[bytes]) -> list[bytes]:
    """Encode logical palette index order -> raw CLDA storage order (0..255)."""
    if len(logical_entries) != 256:
        raise ValueError(f"PSMT8 CLUT requires 256 entries, got {len(logical_entries)}")
    return [logical_entries[_PSMT8_PERM[i]] for i in range(256)]


def decode_psmct16(entry: bytes) -> tuple[int, int, int, int]:
    """Decode 2-byte PS2 ABGR1555 -> RGBA8888 (0x0000 is transparent)."""
    px = struct.unpack("<H", entry)[0]
    r5 = px & 0x1F
    g5 = (px >> 5) & 0x1F
    b5 = (px >> 10) & 0x1F
    r = (r5 * 255) // 31
    g = (g5 * 255) // 31
    b = (b5 * 255) // 31
    a = 0 if px == 0 else 255
    return (r, g, b, a)


def encode_psmct16(rgba: tuple[int, int, int, int], force_transparent: bool = False) -> bytes:
    """Encode RGBA8888 -> 2-byte PS2 ABGR1555 with bit15=0 (AEM mode)."""
    r, g, b, a = rgba
    if force_transparent or a < 128:
        return b"\x00\x00"
    r5 = round(r * 31 / 255) & 0x1F
    g5 = round(g * 31 / 255) & 0x1F
    b5 = round(b * 31 / 255) & 0x1F
    px = r5 | (g5 << 5) | (b5 << 10)
    if px == 0:
        px = 0x0001  # Avoid accidental AEM black transparency on opaque pixels
    return struct.pack("<H", px)


def decode_psmct32(entry: bytes) -> tuple[int, int, int, int]:
    """Decode 4-byte PS2 RGBA (alpha 0x00..0x80) -> RGBA8888."""
    r, g, b, a_ps2 = entry[0], entry[1], entry[2], entry[3]
    a = min(255, round(a_ps2 * 255 / 128))
    return (r, g, b, a)


def encode_psmct32(rgba: tuple[int, int, int, int]) -> bytes:
    """Encode RGBA8888 -> 4-byte PS2 RGBA (alpha 0x00..0x80)."""
    r, g, b, a = rgba
    a_ps2 = min(128, round(a * 128 / 255))
    return bytes((r & 0xFF, g & 0xFF, b & 0xFF, a_ps2 & 0xFF))


@dataclass
class MipHeader:
    txda_offset: int
    unk: int
    height: int
    mem_alloc_res: int
    ram_dest_width: int


@dataclass
class ZTHETexture:
    zthe_chunk_idx: int
    entry_idx: int
    texel_fmt: int
    image_count: int
    tex_id: int
    width: int
    clut_idx: int
    mips: list[MipHeader]
    raw_entry: bytes


@dataclass
class CLHEEntry:
    clda_offset: int
    unk2: int
    vram_dest: int
    size_lookup: int
    pixel_fmt: int


class TXFContainer:
    """Parser and rebuilder for PS2 TXF texture containers."""

    def __init__(self, raw: bytes):
        if raw[:4] != b"TXF ":
            raise ValueError(f"Not a TXF container (magic={raw[:4]!r})")
        self.raw = raw
        self.header_prefix = raw[:8]
        self.subchunks: list[tuple[str, bytearray]] = []
        self.textures: list[ZTHETexture] = []
        self.clhes: list[CLHEEntry] = []
        self.txda_idx: int = -1
        self.clda_idx: int = -1
        self._parse()

    @classmethod
    def from_bytes(cls, raw: bytes) -> "TXFContainer":
        return cls(raw)

    def _parse(self) -> None:
        off = 8
        while off + 8 <= len(self.raw):
            tag = self.raw[off : off + 4].decode("latin-1")
            sz = struct.unpack_from("<I", self.raw, off + 4)[0]
            body = bytearray(self.raw[off + 8 : off + 8 + sz])
            idx = len(self.subchunks)
            self.subchunks.append((tag, body))

            if tag == "ZTHE":
                tex_count = struct.unpack_from("<I", body, 0)[0]
                for i in range(tex_count):
                    e_off = 4 + i * 0x48
                    td = bytes(body[e_off : e_off + 0x48])
                    img_cnt = td[0x31]
                    mips = []
                    for m in range(img_cnt):
                        tx_off, unk, bh, sres, rdw = struct.unpack_from("<IHHHH", td, m * 12)
                        mips.append(MipHeader(tx_off, unk, bh, sres, rdw))
                    self.textures.append(
                        ZTHETexture(
                            zthe_chunk_idx=idx,
                            entry_idx=i,
                            texel_fmt=td[0x30],
                            image_count=img_cnt,
                            tex_id=struct.unpack_from("<H", td, 0x34)[0],
                            width=struct.unpack_from("<H", td, 0x3E)[0],
                            clut_idx=td[0x44],
                            mips=mips,
                            raw_entry=td,
                        )
                    )
            elif tag == "CLHE":
                for i in range(len(body) // 12):
                    coff, u2, vram, lkp, pfmt = struct.unpack_from("<IHHHH", body, i * 12)
                    self.clhes.append(CLHEEntry(coff, u2, vram, lkp, pfmt))
            elif tag == "TXDA":
                self.txda_idx = idx
            elif tag == "CLDA":
                self.clda_idx = idx

            off += 8 + sz

    @property
    def txda(self) -> bytearray:
        return self.subchunks[self.txda_idx][1]

    @property
    def clda(self) -> bytearray:
        return self.subchunks[self.clda_idx][1]

    def get_texture(self, tex_id: int | None = None) -> ZTHETexture:
        if tex_id is None:
            return self.textures[0]
        for t in self.textures:
            if t.tex_id == tex_id:
                return t
        raise KeyError(f"Texture ID {tex_id} not found in TXF")

    def list_textures(self) -> list[dict]:
        out = []
        for t in self.textures:
            clhe = self.clhes[t.clut_idx]
            bpp = 1.0 if t.texel_fmt == PSMT8 else 0.5
            px_bytes = sum(int((t.width >> k) * m.height * bpp) for k, m in enumerate(t.mips))
            pal_colors = 256 if t.texel_fmt == PSMT8 else 16
            pal_bytes = pal_colors * (4 if clhe.pixel_fmt == PSMCT32 else 2)
            out.append(
                {
                    "tex_id": t.tex_id,
                    "width": t.width,
                    "height": t.mips[0].height if t.mips else 0,
                    "texel_fmt": "PSMT8" if t.texel_fmt == PSMT8 else "PSMT4",
                    "clut_fmt": "PSMCT32" if clhe.pixel_fmt == PSMCT32 else "PSMCT16",
                    "mips": t.image_count,
                    "clut_idx": t.clut_idx,
                    "vram_bytes": px_bytes + pal_bytes,
                }
            )
        return out

    def _read_palette(self, tex: ZTHETexture) -> np.ndarray:
        clhe = self.clhes[tex.clut_idx]
        n_colors = 256 if tex.texel_fmt == PSMT8 else 16
        px_bytes = 4 if clhe.pixel_fmt == PSMCT32 else 2
        pal_raw = bytes(self.clda[clhe.clda_offset : clhe.clda_offset + n_colors * px_bytes])
        entries = [pal_raw[i * px_bytes : (i + 1) * px_bytes] for i in range(n_colors)]
        if tex.texel_fmt == PSMT8:
            entries = swizzle_clut_psmt8(entries)
        decoder = decode_psmct32 if clhe.pixel_fmt == PSMCT32 else decode_psmct16
        return np.array([decoder(e) for e in entries], dtype=np.uint8)

    def decode_texture(self, tex_id: int | None = None, mip_level: int = 0) -> Image.Image:
        """Decode one texture (and mip level) to an RGBA Pillow Image."""
        tex = self.get_texture(tex_id)
        if mip_level >= len(tex.mips):
            raise IndexError(f"Mip level {mip_level} out of range ({len(tex.mips)} mips)")
        mip = tex.mips[mip_level]
        w = max(1, tex.width >> mip_level)
        h = mip.height
        n_px = w * h
        palette = self._read_palette(tex)

        if tex.texel_fmt == PSMT8:
            raw_idx = np.frombuffer(
                self.txda, dtype=np.uint8, count=n_px, offset=mip.txda_offset
            )
        elif tex.texel_fmt == PSMT4:
            words = np.frombuffer(
                self.txda, dtype="<u4", count=n_px // 8, offset=mip.txda_offset
            )
            shifts = (np.arange(8, dtype=np.uint32) * 4)[None, :]
            raw_idx = ((words[:, None] >> shifts) & 0xF).reshape(-1).astype(np.uint8)
        else:
            raise ValueError(f"Unsupported texel format: {tex.texel_fmt}")

        rgba = palette[raw_idx].reshape((h, w, 4))
        return Image.fromarray(rgba, mode="RGBA")

    def replace_texture(self, png_img: Image.Image, tex_id: int | None = None) -> None:
        """Encode RGBA image into target texture slot and regenerate ALL mipmaps."""
        tex = self.get_texture(tex_id)
        clhe = self.clhes[tex.clut_idx]
        target_w = tex.width
        target_h = tex.mips[0].height
        img = png_img.convert("RGBA")
        if img.size != (target_w, target_h):
            raise ValueError(
                f"Image size {img.size} != target TXF slot {(target_w, target_h)}"
            )

        n_colors = 256 if tex.texel_fmt == PSMT8 else 16
        arr = np.asarray(img, dtype=np.uint8)

        # Quantize palette cleanly, keeping index 0 as transparent 0x0000 for PSMCT16
        if clhe.pixel_fmt == PSMCT16:
            alpha_mask = arr[:, :, 3] < 128
            rgb_img = Image.fromarray(arr[:, :, :3], mode="RGB")
            q = rgb_img.quantize(
                colors=n_colors - 1, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE
            )
            q_pal = q.getpalette()[: (n_colors - 1) * 3]
            pal_rgba = [(0, 0, 0, 0)]
            for i in range(n_colors - 1):
                r = q_pal[i * 3] if i * 3 < len(q_pal) else 0
                g = q_pal[i * 3 + 1] if i * 3 + 1 < len(q_pal) else 0
                b = q_pal[i * 3 + 2] if i * 3 + 2 < len(q_pal) else 0
                pal_rgba.append((r, g, b, 255))
            mip0_idx = np.asarray(q, dtype=np.uint8) + 1
            mip0_idx[alpha_mask] = 0
            raw_entries = [
                encode_psmct16(c, force_transparent=(i == 0))
                for i, c in enumerate(pal_rgba)
            ]
        else:
            q = img.quantize(
                colors=n_colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
            )
            raw_pal = q.getpalette("RGBA")[: n_colors * 4]
            pal_rgba = [
                tuple(raw_pal[i * 4 : i * 4 + 4]) if i * 4 + 3 < len(raw_pal) else (0, 0, 0, 0)
                for i in range(n_colors)
            ]
            mip0_idx = np.asarray(q, dtype=np.uint8)
            raw_entries = [encode_psmct32(c) for c in pal_rgba]

        if tex.texel_fmt == PSMT8:
            raw_entries = unswizzle_clut_psmt8(raw_entries)

        pal_bytes = b"".join(raw_entries)
        self.clda[clhe.clda_offset : clhe.clda_offset + len(pal_bytes)] = pal_bytes

        # Re-encode mip 0..N-1 using the unified CLUT
        pal_arr = np.array(pal_rgba, dtype=np.int32)
        for k, mip in enumerate(tex.mips):
            mw = max(1, tex.width >> k)
            mh = mip.height
            if k == 0:
                idx_map = mip0_idx.reshape(-1)
            else:
                m_img = img.resize((mw, mh), Image.Resampling.LANCZOS)
                m_arr = np.asarray(m_img, dtype=np.int32).reshape(-1, 4)
                idx_map = _nearest_palette_indices(
                    m_arr, pal_arr, transparent_zero=(clhe.pixel_fmt == PSMCT16)
                )

            if tex.texel_fmt == PSMT8:
                raw_texels = idx_map.astype(np.uint8).tobytes()
            elif tex.texel_fmt == PSMT4:
                words = idx_map.astype(np.uint32).reshape(-1, 8)
                shifts = (np.arange(8, dtype=np.uint32) * 4)[None, :]
                packed = np.bitwise_or.reduce(words << shifts, axis=1).astype("<u4")
                raw_texels = packed.tobytes()
            else:
                raise ValueError(f"Unsupported texel format: {tex.texel_fmt}")

            self.txda[mip.txda_offset : mip.txda_offset + len(raw_texels)] = raw_texels

    def to_bytes(self) -> bytes:
        out = bytearray(self.header_prefix)
        for tag, body in self.subchunks:
            out += tag.encode("latin-1")
            out += struct.pack("<I", len(body))
            out += body
        return bytes(out)


def _nearest_palette_indices(
    pixels_rgba: np.ndarray,
    pal_rgba: np.ndarray,
    transparent_zero: bool = True,
) -> np.ndarray:
    """Fast chunked nearest-color lookup returning uint8 palette indices."""
    n = pixels_rgba.shape[0]
    out = np.empty(n, dtype=np.uint8)
    if transparent_zero:
        search_pal = pal_rgba[1:, :3]
        alpha = pixels_rgba[:, 3]
        for s in range(0, n, 16384):
            e = min(n, s + 16384)
            rgb = pixels_rgba[s:e, :3]
            d2 = np.sum((rgb[:, None, :] - search_pal[None, :, :]) ** 2, axis=2)
            idx = np.argmin(d2, axis=1).astype(np.uint8) + 1
            idx[alpha[s:e] < 128] = 0
            out[s:e] = idx
    else:
        for s in range(0, n, 16384):
            e = min(n, s + 16384)
            px = pixels_rgba[s:e]
            d2 = np.sum((px[:, None, :] - pal_rgba[None, :, :]) ** 2, axis=2)
            out[s:e] = np.argmin(d2, axis=1).astype(np.uint8)
    return out


def replace_texture_in_txf(
    txf_bytes: bytes,
    png_img: Image.Image,
    tex_id: int | None = None,
) -> bytes:
    """Functional helper: decode TXF, replace target texture + mipmaps, return TXF bytes."""
    txf = TXFContainer.from_bytes(txf_bytes)
    txf.replace_texture(png_img, tex_id=tex_id)
    out = txf.to_bytes()
    if len(out) != len(txf_bytes):
        raise AssertionError(f"TXF size changed ({len(txf_bytes)} -> {len(out)})")
    return out


def estimate_vram_usage(txf_bytes_list: list[bytes]) -> dict:
    """Compute total PS2 GS VRAM footprint across a set of TXF containers."""
    total_vram = 0
    per_txf = []
    for raw in txf_bytes_list:
        txf = TXFContainer.from_bytes(raw)
        tex_vram = sum(t["vram_bytes"] for t in txf.list_textures())
        total_vram += tex_vram
        per_txf.append(tex_vram)
    return {
        "txf_count": len(txf_bytes_list),
        "total_vram_bytes": total_vram,
        "limit_bytes": GS_VRAM_LIMIT,
        "within_4mb_budget": total_vram < GS_VRAM_LIMIT,
        "per_txf_bytes": per_txf,
    }


def selftest(glbldata_path: str) -> bool:
    """Run unit + integration self-tests on CLUT swizzle, PSMCT16/32, mipmaps, and VRAM."""
    import fourcc

    # 1. Swizzle inverse identity
    sample = [bytes([i, (i * 3) & 0xFF]) for i in range(256)]
    assert unswizzle_clut_psmt8(swizzle_clut_psmt8(sample)) == sample
    print("  [PASS] PSMT8 CLUT swizzle inverse identity (256 entries)")

    # 2. Alpha 0x00..0x80 <-> 0x00..0xFF and PSMCT16 bit15=0
    assert decode_psmct32(encode_psmct32((10, 20, 30, 255))) == (10, 20, 30, 255)
    assert encode_psmct32((10, 20, 30, 255))[3] == 0x80
    px16 = encode_psmct16((0, 0, 0, 255))
    assert px16 != b"\x00\x00" and (struct.unpack("<H", px16)[0] & 0x8000) == 0
    assert encode_psmct16((12, 34, 56, 0)) == b"\x00\x00"
    print("  [PASS] PSMCT16 bit15=0 AEM & PSMCT32 alpha 0x80 scaling")

    buf = open(glbldata_path, "rb").read()

    # 3. Car TXF 10000 (PSMT8 + PSMCT16 + 4 mipmaps)
    txf_car = fourcc.extract_resource(buf, "txf ", 10000)
    c_obj = TXFContainer.from_bytes(txf_car)
    img0 = c_obj.decode_texture(2048, mip_level=0)
    assert img0.size == (512, 512)
    rebuilt_car = replace_texture_in_txf(txf_car, img0, tex_id=2048)
    assert len(rebuilt_car) == len(txf_car)
    c2 = TXFContainer.from_bytes(rebuilt_car)
    for m in range(4):
        assert c2.decode_texture(2048, mip_level=m).size == (512 >> m, 512 >> m)
    arr_diff = np.abs(
        np.asarray(img0, dtype=np.int16) - np.asarray(c2.decode_texture(2048, 0), dtype=np.int16)
    ).mean()
    print(f"  [PASS] TXF 10000 PSMT8/PSMCT16 4-mip round-trip (mean diff={arr_diff:.2f}/255)")

    # 4. Shared TXF 0 (PSMT4 + PSMCT32)
    txf0 = fourcc.extract_resource(buf, "txf ", 0)
    s_obj = TXFContainer.from_bytes(txf0)
    slot = s_obj.list_textures()[0]
    img_ui = s_obj.decode_texture(slot["tex_id"], 0)
    rebuilt0 = replace_texture_in_txf(txf0, img_ui, tex_id=slot["tex_id"])
    assert len(rebuilt0) == len(txf0)
    print(f"  [PASS] TXF 0 ({slot['texel_fmt']}/{slot['clut_fmt']} id={slot['tex_id']}) round-trip")

    # 5. VRAM budget check (TXF 0 + 6 active cars in a race)
    active = [txf0] + [fourcc.extract_resource(buf, "txf ", 10000 + i * 3) for i in range(6)]
    vram = estimate_vram_usage(active)
    assert vram["within_4mb_budget"]
    print(
        f"  [PASS] VRAM budget (TXF 0 + 6 cars): {vram['total_vram_bytes']:,} / "
        f"{vram['limit_bytes']:,} bytes ({vram['total_vram_bytes'] / (1024*1024):.2f} MB)"
    )
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="PS2 TXF texture converter")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info", help="List textures inside a TXF file")
    p_info.add_argument("txf_file")

    p_dec = sub.add_parser("decode", help="Decode TXF texture to PNG")
    p_dec.add_argument("txf_file")
    p_dec.add_argument("out_png")
    p_dec.add_argument("--tex-id", type=int, default=None)
    p_dec.add_argument("--mip", type=int, default=0)

    p_enc = sub.add_parser("encode", help="Encode PNG into TXF file")
    p_enc.add_argument("txf_file")
    p_enc.add_argument("png_file")
    p_enc.add_argument("out_txf")
    p_enc.add_argument("--tex-id", type=int, default=None)

    p_st = sub.add_parser("selftest", help="Run TXF self-test against GLBLDATA.PS2")
    p_st.add_argument("glbldata")

    args = ap.parse_args(argv)

    if args.cmd == "info":
        txf = TXFContainer.from_bytes(open(args.txf_file, "rb").read())
        for info in txf.list_textures():
            print(info)
        return 0

    if args.cmd == "decode":
        txf = TXFContainer.from_bytes(open(args.txf_file, "rb").read())
        img = txf.decode_texture(tex_id=args.tex_id, mip_level=args.mip)
        os.makedirs(os.path.dirname(os.path.abspath(args.out_png)), exist_ok=True)
        img.save(args.out_png)
        print(f"Decoded -> {args.out_png} ({img.size[0]}x{img.size[1]})")
        return 0

    if args.cmd == "encode":
        raw = open(args.txf_file, "rb").read()
        img = Image.open(args.png_file)
        out = replace_texture_in_txf(raw, img, tex_id=args.tex_id)
        os.makedirs(os.path.dirname(os.path.abspath(args.out_txf)), exist_ok=True)
        with open(args.out_txf, "wb") as f:
            f.write(out)
        print(f"Encoded -> {args.out_txf} ({len(out):,} bytes)")
        return 0

    if args.cmd == "selftest":
        ok = selftest(args.glbldata)
        return 0 if ok else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
