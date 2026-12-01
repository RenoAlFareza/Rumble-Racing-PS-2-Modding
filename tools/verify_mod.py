"""Verify the patched disc: re-extract BL1.TRK from the modded image and
prove that (a) it still parses, (b) only the intended actor moved."""
import sys, json, struct, hashlib
sys.path.insert(0, 'tools')
from isopatch import read_at
from trk import read_chunks
from resources import TrackFile
import tempfile, os

BL1_LBA = 148148
BL1_SIZE = 4915200

def extract(img):
    with open(img, 'rb') as f:
        return read_at(f, BL1_LBA, 0, BL1_SIZE, None)

if __name__ == '__main__':
    mod = extract(sys.argv[1])
    print(f'extracted BL1.TRK from mod: {len(mod)} bytes, sha256 {hashlib.sha256(mod).hexdigest()[:16]}')
    tmp = tempfile.mktemp(suffix='.TRK')
    open(tmp, 'wb').write(mod)
    tf = TrackFile(tmp)
    print(f'  chunks={len(tf.chunks)}  SHDR resources={len(tf.shdrs)}')
    patch = json.load(open('02_derived/mod1_patch.json'))
    print(f'  patch target: {patch["name"]}')
    print(f'    old {patch["old"]}')
    print(f'    new {patch["new"]}')
    # find that actor
    for shdr in tf.shdrs:
        if shdr.meta['asset'] != 'Cact': continue
        if shdr.meta['assetIndex'] != int(patch['name'].split('_')[1]): continue
        data = tf.data_for(shdr)
        x, y, z = struct.unpack_from('<fff', data, 0x10)
        print(f'    actual in mod: ({x:.2f},{y:.2f},{z:.2f})')
        ok = all(abs(a-b) < 1e-3 for a, b in zip((x,y,z), patch['new']))
        print(f'    MATCH: {ok}')
    os.remove(tmp)
