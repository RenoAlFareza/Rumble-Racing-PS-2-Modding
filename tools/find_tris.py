"""Search for the real triangle layout: minimise world-space triangle perimeter."""
import struct, sys, math
sys.path.insert(0, 'tools')
from gmd import chunks
from grvx import vertices

def load(path):
    b = open(path, 'rb').read()
    ch = {t: (o, s) for t, o, s in chunks(b)}
    def payload(t):
        o, s = ch[t]; return b[o+8:o+s]
    return vertices(payload('GrVx')), payload('GrIn'), payload('GrPi')

def score(vs, buf, off, stride, n=4000):
    vals = []
    p = off
    i = 0
    while p + stride <= len(buf) and i < n:
        vals.extend(struct.unpack_from('<3H', buf, p))
        p += stride; i += 1
    tris = [tuple(vals[j:j+3]) for j in range(0, len(vals)-2, 3)]
    tris = [t for t in tris if max(t) < len(vs)]
    if not tris: return 1e9, 0, 0
    per = []
    for a, b, c in tris:
        pa, pb, pc = vs[a], vs[b], vs[c]
        d = (math.dist(pa[:3], pb[:3]) + math.dist(pb[:3], pc[:3]) + math.dist(pc[:3], pa[:3]))
        per.append(d)
    per.sort()
    med = per[len(per)//2]
    big = sum(1 for x in per if x > 20) / len(per)
    return med, big, len(tris)

if __name__ == '__main__':
    vs, gi, gpi = load(sys.argv[1])
    print(f'vertices={len(vs)}  GrIn={len(gi)}  GrPi={len(gpi)}')
    for name, buf in (('GrIn', gi), ('GrPi', gpi)):
        best = []
        for off in range(0, 128, 2):
            for stride in (6, 8, 12, 16):
                med, big, n = score(vs, buf, off, stride)
                if n > 300:
                    best.append((med, big, off, stride, n))
        best.sort()
        print(f'\n--- {name}: best by median perimeter ---')
        for med, big, off, stride, n in best[:6]:
            print(f'  off=0x{off:02x} stride={stride}: median perim={med:.2f} '
                  f'frac>20m={big:.3f} tris={n}')
