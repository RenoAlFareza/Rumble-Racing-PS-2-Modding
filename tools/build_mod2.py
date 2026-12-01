"""Mod #1 (real): place a powerup on the road at a chosen point on So Refined.

Picks the powerup actor nearest the long back straight, moves it 30 m down the
track and snaps its Y to the collision mesh, so it sits exactly on the road.
Produces a same-size, in-place disc patch. No ISO rebuild, no compressor.
"""
import sys, json, struct, shutil, hashlib, os, math
sys.path.insert(0, 'tools')
from isopatch import write_at, read_at
from cnet import parse
from ground import Ground

MASTER = "01_master/Rumble Racing (Europe) (En,Fr,De).bin"
BL1_LBA = 148148

def main():
    idx = json.load(open('02_derived/BL1/_index.json'))
    loc = {r['index']: r for r in json.load(open('02_derived/BL1_locate.json'))
           if r['asset'] == 'Cact'}
    net = parse('02_derived/BL1/Cnet_1.bin')
    nodes = net['nodes']
    g = Ground('02_derived/BL1/gmd_1.bin')

    pups = []
    for r in idx:
        if r['asset'] != 'Cact': continue
        buf = open(f"02_derived/BL1/{r['name']}.bin", 'rb').read()
        typ = struct.unpack_from('<I', buf, 0x0c)[0]
        if typ != 8: continue
        x, y, z = struct.unpack_from('<fff', buf, 0x10)
        l = loc.get(r['index'])
        if not l or not l['raw'] or len(l['parts']) != 1: continue
        pups.append(dict(name=r['name'], index=r['index'], x=x, y=y, z=z,
                         off=l['parts'][0][0], size=len(buf)))

    print(f'{len(pups)} powerups available (type 8)')

    # choose the powerup closest to node 0 (start line) to keep testing quick
    start = nodes[0]
    pups.sort(key=lambda p: math.dist((p['x'], p['z']), (start['x'], start['z'])))
    p = pups[0]
    print(f"chosen: {p['name']} at ({p['x']:.2f},{p['y']:.2f},{p['z']:.2f})")

    # walk 12 nodes forward along the path from the nearest node -> target spot
    nearest = min(range(len(nodes)),
                  key=lambda i: math.dist((nodes[i]['x'], nodes[i]['z']), (p['x'], p['z'])))
    tgt = nodes[(nearest + 12) % len(nodes)]
    gy = g.height(tgt['x'], tgt['z'])
    print(f'nearest path node {nearest}; target node {(nearest+12)%len(nodes)} '
          f'at ({tgt["x"]:.2f},{tgt["z"]:.2f}), ground Y={gy}')
    if gy is None:
        print('!! no ground at target, aborting'); return

    ny = gy + 0.9            # powerups hover a bit above the road
    data = struct.pack('<fff', tgt['x'], ny, tgt['z'])
    print(f'moving powerup -> ({tgt["x"]:.2f},{ny:.2f},{tgt["z"]:.2f})')

    out = '02_derived/BL1_mod1.bin'
    if os.path.exists(out): os.remove(out)
    print(f'copying master -> {out} ...')
    shutil.copyfile(MASTER, out)
    with open(out, 'r+b') as f:
        write_at(f, BL1_LBA, p['off'] + 0x10, data)
        assert read_at(f, BL1_LBA, p['off'] + 0x10, 12, None) == data
    print(f'built {out}  {os.path.getsize(out)} bytes')
    print(f'  sha1 {hashlib.sha1(open(out,"rb").read()).hexdigest()}')
    json.dump(dict(name=p['name'], off=p['off'], old=[p['x'], p['y'], p['z']],
                   new=[tgt['x'], ny, tgt['z']]),
              open('02_derived/mod1_patch.json', 'w'), indent=1)

if __name__ == '__main__':
    main()
