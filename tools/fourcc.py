"""Unified EA FourCC container parser and multi-stream repacker (.TRK / GLBLDATA.PS2)."""

from __future__ import annotations

import argparse
import glob
import os
import struct
import sys
import time
from collections import Counter

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from compress import compress  # noqa: E402
from decompress import decompress  # noqa: E402
from trk import Chunk, fourcc, read_chunks  # noqa: E402
from trk_write import ALIGN, enc_tag, mk_chunk  # noqa: E402

CHUNK_MAX = 8192
SHOC_DATA_HDR = 20  # 8B chunk hdr + 8B unk + 4B subtag


def _pad4(data: bytes) -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + b"\x00" * (4 - rem)


def _pad_to_align(out: bytearray, align: int = ALIGN) -> None:
    rem = len(out) % align
    if rem == 0:
        return
    pad = align - rem
    if pad == 4:
        out += enc_tag("FILL")
    else:
        out += enc_tag("FILL") + struct.pack("<I", pad) + b"\x00" * (pad - 8)


def _emit_chunk(out: bytearray, tag: str, payload: bytes) -> None:
    total = len(payload) + 8
    if out and (len(out) % ALIGN) + total > ALIGN:
        _pad_to_align(out)
    out += mk_chunk(tag, payload)


def rebuild_chunks(chunks: list[Chunk]) -> bytes:
    """Rebuild top-level chunks preserving 0x6000 grid and SWVR alignment."""
    out = bytearray()
    for ch in chunks:
        if ch.tag == "FILL":
            continue
        if ch.tag == "SWVR":
            _pad_to_align(out)
        _emit_chunk(out, ch.tag, ch.payload)
    _pad_to_align(out)
    return bytes(out)


def parse_rlst(data: bytes) -> list[dict]:
    """Parse an RLst resource into [{'tag', 'index', 'name'}]."""
    count = struct.unpack_from("<I", data, 0)[0]
    entries = []
    for i in range(count):
        base = 4 + i * 32
        tag = fourcc(data[base : base + 4])
        idx = struct.unpack_from("<I", data, base + 4)[0]
        name = data[base + 8 : base + 32].split(b"\x00", 1)[0].decode("latin-1")
        entries.append({"tag": tag, "index": idx, "name": name})
    return entries


def parse_ctos(data: bytes) -> dict:
    """Parse a Ctos (tTOS) seek table."""
    magic, size, ver, count = struct.unpack_from("<4s3I", data, 0)
    if magic != b"SOTt":
        raise ValueError(f"Unexpected Ctos magic: {magic!r}")
    entries = []
    for i in range(count):
        off, sz, unk = struct.unpack_from("<3I", data, 16 + i * 12)
        entries.append({"offset": off, "size": sz, "unk": unk})
    return {"magic": magic, "size": size, "version": ver, "entries": entries}


def encode_ctos(version: int, entries: list[dict]) -> bytes:
    """Serialize a Ctos (tTOS) seek table."""
    total_size = 16 + len(entries) * 12
    buf = bytearray(total_size)
    struct.pack_into("<4s3I", buf, 0, b"SOTt", total_size, version, len(entries))
    for i, e in enumerate(entries):
        struct.pack_into("<3I", buf, 16 + i * 12, e["offset"], e["size"], e["unk"])
    return bytes(buf)


def _decode_shdr_stream(chunks: list[Chunk], shdr_pos: int) -> tuple[bytes, int, bool]:
    """Decompress one resource starting at chunks[shdr_pos] (SHDR).

    Returns (data_bytes, next_chunk_pos, used_lz).
    """
    shdr = chunks[shdr_pos]
    need = shdr.meta["totalDataSize"]
    out = bytearray()
    i = shdr_pos + 1
    used_lz = False
    while i < len(chunks) and len(out) < need:
        c = chunks[i]
        if c.tag == "SHOC":
            if c.sub == "SHDR":
                break
            sd = c.payload[12:]
            if c.sub == "SDAT":
                out += sd
            elif c.sub == "Rdat":
                used_lz = True
                dec = decompress(sd[4:], c.meta["outBufferSize"])
                if dec is None or isinstance(dec, tuple):
                    raise RuntimeError(f"EA LZ decompress failed at chunk #{c.index}: {dec}")
                out += dec
        i += 1
    return bytes(out[:need]), i, used_lz


