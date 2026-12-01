"""Identify the player car's address in EE RAM by steering it.

Why steering, and not position
------------------------------
The scan finds hundreds of float triples that advance along the track: every
opponent, every AI path follower, every cached copy of a transform. They all
satisfy "moves forward". Only one object in the whole console responds to the
pad, so the discriminator is not where an object is but whether pressing left
moves it left.

Method
------
The car is on the road, so candidate lateral offsets stay within a couple of
metres. We measure, for each stable candidate:

  1. the lateral offset relative to the racing line (signed, using the track
     tangent),
  2. that offset again after holding Left for a moment,
  3. that offset again after holding Right for a moment.

The player must move left then right; the sign of the change must follow the
key. Opponents do something else -- they keep following their own line, so their
response is either zero or in the wrong direction.

Signed lateral is computed with the track tangent so "left" is well defined
rather than "toward smaller x".

Usage:
    python tools/identify_car.py <image> [tag]
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, 'tools')
import car_state
import keys
import live_mem
import race_from_select as rfs
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
CACHE = os.path.join(ROOT, '02_derived', 'car_addr.json')


def hold(name, down=True):
    vk, scan, ext = keys.VK[name]
    keys._send(vk, scan, ext, not down)


def lateral(px, pz, dense, cum):
    """Signed lateral offset and along-track distance."""
    d = np.hypot(dense[:, 0] - px, dense[:, 1] - pz)
    j = int(d.argmin())
    # tangent from neighbouring samples
    j0 = max(0, j - 3)
    j1 = min(len(dense) - 1, j + 3)
    tx = dense[j1, 0] - dense[j0, 0]
    tz = dense[j1, 1] - dense[j0, 1]
    n = math.hypot(tx, tz) or 1.0
    tx, tz = tx / n, tz / n
    # left normal of the tangent is (tz, -tx); positive means left of travel
    off = (px - dense[j, 0]) * tz + (pz - dense[j, 1]) * (-tx)
    return float(cum[j]), float(off), float(d[j])


def snapshot(live, base, dense, cum, max_off=12.0):
    buf = live.read_host(base, live_mem.EE_SIZE)
    grid, lo, cell = car_state.road_mask(dense)
    idx, X, Y, Z = car_state.candidates(buf, grid, lo, cell)
    out = {}
    for i in idx:
        s, off, e = lateral(float(X[i]), float(Z[i]), dense, cum)
        if e > max_off:
            continue
        out[int(i) * 4] = (s, off, float(X[i]), float(Y[i]), float(Z[i]))
    return out


def main(image, tag='id', anchor=None, settle=12.0):
    anchor = anchor or os.path.join(rfs.RAM, 'vm_04.p2s')
    dense, cum = car_state.load_path()
    print('racing line %.1f m' % cum[-1])

    rfs.launch(image)
    rfs.load_anchor(anchor)
    keys.press('k')
    print('track confirmed; %.0f s to spawn' % settle)
    time.sleep(settle)

    live = live_mem.Live()
    base = car_state.ee_base(live)
    print('EE base 0x%012x' % base)

    hold('k', True)                       # throttle
    time.sleep(2.5)

    a = snapshot(live, base, dense, cum)
    print('candidates %d' % len(a))

    hold('left', True); time.sleep(0.55); hold('left', False)
    time.sleep(0.30)
    b = snapshot(live, base, dense, cum)

    hold('right', True); time.sleep(0.55); hold('right', False)
    time.sleep(0.30)
    c = snapshot(live, base, dense, cum)

    hold('k', False)
    frame = os.path.join(SHOTS, '%s_steer.png' % tag)
    step.grab_game(frame)
    print('frame %s' % frame)

    common = set(a) & set(b) & set(c)
    print('common candidates %d' % len(common))

    rows = []
    for k in common:
        sa, oa, *_ = a[k]
        sb, ob, *_ = b[k]
        sc, oc, *_ = c[k]
        # left press should raise lateral (left of travel), right press lower it
        dl = ob - oa
        dr = oc - ob
        rows.append((k, dl, dr, dl - dr, oa, ob, oc))
    rows.sort(key=lambda r: -r[3])

    print('\ntop responders to steering (left, then right):')
    for k, dl, dr, score, oa, ob, oc in rows[:12]:
        print('  ee 0x%08x  dLeft %+6.2f  dRight %+6.2f  score %+6.2f   '
              'offsets %6.2f %6.2f %6.2f' % (k, dl, dr, score, oa, ob, oc))

    if not rows:
        raise SystemExit('no common candidates; the car may not have spawned')

    best = rows[0]
    verdict = 'LEFT' if best[1] > 0 and best[2] < 0 else 'AMBIGUOUS'
    print('\nbest 0x%08x  dLeft %+0.2f dRight %+0.2f -> %s'
          % (best[0], best[1], best[2], verdict))
    if verdict == 'LEFT':
        json.dump({'ee_addr': best[0], 'image': os.path.basename(image),
                   'd_left': best[1], 'd_right': best[2]},
                  open(CACHE, 'w'), indent=1)
        print('cached %s' % CACHE)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag', nargs='?', default='id')
    ap.add_argument('--anchor', default=None)
    ap.add_argument('--settle', type=float, default=12.0)
    a = ap.parse_args()
    main(a.image, a.tag, a.anchor, a.settle)
