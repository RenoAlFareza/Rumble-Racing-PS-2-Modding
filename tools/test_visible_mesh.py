"""Ask one question: is the `gmd ` collision mesh also the road you SEE?

Why this matters
----------------
`obf ` (visible world) and `gmd ` (drivable surface) are stored separately, and
nothing decoded so far proves which one the renderer draws the road with. If
`gmd` is drawn, then reshaping the track needs only `gmd` -- no `obf` work -- and
a genuinely new layout is reachable. If it is not drawn, every collision edit
will stay invisible and `obf` must be decoded first.

How it answers the question
---------------------------
The test makes a mound far too tall to miss (default 6 m over a 30 m stretch of
open road) and leaves the visible mesh untouched. Then it drives the same
anchor-anchored run on retail and on the test disc and captures matched frames:

    visible road rises  ->  gmd IS drawn, reshape is feasible via gmd alone
    road stays flat     ->  gmd is collision only, obf must be decoded

The camera is fixed and the lap clock is printable, so a flat road on a raised
collision surface cannot be explained by the car having moved elsewhere.

Usage:
    python tools/test_visible_mesh.py [--height 6.0] [--s-lo 300] [--s-hi 330]
"""
import argparse
import math
import os
import shutil
import struct
import sys

sys.path.insert(0, 'tools')
import bump_ground as bg
import iso_edit
import surgical
from cnet import parse_buf
from resources import TrackFile

TRK = bg.TRK
MASTER = bg.MASTER
GMD_ASSET = bg.GMD_ASSET
ISO_PATH = bg.ISO_PATH


def raise_stretch(gmd, line, s_lo, s_hi, radius, height):
    """Add `height` metres to every GrVx vertex near the s_lo..s_hi stretch."""
    samples = [bg.point_at(line, s_lo + (s_hi - s_lo) * i / 24.0)
               for i in range(25)]

    def dist_to_road(x, z):
        best = 1e9
        for px, _py, pz in samples:
            d = math.hypot(x - px, z - pz)
            if d < best:
                best = d
        return best

    vstart = vcount = None
    for tag, start, length in bg.gmd_subchunks(bytes(gmd)):
        if tag == 'GrVx':
            vstart = start + 8
            vcount = length // 16
            break
    if vstart is None:
        raise SystemExit('no GrVx')

    raised = 0
    peak = 0.0
    for i in range(vcount):
        off = vstart + i * 16
        x, y, z = struct.unpack_from('<fff', bytes(gmd), off)
        d = dist_to_road(x, z)
        if d > radius:
            continue
        f = 0.5 * (1.0 + math.cos(math.pi * min(d / radius, 1.0)))
        dy = height * f
        if dy <= 0.001:
            continue
        struct.pack_into('<f', gmd, off + 4, y + dy)
        raised += 1
        peak = max(peak, dy)
    return raised, peak


def main(height=6.0, s_lo=300.0, s_hi=330.0, radius=18.0,
         out_trk='02_derived/SE1_VISMESH.TRK',
         out_iso='02_derived/RR_vismesh.bin'):
    res, _ctrl = surgical.load(TRK)
    tf = TrackFile(TRK)
    line = bg.racing_line(tf)
    gmd = None
    for r in res:
        if (r.asset, r.index) == GMD_ASSET:
            gmd = bytearray(r.data)
            break
    if gmd is None:
        raise SystemExit('gmd not found')

    raised, peak = raise_stretch(gmd, line, s_lo, s_hi, radius, height)
    print('raised %d vertices, peak +%.2f m over s=%.0f..%.0f'
          % (raised, peak, s_lo, s_hi))
    if raised == 0:
        raise SystemExit('nothing raised')

    out = surgical.rebuild(TRK, patches={GMD_ASSET: bytes(gmd)})
    open(out_trk, 'wb').write(out)
    print('%s: %d -> %d b' % (out_trk, os.path.getsize(TRK), len(out)))

    shutil.copyfile(MASTER, out_iso)
    iso_edit.relocate(out_iso, 'DATA/LOCSE/SE1.TRK;1', new_data=out)
    print('disc: %s' % out_iso)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--height', type=float, default=6.0)
    ap.add_argument('--s-lo', type=float, default=300.0)
    ap.add_argument('--s-hi', type=float, default=330.0)
    ap.add_argument('--radius', type=float, default=18.0)
    a = ap.parse_args()
    main(a.height, a.s_lo, a.s_hi, a.radius)
