"""Probe which keys the Track-Selection screen actually responds to.

The screen's footer reads:  Track Records | Previous Menu | Advance | <arrows>
Change Track, so the visible legend names shoulder/arrow glyphs for "Change
Track". Two prior attempts used arrow keys then L1 and both produced an
unchanged name; either the keys never arrive or they are the wrong keys.

This probe presses one key at a time, snapshots the console framebuffer after
each, and reports the NAME-crop difference plus the full-frame difference. It
then prints, for each key, whether anything changed at all -- which separates
"key does nothing" from "key moved the carousel to an identical-looking entry".

Also presses Down then Cross once, because `Start`/`Cross` should advance past
this screen; that confirms the harness can actually deliver input, which is the
control the earlier runs lacked.

Usage:
    python tools/probe_keys.py <image> [--keys q,e,left,right,down,k]
"""
import argparse
import io
import os
import shutil
import sys
import time
import zipfile

import numpy as np
from PIL import Image

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs
import walk_select as ws

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')


def load_anchor_verified():
    ref = ws.grey(ws.zipped_png(ws.ANCHOR))
    shutil.copyfile(ws.ANCHOR, rfs.SLOT1)
    keys.press('f3')
    time.sleep(3.2)
    p, g = ws.snapshot('_pk0', 0)
    if g is None:
        raise SystemExit('no snapshot after F3')
    d = float(np.abs(g - ref).mean())
    print('anchor diff after F3: %.1f (%s)\n'
          % (d, 'MATCH' if d < ws.THR else 'NO'))
    if d >= ws.THR:
        raise SystemExit('anchor did not load; aborting')
    return g


def main(image, keylist, boot_wait=26.0, gap=1.2):
    rfs.launch(image)
    print('booted; waiting %.0fs' % boot_wait)
    time.sleep(boot_wait)
    base = load_anchor_verified()

    print('%-8s %-10s %-10s %s' % ('key', 'NAME diff', 'FULL diff', 'verdict'))
    for i, key in enumerate(keylist, 1):
        keys.press(key)
        time.sleep(gap)
        p, g = ws.snapshot('_pk%d' % i, i)
        if g is None:
            print('%-8s  no snapshot' % key)
            continue
        dn = float(np.abs(ws.crop(g, ws.NAME) - ws.crop(base, ws.NAME)).mean())
        df = float(np.abs(g - base).mean())
        if df < 0.5:
            verdict = 'NOTHING CHANGED (key not delivered or ignored)'
        elif dn < 6.0:
            verdict = 'screen changed but track unchanged'
        else:
            verdict = 'TRACK CHANGED'
        print('%-8s %-10.2f %-10.2f %s' % (key, dn, df, verdict))

    # Control: Down should move the highlight, Cross should leave the screen.
    for key, label in (('down', 'Down'), ('k', 'Cross')):
        keys.press(key)
        time.sleep(gap)
        p, g = ws.snapshot('_ctl_%s' % key, 90 + len(key))
        if g is None:
            print('%s: no snapshot' % label)
            continue
        df = float(np.abs(g - base).mean())
        print('control %-8s full diff %6.2f  %s'
              % (label, df, 'input reaches the game' if df > 2.0
                 else 'NO EFFECT'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--keys', default='q,e,left,right,down,k')
    ap.add_argument('--boot-wait', type=float, default=26.0)
    a = ap.parse_args()
    main(a.image, a.keys.split(','), a.boot_wait)
