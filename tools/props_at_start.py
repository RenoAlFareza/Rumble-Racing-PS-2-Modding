"""Diagnostic: stack every prop right in front of the start line.

A negative or ambiguous result from a full-lap scatter is hard to read, because
obstacles spaced 20+ m apart are easy to miss in a single frame. This variant
moves all props onto the first stretch of road ahead of the grid, so one
screenshot after the start either shows a wall of props or proves the actor
edit is not taking effect.

    python tools/props_at_start.py [--count 40] [--span 120]
"""
import argparse
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, 'tools')
import surgical  # noqa: E402
from cnet import parse_buf  # noqa: E402
from ground import Ground  # noqa: E402
from resources import TrackFile  # noqa: E402

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
LINE_INDEX = 2
BIG_HOP = 60.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--count', type=int, default=40)
    ap.add_argument('--span', type=float, default=140.0)
    ap.add_argument('--out', default='02_derived/SE1_startwall.TRK')
    a = ap.parse_args()

    tf = TrackFile(TRK)
    gmd = [s for s in tf.shdrs if s.meta['asset'] == 'gmd '][0]
    tmp = os.path.join(tempfile.gettempdir(), 'pw_gmd.bin')
    open(tmp, 'wb').write(tf.data_for(gmd))
    g = Ground(tmp)

    net = None
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == LINE_INDEX:
            net = parse_buf(tf.data_for(sh))
    nodes = net['nodes']
    keep = [nodes[0]]
    for n in nodes[1:]:
        if ((n['x'] - keep[-1]['x']) ** 2 + (n['z'] - keep[-1]['z']) ** 2) ** 0.5 <= BIG_HOP:
            keep.append(n)

    # walk the centreline for `span` metres, emitting evenly spaced points
    pts = []
    acc = 0.0
    for i in range(len(keep) - 1):
        ax, az = keep[i]['x'], keep[i]['z']
        bx, bz = keep[i + 1]['x'], keep[i + 1]['z']
        seg = ((bx - ax) ** 2 + (bz - az) ** 2) ** 0.5
        if seg < 1e-6:
            continue
        tx, tz = (bx - ax) / seg, (bz - az) / seg
        s = 0.0
        while s < seg and acc + s <= a.span:
            pts.append((ax + tx * s, az + tz * s, tx, tz))
            s += 4.0
        acc += seg
        if acc > a.span:
            break
    print('centreline points ahead of the grid: %d (%.0f m)' % (len(pts), a.span))

    props = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        if struct.unpack_from('<I', d, 12)[0] != 2:
            continue
        props.append((sh.meta['assetIndex'], d))
    props.sort()
    print('type-2 props available: %d' % len(props))

    patches = {}
    placed = []
    for k, (idx, d) in enumerate(props[:a.count]):
        x, z, tx, tz = pts[k % len(pts)]
        # alternate lanes but stay on the road
        off = 0.0 if k % 2 == 0 else 2.2
        px, pz = x - tz * off, z + tx * off
        y = g.height(px, pz)
        if y is None:
            continue
        nd = bytearray(d)
        struct.pack_into('<fff', nd, 16, px, y + 0.05, pz)
        patches[('Cact', idx)] = bytes(nd)
        placed.append(dict(index=idx, x=px, y=y + 0.05, z=pz))

    out = surgical.rebuild(TRK, patches=patches)
    open(a.out, 'wb').write(out)
    json.dump(dict(placed=placed), open('02_derived/SE1_startwall.json', 'w'), indent=1)
    print('patched %d props; %d bytes (retail %d)'
          % (len(placed), len(out), os.path.getsize(TRK)))


if __name__ == '__main__':
    main()
