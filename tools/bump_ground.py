"""Raise a mound in SE1's collision mesh to prove the ground is editable.

Why this shape of edit
----------------------
`gmd ` holds the drivable surface:

    GrVx  21,527 vertices, 16-byte stride (x, y, z, w=1.0), header 8
    GrPi  18,673 QUADS,   16-byte stride (v0,v1,v2,v3 u16, mat u32, packed u32)
    GrIn / GrFi  adjacency / index structures we have NOT decoded

Because `GrIn`/`GrFi` are undecoded, adding vertices or quads risks an
inconsistent acceleration structure and a crash. So this edit changes **only
the Y values of existing vertices** -- vertex count, quad count, ordering and
every adjacency index stay byte-identical, and `gmd ` keeps its exact size.

Recompression
-------------
`gmd ` ships LZ (`Rdat`) with a 667,204-byte budget, but our compressor is
1.10x EA's (732,276), so it cannot fit back in place. That is fine: the rebuilt
`.TRK` is larger and gets relocated to fresh sectors at the image tail by
`iso_edit.relocate`, which also repairs the ISO9660 extent and volume size.
"""
import math
import struct
import sys

sys.path.insert(0, 'tools')
import iso_edit
import surgical
from cnet import parse_buf
from resources import TrackFile

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
MASTER = '01_master/Rumble Racing (Europe) (En,Fr,De).bin'
GMD_ASSET = ('gmd ', 1)
ISO_PATH = 'DATA/LOCSE/SE1.TRK;1'
OUT_TRK = '02_derived/SE1_MOUND.TRK'
OUT_ISO = '02_derived/RR_mound.bin'


def gmd_subchunks(buf):
    """Yield (tag, payload_start, payload_len) for each gmd subchunk."""
    pos = 0
    while pos + 8 <= len(buf):
        tag = buf[pos:pos + 4][::-1].decode('latin-1')
        size = struct.unpack_from('<I', buf, pos + 4)[0]
        if size < 8 or pos + size > len(buf):
            break
        yield tag, pos + 8, size - 8
        pos += size


def racing_line(tf):
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == 2:
            net = parse_buf(tf.data_for(sh))
            return [(n['x'], n['y'], n['z']) for n in net['nodes']]
    raise SystemExit('no Cnet assetIndex 2')


def lap_length(pts):
    tot = 0.0
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dz = pts[i][2] - pts[i - 1][2]
        tot += math.hypot(dx, dz)
    return tot


def point_at(pts, s):
    """Point on the polyline at arc distance s."""
    acc = 0.0
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dz = pts[i][2] - pts[i - 1][2]
        seg = math.hypot(dx, dz)
        if acc + seg >= s:
            t = (s - acc) / (seg or 1e-6)
            return [pts[i - 1][k] + (pts[i][k] - pts[i - 1][k]) * t
                    for k in range(3)]
        acc += seg
    return list(pts[-1])


def main():
    s_lo, s_hi = 40.0, 110.0      # stretch of road to lift
    radius = 22.0                  # how far sideways the mound reaches
    height = 2.5                   # metres at the crown

    res, _ctrl = surgical.load(TRK)
    tf = TrackFile(TRK)
    line = racing_line(tf)
    lap = lap_length(line)

    gmd = None
    for r in res:
        if (r.asset, r.index) == GMD_ASSET:
            gmd = bytearray(r.data)
            break
    if gmd is None:
        raise SystemExit('gmd not found')

    # Centre of the mound: midpoint of the stretch.
    centre = point_at(line, (s_lo + s_hi) * 0.5)
    samples = [point_at(line, s_lo + (s_hi - s_lo) * i / 24.0)
               for i in range(25)]

    def dist_to_road(x, z):
        best = 1e9
        for px, _py, pz in samples:
            d = math.hypot(x - px, z - pz)
            if d < best:
                best = d
        return best

    vstart = ycount = 0
    for tag, start, length in gmd_subchunks(bytes(gmd)):
        if tag == 'GrVx':
            vstart = start + 8
            vcount = length // 16
            print('GrVx: %d vertices at payload offset %d' % (vcount, start))
            break
    else:
        raise SystemExit('no GrVx')

    raised = 0
    peak = 0.0
    for i in range(vcount):
        off = vstart + i * 16
        x, y, z = struct.unpack_from('<fff', bytes(gmd), off)
        d = dist_to_road(x, z)
        if d > radius:
            continue
        # Smooth falloff so the mesh stays continuous: full height in the
        # middle of the road, tapering to nothing at the radius.
        f = 0.5 * (1.0 + math.cos(math.pi * min(d / radius, 1.0)))
        dy = height * f
        if dy <= 0.001:
            continue
        struct.pack_into('<f', gmd, off + 4, y + dy)
        raised += 1
        peak = max(peak, dy)

    print('raised %d vertices, peak +%.2f m, road centre (%.1f, %.1f)'
          % (raised, peak, centre[0], centre[2]))
    if raised == 0:
        raise SystemExit('nothing raised -- radius too small?')

    out = surgical.rebuild(TRK, patches={GMD_ASSET: bytes(gmd)})
    open(OUT_TRK, 'wb').write(out)
    retail = open(TRK, 'rb').read()
    print('TRK %d -> %d bytes (+%d), differs by %d bytes'
          % (len(retail), len(out), len(out) - len(retail),
             sum(1 for a, b in zip(retail, out) if a != b)))

    import shutil
    print('copying master -> %s' % OUT_ISO)
    shutil.copyfile(MASTER, OUT_ISO)
    iso_edit.relocate(OUT_ISO, ISO_PATH, new_data=out)
    print('disc written to %s' % OUT_ISO)


if __name__ == '__main__':
    main()
