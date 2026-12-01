"""Place the 59 live gates on the road ahead using SE1's OWN ground mesh.

Two bugs this fixes:
  1. add_gates.py raycast GMD = 02_derived/BL1/gmd_1.bin -- the wrong track.
  2. Y was taken from the Cnet spline, which sits ~1.4 m below the tarmac, so
     gates were buried.  Retail gates sit ON the surface (y - groundY ~ 0.00).
So: raycast SE1's gmd at the new XZ, then place the gate slightly above ground.
"""
import struct, sys
sys.path.insert(0, 'tools')
import surgical, grpi
from ground import Ground
from cnet import parse_buf
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
GMD = '02_derived/SE1/gmd_1.bin'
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
    return [pts[i-1][k] + (pts[i][k]-pts[i-1][k])*t for k in range(3)]

g = Ground(GMD)
print('ground mesh: %d tris' % len(g.tris))

gates = [i for i, d in sorted(by.items())
         if struct.unpack_from('<I', d, 12)[0] == 96]
patches, placed, noground = {}, 0, 0
for i, idx in enumerate(gates):
    s = 16.0 + i * (120.0 / max(1, len(gates) - 1))
    x, _y, z = at(s)
    band = (i % 2) * 2 - 1
    lat = band * 4.5
    i2 = min(len(pts) - 1, max(1, int(i * len(pts) / len(gates))))
    tx = pts[i2][0] - pts[i2-1][0]
    tz = pts[i2][2] - pts[i2-1][2]
    n = (tx*tx + tz*tz) ** 0.5 or 1e-6
    px, pz = x - (tz/n)*lat, z + (tx/n)*lat
    gy = g.height(px, pz)
    if gy is None:
        noground += 1
        gy = _y
    else:
        placed += 1
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, px, gy + 0.4, pz)
    patches[('Cact', idx)] = bytes(d)
    if i < 4:
        print('  %3d -> (%.1f, %.2f, %.1f)  ground=%s' %
              (idx, px, gy + 0.4, pz, 'yes' if gy is not None else 'NO'))
print('placed on ground: %d, fallback: %d' % (placed, noground))

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig)
print('diff bytes', sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_WALLOG.TRK', 'wb').write(b)
