"""Add visible obstacles by repurposing INVISIBLE actor slots.

Inserting new Cact resources does not render: the game ignores actors beyond the
ones the shipped file already lists. But SE1 carries 93 actors whose aRSL model
ref is NULL (types 6, 84, 102, 103, 85) -- they exist for gameplay logic and
draw nothing. Overwriting those slots with a visible gate model adds obstacles
without changing the resource count, the resource order, or the file size.

  python add_gates.py --types 6 --count 12 --from-idx 40 --span 130 \
                      --out 02_derived/SE1_GATES.TRK

The template (`--from-idx`) is copied byte-for-byte; only the XYZ floats are
rewritten and the actor is retyped to the template's type. Everything else --
tail flags, aRSL model ref, resource size -- comes from the template, so the
result is a genuine clone of a known-rendering gate.
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surgical
from cnet import parse_buf
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
GMD = '02_derived/BL1/gmd_1.bin'
LINE_INDEX = 2          # Cnet assetIndex whose DONt net is the road


def actors(res):
    out = []
    for r in res:
        if r.asset != 'Cact':
            continue
        d = r.data
        out.append({
            'index': r.index,
            'asset_id': struct.unpack_from('<I', d, 8)[0],
            'atype': struct.unpack_from('<I', d, 12)[0],
            'xyz': struct.unpack_from('<fff', d, 16),
            'ref': bytes(d[struct.unpack_from('<I', d, 4)[0] + 12:
                           struct.unpack_from('<I', d, 4)[0] + 16])[::-1],
            'raw': d,
        })
    return out


def race_line(tf):
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == LINE_INDEX:
            net = parse_buf(tf.data_for(sh))
            break
    else:
        raise SystemExit('no Cnet assetIndex %d' % LINE_INDEX)
    return [(n['x'], n['y'], n['z']) for n in net['nodes']]


def arc(pts):
    cum = [0.0]
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dz = pts[i][2] - pts[i - 1][2]
        cum.append(cum[-1] + (dx * dx + dz * dz) ** 0.5)
    return cum


def at(pts, cum, s):
    s = max(0.0, min(cum[-1], s))
    lo, hi = 0, len(cum) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if cum[mid] < s:
            lo = mid + 1
        else:
            hi = mid
    i = max(1, lo)
    seg = cum[i] - cum[i - 1] or 1e-6
    t = (s - cum[i - 1]) / seg
    x = pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * t
    y = pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t
    z = pts[i - 1][2] + (pts[i][2] - pts[i - 1][2]) * t
    return x, y, z


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--types', default='6',
                    help='comma-separated actor types to sacrifice')
    ap.add_argument('--count', type=int, default=12)
    ap.add_argument('--from-idx', type=int, default=40,
                    help='Cact index of the gate to clone')
    ap.add_argument('--start', type=float, default=0.0,
                    help='metres along the lap for the first gate')
    ap.add_argument('--span', type=float, default=130.0,
                    help='metres of road to fill')
    ap.add_argument('--width', type=float, default=8.0,
                    help='road width for placement (metres)')
    ap.add_argument('--offset', type=float, default=0.0,
                    help='lateral offset for all gates')
    ap.add_argument('--out', default='02_derived/SE1_GATES.TRK')
    a = ap.parse_args()

    want = [int(t) for t in a.types.split(',') if t.strip()]
    res, ctrl = surgical.load(TRK)
    tf = TrackFile(TRK)
    acts = actors(res)
    tmpl = next(x for x in acts if x['index'] == a.from_idx)
    if tmpl['ref'] == b'NULL':
        raise SystemExit('template %d has no model' % a.from_idx)
    print('template Cact_%d type %d model %s size %d' %
          (tmpl['index'], tmpl['atype'], tmpl['ref'], len(tmpl['raw'])))

    victims = [x for x in acts if x['atype'] in want]
    victims.sort(key=lambda x: x['index'])
    if len(victims) < a.count:
        raise SystemExit('only %d actors of type %s, need %d' %
                         (len(victims), want, a.count))
    print('sacrificing %d of %d type-%s actors' %
          (a.count, len(victims), want))

    pts = race_line(tf)
    cum = arc(pts)
    print('lap %.1f m, %d nodes' % (cum[-1], len(pts)))

    patches = {}
    placed = []
    step = a.span / max(1, a.count - 1) if a.count > 1 else 0.0
    for i, v in enumerate(victims[:a.count]):
        s = a.start + step * i
        x, y, z = at(pts, cum, s)
        # nudge sideways inside the road so gates are not all on the centreline
        band = (i % 3) - 1                      # -1, 0, +1
        lateral = band * min(2.6, a.width / 3.0) + a.offset
        j = min(len(pts) - 1, max(1, int(i * len(pts) / max(1, a.count))))
        tx = pts[j][0] - pts[j - 1][0]
        tz = pts[j][2] - pts[j - 1][2]
        n = (tx * tx + tz * tz) ** 0.5 or 1e-6
        px, pz = x - (tz / n) * lateral, z + (tx / n) * lateral

        d = bytearray(tmpl['raw'])              # byte-for-byte clone
        struct.pack_into('<fff', d, 16, px, y, pz)
        # keep the clone's own asset id equal to the slot it occupies
        struct.pack_into('<I', d, 8, v['asset_id'])
        s0 = struct.unpack_from('<I', d, 4)[0]
        struct.pack_into('<I', d, s0 + 4, v['asset_id'])   # aRSL asset id
        patches[('Cact', v['index'])] = bytes(d)
        placed.append({'slot': v['index'], 'was_type': v['atype'],
                       's': round(s, 1), 'x': round(px, 2), 'y': round(y, 2),
                       'z': round(pz, 2)})

    b = surgical.rebuild(TRK, patches=patches)
    orig = open(TRK, 'rb').read()
    same = len(b) == len(orig)
    diffs = sum(1 for i in range(min(len(b), len(orig))) if b[i] != orig[i])
    print('rebuild %d -> %d  same_size=%s  diff_bytes=%d' %
          (len(orig), len(b), same, diffs))
    if not same:
        raise SystemExit('size changed; build_disc needs same-size rewrite')
    open(a.out, 'wb').write(b)
    meta = a.out.replace('.TRK', '.json')
    json.dump({'template': a.from_idx, 'types': want, 'placed': placed},
              open(meta, 'w'), indent=1)
    print('wrote %s (%d placed) + %s' % (a.out, len(placed), meta))


if __name__ == '__main__':
    main()
