"""Locate the in-race lap/total timer so tools/hud.py can match it exactly.

Prior versions of hud.py guessed the timer's position and matched any bright
text in that box -- which made it fire on the RUMBLE RACING logo and on menu
labels, producing false "we are racing" verdicts.

This finds the timer empirically: bright text pixels in the top band, grouped
into connected boxes by row/column profiles.

  python locate_hud.py <race.png> [<race2.png> ...]   # candidates
  python locate_hud.py --neg <menu.png> ...           # must NOT match
"""
import sys

import numpy as np
from PIL import Image

WHITE = 195


def boxes(path, band=(0, 0, 1536, 200)):
    """Connected components of bright pixels inside `band`, as (x,y,w,h,n)."""
    im = Image.open(path).convert('L')
    a = np.asarray(im, dtype=np.uint8)
    x0, y0, x1, y1 = band
    sub = a[y0:y1, x0:x1] >= WHITE
    h, w = sub.shape
    seen = np.zeros_like(sub, dtype=bool)
    out = []
    for yy in range(h):
        for xx in range(w):
            if sub[yy, xx] and not seen[yy, xx]:
                stack = [(yy, xx)]
                seen[yy, xx] = True
                minx = maxx = xx
                miny = maxy = yy
                n = 0
                while stack:
                    cy, cx = stack.pop()
                    n += 1
                    if cx < minx:
                        minx = cx
                    if cx > maxx:
                        maxx = cx
                    if cy < miny:
                        miny = cy
                    if cy > maxy:
                        maxy = cy
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w:
                                if sub[ny, nx] and not seen[ny, nx]:
                                    seen[ny, nx] = True
                                    stack.append((ny, nx))
                out.append((minx + x0, miny + y0, maxx - minx + 1,
                            maxy - miny + 1, n))
    out.sort(key=lambda b: -b[4])
    return out


def merge_line(bs, gap=6):
    """Merge boxes that sit on the same text line, left to right."""
    if not bs:
        return []
    bs = sorted(bs, key=lambda b: (b[1] // 8, b[0]))
    lines = []
    cur = list(bs[0])
    for b in bs[1:]:
        same_row = abs(b[1] - cur[1]) < 10
        close = b[0] <= cur[0] + cur[2] + gap
        if same_row and close:
            cur[2] = max(cur[2], b[0] + b[2] - cur[0])
            cur[3] = max(cur[3], b[1] + b[3] - cur[1])
            cur[4] += b[4]
        else:
            lines.append(tuple(cur))
            cur = list(b)
    lines.append(tuple(cur))
    return lines


def main(argv):
    neg = '--neg' in argv
    files = [a for a in argv if not a.startswith('--')]
    for p in files:
        bs = boxes(p)
        lines = merge_line(bs)[:8]
        print('== %s  (%s)' % (p.split('\\')[-1], 'NEGATIVE' if neg else 'RACE'))
        for (x, y, w, h, n) in lines:
            print('   x=%4d y=%4d w=%4d h=%3d  white=%5d' % (x, y, w, h, n))


if __name__ == '__main__':
    main(sys.argv[1:])
