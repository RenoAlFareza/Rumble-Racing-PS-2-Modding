"""Find the player car's position in the emulated console's RAM, live.

Why this is the hard part
-------------------------
Steering a car by script requires its position at ~10 Hz. Savestates are far
too slow, so we read EE RAM out of the emulator's own process memory. That
needs two facts we do not get for free:

  * where the 32 MB EE block sits in host memory,
  * which float triple inside it is the car.

Locating the block
------------------
The ELF's name table is copied into EE RAM verbatim, so `SE1.TRK` sits at
emulated address 0x1ec5c8 (measured from savestates). Searching host memory for
that string and trying `host - 0x1ec5c8` as the base gives a candidate; it is
confirmed only if the *neighbouring* pointer-table entries also read correctly
(`DA3.TRK` at +0x28, `DA4.TRK` at +0x30). A wrong base cannot pass both.

Finding the car
---------------
Rather than guess a struct layout, we use physics as the filter. A car is a
float triple that

  * lies within a few metres of the racing line, at road height,
  * exists at that same address across several samples,
  * and whose along-track distance increases monotonically while the car drives.

Scenery actors fail the third test because they never move. Opponents pass it,
so the winner is disambiguated separately: the player is the one that reacts to
a steering input (see autopilot.py --identify).

Usage:
    python tools/car_state.py scan [--samples 4] [--gap 0.35]
"""
import argparse
import math
import struct
import sys
import time

import numpy as np

sys.path.insert(0, 'tools')
import live_mem

EE_NAME_SE1 = 0x1ec5c8      # emulated address of the "SE1.TRK" string
EE_NAME_DA3 = 0x1ec5f0
EE_NAME_DA4 = 0x1ec5f8


def ee_base(live):
    """Host address of emulated address 0, verified against three strings."""
    hits = live.find_pattern(b'SE1.TRK', limit=64)
    for h in hits:
        cand = h - EE_NAME_SE1
        if cand < 0:
            continue
        if live.read_host(cand + EE_NAME_DA3, 7) == b'DA3.TRK' \
                and live.read_host(cand + EE_NAME_DA4, 7) == b'DA4.TRK':
            return cand
    raise SystemExit('EE RAM base not identified (%d candidate string hits)'
                     % len(hits))


def read_ee(live, base, addr, size):
    return live.read_host(base + addr, size)


def load_path(trk='02_derived/trk/DATA_LOCSE_SE1.TRK', index=2):
    """Densified racing line as an (N,2) array of x,z plus cumulative s."""
    sys.path.insert(0, 'tools')
    from cnet import parse_buf
    from resources import TrackFile
    tf = TrackFile(trk)
    for sh in tf.shdrs:
        if sh.meta['asset'] == 'Cnet' and sh.meta['assetIndex'] == index:
            net = parse_buf(tf.data_for(sh))
            pts = np.array([(n['x'], n['z']) for n in net['nodes']],
                           dtype=np.float64)
            break
    else:
        raise SystemExit('no Cnet assetIndex %d' % index)

    dense = [pts[0]]
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        seg = float(np.hypot(*(b - a)))
        steps = max(1, int(seg))
        for k in range(1, steps + 1):
            dense.append(a + (b - a) * (k / steps))
    dense = np.array(dense)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(dense, axis=0).T))])
    return dense, cum


def road_mask(dense, pad=14.0, cell=1.0):
    """Boolean grid covering the path bbox, True within `pad` of the line."""
    lo = dense.min(axis=0) - pad - 2
    hi = dense.max(axis=0) + pad + 2
    nx = int((hi[0] - lo[0]) / cell) + 1
    nz = int((hi[1] - lo[1]) / cell) + 1
    grid = np.zeros((nx, nz), dtype=bool)
    r = int(math.ceil(pad / cell))
    for px, pz in dense:
        ix = int((px - lo[0]) / cell)
        iz = int((pz - lo[1]) / cell)
        x0, x1 = max(0, ix - r), min(nx, ix + r + 1)
        z0, z1 = max(0, iz - r), min(nz, iz + r + 1)
        grid[x0:x1, z0:z1] = True
    return grid, lo, cell


