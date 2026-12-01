"""Final proof image: collision mesh + race path + all actors + the moved powerup."""
import sys, json, struct
sys.path.insert(0, 'tools')
from grpi import load as load_grpi, quads_to_tris
from cnet import parse
from PIL import Image, ImageDraw

def main(out, size=1600, pad=50):
    vs, recs, gp = load_grpi('02_derived/BL1/gmd_1.bin')
    tris = quads_to_tris(recs, len(vs))
    nets = [parse(f'02_derived/BL1/Cnet_{i}.bin') for i in (1, 2, 3)]
    actors = json.load(open('02_derived/BL1_actors.json'))
    patch = json.load(open('02_derived/mod1_patch.json'))
    idx = json.load(open('02_derived/BL1/_index.json'))
    pups = []
    for r in idx:
        if r['asset'] != 'Cact': continue
        a = next((x for x in actors if x['name'] == r['name']), None)
        if not a: continue
        b = open(f"02_derived/BL1/{r['name']}.bin", 'rb').read()
        if struct.unpack_from('<I', b, 0x0c)[0] == 8:
            pups.append((a['x'], a['z'], r['name']))

    xs = [v[0] for v in vs]; zs = [v[2] for v in vs]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    s = (size-2*pad)/max(x1-x0, z1-z0, 1e-6)
    img = Image.new('RGB', (size, size), (8, 9, 12))
    d = ImageDraw.Draw(img)
    def P(x, z): return (pad+(x-x0)*s, size-pad-(z-z0)*s)

    # 1. drivable surface (collision)
    for t in tris:
        d.polygon([P(vs[i][0], vs[i][2]) for i in t], fill=(48, 50, 60))
    # 2. race path
    ns = nets[0]['nodes']
    for a, b in zip(ns, ns[1:]):
        d.line([P(a['x'], a['z']), P(b['x'], b['z'])], fill=(0, 235, 130), width=3)
    d.line([P(ns[-1]['x'], ns[-1]['z']), P(ns[0]['x'], ns[0]['z'])], fill=(0, 200, 110), width=3)
    # 3. all actors
    for a in actors:
        x, y = P(a['x'], a['z'])
        d.ellipse([x-1.6, y-1.6, x+1.6, y+1.6], fill=(90, 90, 110))
    # 4. powerups
    for x, z, nm in pups:
        cx, cy = P(x, z)
        d.ellipse([cx-6, cy-6, cx+6, cy+6], outline=(255, 210, 0), width=2)
    # 5. moved powerup: old -> new with arrow
    ox, oz = patch['old'][0], patch['old'][2]
    nx, nz = patch['new'][0], patch['new'][2]
    o = P(ox, oz); n = P(nx, nz)
    d.line([o, n], fill=(255, 60, 60), width=2)
    d.ellipse([o[0]-7, o[1]-7, o[0]+7, o[1]+7], outline=(255, 60, 60), width=2)
    d.ellipse([n[0]-10, n[1]-10, n[0]+10, n[1]+10], fill=(255, 60, 60))
    img.save(out)
    print(f'wrote {out}')
    print(f'  {len(tris)} collision triangles, {len(ns)} path nodes, {len(actors)} actors, {len(pups)} powerups')

if __name__ == '__main__':
    main(sys.argv[1])
