"""Validate the crop regions against a real Track-Selection frame.

A crop that misses the text reports "no change" no matter what the game does,
which is exactly the ambiguity that has wasted earlier runs. So before trusting
any carousel result, dump each crop as its own PNG and look at it.
"""
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')

REGIONS = {
    'name': (0.36, 0.28, 0.66, 0.38),
    'photo': (0.36, 0.06, 0.64, 0.26),
    'mini': (0.22, 0.40, 0.78, 0.80),
    # wider alternatives, in case the tight ones are off
    'name2': (0.30, 0.25, 0.75, 0.42),
    'mini2': (0.25, 0.38, 0.80, 0.82),
}


def main(src):
    im = Image.open(src).convert('RGB')
    w, h = im.size
    print('%s  %dx%d' % (os.path.basename(src), w, h))
    for name, frac in REGIONS.items():
        x0, y0, x1, y1 = frac
        box = (int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))
        out = os.path.join(SHOTS, '_crop_%s.png' % name)
        im.crop(box).resize((box[2] - box[0], box[3] - box[1])).save(out)
        print('  %-6s box %-22s -> %s' % (name, box, os.path.basename(out)))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1
         else os.path.join(SHOTS, 'ws_d4_00.png'))
