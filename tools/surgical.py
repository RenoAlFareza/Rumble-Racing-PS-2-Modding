"""Surgical .TRK writer.

Unlike trk_build.rebuild_trk this NEVER recompresses. Every original LZ chunk
is copied byte-for-byte. Only the resources you explicitly patch are re-emitted
(and only those are ever compressed). That keeps growth to exactly the bytes
you add, and makes a no-op rebuild bit-identical to the shipped file.

Also fixes the bug where rebuild_trk dropped the leading CTRL chunk, whose
last u32 is the file length.
"""
import sys, struct, os
sys.path.insert(0, 'tools')
from trk import read_chunks, fourcc
from compress import compress
from trk_write import enc_tag, mk_chunk, ALIGN

CHUNK_MAX = 8192
HDR = 20


def pad4(b):
    r = len(b) % 4
    return b if r == 0 else b + b'\x00' * (4 - r)


def _room(out):
    return ALIGN - (len(out) % ALIGN)


def _fill_block(out):
    pad = ALIGN - (len(out) % ALIGN)
    if pad == 4:
        out += enc_tag('FILL')
    else:
        out += enc_tag('FILL') + struct.pack('<I', pad) + b'\x00' * (pad - 8)


def shdr_payload(asset, index, total_size, unk, tail):
    return (struct.pack('<I', unk) + enc_tag(asset) +
            struct.pack('<I', index) + struct.pack('<I', total_size) + tail)


class Res:
    """One resource. `pieces` keeps the original chunk payloads for verbatim copy."""

    def __init__(self, asset, index, unk, tail, data, shdr_chunk, pieces, use_lz,
                 pre=8 * b'\x00'):
        self.asset, self.index, self.unk, self.tail = asset, index, unk, tail
        self.data = data            # decompressed bytes
        self.shdr_chunk = shdr_chunk  # original top-level chunk (verbatim copy)
        self.pieces = pieces        # [(pre8, sub, chunk_payload_without_hdr)]
        self.use_lz = use_lz
        self.pre = pre              # the 8 "unknown" bytes of the SHOC header

    def __repr__(self):
        return f'<{self.asset}_{self.index} {len(self.data)}b {"LZ" if self.use_lz else "raw"}>'


def load(path):
    from resources import TrackFile
    tf = TrackFile(path)
    ch = tf.chunks
    ctrl = next((c for c in ch if c.tag == 'CTRL'), None)
    out = []
    for sh in tf.shdrs:
        need = sh.meta['totalDataSize']
        i, got, pieces = sh.index + 1, 0, []
        while i < len(ch) and got < need:
            c = ch[i]
            if c.tag == 'SHOC':
                got += (len(c.payload) - 12) if c.sub == 'SDAT' else c.meta['outBufferSize']
                pieces.append((bytes(c.payload[:8]), c.sub, bytes(c.payload[12:])))
            i += 1
        out.append(Res(sh.meta['asset'], sh.meta['assetIndex'], sh.meta['unk'],
                       bytes.fromhex(sh.meta['tail']), tf.data_for(sh),
                       ch[sh.index], pieces,
                       any(s == 'Rdat' for s in (p[1] for p in pieces)),
                       bytes(ch[sh.index].payload[:8])))
    return out, ctrl


def emit_sdat(out, data, pos, pre=8 * b'\x00'):
    room = _room(out)
    cap = min(CHUNK_MAX, room) - HDR
    n = min(cap, len(data) - pos)
    n -= n % 4
    if n <= 0:
        if cap >= 4:
            n = 4
        else:
            _fill_block(out)
            return 0
    piece = data[pos:pos + n]
    if pos + n >= len(data):
        piece = pad4(piece)
    out += mk_chunk('SHOC', pre + enc_tag('SDAT') + piece)
    return n


