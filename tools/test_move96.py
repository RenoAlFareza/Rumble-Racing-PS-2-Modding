"""Decisive test: (a) keep a type-96 slot's own model but move it onto the road,
(b) clone the big arch (o3da 17) into a different type-96 slot at a later
distance.  One screenshot then separates 'slot type gates rendering' from
'model ref is ignored'."""
import struct, sys
sys.path.insert(0, 'tools')
import surgical
from cnet import parse_buf
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
res, ctrl = surgical.load(TRK)
tf = TrackFile(TRK)
by = {r.index: bytes(r.data) for r in res if r.asset == 'Cact'}

for sh in tf.shdrs:
    if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == 2:
        net = parse_buf(tf.data_for(sh)); break
pts = [(n['x'], n['y'], n['z']) for n in net['nodes']]
cum = [0.0]
for i in range(1, len(pts)):
    dx, dz = pts[i][0]-pts[i-1][0], pts[i][2]-pts[i-1][2]
    cum.append(cum[-1] + (dx*dx+dz*dz)**0.5)

def at(s):
    lo, hi = 0, len(cum)-1
    while lo < hi:
        m = (lo+hi)//2
        if cum[m] < s: lo = m+1
        else: hi = m
    i = max(1, lo); t = (s-cum[i-1])/((cum[i]-cum[i-1]) or 1e-6)
    return tuple(pts[i-1][k] + (pts[i][k]-pts[i-1][k])*t for k in range(3))

patches = {}
# (a) slot 100 keeps its own model (o3d 2) but sits 18 m ahead on the road
for idx, s in ((100, 18.0), (40, 34.0), (158, 50.0)):
    x, y, z = at(s)
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, x, y, z)
    patches[('Cact', idx)] = bytes(d)
    s0 = struct.unpack_from('<I', by[idx], 4)[0]
    print('slot %3d type %d model %s %d -> s=%.0f  (%.1f, %.2f, %.1f)' % (
        idx, struct.unpack_from('<I', by[idx], 12)[0],
        bytes(by[idx][s0+12:s0+16])[::-1].decode('latin-1'),
        struct.unpack_from('<I', by[idx], s0+16)[0], s, x, y, z))

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig), 'size changed'
print('same size, diff bytes =', sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_MOVET96.TRK', 'wb').write(b)
