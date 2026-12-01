"""Move SE1's sightseeing props onto the racing line, staying near home.

The `wall` experiment proved `Cact` XYZ does drive rendering: teleporting every
model-bearing actor made the checkered-flag arch vanish from the start line.
But a stack of 125 actors 30 m ahead rendered as almost nothing, which suggests
an actor is only drawn while the game considers it "in" its own patch of track.

So this variant is deliberately conservative: each prop is projected onto the
nearest point of the racing line and nudged a couple of metres to one side, so
it becomes a trackside obstacle without travelling far from where the game
already expects to find it. Displacements stay roughly 3-25 m instead of 2000.

Model-bearing actor types on SE1 are 2 (65 props), 3 (1) and 96 (59). All three
carry a real `o3d `/`o3da` model reference, so all three are movable scenery.

    python tools/props_onto_road.py [--max-dist 30] [--offset 2.8]
"""
import argparse
import json
import math
import os
import struct
import sys
import tempfile

sys.path.insert(0, 'tools')
import surgical  # noqa: E402
from cnet import parse_buf  # noqa: E402
from resources import TrackFile  # noqa: E402

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
LINE_INDEX = 2          # assetIndex 2 == DONt net 1, the drivable centreline
BIG_HOP = 60.0
MOVABLE = (2, 3, 96)    # actor types whose aRSL points at a real model


def extract(tf, asset, index):
    for sh in tf.shdrs:
        if sh.meta['asset'] == asset and sh.meta['assetIndex'] == index:
            return tf.data_for(sh)
    raise SystemExit('%s_%d not found' % (asset, index))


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
    print('racing line: DONt net %d, %d nodes kept'
          % (net['net'], len(keep)))
    return keep


def project(pts, x, z):
    """Nearest point on the polyline: (px, py, pz, tx, tz, dist)."""
    best = None
    for a, b in zip(pts, pts[1:]):
        ax, ay, az = a
        bx, by, bz = b
        dx, dz = bx - ax, bz - az
        seg2 = dx * dx + dz * dz
        if seg2 < 1e-9:
            continue
        t = ((x - ax) * dx + (z - az) * dz) / seg2
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        px, py, pz = ax + dx * t, ay + (by - ay) * t, az + dz * t
        d = math.hypot(x - px, z - pz)
        if best is None or d < best[5]:
            L = math.sqrt(seg2)
            best = (px, py, pz, dx / L, dz / L, d)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max-dist', type=float, default=30.0,
                    help='only props this close to the line are pulled in')
    ap.add_argument('--offset', type=float, default=2.8)
    ap.add_argument('--out', default='02_derived/SE1_road.TRK')
    a = ap.parse_args()

    tf = TrackFile(TRK)
    line = racing_line(tf)
    all_actors = actors(tf)
    movers = [p for p in all_actors
              if p['atype'] in MOVABLE and p['ref'] in ('o3d', 'o3da')]
    print('SE1: %d actors, %d model-bearing, line %d nodes'
          % (len(all_actors), len(movers), len(line)))

    patches = {}
    placed = []
    for n, p in enumerate(sorted(movers, key=lambda q: q['index'])):
        hit = project(line, p['x'], p['z'])
        if hit is None or hit[5] > a.max_dist:
            continue
        px, py, pz, tx, tz, dist = hit
        side = 1.0 if (n % 2 == 0) else -1.0
        off = a.offset * side * (0.6 + 0.4 * ((n % 3) / 2.0))
        nx, nz = px - tz * off, pz + tx * off
        d = bytearray(p['raw'])
        struct.pack_into('<fff', d, 16, nx, py + 0.05, nz)
        patches[('Cact', p['index'])] = bytes(d)
        placed.append(dict(index=p['index'], atype=p['atype'], model=p['ref'],
                           moved=round(dist, 2), ox=p['x'], oy=p['y'], oz=p['z'],
                           x=round(nx, 2), y=round(py + 0.05, 2), z=round(nz, 2)))

    moved = [q['moved'] for q in placed]
    moved.sort()
    if moved:
        print('pulled %d props onto the line; move distance p10=%.1f p50=%.1f p90=%.1f max=%.1f'
              % (len(moved), moved[len(moved) // 10], moved[len(moved) // 2],
                 moved[9 * len(moved) // 10], moved[-1]))

    out = surgical.rebuild(TRK, patches=patches)
    orig = open(TRK, 'rb').read()
    print('rebuild: %d -> %d bytes  same_size=%s'
          % (len(orig), len(out), len(orig) == len(out)))
    open(a.out, 'wb').write(out)
    json.dump(dict(track='SE1', net=LINE_INDEX, offset=a.offset, placed=placed),
              open('02_derived/SE1_road.json', 'w'), indent=1)
    print('wrote', a.out)


if __name__ == '__main__':
    main()
