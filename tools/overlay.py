"""Overlay the GrPi ground mesh with the Cnet race path.

If the cyan path lies inside the mesh ribbon, then GrPi IS the drivable
surface (collision), and we have found the format that nobody had.
"""
import sys, struct
sys.path.insert(0, 'tools')
from gmd import chunks
from grvx import vertices
from cnet import parse
from PIL import Image, ImageDraw
from grpi import load as load_grpi, quads_to_tris, HDR, STRIDE

def main(gmd_path, cnet_paths, out, size=1500, pad=45):
    vs, recs, gp = load_grpi(gmd_path)
    tris = quads_to_tris(recs, len(vs))
    nets = [parse(p) for p in cnet_paths]

    xs = [v[0] for v in vs]; zs = [v[2] for v in vs]
    for d in nets:
        xs += [n['x'] for n in d['nodes']]
        zs += [n['z'] for n in d['nodes']]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    s = (size-2*pad)/max(x1-x0, z1-z0, 1e-6)
    img = Image.new('RGB', (size, size), (10, 10, 14))
    d = ImageDraw.Draw(img)
    def P(x, z): return (pad+(x-x0)*s, size-pad-(z-z0)*s)

    for t in tris:
        d.polygon([P(vs[i][0], vs[i][2]) for i in t], fill=(70, 70, 82))

    cols = [(0, 255, 140), (255, 200, 0), (255, 60, 200)]
    for net, col in zip(nets, cols):
        ns = net['nodes']
        for a, b in zip(ns, ns[1:]):
            d.line([P(a['x'], a['z']), P(b['x'], b['z'])], fill=col, width=3)
        d.line([P(ns[-1]['x'], ns[-1]['z']), P(ns[0]['x'], ns[0]['z'])], fill=col, width=2)

    # actors
    import json, os
    cact_path = os.path.join(os.path.dirname(gmd_path), 'BL1')
    img.save(out)
    print(f'wrote {out}  ({len(tris)} ground triangles, {sum(len(d["nodes"]) for d in nets)} path nodes)')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:-1], sys.argv[-1])
