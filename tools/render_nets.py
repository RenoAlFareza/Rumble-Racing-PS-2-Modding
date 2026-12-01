"""Plot each Cnet network beside the in-game minimap, to identify the racing line.

The HUD minimap is drawn from one of the DONt networks. Matching its shape by
eye is guesswork, so this puts the minimap crop next to a top-down render of
every network, with hops >60 m drawn red so scrambled networks are obvious.

    python render_nets.py SE1 --shot 02_derived/shots/wl_045.png \
        --crop 270,700,660,864
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, 'tools')
import grpi  # noqa: E402
from cnet import parse_buf  # noqa: E402
from resources import TrackFile  # noqa: E402

S = 560


def nets_and_mesh(code):
    path = '02_derived/trk/DATA_LOC%s_%s.TRK' % (code[:2], code)
    tf = TrackFile(path)
    nets = [parse_buf(tf.data_for(sh)) for sh in tf.shdrs
            if sh.meta['asset'] == 'Cnet']
    vs, tris = [], []
    gsh = [s for s in tf.shdrs if s.meta['asset'] == 'gmd ']
    if gsh:
        import tempfile
        tmp = os.path.join(tempfile.gettempdir(), 'rn_gmd.bin')
        open(tmp, 'wb').write(tf.data_for(gsh[0]))
        vs, recs, _ = grpi.load(tmp)
        tris = grpi.quads_to_tris(recs, len(vs))
    return nets, vs, tris


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('code')
    ap.add_argument('--shot', required=True)
    ap.add_argument('--crop', default='270,700,660,864')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()

    nets, vs, tris = nets_and_mesh(a.code)
    xs = [n['x'] for d in nets for n in d['nodes']]
    zs = [n['z'] for d in nets for n in d['nodes']]
    x0, x1 = min(xs), max(xs)
    z0, z1 = min(zs), max(zs)
    pad = 28
    sc = (S - 2 * pad) / max(x1 - x0, z1 - z0, 1e-6)

    def P(x, z):
        return (pad + (x - x0) * sc, S - pad - (z - z0) * sc)

    shot = Image.open(a.shot).convert('RGB')
    cx0, cy0, cx1, cy1 = [int(v) for v in a.crop.split(',')]
    mini = shot.crop((cx0, cy0, cx1, cy1))
    mini = mini.resize((S, int(S * mini.height / mini.width)), Image.LANCZOS)

    H = max(S, mini.height + 26)
    canvas = Image.new('RGB', (S * (len(nets) + 1) + 8 * len(nets), H), (18, 18, 22))
    canvas.paste(mini, (0, 0))
    d0 = ImageDraw.Draw(canvas)
    d0.text((6, mini.height + 4), 'in-game minimap', fill=(255, 235, 120))

    for k, net in enumerate(nets):
        ox = (k + 1) * (S + 8)
        img = Image.new('RGB', (S, S), (18, 18, 22))
        d = ImageDraw.Draw(img)
        for t in tris:
            for i in range(3):
                aa = vs[t[i]]
                bb = vs[t[(i + 1) % 3]]
                d.line([P(aa[0], aa[2]), P(bb[0], bb[2])], fill=(42, 44, 54))

        ns = net['nodes']
        for i in range(len(ns) - 1):
            dx = ns[i + 1]['x'] - ns[i]['x']
            dz = ns[i + 1]['z'] - ns[i]['z']
            big = (dx * dx + dz * dz) ** 0.5 > 60
            d.line([P(ns[i]['x'], ns[i]['z']), P(ns[i + 1]['x'], ns[i + 1]['z'])],
                   fill=(230, 60, 60) if big else (0, 235, 120), width=1)
        for n in ns:
            px, py = P(n['x'], n['z'])
            d.ellipse([px - 1, py - 1, px + 1, py + 1], fill=(255, 240, 140))
        d.text((6, 6), 'net%d  %d nodes' % (net['net'], len(ns)),
               fill=(255, 255, 255))
        canvas.paste(img, (ox, 0))

    out = a.out or '02_derived/nets_%s.png' % a.code
    canvas.save(out)
    print('%s -> %s (%d nets, %d tris)' % (a.code, out, len(nets), len(tris)))


if __name__ == '__main__':
    main()
