"""Walk the Track-Selection carousel and count how many tracks are selectable.

Harness failures eliminated (each with the evidence that forced it)
------------------------------------------------------------------
1. **Window grabs recorded the desktop, not the console.** When PCSX2 lost the
   foreground, `step.grab_game` fell back to grabbing the screen and captured
   this chat window instead of the game -- confirmed by opening the frames.
   All observation now comes from the console's own framebuffer, which PCSX2
   stores as `Screenshot.png` inside every `.p2s`.

2. **F3 loads the *selected* savestate slot.** Staging the anchor in slot 10
   and pressing F3 loaded slot 1, so every attempt landed on the boot language
   dialog. Proven directly: with the anchor in slot 1, F3 does reach Track
   Selection. Everything therefore uses slot 1, and the anchor is simply
   re-copied from disk before each F3, which makes the overwrite harmless.

3. **Whole-frame hashes cannot detect a carousel move**, because the background
   animates. Only the name/photo/minimap crops are compared.

Measured separations (320x240 grey, mean absolute luminance):
    Track Selection vs boot language dialog : 46.5
    Track Selection vs in-race              : 70+
Threshold 32 accepts the anchor screen and rejects both.

Usage:
    python tools/walk_select.py <image> <tag> [--key q] [--presses 20]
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAM = os.path.join(ROOT, '02_derived', 'ram')
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
ANCHOR = os.path.join(RAM, 'vm_04.p2s')
THR = 32.0

NAME = (0.36, 0.28, 0.66, 0.38)
PHOTO = (0.36, 0.06, 0.64, 0.26)
MINI = (0.22, 0.40, 0.78, 0.80)


def zipped_png(path):
    try:
        with zipfile.ZipFile(path) as z:
            pick = next((n for n in z.namelist()
                         if n.lower().endswith('.png')), None)
            return z.read(pick) if pick else None
    except (zipfile.BadZipFile, OSError, PermissionError):
        return None


def grey(data, size=(320, 240)):
    return np.asarray(Image.open(io.BytesIO(data)).convert('L').resize(size),
                      dtype=np.int16)


def snapshot(tag, n, settle=2.3):
    """F1 -> slot 1 -> return (png path, grey array)."""
    before = os.path.getmtime(rfs.SLOT1) if os.path.exists(rfs.SLOT1) else 0.0
    for _ in range(3):
        keys.press('f1')
        time.sleep(settle)
        if os.path.exists(rfs.SLOT1) and os.path.getmtime(rfs.SLOT1) > before:
            data = zipped_png(rfs.SLOT1)
            if data:
                dst = os.path.join(SHOTS, 'ws_%s_%02d.png' % (tag, n))
                with open(dst, 'wb') as f:
                    f.write(data)
                return dst, grey(data)
        time.sleep(0.4)
    return None, None


def crop(g, frac):
    h, w = g.shape
    x0, y0, x1, y1 = frac
    return g[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]


def load_anchor(ref, tries=5):
    for k in range(1, tries + 1):
        shutil.copyfile(ANCHOR, rfs.SLOT1)     # restore before every F3
        keys.press('f3')
        time.sleep(3.2)
        p, g = snapshot('_probe%d' % k, k)
        if g is None:
            print('  try %d: no snapshot' % k)
            continue
        d = float(np.abs(g - ref).mean())
        print('  try %d: diff to anchor %5.1f  %s'
              % (k, d, 'MATCH' if d < THR else 'no'))
        if d < THR:
            return True
        time.sleep(0.8)
    return False


def run(image, tag, key='q', presses=18, gap=1.3, boot_wait=26.0):
    data = zipped_png(ANCHOR)
    if not data:
        raise SystemExit('anchor has no screenshot')
    ref = grey(data)
    print('anchor reference ready (%s)' % os.path.basename(ANCHOR))

    rfs.launch(image)
    print('booted; waiting %.0fs before hotkeys' % boot_wait)
    time.sleep(boot_wait)

    if not load_anchor(ref):
        raise SystemExit('ANCHOR NEVER LOADED -- aborting; no result recorded')
    print('anchor CONFIRMED on Track Selection\n')

    rows = []
    p, g = snapshot(tag, 0)
    if g is not None:
        rows.append(dict(n=0, png=p, g=g, d=float(np.abs(g - ref).mean())))
        print('  %2d  diff-anchor %5.1f  %s' % (0, rows[-1]['d'],
                                                os.path.basename(p)))

    for n in range(1, presses + 1):
        keys.press(key)
        time.sleep(gap)
        p, g = snapshot(tag, n)
        if g is None:
            print('  %2d  no snapshot' % n)
            continue
        rows.append(dict(n=n, png=p, g=g, d=float(np.abs(g - ref).mean())))
        print('  %2d  diff-anchor %5.1f %-10s %s'
              % (n, rows[-1]['d'],
                 'select' if rows[-1]['d'] < THR else 'ELSEWHERE',
                 os.path.basename(p)))

    if not rows:
        raise SystemExit('no snapshots captured')

    for r in rows:
        r['name'] = crop(r['g'], NAME)
        r['photo'] = crop(r['g'], PHOTO)
        r['mini'] = crop(r['g'], MINI)

    print('\n== distinct states per region ==')
    counts = {}
    for field, label in (('name', 'NAME'), ('photo', 'PHOTO'), ('mini', 'MINIMAP')):
        groups = []
        for r in rows:
            for i, gg in enumerate(groups):
                if float(np.abs(r[field] - gg[0]).mean()) < 6.0:
                    gg.append(r[field])
                    r[field + '_grp'] = i
                    break
            else:
                groups.append([r[field]])
                r[field + '_grp'] = len(groups) - 1
        counts[label] = len(groups)
        print('  %-8s distinct: %2d  sizes %s'
              % (label, len(groups), [len(x) for x in groups]))

    print('\n== sequence ==')
    for r in rows:
        print('  %2d  NAMEgrp %-3s %-10s %s'
              % (r['n'], r.get('name_grp', 0),
                 'select' if r['d'] < THR else 'ELSE',
                 os.path.basename(r['png'])))

    print('\n  RESULT: %d samples, %d distinct NAME states'
          % (len(rows), counts.get('NAME', 0)))
    return rows, counts


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--key', default='q')
    ap.add_argument('--presses', type=int, default=18)
    ap.add_argument('--gap', type=float, default=1.3)
    ap.add_argument('--boot-wait', type=float, default=26.0)
    a = ap.parse_args()
    run(a.image, a.tag, a.key, a.presses, a.gap, a.boot_wait)
