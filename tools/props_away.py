"""Decisive test: teleport every type-2 prop far away.

If Cact XYZ controls placement, the roadside trees/fences/signs vanish. If the
scenery looks normal, the game derives actor transforms from something other
than the Cact record and the same-size XYZ patch is a dead end.

    python tools/props_away.py [--x 2000]
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, 'tools')
import surgical  # noqa: E402
from resources import TrackFile  # noqa: E402

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--x', type=float, default=2000.0)
    ap.add_argument('--out', default='02_derived/SE1_away.TRK')
    a = ap.parse_args()

    tf = TrackFile(TRK)
    patches = {}
    rows = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        if struct.unpack_from('<I', d, 12)[0] != 2:
            continue
        ox, oy, oz = struct.unpack_from('<fff', d, 16)
        nd = bytearray(d)
        struct.pack_into('<fff', nd, 16, ox + a.x, oy, oz)
        patches[('Cact', sh.meta['assetIndex'])] = bytes(nd)
        rows.append(dict(index=sh.meta['assetIndex'], ox=ox, oy=oy, oz=oz))

    out = surgical.rebuild(TRK, patches=patches)
    open(a.out, 'wb').write(out)
    json.dump(rows, open('02_derived/SE1_away.json', 'w'), indent=1)
    print('moved %d props by +%.0f in X; %d bytes (retail %d)'
          % (len(rows), a.x, len(out), os.path.getsize(TRK)))


if __name__ == '__main__':
    main()
