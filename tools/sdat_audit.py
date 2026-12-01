"""Which resources are stored RAW (SDAT) vs COMPRESSED (Rdat)?

This is the decisive question: a raw resource can be edited in place with a
same-size patch, needing no compressor and no ISO rebuild.
"""
import sys, json
sys.path.insert(0, 'tools')
from resources import TrackFile

def audit(trk):
    tf = TrackFile(trk)
    # walk forward from each SHDR, note which SHOC containers it consumes
    out = []
    for shdr in tf.shdrs:
        need = shdr.meta['totalDataSize']
        got = 0
        i = shdr.index + 1
        kinds = []
        while i < len(tf.chunks) and got < need:
            c = tf.chunks[i]
            if c.tag == 'SHOC':
                kinds.append(c.sub)
                if c.sub == 'SDAT':
                    got += len(c.payload) - 12
                elif c.sub == 'Rdat':
                    got += c.meta['outBufferSize']
            i += 1
        out.append(dict(asset=shdr.meta['asset'], index=shdr.meta['assetIndex'],
                        size=need, kinds=kinds, shdrIndex=shdr.index,
                        shdrOffset=shdr.offset))
    return out

if __name__ == '__main__':
    rows = audit(sys.argv[1])
    from collections import Counter, defaultdict
    c = Counter()
    per_asset = defaultdict(lambda: [0, 0])
    for r in rows:
        k = 'RAW' if r['kinds'] and all(x == 'SDAT' for x in r['kinds']) else 'LZ'
        c[k] += 1
        per_asset[r['asset'].strip()][0 if k == 'RAW' else 1] += 1
    print(f'{sys.argv[1]}: {c["RAW"]} resources fully RAW, {c["LZ"]} involve LZ')
    print(f'{"asset":<6} {"raw":>4} {"lz":>4}')
    for a, (raw, lz) in sorted(per_asset.items()):
        print(f'{a:<6} {raw:>4} {lz:>4}')
    json.dump(rows, open(sys.argv[2], 'w'), indent=1)
