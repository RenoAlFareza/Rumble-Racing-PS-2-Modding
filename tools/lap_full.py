"""Spread every instantiable actor evenly around the WHOLE lap.

The retail-vs-blockade A/B just proved the mechanism works: in retail two
checkered flag banners stand on roadside pillars; in the modded disc the banners
are gone from the pillars while the poles (baked into the obf mesh) remain.
So Cact XYZ does drive rendering -- the blockade simply sat at s=10..28 m,
behind the camera by the time the probe frame is taken (Lap 00:15.60).

Fix: distribute all instantiable actors around the full 1227 m lap so that a
large group is always immediately ahead of the car, whatever the lap time.

Instantiable = the types RAM probing found present at runtime:
   96: 59/59   2: 37/65   84: 25/25   6: 15/32   8: 18/23   3: 1/1
102 is 0/9 (never instantiated) so it is excluded.
"""
import struct, sys
sys.path.insert(0, 'tools')
import surgical
from ground import Ground
from cnet import parse_buf
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
GMD = '02_derived/SE1/gmd_1.bin'
TYPES = (96, 2, 6, 8, 84, 3)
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
LAP = cum[-1]

def at(s):
    s = s % LAP
    lo, hi = 0, len(cum)-1
    while lo < hi:
        m = (lo+hi)//2
        if cum[m] < s: lo = m+1
        else: hi = m
    i = max(1, lo); t = (s-cum[i-1])/((cum[i]-cum[i-1]) or 1e-6)
    return [pts[i-1][k] + (pts[i][k]-pts[i-1][k])*t for k in range(3)]

def tan(s):
    s = s % LAP
    lo, hi = 0, len(cum)-1
    while lo < hi:
        m = (lo+hi)//2
        if cum[m] < s: lo = m+1
        else: hi = m
    i = max(1, min(len(pts)-2, lo))
    tx = pts[i][0]-pts[i-1][0]; tz = pts[i][2]-pts[i-1][2]
    n = (tx*tx+tz*tz)**0.5 or 1e-6
    return tx/n, tz/n

cands = [i for i, d in sorted(by.items())
         if struct.unpack_from('<I', d, 12)[0] in TYPES]
print('instantiable candidates: %d over a %.0f m lap' % (len(cands), LAP))
g = Ground(GMD)
step = LAP / len(cands)
patches, put, miss = {}, 0, 0
for j, idx in enumerate(cands):
    s = j * step
    lat = (-6.0, -3.0, 0.0, 3.0, 6.0)[j % 5]
    x, _y, z = at(s)
    tx, tz = tan(s)
    px, pz = x - tz*lat, z + tx*lat
    gy = g.height(px, pz)
    if gy is None:
        gy = _y
        miss += 1
    else:
        put += 1
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, px, gy + 0.35, pz)
    patches[('Cact', idx)] = bytes(d)
print('ground %d / fallback %d, spacing %.1f m' % (put, miss, step))

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig)
print('diff bytes %d' % sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_LAPFULL.TRK', 'wb').write(b)
