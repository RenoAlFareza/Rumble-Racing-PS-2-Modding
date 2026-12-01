"""Parse GrVx vertices and hunt for the triangle index buffer."""
import struct, sys
sys.path.insert(0, 'tools')
from gmd import chunks

def vertices(payload, hdr=8, stride=16):
    n = (len(payload) - hdr) // stride
    out = []
    for i in range(n):
        o = hdr + i*stride
        x, y, z, w = struct.unpack_from('<4f', payload, o)
        out.append((x, y, z, w))
    return out

def longest_valid_u16_run(buf, limit, start=0):
    """Find the longest contiguous run of u16 values all < limit."""
    best = (0, 0); cur_start = None; cur = 0
    n = (len(buf) - start) // 2
    for i in range(n):
        v = struct.unpack_from('<H', buf, start + i*2)[0]
        if v < limit:
            if cur_start is None: cur_start = i
            cur += 1
            if cur > best[0]: best = (cur, cur_start)
        else:
            cur_start = None; cur = 0
    return best  # (length, start_index)

if __name__ == '__main__':
    b = open(sys.argv[1], 'rb').read()
    ch = {t: (o, s) for t, o, s in chunks(b)}
    vp = b[ch['GrVx'][0]+8: ch['GrVx'][0]+ch['GrVx'][1]]
    vs = vertices(vp)
    xs = [v[0] for v in vs]; ys = [v[1] for v in vs]; zs = [v[2] for v in vs]
    print(f'GrVx: {len(vs)} vertices')
    print(f'  x {min(xs):.2f}..{max(xs):.2f}')
    print(f'  y {min(ys):.2f}..{max(ys):.2f}')
    print(f'  z {min(zs):.2f}..{max(zs):.2f}')
    print(f'  w unique: {sorted(set(round(v[3],3) for v in vs))[:6]}')

    for name in ('GrPi', 'GrIn', 'GrFi'):
        o, s = ch[name]
        p = b[o+8:o+s]
        L, st = longest_valid_u16_run(p, len(vs))
        print(f'\n{name}: payload={len(p)}')
        print(f'  longest all-<{len(vs)} u16 run: {L} values starting at byte 0x{st*2:x} '
              f'-> {L//3} triangles if stride 6')
        for hdr in range(0, 32, 2):
            L2, st2 = longest_valid_u16_run(p, len(vs), hdr)
            if L2 > 1000:
                print(f'    aligned @hdr {hdr}: run={L2} ({L2//3} tris) at +0x{st2*2:x}')
                break
