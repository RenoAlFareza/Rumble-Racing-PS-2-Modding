"""Build the final SE1 obstacle mod: a slalom of checkered markers plus a
power-up line, distributed over the whole lap.

Design, and why each decision is what it is
-------------------------------------------
* Only actors the game ACTUALLY instantiates are used. RAM probing (see
  mem_probe.py) found 158 of SE1's 241 actors present in Emotion Engine RAM
  once the track is loaded:
      type 96  59/59   checkered road markers   <- tall, reads as an obstacle
      type  2  37/65   small props
      type 84  25/25   NULL model, invisible
      type  8  18/23   power-up bubbles
      type  6  15/32
      type 103  2/26
      type 102  0/9    never instantiated at all
  So type 102 is excluded and type 96 is the backbone of the slalom.

* Y is raycast against SE1's OWN collision mesh (02_derived/SE1/gmd_1.bin).
  The earlier tooling used BL1's gmd -- a real bug that put obstacles under the
  terrain. Retail markers sit within a few cm of the surface (measured:
  type 96 median y-ground = -0.00), so `ground + 0.10` reproduces retail.

* Placement is a slalom: alternating lateral offsets, even arc spacing, so the
  result is a driveable gate sequence rather than a wall.

* Patch is same-size (only the 12 XYZ bytes per actor change), so the disc needs
  no ISO rebuild -- build_disc.py overwrites SE1.TRK in place.
"""
import json
import struct
import sys

sys.path.insert(0, 'tools')
import surgical
from cnet import parse_buf
from ground import Ground
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
GMD = '02_derived/SE1/gmd_1.bin'
OUT_TRK = '02_derived/SE1_FINAL.TRK'
OUT_JSON = '02_derived/SE1_FINAL.json'

GATE_TYPE = 96
POWERUP_TYPE = 8
PROP_TYPE = 2
ONEOFF_TYPE = 3
# Types that actually have a model AND are instantiated at runtime.
VISIBLE = (GATE_TYPE, PROP_TYPE, POWERUP_TYPE, ONEOFF_TYPE)
LIFT = 0.10                 # metres above the collision surface
SLALOM = (-2.8, 2.8)              # lateral offsets, alternating on the tarmac


def interleave(groups):
    """Round-robin several index lists so consecutive slots differ in model."""
    out = []
    queues = [list(g) for g in groups if g]
    while queues:
        for q in queues:
            if q:
                out.append(q.pop(0))
        queues = [q for q in queues if q]
    return out


def racing_line(tf):
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == 2:
            net = parse_buf(tf.data_for(sh))
            return [(n['x'], n['y'], n['z']) for n in net['nodes']]
    raise SystemExit('no Cnet assetIndex 2')


