"""Top-down + side plot of Cnet networks to prove they form a track."""
import sys, os
sys.path.insert(0, 'tools')
from cnet import parse
from PIL import Image, ImageDraw

COLORS = [(255,80,80), (80,200,255), (255,220,80)]
NAMES  = ['net0 (592 nodes, width varies)', 'net1 (208 nodes)', 'net2 (53 nodes, jumps)']

def plot(paths, out, size=1400, pad=60):
    nets = [parse(p) for p in paths]
    alln = [n for d in nets for n in d['nodes']]
    xs = [n['x'] for n in alln]; zs = [n['z'] for n in alln]; ys = [n['y'] for n in alln]
    x0, x1 = min(xs), max(xs); z0, z1 = min(zs), max(zs)
    sx = (size - 2*pad) / max(x1-x0, 1e-6); sz = (size - 2*pad) / max(z1-z0, 1e-6)
    s = min(sx, sz)
    img = Image.new('RGB', (size, size), (18,18,22))
    d = ImageDraw.Draw(img)

    def P(x, z):
        return (pad + (x-x0)*s, size - pad - (z-z0)*s)

    # grid
    for g in range(-200, 401, 50):
        if x0 <= g <= x1:
            a = P(g, z0); b = P(g, z1)
            d.line([a,b], fill=(38,38,44), width=1)
        if z0 <= g <= z1:
            a = P(x0, g); b = P(x1, g)
            d.line([a,b], fill=(38,38,44), width=1)

    for net, col, name in zip(nets, COLORS, NAMES):
        ns = net['nodes']
        for i in range(len(ns)-1):
            d.line([P(ns[i]['x'], ns[i]['z']), P(ns[i+1]['x'], ns[i+1]['z'])], fill=col, width=3)
        # close the loop if plausible
        d.line([P(ns[-1]['x'], ns[-1]['z']), P(ns[0]['x'], ns[0]['z'])], fill=(col[0]//2,col[1]//2,col[2]//2), width=2)
        for n in ns:
            c = P(n['x'], n['z'])
            r = max(1, n['w']*s*0.5)
            d.ellipse([c[0]-r, c[1]-r, c[0]+r, c[1]+r], fill=col)
    img.save(out)
    print(f'wrote {out}')
    print(f'  x {x0:.1f}..{x1:.1f}  z {z0:.1f}..{z1:.1f}  y {min(ys):.1f}..{max(ys):.1f}')

    # side view (y over node index) as text stats
    for net, name in zip(nets, NAMES):
        ns = net['nodes']
        jumps = [(i, ns[i]['y'], ns[i+1]['y']) for i in range(len(ns)-1) if abs(ns[i+1]['y']-ns[i]['y']) > 1.0]
        print(f'  {name}: {len(jumps)} vertical steps > 1.0  first={jumps[:4]}')

if __name__ == '__main__':
    plot(sys.argv[1:-1], sys.argv[-1])