def emit_rdat(out, data, pos, level=5, pre=8 * b'\x00'):
    room = _room(out)
    cap = min(CHUNK_MAX, room) - HDR - 4
    if cap < 16:
        _fill_block(out)
        return 0
    want = min(8192, len(data) - pos)
    lz = None
    while want >= 4:
        lz = pad4(compress(data[pos:pos + want], level))
        if len(lz) <= cap:
            break
        want = (want * 3) // 4
        want -= want % 4
    if lz is None or len(lz) > cap:
        _fill_block(out)
        return 0
    out += mk_chunk('SHOC', pre + enc_tag('Rdat') +
                    struct.pack('<I', want) + lz)
    return want


def emit_verbatim(out, res):
    """Copy the original SHDR + payload chunks exactly."""
    room = _room(out)
    if res.shdr_chunk.total > room:
        _fill_block(out)
    out += res.shdr_chunk.raw
    for pre, sub, payload in res.pieces:
        room = _room(out)
        # payload here is [pre8][fourcc][data]; the emitted chunk is
        # [chunk hdr 8][pre8][fourcc][data] -> total = 8 + len(payload) + 4
        total = len(payload) + 20
        if total > room:
            _fill_block(out)
        out += mk_chunk('SHOC', pre + enc_tag(sub) + payload)


def emit_fresh(out, res, data, level=5, asset=None):
    """Re-emit a resource whose content (and maybe size) changed."""
    asset = asset or res.asset
    room = _room(out)
    if 32 > room:
        _fill_block(out)
    shdr = mk_chunk('SHOC', res.pre + enc_tag('SHDR') +
                    shdr_payload(asset, res.index, len(data), res.unk, res.tail))
    if len(shdr) > _room(out):
        _fill_block(out)
    out += shdr
    pos = 0
    while pos < len(data):
        k = (emit_rdat(out, data, pos, level, res.pre) if res.use_lz
             else emit_sdat(out, data, pos, res.pre))
        pos += k


def rebuild(path, patches=None, inserts=None, level=5, update_ctrl=True,
            retag=None):
    """patches: {(asset,index): bytes}.
    inserts: [(after_key, asset, index, bytes)].
    retag: {(asset,index): new_asset} — rewrite the SHDR fourcc, i.e. turn an
    existing resource into a different asset type in place.
    """
    res_list, ctrl = load(path)
    patches = patches or {}
    inserts = inserts or []
    by_key = {(r.asset, r.index): r for r in res_list}

    # group inserts by the key they follow
    ins_after = {}
    for item in inserts:
        after = item[0]
        ins_after.setdefault(after, []).append(item[1:])

    out = bytearray()
    if ctrl is not None:
        out += ctrl.raw

    for r in res_list:
        key = (r.asset, r.index)
        if key in patches and patches[key] != r.data:
            emit_fresh(out, r, patches[key], level, retag.get(key, r.asset)
                       if retag else None)
        else:
            emit_verbatim(out, r)
        for asset, index, data in ins_after.get(key, []):
            nres = Res(asset, index, r.unk, r.tail, data, None, [], False)
            emit_fresh(out, nres, data, level)

    if len(out) % ALIGN:
        _fill_block(out)

    if ctrl is not None and update_ctrl and len(ctrl.payload) >= 16:
        p = bytearray(ctrl.payload)
        struct.pack_into('<I', p, 12, len(out))
        out[ctrl.offset + 8:ctrl.offset + 8 + len(p)] = p

    return bytes(out)


if __name__ == '__main__':
    src = sys.argv[1]
    mine = rebuild(src)
    orig = open(src, 'rb').read()
    print(f'{os.path.basename(src)}: orig {len(orig):,} new {len(mine):,} '
          f'IDENTICAL={mine == orig}')
    if mine != orig:
        for i in range(min(len(mine), len(orig))):
            if mine[i] != orig[i]:
                print(f'  first diff at {i:#x}: orig {orig[i:i+16].hex()} '
                      f'new {mine[i:i+16].hex()}')
                break
