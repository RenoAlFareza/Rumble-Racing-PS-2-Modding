"""Rumble Racing .TRK container parser — verified against rumble-racing-re Go source.

Top-level chunk layout:  [tag:4 reversed][size:u32 le INCLUDING the 8-byte header][payload:size-8]
FILL special case: if the byte offset immediately after the 4-byte tag is a multiple
of 0x6000, the FILL is just the 4-byte tag with no size field (end-of-block padding).

SHOC payload:  [8 unknown bytes][subchunk fourcc:4 reversed][subchunk data...]
  SHDR -> unk:u32, assetFourCC:4 reversed, index:u32, totalDataSize:u32, 24 more bytes
  SDAT -> raw bytes
  Rdat -> outBufferSize:u32, then LZ-compressed bytes
"""
import struct, sys, json

def fourcc(b):
    return bytes(b[::-1]).decode('latin-1')

class Chunk:
    __slots__ = ('tag','offset','total','payload','sub','meta','index','raw')
    def __init__(self, tag, offset, total, payload, index, raw=None):
        self.tag=tag; self.offset=offset; self.total=total
        self.payload=payload; self.index=index
        self.sub=None; self.meta=None
        self.raw = raw
    def __repr__(self):
        return f'<{self.tag} #{self.index} @0x{self.offset:x} {self.total}b {self.sub or ""}>'

def read_chunks(buf, limit=None):
    """Walk top-level chunks to EOF. Returns list (FILLs kept, flagged)."""
    out=[]; pos=0; idx=0; n=len(buf) if limit is None else limit
    while pos + 4 <= n:
        tag = fourcc(buf[pos:pos+4])
        after_tag = pos + 4
        if tag == 'FILL' and after_tag % 0x6000 == 0:
            out.append(Chunk('FILL', pos, 4, b'', idx)); idx+=1; pos = after_tag; continue
        if pos + 8 > n: break
        size = struct.unpack_from('<I', buf, pos+4)[0]
        if size < 8 or pos + size > n:
            print(f'  !! stop at 0x{pos:x}: tag={tag!r} size={size} (remaining {n-pos})')
            break
        payload = buf[pos+8: pos+size]
        c = Chunk(tag, pos, size, payload, idx, buf[pos:pos+size])
        if tag == 'SHOC' and len(payload) >= 12:
            c.sub = fourcc(payload[8:12])
            sd = payload[12:]
            c.meta = parse_sub(c.sub, sd)
        out.append(c); idx+=1; pos += size
    return out

def parse_sub(sub, sd):
    if sub == 'SHDR' and len(sd) >= 16:
        return {'unk': struct.unpack_from('<I', sd, 0)[0],
                'asset': fourcc(sd[4:8]),
                'assetIndex': struct.unpack_from('<I', sd, 8)[0],
                'totalDataSize': struct.unpack_from('<I', sd, 12)[0],
                'tail': sd[16:40].hex()}
    if sub == 'Rdat' and len(sd) >= 4:
        return {'outBufferSize': struct.unpack_from('<I', sd, 0)[0], 'compSize': len(sd)-4}
    if sub == 'SDAT':
        return {'rawSize': len(sd)}
    return {'len': len(sd)}

def summarize(chunks):
    from collections import Counter
    print(f'total top-level chunks: {len(chunks)}')
    c = Counter((ch.tag, ch.sub) for ch in chunks)
    for (tag, sub), n in sorted(c.items(), key=lambda x: -x[1]):
        print(f'  {tag:<6} {str(sub or ""):<6} x{n}')

if __name__ == '__main__':
    path = sys.argv[1]
    buf = open(path,'rb').read()
    print(f'file  : {path}  ({len(buf)} bytes)')
    print(f'magic : {fourcc(buf[0:4])}')
    chunks = read_chunks(buf)
    summarize(chunks)
    if len(sys.argv) > 2 and sys.argv[2] == 'tree':
        print('\n--- SHDR entries (resource table) ---')
        for ch in chunks:
            if ch.sub == 'SHDR':
                m = ch.meta
                print(f"  #{ch.index:<4} @0x{ch.offset:08x} {m['asset']:<5} idx={m['assetIndex']:<4} size={m['totalDataSize']:<8} unk={m['unk']}")
