"""Offset-tolerant HUD ('Lap:'/'Total:' timer) detector.

hud2.py used a fixed-pixel glyph mask taken from one reference frame. That
works while the video mode never changes, but the game re-centres the HUD
when the pillarbox/viewport changes, and then a genuine race frame scores
~0.2 and gets rejected. This version searches a small neighbourhood for the
best mask alignment, so it is position-tolerant but still shape-specific
(a logo or a fade cannot satisfy the stroke mask).

Usage:
    python hud3.py <png> [more.png ...]
    python hud3.py --calibrate
    python hud3.py --sweep <dir>
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MASK_DIR = os.path.join(ROOT, '02_derived', 'hudmask')
REF = os.path.join(ROOT, '02_derived', 'shots', 'wl_045.png')

# where the masks were taken from in the reference frame
LAP_BOX = (303, 68, 400, 118)
TOTAL_BOX = (303, 126, 400, 176)

THRESH = 190        # luminance considered "white text"
MIN_HIT = 0.55      # fraction of mask strokes that must be bright
MAX_FILL = 0.45     # too much non-stroke brightness => fade / solid fill
DX = range(-10, 11, 2)
DY = range(-10, 11, 2)


def _load_box(path, box):
    im = Image.open(path).convert('L')
    a = np.asarray(im, dtype=np.uint8)
    x0, y0, x1, y1 = box
    return a[y0:y1, x0:x1] >= THRESH


def calibrate():
    os.makedirs(MASK_DIR, exist_ok=True)
    for name, box in (('lap', LAP_BOX), ('total', TOTAL_BOX)):
        m = _load_box(REF, box)
        np.save(os.path.join(MASK_DIR, name + '.npy'), m)
        print('%-6s %d stroke px  from %s' % (name, int(m.sum()), os.path.basename(REF)))


def _masks():
    out = []
    for name, box in (('lap', LAP_BOX), ('total', TOTAL_BOX)):
        p = os.path.join(MASK_DIR, name + '.npy')
        if not os.path.exists(p):
            raise SystemExit('missing mask %s -- run: python hud3.py --calibrate' % p)
        out.append((np.load(p), box))
    return out


def _best(a, mask, box):
    """Max stroke-hit fraction over a small search window."""
    x0, y0, x1, y1 = box
    h, w = mask.shape
    best = 0.0
    total = float(mask.sum())
    for dy in DY:
        yy = y0 + dy
        if yy < 0 or yy + h > a.shape[0]:
            continue
        for dx in DX:
            xx = x0 + dx
            if xx < 0 or xx + w > a.shape[1]:
                continue
            patch = a[yy:yy + h, xx:xx + w] >= THRESH
            hit = float((patch & mask).sum()) / total
            if hit > best:
                best = hit
    return best


def score(path):
    """(lap_hit, total_hit); is_race() requires both above MIN_HIT."""
    a = np.asarray(Image.open(path).convert('L'), dtype=np.uint8)
    vals = []
    for mask, box in _masks():
        x0, y0, x1, y1 = box
        h, w = mask.shape
        # fill guard at the reference position only: a fade fills everything
        patch = a[y0:y0 + h, x0:x1] >= THRESH
        nons = float((patch & ~mask).sum()) / float((~mask).sum() or 1)
        hit = _best(a, mask, box)
        vals.append(0.0 if nons > MAX_FILL else hit)
    return vals[0], vals[1]


def is_race(path, need=MIN_HIT):
    a, b = score(path)
    return a >= need and b >= need


def main(argv):
    if '--calibrate' in argv:
        calibrate()
        return
    if '--sweep' in argv:
        d = argv[argv.index('--sweep') + 1]
        for n in sorted(os.listdir(d)):
            if n.endswith('.png'):
                p = os.path.join(d, n)
                try:
                    a, b = score(p)
                except Exception as e:
                    print('%-34s ERR %s' % (n, e))
                    continue
                print('%-34s lap=%.2f tot=%.2f  %s' %
                      (n, a, b, 'RACE' if (a >= MIN_HIT and b >= MIN_HIT) else '-'))
        return
    for p in [x for x in argv if x.endswith('.png')]:
        a, b = score(p)
        print('%-34s lap=%.2f tot=%.2f  %s' %
              (os.path.basename(p), a, b,
               'RACE' if (a >= MIN_HIT and b >= MIN_HIT) else '-'))


if __name__ == '__main__':
    main(sys.argv[1:])
