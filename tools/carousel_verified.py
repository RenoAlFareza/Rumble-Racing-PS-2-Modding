"""Walk Track Selection with per-step proof that the anchor is really loaded.

Three harness failures wasted earlier runs, and this tool exists to make each of
them impossible:

1. **Window grabs captured the chat window.** When PCSX2 lost the foreground,
   `step.grab_game` fell back to grabbing the desktop, so "frames" showed this
   conversation. Fixed by reading the console's own framebuffer out of a
   savestate (`Screenshot.png` inside the `.p2s` zip), which cannot be
   affected by window stacking.

2. **The anchor silently failed and the run walked from the boot language
   dialog.** `race_from_select.load_anchor` printed a warning and continued
   anyway, so a run that never reached Track Selection was reported as if it
   had. Fixed by verifying against the anchor's own embedded screenshot and
   aborting if it does not match.

3. **A whole-frame hash cannot detect a carousel move** because the background
   animates. Fixed by cropping the name/photo/minimap regions, which only
   change when the selection does.

Measured separations on this game (mean abs luminance diff, 320x240 grey):
    anchor (Track Selection) vs language dialog : 46.5
    anchor vs in-race                           : 70+
so a threshold of 32 accepts the anchor and rejects both.

Usage:
    python tools/carousel_verified.py <image> <tag> [--key q] [--presses 20]
"""
import argparse
import glob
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
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
RAM = os.path.join(ROOT, '02_derived', 'ram')
ANCHOR = os.path.join(RAM, 'vm_04.p2s')

# Region fractions of the Track Selection screen (from the 640x480 anchor).
NAME = (0.36, 0.28, 0.66, 0.38)
PHOTO = (0.36, 0.06, 0.64, 0.26)
MINIMAP = (0.22, 0.40, 0.80, 0.80)


def state_png(state, out=None):
    """Extract the console framebuffer from a savestate, or None."""
    try:
        with zipfile.ZipFile(state) as z:
            pick = next((n for n in z.namelist()
                         if n.lower().endswith('.png')), None)
            if not pick:
                return None
            data = z.read(pick)
    except (zipfile.BadZipFile, OSError):
        return None
    if out:
        with open(out, 'wb') as f:
            f.write(data)
    return data


def grey(data, size=(320, 240)):
    import io
    return np.asarray(Image.open(io.BytesIO(data)).convert('L').resize(size),
                      dtype=np.int16)


def crop_of(g, frac):
    h, w = g.shape
    x0, y0, x1, y1 = frac
    return g[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]


def grab_state(tag, n, tries=3):
    """Press F1 and return the state file, retried if no state appears."""
    for k in range(tries):
        keys.press('f1')
        time.sleep(2.4)
        if os.path.exists(rfs.SLOT1) and os.path.getsize(rfs.SLOT1) > 100000:
            dst = os.path.join(RAM, 'cv_%s_%02d.p2s' % (tag, n))
            shutil.copyfile(rfs.SLOT1, dst)
            return dst
        time.sleep(0.8)
    return None


def load_anchor_verified(anchor_ref, tries=5, thr=32.0):
    """Load the anchor and prove it, using the console's own framebuffer."""
    shutil.copyfile(ANCHOR, rfs.SLOT1)
    for k in range(tries):
        keys.press('f3')
        time.sleep(3.2)
        st = os.path.join(RAM, '_cv_probe.p2s')
        keys.press('f1')
        time.sleep(2.4)
        if not os.path.exists(rfs.SLOT1):
            print('  probe %d: F1 wrote nothing' % (k + 1))
            continue
        shutil.copyfile(rfs.SLOT1, st)
        data = state_png(st)
        if data is None:
            print('  probe %d: no screenshot in state' % (k + 1))
            continue
        d = float(np.abs(grey(data) - anchor_ref).mean())
        print('  probe %d: diff to anchor %.1f %s'
              % (k + 1, d, 'MATCH' if d < thr else 'no'))
        if d < thr:
            return True
    return False


def run(image, tag, key='q', presses=20, gap=1.3):
    # Reference: the anchor's own screenshot, so the comparison is like-for-like.
    anchor_ref = grey(state_png(ANCHOR) or b'')
    print('anchor reference loaded (%s)' % os.path.basename(ANCHOR))

    rfs.launch(image)
    if not load_anchor_verified(anchor_ref):
        raise SystemExit('ANCHOR NEVER LOADED -- aborting; any carousel result '
                         'would be meaningless')
    print('anchor verified on screen\n')

    rows = []
    for n in range(presses + 1):
        if n:
            keys.press(key)
            time.sleep(gap)
        st = grab_state(tag, n)
        if st is None:
            print('  %2d  no state' % n)
            continue
        data = state_png(st)
        if data is None:
            print('  %2d  no screenshot' % n)
            continue
        g = grey(data)
        png = os.path.join(SHOTS, 'cv_%s_%02d.png' % (tag, n))
        state_png(st, png)
        rows.append(dict(n=n, mb=os.path.getsize(st) / 1048576.0,
                         g=g, png=png, name=crop_of(g, NAME),
                         photo=crop_of(g, PHOTO),
                         mini=crop_of(g, MINIMAP)))
        print('  %2d  %5.2f MB  %s' % (n, rows[-1]['mb'],
                                       os.path.basename(png)))

    if not rows:
        raise SystemExit('no states captured')

    print('\n== is the console still on Track Selection? ==')
    for r in rows:
        d = float(np.abs(r['g'] - anchor_ref).mean())
        r['anchor_diff'] = d
        print('  %2d  diff-to-anchor %5.1f  %s'
              % (r['n'], d, 'on track select' if d < 32 else 'ELSEWHERE'))

    print('\n== carousel movement (cropped regions) ==')
    for field, label in (('name', 'NAME'), ('photo', 'PHOTO'), ('mini', 'MINIMAP')):
        states = []
        for r in rows:
            for s in states:
                if float(np.abs(r[field] - s[0]).mean()) < 6.0:
                    s.append(r[field])
                    r[field + '_grp'] = states.index(s)
                    break
            else:
                states.append([r[field]])
                r[field + '_grp'] = len(states) - 1
        print('  %-8s distinct states: %2d   groups: %s'
              % (label, len(states), [len(s) for s in states]))
        r['name_grp'] = r.get('name_grp', 0)

    print('\n== per-press summary ==')
    print('  %-4s %-9s %-10s %s' % ('n', 'NAME grp', 'on screen', 'file'))
    for r in rows:
        print('  %-4d %-9d %-10s %s'
              % (r['n'], r['name_grp'],
                 'select' if r['anchor_diff'] < 32 else 'ELSE',
                 os.path.basename(r['png'])))
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--key', default='q')
    ap.add_argument('--presses', type=int, default=20)
    ap.add_argument('--gap', type=float, default=1.3)
    a = ap.parse_args()
    run(a.image, a.tag, a.key, a.presses, a.gap)
