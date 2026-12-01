"""Race detector based on the bottom-left MINIMAP, not on HUD text.

Why this replaces hud2/hud3: the 'Lap:'/'Total:' timer is the most reliable
*content* signal but its glyph size and position shift with the video mode,
so a fixed-pixel stroke mask scores ~0.2 on genuine race frames and the walk
harness then times out. The minimap is a large, thin, near-white polyline
that only exists while racing -- no front-end screen, fade or FMV draws it --
and its stroke width is 1-2 px at every scale, so a *stroke density* test is
scale tolerant.

Region (from the verified race frames): x 250..560, y 660..840 at 1536x864.
Pixels at or above NEAR_WHITE are counted; a raced frame has thousands of
them inside a thin outline, a menu/fade has either almost none or a solid
fill (caught by the density cap).

Usage:
    python hud4.py <png> [more.png ...]
    python hud4.py --sweep <dir>
"""
import os
import sys

import numpy as np
from PIL import Image

BOX = (250, 660, 560, 840)
NEAR_WHITE = 175
MIN_WHITE = 900        # absolute count of light pixels in the box
MAX_DENSITY = 0.30     # a fade fills the box; an outline does not


def score(path):
    a = np.asarray(Image.open(path).convert('L'), dtype=np.uint8)
    x0, y0, x1, y1 = BOX
    patch = a[y0:y1, x0:x1]
    b = patch >= NEAR_WHITE
    n = int(b.sum())
    density = n / float(b.size)
    if density > MAX_DENSITY:
        return 0.0, n, density
    return (1.0 if n >= MIN_WHITE else 0.0), n, density


def is_race(path):
    s, _, _ = score(path)
    return s >= 1.0


def main(argv):
    if '--sweep' in argv:
        d = argv[argv.index('--sweep') + 1]
        names = sorted(n for n in os.listdir(d) if n.endswith('.png'))
    else:
        names = [x for x in argv if x.endswith('.png')]
    for p in names:
        full = p if os.path.isabs(p) or os.path.exists(p) else os.path.join(argv and '' or '', p)
        try:
            s, n, dens = score(p)
        except Exception as e:
            print('%-34s ERR %s' % (os.path.basename(p), e))
            continue
        print('%-34s white=%6d dens=%.2f  %s' %
              (os.path.basename(p), n, dens, 'RACE' if s else '-'))


if __name__ == '__main__':
    main(sys.argv[1:])