def _emit_shoc_resource(
    out: bytearray,
    asset: str,
    index: int,
    unk: int,
    tail: bytes,
    data: bytes,
    use_lz: bool,
    lz_level: int = 5,
) -> None:
    """Emit SHDR + SDAT/Rdat chunks cleanly onto a 0x6000-aligned bytearray."""
    shdr_body = (
        b"\x00" * 8
        + enc_tag("SHDR")
        + struct.pack("<I", unk)
        + enc_tag(asset)
        + struct.pack("<II", index, len(data))
        + tail
    )
    _emit_chunk(out, "SHOC", shdr_body)

    pos = 0
    total_len = len(data)
    while pos < total_len:
        room = ALIGN - (len(out) % ALIGN)
        if not use_lz:
            cap = min(CHUNK_MAX, room) - SHOC_DATA_HDR
            if cap < 4:
                _pad_to_align(out)
                continue
            n = min(cap, total_len - pos)
            if pos + n < total_len:
                n -= n % 4
                if n <= 0:
                    _pad_to_align(out)
                    continue
            piece = data[pos : pos + n]
            if pos + n >= total_len:
                piece = _pad4(piece)
            _emit_chunk(out, "SHOC", b"\x00" * 8 + enc_tag("SDAT") + piece)
            pos += n
        else:
            cap = min(CHUNK_MAX, room) - SHOC_DATA_HDR - 4
            if cap < 16:
                _pad_to_align(out)
                continue
            want = min(8192, total_len - pos)
            lz = None
            while want >= 4:
                lz = _pad4(compress(data[pos : pos + want], lz_level))
                if len(lz) <= cap:
                    break
                want = (want * 3) // 4
                want -= want % 4
            if lz is None or len(lz) > cap or want < 1:
                _pad_to_align(out)
                continue
            body = b"\x00" * 8 + enc_tag("Rdat") + struct.pack("<I", want) + lz
            _emit_chunk(out, "SHOC", body)
            pos += want


def split_streams(chunks: list[Chunk]) -> list[list[Chunk]]:
    """Split top-level chunks into [stream_0, stream_1, ...] where stream >= 1 begins at SWVR."""
    streams: list[list[Chunk]] = []
    cur: list[Chunk] = []
    for ch in chunks:
        if ch.tag == "SWVR" and cur:
            streams.append(cur)
            cur = [ch]
        else:
            cur.append(ch)
    if cur:
        streams.append(cur)
    return streams


def extract_resource(buf: bytes, asset_tag: str, asset_index: int) -> bytes:
    """Extract and decompress a single resource by (FourCC tag, assetIndex)."""
    chunks = read_chunks(buf)
    for idx, ch in enumerate(chunks):
        if ch.sub == "SHDR" and ch.meta["asset"] == asset_tag and ch.meta["assetIndex"] == asset_index:
            data, _, _ = _decode_shdr_stream(chunks, idx)
            return data
    raise KeyError(f"Resource ({asset_tag!r}, {asset_index}) not found")


def _rebuild_stream(
    stream_chunks: list[Chunk],
    replacements: dict[tuple[str, int], bytes],
    lz_level: int = 5,
) -> bytes:
    """Rebuild one aligned stream replacing any matching (asset, assetIndex) resources."""
    out = bytearray()
    i = 0
    n = len(stream_chunks)
    while i < n:
        c = stream_chunks[i]
        if c.tag == "FILL":
            i += 1
            continue
        if c.sub == "SHDR":
            key = (c.meta["asset"], c.meta["assetIndex"])
            if key in replacements:
                _, next_i, used_lz = _decode_shdr_stream(stream_chunks, i)
                tail = bytes.fromhex(c.meta["tail"])
                _emit_shoc_resource(
                    out,
                    c.meta["asset"],
                    c.meta["assetIndex"],
                    c.meta["unk"],
                    tail,
                    replacements[key],
                    used_lz,
                    lz_level=lz_level,
                )
                i = next_i
                continue
        _emit_chunk(out, c.tag, c.payload)
        i += 1
    _pad_to_align(out)
    return bytes(out)


