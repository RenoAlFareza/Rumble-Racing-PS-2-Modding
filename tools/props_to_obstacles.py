"""Turn SE1's roadside props into slalom obstacles on the racing line.

Why move props instead of inserting new actors: this is a SAME-SIZE edit. Each
type-2 actor keeps its model reference and its type-specific tail, and only the
three XYZ floats change. The .TRK therefore keeps its exact byte length, the
disc keeps its exact layout, and nothing about the resource count changes --
which is the one thing the retail loader has never been asked to accept.

The racing line is Cnet net index 1 on SE1: 154 nodes, 1227 m, a clean closed
loop that matches the in-game minimap. Hops >60 m in that net are closing
artefacts, so they are filtered out before sampling.

    python tools/props_to_obstacles.py [--count 30] [--spacing 36]
"""
import argparse
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, 'tools')
import grpi  # noqa: E402
import surgical  # noqa: E402
from cnet import parse_buf  # noqa: E402
from ground import Ground  # noqa: E402
from resources import TrackFile  # noqa: E402

CODE = 'SE1'
TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
# The DONt header's `net` field is (assetIndex - 1). SE1's road centreline is
# assetIndex 2 (DONt net 1): 154 nodes, 1227 m, a clean closed loop whose width
# is 3.0-10.0 m. assetIndex 1 is a 425-node spline only 0.4 m wide, and its
# nodes are stored out of order, so it cannot be used for ordered placement.
LINE_INDEX = 2
BIG_HOP = 60.0


def load_track(path=TRK):
    return TrackFile(path)


def extract(tf, asset, index):
    for sh in tf.shdrs:
        if sh.meta['asset'] == asset and sh.meta['assetIndex'] == index:
            return tf.data_for(sh)
    raise SystemExit('%s_%d not found' % (asset, index))


def ground_of(tf):
    tmp = os.path.join(tempfile.gettempdir(), 'se1_gmd.bin')
    open(tmp, 'wb').write(extract(tf, 'gmd ', 1))
    return Ground(tmp)


def actors(tf):
    """Every Cact with its type, model ref and raw bytes."""
    out = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        atype = struct.unpack_from('<I', d, 12)[0]
        x, y, z = struct.unpack_from('<fff', d, 16)
        s0 = struct.unpack_from('<I', d, 4)[0]
        ref = d[s0 + 12:s0 + 16][::-1].decode('latin-1', 'replace')
        mdi = struct.unpack_from('<I', d, s0 + 16)[0]
        out.append(dict(index=sh.meta['assetIndex'], atype=atype, x=x, y=y, z=z,
                        ref=ref.strip(), refidx=mdi, raw=d))
    return out


def racing_line(tf):
    """Ordered points of the race centreline, big closing hops removed."""
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == LINE_INDEX:
            net = parse_buf(tf.data_for(sh))
            break
    else:
        raise SystemExit('no Cnet assetIndex %d' % LINE_INDEX)
    print('racing line: DONt net %d, %d nodes, widths %s'
          % (net['net'], len(net['nodes']),
             sorted({round(n['w'], 1) for n in net['nodes']})))
    pts = [(n['x'], n['z']) for n in net['nodes']]
    keep = [pts[0]]
    for p in pts[1:]:
        if ((p[0] - keep[-1][0]) ** 2 + (p[1] - keep[-1][1]) ** 2) ** 0.5 <= BIG_HOP:
            keep.append(p)
    return keep


def resample(pts, spacing):
    """Points every `spacing` metres with a unit tangent."""
    out = []
    carry = 0.0
    for i in range(len(pts) - 1):
        ax, az = pts[i]
        bx, bz = pts[i + 1]
        seg = ((bx - ax) ** 2 + (bz - az) ** 2) ** 0.5
        if seg < 1e-6:
            continue
        tx, tz = (bx - ax) / seg, (bz - az) / seg
        s = carry
        while s < seg:
            out.append((ax + tx * s, az + tz * s, tx, tz))
            s += spacing
        carry = s - seg
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--count', type=int, default=30)
    ap.add_argument('--spacing', type=float, default=36.0)
    ap.add_argument('--max-offset', type=float, default=3.6)
    ap.add_argument('--out', default='02_derived/SE1_obstacles.TRK')
    a = ap.parse_args()

    tf = load_track()
    g = ground_of(tf)
    line = racing_line(tf)
    all_actors = actors(tf)
    props = [p for p in all_actors if p['atype'] == 2]
    print('SE1: %d actors, %d type-2 props, racing line %d nodes'
          % (len(all_actors), len(props), len(line)))

    # slalom: alternate side each gate so a gap always exists
    gates = resample(line, a.spacing)
    print('placement slots: %d (%.0f m spacing)' % (len(gates), a.spacing))

    props.sort(key=lambda p: p['index'])

    patches = {}
    placed = []
    used_slots = set()
    gi = 0
    for n, p in enumerate(props):
        if len(placed) >= a.count:
            break
        # walk forward for an unused slot that yields ground
        while len(used_slots) < len(gates):
            slot = gi % len(gates)
            gi += 1
            if slot in used_slots:
                continue
            x, z, tx, tz = gates[slot]
            side = 1.0 if (slot % 2 == 0) else -1.0
            off = a.max_offset * side * (0.55 + 0.45 * ((slot % 3) / 2.0))
            px, pz = x - tz * off, z + tx * off
            y = g.height(px, pz)
            if y is None:
                used_slots.add(slot)
                continue
            used_slots.add(slot)
            # rewrite only the XYZ floats; type, model and tail are untouched
            d = bytearray(p['raw'])
            struct.pack_into('<fff', d, 16, px, y + 0.05, pz)
            patches[('Cact', p['index'])] = bytes(d)
            placed.append(dict(index=p['index'], model=p['ref'], modelIdx=p['refidx'],
                               slot=slot, ox=p['x'], oy=p['y'], oz=p['z'],
                               x=px, y=y + 0.05, z=pz))
            break

    print('placed %d of %d props over %d slots'
          % (len(placed), len(props), len(gates)))
    out = surgical.rebuild(TRK, patches=patches)
    orig = open(TRK, 'rb').read()
    print('rebuild: %d -> %d bytes  same_size=%s'
          % (len(orig), len(out), len(orig) == len(out)))
    open(a.out, 'wb').write(out)
    json.dump(dict(track=CODE, net=LINE_INDEX, spacing=a.spacing, placed=placed),
              open('02_derived/SE1_obstacles.json', 'w'), indent=1)
    print('wrote', a.out)


if __name__ == '__main__':
    main()
