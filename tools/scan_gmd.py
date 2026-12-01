"""Find the real record layout of the gmd ground chunks by testing strides."""
import struct, sys
sys.path.insert(0, 'tools')
from gmd import chunks

def float_quality(buf, off, stride, n=200):
    """Fraction of records that look like (x,y,z,1.0) vertex records."""
    ok = tot = 0
    p = off
    while p + stride <= len(buf) and tot < n:
        vals = struct.unpack_from('<4f', buf, p) if stride >= 16 else None
        if vals:
            x, y, z, w = vals
            good = all(-5000 < v < 5000 for v in (x, y, z)) and abs(w - 1.0) < 1e-3
            ok += good; tot += 1
        p += stride
    return ok / max(tot, 1), tot

def idx_quality(buf, off, stride, fmt, vcount):
    import array
    vals = []
    p = off
    while p + stride <= len(buf) and len(vals) < 4000:
        vals.extend(struct.unpack_from(fmt, buf, p))
        p += stride
    if not vals: return 0, 0
    n = len(vals)
    return sum(1 for v in vals if v < vcount) / n, max(vals)

if __name__ == '__main__':
    b = open(sys.argv[1], 'rb').read()
    for tag, off, sz in chunks(b):
        payload = b[off+8:off+sz]
        print(f'=== {tag} payload={len(payload)}')
        for hdr in (0, 4, 8, 12, 16, 24):
            for stride in (8, 12, 16, 20, 24, 32):
                if stride >= 16:
                    q, n = float_quality(payload, hdr, stride, 120)
                    if q > 0.9:
                        print(f'   FLOATS hdr={hdr} stride={stride} -> quality {q:.2f} ({n} sampled), '
                              f'count={(len(payload)-hdr)//stride}')
        for hdr in (8, 12, 16, 24):
            for stride, fmt in ((6,'<3H'), (8,'<4H'), (12,'<6H'), (2,'<1H'), (4,'<2H')):
                q, mx = idx_quality(payload, hdr, stride, fmt, 27670)
                if q > 0.999 and mx > 100:
                    print(f'   INDICES hdr={hdr} stride={stride} {fmt} max={mx} count={(len(payload)-hdr)//stride}')
