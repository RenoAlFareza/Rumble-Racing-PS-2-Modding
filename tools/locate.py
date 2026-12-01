"""Locate each SDAT resource's absolute byte range inside the .TRK file.

For resources stored RAW (SDAT) and occupying exactly one SHOC container,
the payload sits at a known absolute offset in the .TRK. That means a
same-size edit can be done as an IN-PLACE BYTE PATCH -- no compressor,
no container rebuild, no risk to the rest of the file.
"""
import sys, json
sys.path.insert(0, 'tools')
from resources import TrackFile

def locate(trk):
    tf = TrackFile(trk)
    out = []
    for shdr in tf.shdrs:
        need = shdr.meta['totalDataSize']
        i = shdr.index + 1
        got = 0
        parts = []
        while i < len(tf.chunks) and got < need:
            c = tf.chunks[i]
            if c.tag == 'SHOC':
                if c.sub == 'SDAT':
                    # SHOC chunk layout: [tag 4][size 4][unk 8][sub fourcc 4][data...]
                    # so subchunk DATA begins at chunk.offset + 8 + 12 = offset + 20
                    n = len(c.payload) - 12
                    parts.append((c.offset + 20, n))   # abs file offset of subchunk data
                    got += n
                elif c.sub == 'Rdat':
                    parts.append((None, c.meta['outBufferSize']))
                    got += c.meta['outBufferSize']
            i += 1
        raw = all(p[0] is not None for p in parts)
        out.append(dict(asset=shdr.meta['asset'].strip(),
                        index=shdr.meta['assetIndex'], size=need,
                        raw=raw, parts=parts))
    return out

if __name__ == '__main__':
    rows = locate(sys.argv[1])
    json.dump(rows, open(sys.argv[2], 'w'), indent=1)
    raw = [r for r in rows if r['raw']]
    print(f'{len(raw)} of {len(rows)} resources are patchable in place')
    single = [r for r in raw if len(r['parts']) == 1]
    print(f'{len(single)} of them occupy a single contiguous range')
    from collections import Counter
    print(Counter(r['asset'] for r in raw).most_common())
    cacts = [r for r in single if r['asset'] == 'Cact']
    if cacts:
        r = cacts[0]
        off, n = r['parts'][0]
        print(f'\nexample Cact_{r["index"]}: file offset 0x{off:x}, {n} bytes, declared {r["size"]}')
        print(f'  XYZ floats at 0x{off+0x10:x} .. 0x{off+0x10+12:x}')