def replace_resources(
    buf: bytes,
    replacements: dict[tuple[str, int], bytes],
    lz_level: int = 5,
) -> bytes:
    """Replace one or more resources in a .TRK or multi-stream GLBLDATA.PS2 container.

    Unmodified SWVR streams are copied verbatim for speed and invariance.
    When Ctos is present (e.g. GLBLDATA.PS2), stream offsets/sizes and CTRL[0]
    are updated and verified automatically.
    """
    chunks = read_chunks(buf)
    streams = split_streams(chunks)

    # Map each stream to its byte slice in buf and its resource keys
    stream_slices: list[bytes] = []
    stream_keys: list[set[tuple[str, int]]] = []
    for s_idx, st in enumerate(streams):
        start_off = st[0].offset
        if s_idx + 1 < len(streams):
            end_off = streams[s_idx + 1][0].offset
        else:
            end_off = len(buf)
        stream_slices.append(buf[start_off:end_off])
        stream_keys.append(
            {(c.meta["asset"], c.meta["assetIndex"]) for c in st if c.sub == "SHDR"}
        )

    rebuilt_streams: list[bytes] = []
    for s_idx, st in enumerate(streams):
        if any(k in stream_keys[s_idx] for k in replacements):
            rebuilt_streams.append(_rebuild_stream(st, replacements, lz_level=lz_level))
        else:
            rebuilt_streams.append(stream_slices[s_idx])

    # Check if stream 0 contains a Ctos table
    has_ctos = any(c.sub == "SHDR" and c.meta["asset"] == "Ctos" for c in streams[0])
    if has_ctos and len(rebuilt_streams) > 1:
        ctos_sh_pos = next(
            i for i, c in enumerate(streams[0]) if c.sub == "SHDR" and c.meta["asset"] == "Ctos"
        )
        orig_ctos_bytes, _, _ = _decode_shdr_stream(streams[0], ctos_sh_pos)
        ctos = parse_ctos(orig_ctos_bytes)

        # Compute offsets relative to G001 (start of stream 1)
        # Note: FE2*.TRK has a trailing sentinel SWVR after the 111th stream, so
        # only update the first len(ctos["entries"]) streams.
        n_ctos = len(ctos["entries"])
        new_entries = []
        rel_off = 0
        for s_idx in range(1, min(len(rebuilt_streams), 1 + n_ctos)):
            sz = len(rebuilt_streams[s_idx])
            unk = ctos["entries"][s_idx - 1]["unk"]
            new_entries.append({"offset": rel_off, "size": sz, "unk": unk})
            rel_off += sz

        if new_entries != ctos["entries"] or len(rebuilt_streams[0]) != len(stream_slices[0]):
            new_ctos_bytes = encode_ctos(ctos["version"], new_entries)
            # Rebuild stream 0 with updated Ctos (and updated CTRL[0] base offset if needed)
            s0_repl = dict(replacements)
            s0_repl[("Ctos", streams[0][ctos_sh_pos].meta["assetIndex"])] = new_ctos_bytes
            s0_bytes = _rebuild_stream(streams[0], s0_repl, lz_level=lz_level)
            # Patch CTRL[0] tail u32 (= offset of stream 1) if CTRL[0] is at offset 0
            s0_chunks = read_chunks(s0_bytes)
            if s0_chunks and s0_chunks[0].tag == "CTRL" and len(s0_chunks[0].payload) == 16:
                g001_base = len(s0_bytes)
                old_tail = struct.unpack_from("<I", s0_chunks[0].payload, 12)[0]
                if old_tail != g001_base:
                    s0_mut = bytearray(s0_bytes)
                    struct.pack_into("<I", s0_mut, 8 + 12, g001_base)
                    s0_bytes = bytes(s0_mut)
            rebuilt_streams[0] = s0_bytes

    out = b"".join(rebuilt_streams)

    # Post-build invariant verification for multi-stream Ctos containers
    if has_ctos and len(rebuilt_streams) > 1:
        verify_ctos_consistency(out)

    return out


