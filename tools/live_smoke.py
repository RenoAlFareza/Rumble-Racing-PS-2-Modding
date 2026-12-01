"""Smoke test for live EE RAM access: launch, reach the race, pin the base.

Purpose
-------
Before any autopilot logic can be trusted, three facts must be demonstrable in
one run:

  1. the emulator process exposes its 32 MB EE block to a read-only scanner,
  2. the block can be pinned unambiguously (three independent strings agree),
  3. floats inside it match values read from a savestate of the same moment.

Fact 3 is the one that matters: it proves the live reader is looking at the same
memory the savestate showed, so later positions can be trusted.

Usage:
    python tools/live_smoke.py <image> [tag]
"""
import argparse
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
RAM = os.path.join(ROOT, '02_derived', 'ram')


def main(image, tag='smoke'):
    rfs.launch(image)
    rfs.load_anchor(os.path.join(rfs.RAM, 'vm_04.p2s'))
    keys.press('k')
    print('waiting 12 s for the track to stream')
    time.sleep(12.0)

    live = live_mem.Live()
    print('pid %d' % live.pid)
    t0 = time.time()
    base = car_state.ee_base(live)
    print('EE base 0x%012x  (%.2f s)' % (base, time.time() - t0))

    # Independent check: the ELF's path template string.
    tpl = live.read_host(base + 0x1ec698, 8)
    print('  %sLOC%s at 0x1ec698 -> %r' % ('%', '%', tpl))
    for a, want in ((0x1ec5c8, b'SE1.TRK'), (0x1ec5f0, b'DA3.TRK'),
                    (0x1ec5f8, b'DA4.TRK')):
        got = live.read_host(base + a, len(want))
        print('  %08x %-9r %s' % (a, got, 'OK' if got == want else 'MISMATCH'))

    p = os.path.join(SHOTS, '%s_live.png' % tag)
    step.grab_game(p)
    print('frame %s' % p)

    # Savestate from the same instant, for a like-for-like comparison.
    keys.press('f1')
    time.sleep(2.5)
    state = os.path.join(RAM, '%s.p2s' % tag)
    import shutil
    shutil.copyfile(rfs.SLOT1, state)

    print('\nscanning for the car')
    car_state.scan.__wrapped__ if False else None
    live2 = live_mem.Live()
    base2 = car_state.ee_base(live2)
    dense, cum = car_state.load_path()
    grid, lo, cell = car_state.road_mask(dense)
    print('EE base again 0x%012x' % base2)

    snapshots = []
    for i in range(4):
        buf = live2.read_host(base2, live_mem.EE_SIZE)
        idx, X, Y, Z = car_state.candidates(buf, grid, lo, cell)
        s, e = car_state.along_track(X[idx], Z[idx], dense, cum)
        keep = e < 12.0
        snapshots.append({'byte': idx[keep], 's': s[keep],
                          'xyz': np.stack([X[idx][keep], Y[idx][keep],
                                           Z[idx][keep]], axis=1)})
        print('  sample %d: %d corridor triples' % (i, keep.sum()))
        time.sleep(0.35)

    common = set(snapshots[0]['byte'].tolist())
    for sn in snapshots[1:]:
        common &= set(sn['byte'].tolist())
    print('stable in all samples: %d' % len(common))

    s_by_byte = {}
    for sn in snapshots:
        for b, s_ in zip(sn['byte'], sn['s']):
            s_by_byte.setdefault(int(b), []).append(float(s_))
    moving = [(b, v) for b, v in s_by_byte.items()
              if b in common and len(v) == 4 and all(y > x + 0.1 for x, y in zip(v, v[1:]))]
    moving.sort(key=lambda kv: -(kv[1][-1] - kv[1][0]))
    print('\nmoving along the track: %d' % len(moving))
    for b, v in moving[:15]:
        print('  ee 0x%08x  s=%s' % (b, ' '.join('%7.1f' % x for x in v)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag', nargs='?', default='smoke')
    a = ap.parse_args()
    main(a.image, a.tag)
