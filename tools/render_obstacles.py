"""Render the obstacle mod: collision mesh + racing line + every actor."""
import sys, json
sys.path.insert(0, 'tools')
from grpi import load as load_grpi, quads_to_tris
from cnet import parse as parse_cnet
from mod_build import read_actors
from PIL import Image, ImageDraw

GMD = '02_derived/BL1/gmd_1.bin'
TRK = '02_derived/BL1_obstacles.TRK'
OUT = '02_derived/BL1_obstacles.png'
SIZE, PAD = 1700, 60

vs, recs, _ = load_grpi(GMD)
tris = quads_to_tris(recs, len(vs))
net = parse_cnet('02_derived/BL1/Cnet_2.bin')['nodes']
actors = read_actors(TRK)
new = [a for a in actors if a['index'] >= 326]

xs = [v[0] for v in vs]; zs = [v[2] for v in vs]
x0, x1 = min(xs), max(xs); z0, z1 = min(zs), max(zs)
s = (SIZE - 2 * PAD) / max(x1 - x0, z1 - z0, 1e-6)
P = lambda x, z: (PAD + (x - x0) * s, SIZE - PAD - (z - z0) * s)

img = Image.new('RGB', (SIZE, SIZE), (8, 9, 14))
d = ImageDraw.Draw(img)
for t in tris:
    d.polygon([P(vs[i][0], vs[i][2]) for i in t], fill=(48, 50, 62))

pts = [P(n['x'], n['z']) for n in net]
d.line(pts + [pts[0]], fill=(0, 150, 90), width=2)
for a in actors:
    if a['index'] >= 326:
        continue
    px, py = P(a['x'], a['z'])
    r = 3 if a['atype'] == 2 else 1
    d.ellipse([px - r, py - r, px + r, py + r], fill=(95, 95, 118))
for a in new:
    px, py = P(a['x'], a['z'])
    d.ellipse([px - 9, py - 9, px + 9, py + 9], outline=(255, 120, 0), width=3)
    d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(255, 120, 0))
img.save(OUT)
print(f'{OUT}: {len(tris)} tris, {len(net)} path nodes, {len(actors)} actors, {len(new)} new')