def verify_ctos_consistency(buf: bytes) -> dict:
    """Verify every SWVR offset and stream span matches Ctos in Group 0."""
    chunks = read_chunks(buf)
    streams = split_streams(chunks)
    ctos_sh = next(
        (i for i, c in enumerate(chunks) if c.sub == "SHDR" and c.meta["asset"] == "Ctos"),
        None,
    )
    if ctos_sh is None:
        return {"has_ctos": False, "streams": len(streams)}

    ctos_raw, _, _ = _decode_shdr_stream(chunks, ctos_sh)
    ctos = parse_ctos(ctos_raw)
    swvrs = [c for c in chunks if c.tag == "SWVR"]
    if not swvrs:
        return {"has_ctos": True, "swvr_count": 0, "ctos_entries": len(ctos["entries"])}
    n_ctos = len(ctos["entries"])
    if len(swvrs) not in (n_ctos, n_ctos + 1):
        raise AssertionError(
            f"SWVR count ({len(swvrs)}) incompatible with Ctos count ({n_ctos})"
        )
    g001_base = swvrs[0].offset
    if g001_base % ALIGN != 0:
        raise AssertionError(f"G001 base 0x{g001_base:x} not 0x6000-aligned")

    for i, ent in enumerate(ctos["entries"]):
        sw = swvrs[i]
        if sw.offset % ALIGN != 0:
            raise AssertionError(f"SWVR[{i}] offset 0x{sw.offset:x} not 0x6000-aligned")
        expected_off = g001_base + ent["offset"]
        if sw.offset != expected_off:
            raise AssertionError(
                f"Ctos[{i}] offset mismatch: SWVR=0x{sw.offset:x}, Ctos=0x{expected_off:x}"
            )
        next_off = swvrs[i + 1].offset if i + 1 < len(swvrs) else len(buf)
        actual_sz = next_off - sw.offset
        if actual_sz != ent["size"]:
            raise AssertionError(
                f"Ctos[{i}] size mismatch: actual=0x{actual_sz:x}, Ctos=0x{ent['size']:x}"
            )
    return {"has_ctos": True, "g001_base": g001_base, "swvr_count": len(swvrs)}


def roundtrip_check(path: str) -> dict:
    """Verify FourCC parse -> rebuild invariance on a .TRK or GLBLDATA.PS2 file."""
    buf = open(path, "rb").read()
    chunks = read_chunks(buf)
    rebuilt = rebuild_chunks(chunks)
    byte_identical = rebuilt == buf

    ch2 = read_chunks(rebuilt)
    nf1 = [(c.tag, c.offset, c.total, c.payload) for c in chunks if c.tag != "FILL"]
    nf2 = [(c.tag, c.offset, c.total, c.payload) for c in ch2 if c.tag != "FILL"]
    nonfill_exact = nf1 == nf2

    ctos_info = verify_ctos_consistency(rebuilt)
    return {
        "file": os.path.basename(path),
        "size": len(buf),
        "chunks": len(chunks),
        "nonfill_chunks": len(nf1),
        "byte_identical": byte_identical,
        "nonfill_exact": nonfill_exact,
        "ctos": ctos_info,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="EA FourCC container tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect chunks and assets in a FourCC file")
    p_ins.add_argument("file")

    p_rt = sub.add_parser("roundtrip", help="Run round-trip invariance check")
    p_rt.add_argument("paths", nargs="+")

    p_ext = sub.add_parser("extract", help="Extract one resource by FourCC and index")
    p_ext.add_argument("file")
    p_ext.add_argument("asset")
    p_ext.add_argument("index", type=int)
    p_ext.add_argument("out")

    args = ap.parse_args(argv)

    if args.cmd == "inspect":
        buf = open(args.file, "rb").read()
        chunks = read_chunks(buf)
        print(f"File: {args.file} ({len(buf):,} bytes, {len(chunks)} chunks)")
        counts = Counter((c.tag, c.sub) for c in chunks)
        for (tag, sub_t), n in counts.most_common():
            print(f"  {tag:<6} {str(sub_t or ''):<6} x{n}")
        assets = Counter(c.meta["asset"] for c in chunks if c.sub == "SHDR")
        print("SHDR asset types:")
        for a, n in assets.most_common():
            print(f"  {a!r:<8} x{n}")
        return 0

    if args.cmd == "roundtrip":
        files: list[str] = []
        for pat in args.paths:
            matched = sorted(glob.glob(pat))
            files.extend(matched if matched else [pat])
        t0 = time.time()
        all_ok = True
        for p in files:
            r = roundtrip_check(p)
            status = "BYTE-OK" if r["byte_identical"] else ("NF-OK  " if r["nonfill_exact"] else "FAIL   ")
            if not r["nonfill_exact"]:
                all_ok = False
            extra = f"SWVR={r['ctos']['swvr_count']}" if r["ctos"].get("has_ctos") else ""
            print(
                f"  {status} {r['file']:<24} {r['size']:>10,} b  "
                f"nonfill={r['nonfill_chunks']:<5} {extra}"
            )
        print(f"Done {len(files)} files in {time.time() - t0:.2f}s | all non-FILL exact: {all_ok}")
        return 0 if all_ok else 1

    if args.cmd == "extract":
        buf = open(args.file, "rb").read()
        data = extract_resource(buf, args.asset, args.index)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "wb") as f:
            f.write(data)
        print(f"Extracted ({args.asset!r}, {args.index}) -> {args.out} ({len(data):,} bytes)")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
