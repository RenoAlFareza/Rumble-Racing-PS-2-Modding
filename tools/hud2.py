"""Race-HUD detector that matches the actual "Lap:" glyphs.

Why not bright-pixel counting: the lap timer (x 305-675, y 70-170) overlaps the
position of the RUMBLE RACING logo on the main menu (x 305-785, y 78-134), so
any "is there white text here" test fires on the menu. That produced false
RACE verdicts and wasted several mod tests.

The "Lap:" label itself is static while racing, so this detector keeps a glyph
mask of it from a verified race frame and requires those exact strokes to be
bright in the candidate frame. The menu logo does not line up with the mask, so
it fails.

  python hud2.py <png> ...        -> verdict per file
  python hud2.py --sweep <dir>
  python hud2.py --calibrate      -> rebuild the mask from a known race frame
"""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
MASKDIR = os.path.join(HERE, '..', '02_derived', 'hudmask')
# "Lap:" only -- two lines of digits change every frame, the label does not.
LABEL_BOX = (303, 68, 400, 118)
# "Total:" label, a second independent witness on the line below.
TOTAL_BOX = (303, 126, 400, 176)

REF = os.path.join(HERE, '..', '02_derived', 'shots', 'wl_045.png')
MIN_HIT = 0.55      # fraction of mask strokes that must be bright
MAX_FILL = 0.55     # if this much non-stroke area is bright it is a fade


def glyph_mask(path, box, thresh=190):
    im = Image.open(path).convert('L')
    a = np.asarray(im.crop(box), dtype=np.uint8)
    return (a >= thresh)


def save_mask(name, box, ref=REF):
    os.makedirs(MASKDIR, exist_ok=True)
    m = glyph_mask(ref, box)
    np.save(os.path.join(MASKDIR, name + '.npy'), m)
    meta = {'box': box, 'ref': ref, 'strokes': int(m.sum())}
    json.dump(meta, open(os.path.join(MASKDIR, name + '.json'), 'w'), indent=1)
    print('%s: %d stroke pixels from %s' % (name, m.sum(), os.path.basename(ref)))
    return m


def load_mask(name, box):
    p = os.path.join(MASKDIR, name + '.npy')
    if os.path.exists(p):
        m = np.load(p)
        if m.shape == (box[3] - box[1], box[2] - box[0]):
            return m
    return save_mask(name, box)


def hit(path, box, mask, thresh=190):
    """Fraction of mask strokes that are bright, penalised for saturation.

    A white flash would satisfy every stroke, so also require the non-stroke
    pixels to stay mostly dark -- text is strokes on a background, a fade is
    a solid fill.
    """
    im = Image.open(path).convert('L')
    a = np.asarray(im.crop(box), dtype=np.uint8)
    if a.shape != mask.shape:
        return 0.0
    n = mask.sum()
    if not n:
        return 0.0
    bright = a >= thresh
    strokes = float((bright & mask).sum()) / float(n)
    fill = float((bright & ~mask).sum()) / float((~mask).sum() or 1)
    if fill > MAX_FILL:
        return 0.0
    return strokes


def score(path):
    m1 = load_mask('lap', LABEL_BOX)
    m2 = load_mask('total', TOTAL_BOX)
    return hit(path, LABEL_BOX, m1), hit(path, TOTAL_BOX, m2)


def is_race(path, need=MIN_HIT):
    a, b = score(path)
    return max(a, b) >= need


def calibrate():
    m1 = save_mask('lap', LABEL_BOX)
    m2 = save_mask('total', TOTAL_BOX)
    return m1, m2


def main(argv):
    if argv and argv[0] == '--calibrate':
        calibrate()
        return
    if argv and argv[0] == '--sweep':
        d = argv[1]
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                p = os.path.join(d, f)
                a, b = score(p)
                print('%-28s lap=%.2f tot=%.2f  %s' %
                      (f, a, b, 'RACE' if max(a, b) >= MIN_HIT else '-'))
        return
    for p in argv:
        a, b = score(p)
        print('%-34s lap=%.2f tot=%.2f  %s' %
              (os.path.basename(p), a, b,
               'RACE' if max(a, b) >= MIN_HIT else '-'))


if __name__ == '__main__':
    main(sys.argv[1:])
