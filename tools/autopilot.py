"""Drive the player car along the track's own AI racing line.

Why this is possible at all
---------------------------
`Cnet` (the `DONt` chunks) is the game's own AI path -- the line the computer
opponents follow. It is a closed polyline with per-node widths. If we can read
the player car's position live and press left/right accordingly, we can follow
the same line the AI does, with no game code patched and no memory written.

Loop
----
    read car (x, z) from EE RAM  ->  aim at a point `lookahead` metres ahead
    ->  compare heading to bearing  ->  tap left/right  ->  repeat

Cross (accelerate) is held down the whole time. Braking is applied when the
heading error is large, which is what stops the car from ploughing into a
barrier on the tighter corners.

Identification
--------------
`car_state.scan` returns the float triples that advance along the track while
the car drives. Scenery never advances; opponents do. `--identify` narrows to
the player by steering hard left for a moment and keeping only the triple whose
lateral offset moves the same way. Once found, the EE address is cached in
`02_derived/car_addr.json` so later runs start immediately.

Usage:
    python tools/autopilot.py --image 02_derived/RR_final.bin --tag ap1
    python tools/autopilot.py --image ... --identify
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

VK = keys.VK


def hold(name, down=True):
    vk, scan, ext = VK[name]
    keys._send(vk, scan, ext, not down)


def tap_quick(name, hold_s=0.05):
    vk, scan, ext = VK[name]
    keys._send(vk, scan, ext, False)
    time.sleep(hold_s)
    keys._send(vk, scan, ext, True)


def nearest(px, pz, dense, cum):
    d = np.hypot(dense[:, 0] - px, dense[:, 1] - pz)
    j = int(d.argmin())
    return j, float(cum[j]), float(d[j])


def lap_total(cum):
    return float(cum[-1])


class Driver:
    def __init__(self, live, base, addr, dense, cum, lookahead=14.0):
        self.live = live
        self.base = base
        self.addr = addr
        self.dense = dense
        self.cum = cum
        self.total = lap_total(cum)
        self.lookahead = lookahead
        self.prev_j = None
        self.laps = 0

    def pos(self):
        d = live_mem.k32 and self.live.read_host(self.base + self.addr, 12)
        if len(d) < 12:
            return None
        x, y, z = (float(v) for v in np.frombuffer(d, dtype='<f4'))
        return x, y, z

    def step_once(self, max_turn=0.42):
        p = self.pos()
        if p is None:
            return None
        x, y, z = p
        j, s, off = nearest(x, z, self.dense, self.cum)
        if self.prev_j is not None:
            # crossing the seam at s ~ 0 counts a lap
            if self.prev_j > 0.75 * len(self.dense) and j < 0.25 * len(self.dense):
                self.laps += 1
        self.prev_j = j

        target_s = (s + self.lookahead) % self.total
        tj = int(np.searchsorted(self.cum, target_s)) % len(self.dense)
        tx, tz = self.dense[tj]

        # bearing from car to target, relative to the car's own heading.
        # We do not know the car's heading directly, so we estimate it from the
        # direction of travel between successive samples.
        heading = self._heading(x, z)
        want = math.atan2(tz - z, tx - x)
        err = (want - heading + math.pi) % (2 * math.pi) - math.pi

        if f'_{err}' and abs(err) > max_turn:
            tap_quick('s')                       # brake: Square
        if err > 0.06:
            tap_quick('right')
        elif err < -0.06:
            tap_quick('left')
        return x, y, z, s, off, err

    def _heading(self, x, z):
        if not hasattr(self, '_last'):
            self._last = (x, z)
            return math.atan2(self.dense[1][1] - self.dense[0][1],
                              self.dense[1][0] - self.dense[0][0])
        lx, lz = self._last
        dx, dz = x - lx, z - lz
        if math.hypot(dx, dz) < 0.05:
            return getattr(self, '_h', 0.0)
        h = math.atan2(dz, dx)
        self._h = h
        self._last = (x, z)
        return h


def run(image, tag, anchor, addr=None, seconds=45.0, lookahead=14.0,
        identify=False, fps=6.0):
    dense, cum = car_state.load_path()
    print('racing line %.1f m' % cum[-1])

    rfs.launch(image)
    rfs.load_anchor(anchor)
    keys.press('k')
    print('track confirmed; waiting 10 s to spawn')
    time.sleep(10.0)

    live = live_mem.Live()
    base = car_state.ee_base(live)
    print('EE base 0x%012x' % base)

    if identify:
        addr = identify_car(live, base, dense, cum)
        json.dump({'ee_addr': addr, 'image': os.path.basename(image)},
                  open(CACHE, 'w'), indent=1)
        print('car address 0x%08x cached' % addr)
    if addr is None:
        if os.path.exists(CACHE):
            addr = json.load(open(CACHE))['ee_addr']
            print('using cached car address 0x%08x' % addr)
        else:
            raise SystemExit('no car address: run once with --identify')

    drv = Driver(live, base, addr, dense, cum, lookahead)
    hold('k', True)                     # throttle on
    t0 = time.time()
    n = 0
    try:
        while time.time() - t0 < seconds:
            r = drv.step_once()
            if r:
                x, y, z, s, off, err = r
                if n % 6 == 0:
                    print('  t=%4.1f  s=%6.1f  off=%4.1f  err=%+5.2f  laps=%d'
                          % (time.time() - t0, s, off, err, drv.laps))
            n += 1
            time.sleep(1.0 / fps)
    finally:
        hold('k', False)
    p = os.path.join(SHOTS, '%s_final.png' % tag)
    step.grab_game(p)
    print('laps=%d  final frame %s' % (drv.laps, p))


def identify_car(live, base, dense, cum, tries=3):
    """Press left, and keep the triple that moves left."""
    hold('k', True)
    time.sleep(2.0)
    snaps = []
    for _ in range(3):
        buf = live.read_host(base, live_mem.EE_SIZE)
        grid, lo, cell = car_state.road_mask(dense)
        idx, X, Y, Z = car_state.candidates(buf, grid, lo, cell)
        s, e = car_state.along_track(X[idx], Z[idx], dense, cum)
        keep = e < 12.0
        snaps.append({'byte': (idx[keep] * 4).tolist(),
                      'xyz': np.stack([X[idx][keep], Y[idx][keep],
                                       Z[idx][keep]], axis=1)})
        time.sleep(0.3)

    common = set(snaps[0]['byte'])
    for sn in snaps[1:]:
        common &= set(sn['byte'])
    if not common:
        hold('k', False)
        raise SystemExit('no stable triples; is the race running?')

    before = {b: v for b, v in zip(snaps[0]['byte'], snaps[0]['xyz'])}
    mid = {b: v for b, v in zip(snaps[2]['byte'], snaps[2]['xyz'])}
    hold('left', True)
    time.sleep(0.6)
    hold('left', False)
    time.sleep(0.25)
    buf = live.read_host(base, live_mem.EE_SIZE)
    grid, lo, cell = car_state.road_mask(dense)
    idx, X, Y, Z = car_state.candidates(buf, grid, lo, cell)
    after = {int(b): np.array([X[int(b // 4)], Y[int(b // 4)], Z[int(b // 4)]])
             for b in idx * 4 if int(b) in common}

    best, best_d = None, 0.0
    for b, v in after.items():
        if b not in mid:
            continue
        d = float(np.hypot(v[0] - mid[b][0], v[2] - mid[b][2]))
        if d > best_d:
            best, best_d = b, d
    hold('k', False)
    if best is None:
        raise SystemExit('could not identify the car')
    print('identified car at ee 0x%08x (moved %.2f m)' % (best, best_d))
    return best


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', required=True)
    ap.add_argument('--tag', default='ap')
    ap.add_argument('--anchor', default=os.path.join(rfs.RAM, 'vm_04.p2s'))
    ap.add_argument('--addr', type=lambda s: int(s, 0), default=None)
    ap.add_argument('--seconds', type=float, default=45.0)
    ap.add_argument('--lookahead', type=float, default=14.0)
    ap.add_argument('--identify', action='store_true')
    a = ap.parse_args()
    run(a.image, a.tag, a.anchor, a.addr, a.seconds, a.lookahead, a.identify)
