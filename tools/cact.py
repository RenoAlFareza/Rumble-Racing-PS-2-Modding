"""Cact parser -- ACTOR INSTANCES (powerups, obstacles, ramps, spawns).

Layout verified against 03_lab/rumble-racing-re/rumble-reader/core/asset/Cact.go
plus direct float verification on BL1:

    +0x00  'TCAt'      chunk magic (byte-reversed)
    +0x04  u32         chunk size (includes 8-byte header)
    +0x08  u32         ?  (== asset id, e.g. 96)
    +0x0c  u32         ?  (small; ActorType per Go header[4] -> this byte)
    +0x10  f32 X
    +0x14  f32 Y
    +0x18  f32 Z
    +0x1c  u32         ...
"""
import struct, sys, json

def parse(buf):
    assert buf[0:4] == b'TCAt', buf[0:4]
    size = struct.unpack_from('<I', buf, 4)[0]
    a, b = struct.unpack_from('<II', buf, 8)
    x, y, z = struct.unpack_from('<fff', buf, 0x10)
    return dict(total=size, field8=a, field12=b, x=x, y=y, z=z, raw=buf)

if __name__ == '__main__':
    idx = json.load(open(f'{sys.argv[1]}/_index.json'))
    cacts = [r for r in idx if r['asset'] == 'Cact']
    xs = []; ys = []; zs = []
    types = {}
    for r in cacts:
        buf = open(f"{sys.argv[1]}/{r['name']}.bin", 'rb').read()
        d = parse(buf)
        xs.append(d['x']); ys.append(d['y']); zs.append(d['z'])
        types[d['field12']] = types.get(d['field12'], 0) + 1
    print(f'{len(cacts)} actors')
    print(f'  X {min(xs):8.2f} .. {max(xs):8.2f}')
    print(f'  Y {min(ys):8.2f} .. {max(ys):8.2f}')
    print(f'  Z {min(zs):8.2f} .. {max(zs):8.2f}')
    print(f'  field12 histogram (top): {sorted(types.items(), key=lambda kv: -kv[1])[:10]}')
    bad = [r for r in cacts if not (-1000 < parse(open(f"{sys.argv[1]}/{r['name']}.bin",'rb').read())['x'] < 1000)]
    print(f'  out-of-world actors: {len(bad)}')
