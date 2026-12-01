"""Place N extra type-2 props on the BL1 racing line, snapped to ground.

Why Cnet_2 and not Cnet_1:
  Cnet_1 (592 nodes) stores its nodes scrambled - consecutive records are not
  neighbours, so any walk needs nearest-neighbour repair and still doubles back
  over the lap (2761 m for a ~1120 m circuit).
  Cnet_2 (208 nodes) is already stored in drivable order: total walk 1122 m,
  median hop 4.52 m, zero hops over 60 m. It IS the clean closed loop.

Placement:
  * walk Cnet_2 in storage order, emit a point every `spacing` metres
  * ray-cast the gmd collision mesh for ground height
  * clone a type-2 Cact template (it carries a real o3d model), retarget XYZ
  * new Cact indices start at 326 (Cact max is 325; 110/121/311 are taken by
    Csac, which reuses the same TCAt magic and must not be overwritten)

Outputs 02_derived/BL1_obstacles.TRK + .json
"""
import sys, json, math, os
sys.path.insert(0, 'tools')
from mod_build import read_actors, build_cact, nested, BL1
from cnet import parse as parse_cnet
from ground import Ground
from surgical import rebuild, load

NET = '02_derived/BL1/Cnet_2.bin'
GMD = '02_derived/BL1/gmd_1.bin'
OUT_TRK = '02_derived/BL1_obstacles.TRK'
FIRST_FREE_INDEX = 326


def lap_points(spacing):
    """Sample the Cnet_2 loop every `spacing` metres, in storage order.

    Returns (x, z, tx, tz) where (tx, tz) is the unit tangent, so callers can
    offset sideways from the centre line.
    """
    d = parse_cnet(NET)
    pts = [(n['x'], n['y'], n['z']) for n in d['nodes']]
    pts.append(pts[0])
    out, acc = [], 0.0
    for i in range(len(pts) - 1):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[i + 1]
        seg = math.dist((x0, z0), (x1, z1))
        if seg < 1e-6:
            continue
        tx, tz = (x1 - x0) / seg, (z1 - z0) / seg
        t = 0.0
        while acc + seg * (1 - t) >= spacing:
            t += (spacing - acc) / seg
            out.append((x0 + (x1 - x0) * t, z0 + (z1 - z0) * t, tx, tz))
            acc = 0.0
        acc += seg * (1 - t)
    return out


# Lateral offset pattern (metres, +ve = left of travel). A repeating slalom
# reads as deliberate obstacle design rather than a dotted line down the middle.
OFFSETS = (0.0, 2.6, -2.6, 1.4, -1.4, 3.4, -3.4, 0.0)


def main(count=26, spacing=40.0):
    acts = read_actors()
    props = [a for a in acts if a['atype'] == 2]
    tmpl_by_model = {}
    for a in props:
        tmpl_by_model.setdefault((a['ref'], a['refidx']), a)
    tmpl = sorted(tmpl_by_model.values(), key=lambda a: -a['asset_id'])

    g = Ground(GMD)
    placed = []
    skipped = 0
    for n, (x, z, tx, tz) in enumerate(lap_points(spacing)):
        if len(placed) >= count:
            break
        # left-hand normal of the tangent in the XZ plane
        off = OFFSETS[n % len(OFFSETS)]
        px, pz = x - tz * off, z + tx * off
        h = g.height(px, pz)
        if h is None:
            h = g.height(x, z)
            px, pz = x, z
        if h is None:
            skipped += 1
            continue
        placed.append((px, h, pz))
    print(f'{len(placed)} placements ({skipped} candidates had no ground beneath)')

    inserts = []
    meta = []
    for i, (x, y, z) in enumerate(placed):
        t = tmpl[i % len(tmpl)]
        tail = nested(t['raw'])[0][2][20:]
        idx = FIRST_FREE_INDEX + i
        data = build_cact(idx, 2, (x, y, z), t['ref'], t['refidx'], tail_payload=tail)
        inserts.append((('Cact', 325), 'Cact', idx, data))
        meta.append(dict(index=idx, x=x, y=y, z=z,
                         model=t['ref'].strip(), modelIdx=t['refidx']))

    out = rebuild(BL1, inserts=inserts)
    open(OUT_TRK, 'wb').write(out)
    print(f'wrote {OUT_TRK}  {len(out):,} b (orig {os.path.getsize(BL1):,})')
    json.dump(meta, open('02_derived/BL1_obstacles.json', 'w'), indent=1)
    return OUT_TRK


if __name__ == '__main__':
    main()
