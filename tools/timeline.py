"""Watch the front-end's natural timeline without pressing anything.

Why: every "mod failed" verdict so far was really "the script was sitting on
the controller-help attract screen". That screen is part of the intro loop and
Cross presses do not dismiss it -- they can even restart the loop. So first
map what the game does on its own, then pick presses that match.

Prints a frame-to-frame difference so screen transitions show up as spikes,
and saves each frame so a specific one can be inspected.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, 'tools')
import keys
import menu_state
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'


def luma(png):
    """Mean luminance of a PNG, using only the stdlib-free path in step.py."""
    import zlib
    import struct
    w, h, digest = step.grab_png  # unused; placeholder for clarity
    return 0


def diff(a, b):
    from PIL import Image
    import numpy as np
    A = np.asarray(Image.open(a).convert('L'), dtype=np.int16)
    B = np.asarray(Image.open(b).convert('L'), dtype=np.int16)
    if A.shape != B.shape:
        return 999.0
    return float(np.abs(A - B).mean())


def main(image, tag, presses=1, total=80.0, gap=2.0):
    menu_state.load(image)                      # proves F3 landed
    if presses:
        keys.tap('enter')                       # English
    prev = None
    t0 = time.time()
    i = 0
    while time.time() - t0 < total:
        p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
        step.grab_png(p)
        d = diff(prev, p) if prev else 0.0
        print('t=%5.1fs  frame %02d  diff=%.1f' % (time.time() - t0, i, d))
        prev = p
        i += 1
        time.sleep(gap)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'tl',
         int(sys.argv[3]) if len(sys.argv) > 3 else 1)
