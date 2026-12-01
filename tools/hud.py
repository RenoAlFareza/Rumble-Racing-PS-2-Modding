"""Race-HUD detector: tell real gameplay from menus/FMV in a screenshot.

The lap timer ("Lap: 00:32.58" / "Total: ...") is drawn as bright white digits
with a dark drop shadow in a fixed top-left box. Menus and the intro FMV put
other content there, so counting near-white pixels in that exact band
separates them cleanly.

  python hud.py <png> [png ...]      -> prints score + verdict per file
  python hud.py --sweep <dir>        -> score every png in a directory
"""
import os
import sys

from PIL import Image

# Boxes are for the 1536x864 fullscreen capture. The game renders 4:3 centred,
# so the HUD sits at these coordinates in every frame we capture.
LAP_BOX = (430, 55, 700, 115)      # digits of "Lap: 00:00.00"
TOT_BOX = (430, 110, 700, 170)     # digits of "Total: 00:00.00"
MIN_WHITE = 260                    # near-white pixels needed in either box
# A fade-to-white / flash fills the whole box (270*60 = 16200). Real digits
# occupy well under a third of it, so an upper bound rejects saturated frames.
MAX_WHITE = 6000
# Text always breaks into many short horizontal runs; a solid fill cannot.
MIN_RUNS = 120


def _stats(img, box, thresh=205):
    """(white pixels, white runs) inside a box.

    Runs are the real discriminator: text glyphs produce hundreds of short
    horizontal runs (250-320 measured on real HUD frames), while a white
    flash produces exactly one run per row (60 for this box).
    """
    crop = img.crop(box).convert('L')
    px = crop.load()
    w, h = crop.size
    white = runs = 0
    for y in range(h):
        prev = False
        for x in range(w):
            c = px[x, y] >= thresh
            if c:
                white += 1
                if not prev:
                    runs += 1
            prev = c
    return white, runs


def score(path):
    img = Image.open(path)
    a, ra = _stats(img, LAP_BOX)
    b, rb = _stats(img, TOT_BOX)
    return a, b, ra, rb


def ok(white, runs, need=None):
    need = MIN_WHITE if need is None else need
    return need <= white <= MAX_WHITE and runs >= MIN_RUNS


def is_race(path, need=None):
    a, b, ra, rb = score(path)
    return ok(a, ra, need) or ok(b, rb, need)


def main(argv):
    if argv and argv[0] == '--sweep':
        d = argv[1]
        files = sorted(f for f in os.listdir(d) if f.lower().endswith('.png'))
        for f in files:
            p = os.path.join(d, f)
            a, b = score(p)
            print('%-26s lap=%5d tot=%5d  %s' %
                  (f, a, b, 'RACE' if (a >= MIN_WHITE or b >= MIN_WHITE)
                   else '-'))
        return
    for p in argv:
        a, b = score(p)
        print('%-40s lap=%5d tot=%5d  %s' %
              (os.path.basename(p), a, b,
               'RACE' if (a >= MIN_WHITE or b >= MIN_WHITE) else '-'))


if __name__ == '__main__':
    main(sys.argv[1:])
