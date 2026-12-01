"""Build the first real mod: a 12-byte in-place patch to the disc image.

Moves one powerup actor on So Refined (BL1). Same-size edit -> no ISO rebuild,
no compressor, no filesystem change. Everything else stays byte-identical.
"""
import sys, json, struct, shutil, hashlib, os
sys.path.insert(0, 'tools')
from isopatch import write_at, read_at

MASTER = "01_master/Rumble Racing (Europe) (En,Fr,De).bin"
BL1_LBA = 148148

def build(out, patches):
    if os.path.exists(out):
        os.remove(out)
    print(f'copying master -> {out} ...')
    shutil.copyfile(MASTER, out)
    with open(out, 'r+b') as f:
        for name, off, data in patches:
            write_at(f, BL1_LBA, off, data)
            back = read_at(f, BL1_LBA, off, len(data), None)
            assert back == data, f'write verify failed for {name}'
            print(f'  patched {name}: {len(data)} bytes at BL1+0x{off:x}')
    return out

if __name__ == '__main__':
    actors = {a['name']: a for a in json.load(open('02_derived/BL1_actors.json'))}
    a = actors['Cact_130']
    print(f"target: {a['name']} type={a['type']} at "
          f"({a['x']:.2f},{a['y']:.2f},{a['z']:.2f}) path-dist={a['dist_to_path']:.2f}")
    # move it 6 metres along +Z (down the track) -- obviously visible but safe
    nx, ny, nz = a['x'], a['y'] + 4.0, a['z'] + 6.0
    data = struct.pack('<fff', nx, ny, nz)
    print(f'  new position ({nx:.2f},{ny:.2f},{nz:.2f})')
    out = build('02_derived/BL1_mod1.bin', [(a['name'], a['fileOff'] + 0x10, data)])
    print(f'built {out}  {os.path.getsize(out)} bytes')
    print(f'  sha1 {hashlib.sha1(open(out,"rb").read()).hexdigest()}')
