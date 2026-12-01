"""Prove GrVx+GrFi is the collision mesh by rendering it top-down."""
import struct, sys, math
sys.path.insert(0, 'tools')
from gmd import chunks
from grvx import vertices
from PIL import Image, ImageDraw

def load(path):
    b = open(path, 'rb').read()
    ch = {t: (o, s) for t, o, s in chunks(b)}
    vp = b[ch['GrVx'][0]+8: ch['GrVx'][0]+ch['GrVx'][1]]
    vs = vertices(vp)
    ip = b[ch['GrFi'][0]+8: ch['GrFi'][0]+ch['GrFi'][1]]
    idx = list(struct.unpack_from('<%dH' % (len(ip)//2), ip, 0))
    return vs, idx

def render(vs, idx, out, size=1600, pad=50, tint_height=True):
    tris = []
    nbad = 0
    for i in range(0, len(idx)-2, 3):
        a, bb, c = idx[i], idx[i+1], idx[i+2]
        if max(a,bb,c) >= len(vs): nbad += 1; continue
        tris.append((vs[a], vs[bb], vs[c]))
    print(f'  triangles: {len(tris)}  dropped(oob): {nbad}')
    xs = [v[0] for v in vs]; zs = [v[2] for v in vs]; ys = [v[1] for v in vs]
    x0,x1 = min(xs),max(xs); z0,z1 = min(zs),max(zs)
    s = (size-2*pad)/max(x1-x0, z1-z0, 1e-6)
    img = Image.new('RGB',(size,size),(14,14,18)); d = ImageDraw.Draw(img)
    def P(x,z): return (pad+(x-x0)*s, size-pad-(z-z0)*s)
    ymin, ymax = min(ys), max(ys)
    for t in tris:
        cy = sum(v[1] for v in t)/3
        f = (cy-ymin)/max(ymax-ymin,1e-6)
        col = (int(60+195*f), int(160-80*f), int(255-180*f))
        d.polygon([P(v[0],v[2]) for v in t], fill=col)
    img.save(out)
    print(f'  wrote {out}')
    print(f'  bounds x {x0:.1f}..{x1:.1f}  y {ymin:.2f}..{ymax:.2f}  z {z0:.1f}..{z1:.1f}')

if __name__ == '__main__':
    vs, idx = load(sys.argv[1])
    render(vs, idx, sys.argv[2])
