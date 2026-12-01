"""Rebuild a .TRK from (possibly modified) resources.

Constraints derived from the shipped files:
  * every chunk total size is a multiple of 4
  * no chunk may straddle a 0x6000 block boundary
  * a data chunk is [chunk hdr 8][unk 8][sub fourcc 4][payload]
      SDAT payload = raw bytes
      Rdat payload = [outBufferSize u32][LZ stream]
  * chunk total <= 8192
Resources may grow -- iso_edit.relocate() moves the file to fresh sectors.
"""
import sys, struct, os
sys.path.insert(0, 'tools')
from trk import read_chunks, fourcc
from compress import compress
from trk_write import enc_tag, mk_chunk, ALIGN

CHUNK_MAX = 8192        # hard cap seen in the shipped data
HDR = 20                # 8 chunk header + 8 unk + 4 sub fourcc


def pad4(b):
    r = len(b) % 4
    return b if r == 0 else b + b'\x00' * (4 - r)


def shdr_payload(asset, index, total_size, unk, tail):
    return (struct.pack('<I', unk) + enc_tag(asset) +
            struct.pack('<I', index) + struct.pack('<I', total_size) + tail)


class Resource:
    def __init__(self, asset, index, unk, tail, data, use_lz):
        self.asset, self.index, self.unk, self.tail = asset, index, unk, tail
        self.data, self.use_lz = data, use_lz
    def __repr__(self):
        return f'<{self.asset}_{self.index} {len(self.data)}b {"LZ" if self.use_lz else "raw"}>'


def _room(out):
    """Bytes remaining in the current 0x6000 block."""
    return ALIGN - (len(out) % ALIGN)


def _fill_block(out):
    pad = ALIGN - (len(out) % ALIGN)
    if pad == 4:
        out += enc_tag('FILL')
    else:
        out += enc_tag('FILL') + struct.pack('<I', pad) + b'\x00' * (pad - 8)


def emit_sdat(out, data, pos):
    """Emit one raw chunk; returns bytes consumed."""
    room = _room(out)
    cap = min(CHUNK_MAX, room) - HDR
    n = min(cap, len(data) - pos)
    n -= n % 4                              # keep chunk totals 4-aligned
    if n <= 0:
        if cap >= 4:
            n = 4
        else:
            _fill_block(out)
            return 0
    piece = data[pos:pos + n]
    if pos + n >= len(data):                # last piece: pad to 4
        piece = pad4(piece)
    out += mk_chunk('SHOC', b'\x00' * 8 + enc_tag('SDAT') + piece)
    return n


def emit_rdat(out, data, pos, level):
    """Emit one LZ chunk; returns bytes consumed."""
    room = _room(out)
    cap = min(CHUNK_MAX, room) - HDR - 4    # payload minus the u32 outBufferSize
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
    body = struct.pack('<I', want) + lz
    out += mk_chunk('SHOC', b'\x00' * 8 + enc_tag('Rdat') + body)
    return want


def emit_resource(out, res, level=5):
    out += mk_chunk('SHOC', b'\x00' * 8 + enc_tag('SHDR') +
                    shdr_payload(res.asset, res.index, len(res.data),
                                 res.unk, res.tail))
    pos = 0
    while pos < len(res.data):
        k = (emit_rdat(out, res.data, pos, level) if res.use_lz
             else emit_sdat(out, res.data, pos))
        pos += k


def rebuild_trk(resources, level=5, log=None):
    out = bytearray()
    for r in resources:
        emit_resource(out, r, level)
        if log:
            log(r, len(out))
    if len(out) % ALIGN:
        _fill_block(out)
    return bytes(out)


def load_resources(path):
    from resources import TrackFile
    tf = TrackFile(path)
    ch = tf.chunks
    out = []
    for sh in tf.shdrs:
        need = sh.meta['totalDataSize']
        i, got, subs = sh.index + 1, 0, []
        while i < len(ch) and got < need:
            c = ch[i]
            if c.tag == 'SHOC':
                got += (len(c.payload) - 12) if c.sub == 'SDAT' else c.meta['outBufferSize']
                subs.append(c.sub)
            i += 1
        out.append(Resource(sh.meta['asset'], sh.meta['assetIndex'], sh.meta['unk'],
                            bytes.fromhex(sh.meta['tail']), tf.data_for(sh),
                            any(s == 'Rdat' for s in subs)))
    return out


if __name__ == '__main__':
    src = sys.argv[1]
    lvl = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    res = load_resources(src)
    mine = rebuild_trk(res, lvl)
    orig = open(src, 'rb').read()
    tmp = '02_derived/_rt_test.TRK'
    open(tmp, 'wb').write(mine)
    print(f'src {len(orig):,} ({len(res)} resources) -> new {len(mine):,} '
          f'({len(mine)/len(orig)*100:.1f}%)')
    res2 = load_resources(tmp)
    bad = [a for a, b in zip(res, res2)
           if a.asset != b.asset or a.index != b.index or a.data != b.data]
    print(f'resources={len(res2)}  mismatches={len(bad)}')
    for a in bad[:5]:
        print('  BAD', a)
