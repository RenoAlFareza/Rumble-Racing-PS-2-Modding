"""Did the Track-Selection carousel actually move?

Why a whole-frame hash cannot answer this
-----------------------------------------
The selection screen has an animated background, so every frame hashes
differently even when the selection is unchanged. Twelve arrow presses and 18
shoulder presses both produced "all frames changed", which proves nothing.

The selection's state lives in two small, non-animated regions: the track NAME
text and the small preview PHOTO. Cropping to those and comparing means a
change in the crop is evidence the selection moved, and an unchanged crop is
evidence it did not.

Crops are expressed as fractions of the frame so the tool works at any
resolution (captures have come out both 1536x864 and 1050x666).

Usage:
    python tools/analyze_carousel.py <shot-prefix> [count]
"""
import glob
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')

# Fractions measured off the 1536x864 captures.
NAME = (0.49, 0.36, 0.76, 0.46)      # x0, y0, x1, y1 -- "True Grits"
PHOTO = (0.51, 0.12, 0.74, 0.35)     # preview thumbnail
MINIMAP = (0.42, 0.60, 0.85, 0.95)   # track outline


def crop(path, frac, size=(160, 64)):
    im = Image.open(path).convert('L')
    w, h = im.size
    x0, y0, x1, y1 = frac
    box = (int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))
    return np.asarray(im.crop(box).resize(size), dtype=np.int16)


def main(prefix, count=None):
    files = sorted(glob.glob(os.path.join(SHOTS, prefix + '*.png')))
    if count:
        files = files[:count]
    if not files:
        raise SystemExit('no files matching %s*' % prefix)
    print('%d frames: %s .. %s'
          % (len(files), os.path.basename(files[0]),
             os.path.basename(files[-1])))

    for label, frac in (('NAME', NAME), ('PHOTO', PHOTO), ('MINIMAP', MINIMAP)):
        crops = [crop(f, frac) for f in files]
        base = crops[0]
        print('\n== %s region ==' % label)
        for f, c in zip(files, crops):
            d = float(np.abs(c - base).mean())
            print('  %-22s  diff-to-first %7.2f  %s'
                  % (os.path.basename(f), d,
                     'SAME' if d < 6.0 else 'DIFFERS'))
        # How many mutually distinct states, grouping by closeness?
        groups = []
        for c in crops:
            for g in groups:
                if float(np.abs(c - g[0]).mean()) < 6.0:
                    g.append(c)
                    break
            else:
                groups.append([c])
        print('  distinct states: %d' % len(groups))
        if len(groups) > 1:
            print('  group sizes: %s' % [len(g) for g in groups])
            # Mean diff between group representatives, as a sanity margin.
            if len(groups) >= 2:
                print('  separation between group 0 and 1: %.2f'
                      % float(np.abs(groups[0][0] - groups[1][0]).mean()))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'car_da4q_',
         int(sys.argv[2]) if len(sys.argv) > 2 else None)
