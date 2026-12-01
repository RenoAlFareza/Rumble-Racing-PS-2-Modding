"""Dense wall of the ONLY actors the game actually instantiates.

RAM probing proved which actors exist at runtime: all 59 type-96 gates are
present in a contiguous table (0x009a3be0..0x009a9680), while type 102 is 0/9,
type 103 2/26 and the NULL-model actors are scattered fragments. So type 96 is
the reliable population to move.

This stacks all 59 of them into the first 120 m of road, alternating sides, so
the start-line camera cannot miss them."""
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

gates = []
for idx, d in sorted(by.items()):
    if struct.unpack_from('<I', d, 12)[0] == 96:
        gates.append(idx)
print('instanced type-96 gates:', len(gates))

patches = {}
for i, idx in enumerate(gates):
    s = 18.0 + i * (110.0 / max(1, len(gates) - 1))
    x, y, z = at(s)
    band = (i % 2) * 2 - 1                      # strictly alternating
    lat = band * 4.0
    i2 = min(len(pts) - 1, max(1, int(i * len(pts) / len(gates))))
    tx = pts[i2][0] - pts[i2-1][0]
    tz = pts[i2][2] - pts[i2-1][2]
    n = (tx*tx + tz*tz) ** 0.5 or 1e-6
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, x - (tz/n)*lat, y, z + (tx/n)*lat)
    patches[('Cact', idx)] = bytes(d)

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig), 'size changed'
print('diff bytes =', sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_WALLOFGATES.TRK', 'wb').write(b)