class Lap:
    def __init__(self, pts):
        self.pts = pts
        self.cum = [0.0]
        for i in range(1, len(pts)):
            dx = pts[i][0] - pts[i - 1][0]
            dz = pts[i][2] - pts[i - 1][2]
            self.cum.append(self.cum[-1] + (dx * dx + dz * dz) ** 0.5)

    @property
    def length(self):
        return self.cum[-1]

    def _seg(self, s):
        s %= self.length
        lo, hi = 0, len(self.cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if self.cum[mid] < s:
                lo = mid + 1
            else:
                hi = mid
        return max(1, lo), s

    def at(self, s):
        i, s = self._seg(s)
        span = self.cum[i] - self.cum[i - 1] or 1e-6
        t = (s - self.cum[i - 1]) / span
        return [self.pts[i - 1][k] + (self.pts[i][k] - self.pts[i - 1][k]) * t
                for k in range(3)]

    def tangent(self, s):
        i, _ = self._seg(s)
        i = min(len(self.pts) - 2, i)
        tx = self.pts[i][0] - self.pts[i - 1][0]
        tz = self.pts[i][2] - self.pts[i - 1][2]
        n = (tx * tx + tz * tz) ** 0.5 or 1e-6
        return tx / n, tz / n

    def offset_point(self, s, lat):
        x, _y, z = self.at(s)
        tx, tz = self.tangent(s)
        return x - tz * lat, z + tx * lat


def main():
    res, _ctrl = surgical.load(TRK)
    tf = TrackFile(TRK)
    raw = {r.index: bytes(r.data) for r in res if r.asset == 'Cact'}
    atype = {i: struct.unpack_from('<I', d, 12)[0] for i, d in raw.items()}

    gates = sorted(i for i, t in atype.items() if t == GATE_TYPE)
    pows = sorted(i for i, t in atype.items() if t == POWERUP_TYPE)
    props = sorted(i for i, t in atype.items() if t == PROP_TYPE)
    ones = sorted(i for i, t in atype.items() if t == ONEOFF_TYPE)
    print('gates %d, props %d, power-ups %d, one-offs %d'
          % (len(gates), len(props), len(pows), len(ones)))

    lap = Lap(racing_line(tf))
    print('lap %.1f m over %d nodes' % (lap.length, len(lap.pts)))
    ground = Ground(GMD)
    print('collision mesh: %d triangles' % len(ground.tris))

    # Every visible actor gets a slot. Interleaved so the lap does not read as
    # long runs of one model, and the big markers are spread evenly rather than
    # clumping. Power-ups are folded in as well -- they hover, so they fill the
    # gaps between ground props.
    order = interleave([gates, props, ones, pows])
    print('slots: %d  (spacing %.1f m)' % (len(order), lap.length / len(order)))

    patches, report = {}, []

    def place(idx, s, lat, lift):
        """Put actor `idx` at arc position s, lateral offset lat.

        Walks the offset in towards the centreline until it lands on the
        collision mesh: an actor hanging off the edge of the road reads as
        broken, and the mesh does not cover the grass everywhere.
        """
        px = pz = gy = None
        for scale in (1.0, 0.8, 0.6, 0.4, 0.2, 0.0):
            px, pz = lap.offset_point(s, lat * scale)
            gy = ground.height(px, pz)
            if gy is not None:
                break
        falling = gy is None
        if falling:
            # The Cnet spline rides ~1.4 m UNDER the tarmac, so using it would
            # bury the actor. Fall back to the actor's own retail Y, which is a
            # known-good surface height.
            gy = struct.unpack_from('<f', raw[idx], 20)[0]
        y = gy + lift
        d = bytearray(raw[idx])
        struct.pack_into('<fff', d, 16, px, y, pz)
        patches[('Cact', idx)] = bytes(d)
        report.append({'index': idx, 'type': atype[idx], 's': round(s, 1),
                       'lat': round(lat, 2), 'x': round(px, 2),
                       'y': round(y, 2), 'z': round(pz, 2),
                       'ground': not falling})

    # 1) Markers: a genuine slalom ON the tarmac. The road is 3-10 m wide, so
    #    +/-2.8 m keeps each marker on the driving surface and forces a weave.
    step = lap.length / len(gates)
    for i, idx in enumerate(gates):
        s = (i + 0.3) * step
        place(idx, s, SLALOM[i % 2], LIFT)

    # 2) Props: roadside decoration just outside the racing line.
    step = lap.length / len(props)
    for i, idx in enumerate(props):
        s = (i + 0.7) * step
        place(idx, s, SLALOM[i % 2] * 1.9, LIFT)

    # 3) The lone one-off prop goes on the centreline.
    for i, idx in enumerate(ones):
        place(idx, lap.length * 0.5, 0.0, LIFT)

    # 4) Power-ups: hover above the centreline so they read as collectables.
    step = lap.length / len(pows)
    for i, idx in enumerate(pows):
        s = (i + 0.5) * step
        place(idx, s, 0.0, 0.6)



    out = surgical.rebuild(TRK, patches=patches)
    orig = open(TRK, 'rb').read()
    if len(out) != len(orig):
        raise SystemExit('size changed (%d -> %d); in-place patch requires '
                         'identical size' % (len(orig), len(out)))
    open(OUT_TRK, 'wb').write(out)

    grounded = sum(1 for r in report if r['ground'])
    print('placed %d actors (%d on collision mesh, %d fallback)'
          % (len(report), grounded, len(report) - grounded))
    print('size kept at %d bytes, %d bytes differ from retail'
          % (len(out), sum(1 for a, b in zip(orig, out) if a != b)))
    json.dump({'lap_m': round(lap.length, 1), 'placed': report},
              open(OUT_JSON, 'w'), indent=1)
    print('wrote %s + %s' % (OUT_TRK, OUT_JSON))


if __name__ == '__main__':
    main()
