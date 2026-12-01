"""GrFi = 8-byte records: v0:u16, v1:u16, pad:u16, flags:u16 (0x0100 = edge marker).

Hypothesis: this is a *half-edge / edge adjacency* structure, not a triangle list.
"""
import struct, sys, collections
sys.path.insert(0, 'tools')
from gmd import chunks
from grvx import vertices

def load(path):
    b = open(path, 'rb').read()
    ch = {t: (o, s) for t, o, s in chunks(b)}
    vp = b[ch['GrVx'][0]+8: ch['GrVx'][0]+ch['GrVx'][1]]
    vs = vertices(vp)
    ip = b[ch['GrFi'][0]+8: ch['GrFi'][0]+ch['GrFi'][1]]
    recs = []
    for i in range(len(ip)//8):
        v0, v1, pad, flags = struct.unpack_from('<4H', ip, i*8)
        recs.append((v0, v1, pad, flags))
    return vs, recs

if __name__ == '__main__':
    vs, recs = load(sys.argv[1])
    print(f'records: {len(recs)}  vertices: {len(vs)}')
    print(f'pad values: {collections.Counter(r[2] for r in recs).most_common(5)}')
    print(f'flags values: {collections.Counter(r[3] for r in recs).most_common(5)}')
    allv = [r[0] for r in recs] + [r[1] for r in recs]
    print(f'vertex ids used: {len(set(allv))} of {len(vs)}  max={max(allv)}')
    # are records grouped by v0?
    v0s = [r[0] for r in recs]
    runs = 1 + sum(1 for a, b in zip(v0s, v0s[1:]) if a != b)
    print(f'distinct v0 values: {len(set(v0s))}  contiguous runs: {runs}  (1.0 = sorted by v0)')
    # per-v0 fan
    byv0 = collections.defaultdict(list)
    for r in recs: byv0[r[0]].append(r[1])
    sizes = [len(v) for v in byv0.values()]
    print(f'neighbours per v0: min={min(sizes)} max={max(sizes)} mean={sum(sizes)/len(sizes):.2f}')
