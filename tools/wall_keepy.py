"""Move the 59 live gates onto the road AHEAD but keep each gate's own Y.

Suspect from the previous run: the gates vanished from their retail spots but
did not appear ahead, because I set Y from the Cnet spline (about 1.4 m below
the tarmac), burying them under the road.  Here only X and Z change, so the
gate keeps the height the game shipped it at."""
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
    return [pts[i-1][k] + (pts[i][k]-pts[i-1][k])*t for k in range(3)]

gates = [i for i, d in sorted(by.items())
         if struct.unpack_from('<I', d, 12)[0] == 96]
print('gates:', len(gates))
patches = {}
for i, idx in enumerate(gates):
    s = 16.0 + i * (120.0 / max(1, len(gates) - 1))
    x, _y, z = at(s)
    ox, oy, oz = struct.unpack_from('<fff', by[idx], 16)
    band = (i % 2) * 2 - 1
    lat = band * 4.5
    i2 = min(len(pts) - 1, max(1, int(i * len(pts) / len(gates))))
    tx = pts[i2][0] - pts[i2-1][0]
    tz = pts[i2][2] - pts[i2-1][2]
    n = (tx*tx + tz*tz) ** 0.5 or 1e-6
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, x - (tz/n)*lat, oy, z + (tx/n)*lat)
    patches[('Cact', idx)] = bytes(d)
    if i < 3:
        print('  %3d  (%.1f, %.1f, %.1f) -> (%.1f, %.1f, %.1f)' %
              (idx, ox, oy, oz, x - (tz/n)*lat, oy, z + (tx/n)*lat))

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig)
print('diff bytes', sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_WALLKEEPY.TRK', 'wb').write(b)