def candidates(buf, grid, lo, cell):
    """Float-triple byte offsets whose x,z fall inside the road corridor."""
    f = np.frombuffer(buf, dtype='<f4')
    X, Y, Z = f[:-2], f[1:-1], f[2:]
    nx, nz = grid.shape
    ix = ((X - lo[0]) / cell).astype(np.int32)
    iz = ((Z - lo[1]) / cell).astype(np.int32)
    ok = (X > -1e4) & (X < 1e4) & (Y > -40) & (Y < 60) & (Z > -1e4) & (Z < 1e4)
    ok &= (ix >= 0) & (ix < nx) & (iz >= 0) & (iz < nz)
    idx = np.nonzero(ok)[0]
    idx = idx[grid[ix[idx], iz[idx]]]
    return idx, X, Y, Z


def along_track(px, pz, dense, cum):
    """(s, lateral) of each point against the densified polyline."""
    out_s = np.empty(len(px))
    out_e = np.empty(len(px))
    CH = 20000
    for i in range(0, len(px), CH):
        a = px[i:i + CH, None]
        b = pz[i:i + CH, None]
        d = np.hypot(a - dense[None, :, 0], b - dense[None, :, 1])
        j = d.argmin(axis=1)
        out_s[i:i + CH] = cum[j]
        out_e[i:i + CH] = d[np.arange(len(j)), j]
    return out_s, out_e


def scan(samples=4, gap=0.35, trk='02_derived/trk/DATA_LOCSE_SE1.TRK'):
    live = live_mem.Live()
    base = ee_base(live)
    print('EE base = 0x%012x (pid %d)' % (base, live.pid))
    dense, cum = load_path(trk)
    grid, lo, cell = road_mask(dense)
    print('path %.0f m, corridor grid %s' % (cum[-1], grid.shape))

    snaps = []
    for i in range(samples):
        buf = read_ee(live, base, 0, live_mem.EE_SIZE)
        idx, X, Y, Z = candidates(buf, grid, lo, cell)
        s, e = along_track(X[idx], Z[idx], dense, cum)
        keep = e < 12.0
        idx, s = idx[keep], s[keep]
        snaps.append({'byte': idx * 4, 's': s,
                      'xyz': np.stack([X[idx], Y[idx], Z[idx]], axis=1)})
        print('  sample %d: %d corridor triples' % (i, len(idx)))
        time.sleep(gap)

    # Intersect on byte offset across every sample.
    common = set(snaps[0]['byte'].tolist())
    for sn in snaps[1:]:
        common &= set(sn['byte'].tolist())
    print('triples present in all %d samples: %d' % (samples, len(common)))

    rows = []
    for sn in snaps:
        m = {int(b): (float(s), tuple(v)) for b, s, v in
             zip(sn['byte'], sn['s'], sn['xyz'])}
        sn['map'] = m
    for b in sorted(common):
        ss = [sn['map'][b][0] for sn in snaps]
        if all(y > x + 0.2 for x, y in zip(ss, ss[1:])):
            rows.append((b, ss, snaps[0]['map'][b][1]))

    rows.sort(key=lambda r: -(r[1][-1] - r[1][0]))
    print('\nmoving along the track (%d):' % len(rows))
    for b, ss, v in rows[:20]:
        print('  ee 0x%08x  s %s  xyz (%.2f, %.2f, %.2f)'
              % (b, ' '.join('%7.1f' % s for s in ss), *v))
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', nargs='?', default='scan')
    ap.add_argument('--samples', type=int, default=4)
    ap.add_argument('--gap', type=float, default=0.35)
    a = ap.parse_args()
    scan(a.samples, a.gap)
