"""Render SE1's racing line and the relocated props, as a sanity check.

    python tools/render_se1.py
"""
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, 'tools')
import grpi  # noqa: E402
from cnet import parse_buf  # noqa: E402
from resources import TrackFile  # noqa: E402

S = 1500
PAD = 60
BIG_HOP = 60.0
MOD = '02_derived/SE1_obstacles.TRK'
BASE = '02_derived/trk/DATA_LOCSE_SE1.TRK'


def mesh(tf):
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'gmd ':
            tmp = os.path.join(tempfile.gettempdir(), 'rs_gmd.bin')
            open(tmp, 'wb').write(tf.data_for(sh))
            vs, recs, _ = grpi.load(tmp)
            return vs, grpi.quads_to_tris(recs, len(vs))
    return [], []


def line_of(tf, net=1):
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == net:
            return parse_buf(tf.data_for(sh))['nodes']
    return []


def props(tf):
    import struct
    out = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        if struct.unpack_from('<I', d, 12)[0] != 2:
            continue
        x, y, z = struct.unpack_from('<fff', d, 16)
        out.append((sh.meta['assetIndex'], x, y, z))
    return out


def main():
    tf = TrackFile(MOD)
    vs, tris = mesh(tf)
    nodes = line_of(tf)
    mod_props = props(tf)
    base_props = props(TrackFile(BASE))
    moved = json.load(open('02_derived/SE1_obstacles.json'))['placed']
    moved_idx = {m['index'] for m in moved}

    xs = [v[0] for v in vs]
    zs = [v[2] for v in vs]
    x0, x1 = min(xs), max(xs)
    z0, z1 = min(zs), max(zs)
    sc = (S - 2 * PAD) / max(x1 - x0, z1 - z0, 1e-6)

    def P(x, z):
        return (PAD + (x - x0) * sc, S - PAD - (z - z0) * sc)

    img = Image.new('RGB', (S, S), (16, 16, 20))
    d = ImageDraw.Draw(img)
    for t in tris:
        for i in range(3):
            a = vs[t[i]]
            b = vs[t[(i + 1) % 3]]
            d.line([P(a[0], a[2]), P(b[0], b[2])], fill=(46, 48, 58))

    keep = [nodes[0]]
    for n in nodes[1:]:
        if ((n['x'] - keep[-1]['x']) ** 2 + (n['z'] - keep[-1]['z']) ** 2) ** 0.5 <= BIG_HOP:
            keep.append(n)
    for i in range(len(keep) - 1):
        d.line([P(keep[i]['x'], keep[i]['z']), P(keep[i + 1]['x'], keep[i + 1]['z'])],
               fill=(0, 200, 110), width=2)

    for idx, x, y, z in mod_props:
        px, py = P(x, z)
        if idx in moved_idx:
            d.ellipse([px - 11, py - 11, px + 11, py + 11], outline=(255, 130, 0), width=3)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(255, 220, 90))
        else:
            d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(110, 112, 135))

    d.text((14, 14), 'SE1 True Grits  %d tris  %d line nodes  %d moved props'
           % (len(tris), len(keep), len(moved)), fill=(240, 240, 240))
    out = '02_derived/SE1_obstacles.png'
    img.save(out)
    print(out, len(tris), len(keep), len(mod_props), len(moved))


if __name__ == '__main__':
    main()
