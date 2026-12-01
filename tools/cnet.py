"""Cnet ('DONt') — track network / path nodes.

Header (16 bytes):
  0x00 fourcc  'DONt'
  0x04 u32     total size
  0x08 u32     version (=1)
  0x0c u16     network index (0,1,2)
  0x0e u16     node count
Then node count x 32-byte records:
  0x00 f32 x
  0x04 f32 y
  0x08 f32 z
  0x0c f32 width/radius
  0x10 u16 a
  0x12 u16 b
  0x14 u32 c
  0x18 u32 0
  0x1c u32 0
"""
import struct, sys

def parse_buf(b):
    """Same as parse() but takes the already-extracted resource bytes."""
    magic = b[0:4]
    size, ver = struct.unpack_from('<II', b, 4)
    net_idx, count = struct.unpack_from('<HH', b, 0x0c)
    expect = 16 + count * 32
    nodes = []
    for i in range(count):
        o = 16 + i * 32
        x, y, z, w = struct.unpack_from('<ffff', b, o)
        a, bb, c = struct.unpack_from('<HHI', b, o + 0x10)
        nodes.append(dict(i=i, x=x, y=y, z=z, w=w, a=a, b=bb, c=c))
    return dict(magic=magic, size=size, ver=ver, net=net_idx,
                count=count, expect=expect, actual=len(b), nodes=nodes)


def parse(path):
    return parse_buf(open(path, 'rb').read())

if __name__ == '__main__':
    for p in sys.argv[1:]:
        d = parse(p)
        print(f'{p}: {d["magic"]} size={d["size"]} ver={d["ver"]} net={d["net"]} '
              f'nodes={d["count"]} expect={d["expect"]} actual={d["actual"]} '
              f'{"OK" if d["expect"]==d["actual"] else "MISMATCH"}')
        ns = d['nodes']
        xs = [n['x'] for n in ns]; ys = [n['y'] for n in ns]; zs = [n['z'] for n in ns]
        print(f'   x {min(xs):.1f}..{max(xs):.1f}  y {min(ys):.1f}..{max(ys):.1f}  z {min(zs):.1f}..{max(zs):.1f}')
        print(f'   w unique: {sorted(set(round(n["w"],3) for n in ns))[:8]}')
        print(f'   a range {min(n["a"] for n in ns)}..{max(n["a"] for n in ns)} '
              f'c range {min(n["c"] for n in ns)}..{max(n["c"] for n in ns)}')
        print(f'   first 5: {[(round(n["x"],1),round(n["y"],1),round(n["z"],1),n["a"],n["b"],n["c"]) for n in ns[:5]]}')
