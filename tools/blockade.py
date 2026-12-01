"""Blockade of already-instantiated actors, immediately ahead of the grid.

RAM probing proved which actors the game actually instantiates:
  type 96  59/59   (checkered road markers)
  type 84  25/25   (NULL model -> invisible)
  type  2  37/65   (small props: signs, debris)
  type  6  15/32
  type  8  18/23   (powerups)
  type 103  2/26
  type 102  0/9    <-- never instantiated, so never renderable

Two earlier mistakes fixed here:
  * ground was raycast against BL1's gmd, not SE1's;
  * Y came from the Cnet spline (~1.4 m under the tarmac), burying actors.

Everything is placed 10-30 m ahead using SE1's own collision mesh, tightly
spaced across the full road width, so the start-line camera cannot miss it."""
import struct, sys
sys.path.insert(0, 'tools')
import surgical
from ground import Ground
from cnet import parse_buf
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
GMD = '02_derived/SE1/gmd_1.bin'
TYPES = (2, 96, 6, 8)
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

def tangent(s):
    i = min(len(pts)-2, max(1, int(s / max(cum[-1], 1e-6) * (len(pts)-1))))
    tx = pts[i][0]-pts[i-1][0]; tz = pts[i][2]-pts[i-1][2]
    n = (tx*tx+tz*tz)**0.5 or 1e-6
    return tx/n, tz/n

g = Ground(GMD)
cands = [i for i, d in sorted(by.items())
         if struct.unpack_from('<I', d, 12)[0] in TYPES]
print('candidate actors: %d' % len(cands))

ROWS = (10.0, 16.0, 22.0, 28.0)
patches, put, miss = {}, 0, 0
for j, idx in enumerate(cands):
    row = j % len(ROWS)
    s = ROWS[row]
    slot = j // len(ROWS)
    lat = -6.0 + 1.5 * (slot % 9)          # -6 .. +6 m across the road
    x, _y, z = at(s)
    tx, tz = tangent(s)
    px, pz = x - tz * lat, z + tx * lat
    gy = g.height(px, pz)
    if gy is None:
        miss += 1
        continue
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, px, gy + 0.35, pz)
    patches[('Cact', idx)] = bytes(d)
    put += 1
print('placed %d, no ground %d' % (put, miss))

b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig), 'size changed'
print('diff bytes %d' % sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_BLOCK.TRK', 'wb').write(b)
