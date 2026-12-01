"""GrIn = header + trailing u16 triangle index list -> render collision mesh."""
import struct, sys
sys.path.insert(0, 'tools')
from gmd import chunks
from grvx import vertices
from PIL import Image, ImageDraw

def load(path):
    b = open(path, 'rb').read()
    ch = {t: (o, s) for t, o, s in chunks(b)}
    def payload(t):
        o, s = ch[t]; return b[o+8:o+s]
    vs = vertices(payload('GrVx'))
    gi = payload('GrIn')
    hv = len(vs)
    # find start of the all-valid tail
    start = None
    for i in range(len(gi)//2):
        v = struct.unpack_from('<H', gi, i*2)[0]
        if v < hv:
            start = i*2; break
    return vs, gi, start

def render(vs, idx, out, size=1600, pad=50):
    tris = [(idx[i], idx[i+1], idx[i+2]) for i in range(0, len(idx)-2, 3)]
    tris = [t for t in tris if max(t) < len(vs)]
    xs=[v[0] for v in vs]; zs=[v[2] for v in vs]; ys=[v[1] for v in vs]
    x0,x1=min(xs),max(xs); z0,z1=min(zs),max(zs)
    s=(size-2*pad)/max(x1-x0,z1-z0,1e-6)
    img=Image.new('RGB',(size,size),(12,12,16)); d=ImageDraw.Draw(img)
    def P(x,z): return (pad+(x-x0)*s, size-pad-(z-z0)*s)
    ymin,ymax=min(ys),max(ys)
    for t in tris:
        cy=sum(vs[i][1] for i in t)/3
        f=(cy-ymin)/max(ymax-ymin,1e-6)
        col=(int(40+215*f), int(150-60*f), int(255-190*f))
        d.polygon([P(vs[i][0],vs[i][2]) for i in t], fill=col)
    img.save(out)
    print(f'  rendered {len(tris)} triangles -> {out}')

if __name__ == '__main__':
    vs, gi, start = load(sys.argv[1])
    n_idx = (len(gi)-start)//2
    print(f'GrIn payload={len(gi)}  index list starts at 0x{start:x} ({start} bytes header)')
    print(f'  {n_idx} indices = {n_idx//3} triangles, vertices={len(vs)}')
    idx = list(struct.unpack_from('<%dH'%n_idx, gi, start))
    render(vs, idx, sys.argv[2])
