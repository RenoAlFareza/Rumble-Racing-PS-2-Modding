"""Spread SE1's movable props as a slalom around the whole lap.

Proven by experiment:
  * `Cact` XYZ drives rendering -- moving all model-bearing actors made the
    start-line flag arch relocate (and stacking them made it vanish).
  * The arch/gate set pieces are actorType 96, not 2. Type 2 are the small
    roadside props. Both carry real `o3d ` models, so both are movable.
  * An actor 2000 m from home is not drawn; a few tens of metres is fine.

So: take every model-bearing actor (types 2, 3, 96), sort by where it currently
sits along the lap, and reposition it onto the racing line at a slalom offset.
Each actor stays near its own patch of track, which keeps whatever streaming or
visibility logic the game uses happy, while the road gets an obstacle every
handful of metres.

    python tools/slalom_lap.py [--offset 3.2] [--min-gap 8]
"""
import argparse
import json
import math
import struct
import sys

sys.path.insert(0, 'tools')
import surgical  # noqa: E402
from cnet import parse_buf  # noqa: E402
from resources import TrackFile  # noqa: E402

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
LINE_INDEX = 2
BIG_HOP = 60.0
MOVABLE = (2, 3, 96)


def actors(tf):
    out = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        atype = struct.unpack_from('<I', d, 12)[0]
        x, y, z = struct.unpack_from('<fff', d, 16)
        s0 = struct.unpack_from('<I', d, 4)[0]
        ref = d[s0 + 12:s0 + 16][::-1].decode('latin-1', 'replace').strip()
        out.append(dict(index=sh.meta['assetIndex'], atype=atype, x=x, y=y, z=z,
                        ref=ref, raw=d))
    return out


def racing_line(tf):
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == LINE_INDEX:
            net = parse_buf(tf.data_for(sh))
            break
    else:
        raise SystemExit('no Cnet assetIndex %d' % LINE_INDEX)
    pts = [(n['x'], n['y'], n['z']) for n in net['nodes']]
    keep = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - keep[-1][0], p[2] - keep[-1][2]) <= BIG_HOP:
            keep.append(p)
    return net['net'], keep


def arc_lengths(pts):
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[2] - a[2]))
    return cum


def at_distance(pts, cum, s):
    """Point + unit tangent at arc length s."""
    for i in range(len(pts) - 1):
        if cum[i + 1] >= s:
            a, b = pts[i], pts[i + 1]
            seg = cum[i + 1] - cum[i]
            t = 0.0 if seg < 1e-9 else (s - cum[i]) / seg
            x = a[0] + (b[0] - a[0]) * t
            y = a[1] + (b[1] - a[1]) * t
            z = a[2] + (b[2] - a[2]) * t
            d = math.hypot(b[0] - a[0], b[2] - a[2])
            if d < 1e-9:
                return x, y, z, 1.0, 0.0
            return x, y, z, (b[0] - a[0]) / d, (b[2] - a[2]) / d
    a, b = pts[-2], pts[-1]
    d = math.hypot(b[0] - a[0], b[2] - a[2]) or 1.0
    return b[0], b[1], b[2], (b[0] - a[0]) / d, (b[2] - a[2]) / d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--offset', type=float, default=3.2)
    ap.add_argument('--types', default='2,3,96',
                    help='comma-separated actor types to move (96 = the big '
                         'checkered gates, 2 = small roadside props)')
    ap.add_argument('--out', default='02_derived/SE1_slalom.TRK')
    a = ap.parse_args()

    want = {int(t) for t in a.types.split(',')}
    tf = TrackFile(TRK)
    netno, line = racing_line(tf)
    cum = arc_lengths(line)
    lap = cum[-1]
    movable = [p for p in actors(tf)
               if p['atype'] in want and p['ref'] in ('o3d', 'o3da')]
    print('SE1: racing line DONt net %d, %d nodes, lap %.1f m' % (netno, len(line), lap))
    print('model-bearing actors: %d' % len(movable))

    # Sort actors by where they already sit along the lap, then hand out evenly
    # spaced slots in that same order. Each actor travels a short distance.
    def s_of(p):
        best = (1e9, 0.0)
        for i in range(len(line) - 1):
            ax, az = line[i][0], line[i][2]
            bx, bz = line[i + 1][0], line[i + 1][2]
            dx, dz = bx - ax, bz - az
            seg2 = dx * dx + dz * dz
            if seg2 < 1e-9:
                continue
            t = ((p['x'] - ax) * dx + (p['z'] - az) * dz) / seg2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            d = math.hypot(p['x'] - (ax + dx * t), p['z'] - (az + dz * t))
            if d < best[0]:
                best = (d, cum[i] + (dx * dx + dz * dz) ** 0.5 * t)
        return best[1]

    movable.sort(key=s_of)

    n = len(movable)
    span = lap / n
    print('distribution: %d actors over %.0f m lap = one per %.1f m'
          % (n, lap, span))

    # Each actor is pulled sideways onto the road at *its own* along-lap
    # position, not relocated to an evenly spaced slot. Travel is therefore
    # purely lateral (roughly 2-30 m) instead of up to 180 m, which keeps each
    # prop inside the patch of track the game already draws it in.
    patches = {}
    placed = []
    for i, p in enumerate(movable):
        s = s_of(p)
        x, y, z, tx, tz = at_distance(line, cum, s)
        # alternate sides; every third one sits nearer the middle so the player
        # always has a gap to aim at
        band = i % 3
        if band == 0:
            off = a.offset          # right, hard
        elif band == 1:
            off = -a.offset         # left, hard
        else:
            off = 0.0               # centre, thread it
        nx, nz = x - tz * off, z + tx * off
        d = bytearray(p['raw'])
        struct.pack_into('<fff', d, 16, nx, y + 0.05, nz)
        patches[('Cact', p['index'])] = bytes(d)
        placed.append(dict(index=p['index'], atype=p['atype'], model=p['ref'],
                           s=round(s, 1), off=round(off, 2),
                           ox=round(p['x'], 2), oy=round(p['y'], 2), oz=round(p['z'], 2),
                           x=round(nx, 2), y=round(y + 0.05, 2), z=round(nz, 2)))

    dists = sorted(math.hypot(q['x'] - q['ox'], q['z'] - q['oz']) for q in placed)
    print('travel distance p50=%.1f p90=%.1f max=%.1f m'
          % (dists[len(dists) // 2], dists[9 * len(dists) // 10], dists[-1]))

    out = surgical.rebuild(TRK, patches=patches)
    orig = open(TRK, 'rb').read()
    print('rebuild: %d -> %d bytes  same_size=%s'
          % (len(orig), len(out), len(orig) == len(out)))
    open(a.out, 'wb').write(out)
    json.dump(dict(track='SE1', net=netno, offset=a.offset, placed=placed),
              open('02_derived/SE1_slalom.json', 'w'), indent=1)
    print('wrote', a.out)


if __name__ == '__main__':
    main()
