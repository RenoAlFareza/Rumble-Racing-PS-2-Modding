"""GrPi = 16-byte records. Header 0x28 bytes, then records of:
     v0:u16 v1:u16 v2:u16 v3:u16 | mat:u32 | packed:u32
   -> a quad (v0,v1,v2,v3). Split into 2 triangles for rendering.
"""
import struct, sys, collections
sys.path.insert(0, 'tools')
from gmd import chunks
from grvx import vertices
from PIL import Image, ImageDraw

HDR = 0x28
STRIDE = 16

def load(path):
    b = open(path, 'rb').read()
    ch = {t: (o, s) for t, o, s in chunks(b)}
    def payload(t):
        o, s = ch[t]; return b[o+8:o+s]
    vs = vertices(payload('GrVx'))
    gp = payload('GrPi')
    recs = []
    n = (len(gp) - HDR) // STRIDE
    for i in range(n):
        o = HDR + i*STRIDE
        v0, v1, v2, v3, mat, packed = struct.unpack_from('<4HII', gp, o)
        recs.append((v0, v1, v2, v3, mat, packed))
    return vs, recs, gp

def quads_to_tris(recs, nv):
    tris = []
    for v0, v1, v2, v3, mat, packed in recs:
        if max(v0, v1, v2, v3) >= nv: continue
        tris.append((v0, v1, v2))
        tris.append((v0, v2, v3))
    return tris

def render(vs, tris, out, size=1500, pad=45):
    xs=[v[0] for v in vs]; zs=[v[2] for v in vs]; ys=[v[1] for v in vs]
    x0,x1=min(xs),max(xs); z0,z1=min(zs),max(zs)
    s=(size-2*pad)/max(x1-x0,z1-z0,1e-6)
    img=Image.new('RGB',(size,size),(12,12,16)); d=ImageDraw.Draw(img)
    def P(x,z): return (pad+(x-x0)*s, size-pad-(z-z0)*s)
    ymin,ymax=min(ys),max(ys)
    painted=0
    for t in tris:
        try:
            pts=[P(vs[i][0], vs[i][2]) for i in t]
        except IndexError:
            continue
        cy=sum(vs[i][1] for i in t)/3
        f=(cy-ymin)/max(ymax-ymin,1e-6)
        col=(int(30+220*f), int(140+40*(1-f)), int(255-200*f))
        d.polygon(pts, fill=col); painted+=1
    img.save(out)
    print(f'  painted {painted} triangles -> {out}')

if __name__ == '__main__':
    vs, recs, gp = load(sys.argv[1])
    print(f'GrPi records: {len(recs)}  vertices: {len(vs)}')
    print(f'mat values: {collections.Counter(r[4] for r in recs).most_common(6)}')
    tris = quads_to_tris(recs, len(vs))
    print(f'triangles after quad split: {len(tris)}')
    render(vs, tris, sys.argv[2])
