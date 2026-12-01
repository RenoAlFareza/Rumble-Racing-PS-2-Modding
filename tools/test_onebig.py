"""Move ONLY the two big-arch instances (o3da 17 = slots 158, 159) onto the
centreline just ahead of the grid.  Nothing else changes.  If a giant arch is
suddenly parked on the road, actor relocation is a working obstacle mechanism
even though model substitution is not."""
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
for idx, s in ((158, 22.0), (159, 68.0)):
    x, y, z = at(s)
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, x, y, z + 0.2)
    patches[('Cact', idx)] = bytes(d)
    print('slot %d -> s=%.0f  (%.2f, %.2f, %.2f)' % (idx, s, x, y, z))

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig)
print('diff bytes =', sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_ONEBIG.TRK', 'wb').write(b)
