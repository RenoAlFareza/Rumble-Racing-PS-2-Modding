"""Count selectable tracks by walking the carousel on a verified fresh boot.

Design notes, all driven by earlier failures
--------------------------------------------
* **Fresh boot only.** A savestate restores RAM, including the front-end's
  cached track list, so loading `vm_04.p2s` (captured on retail) can never show
  a track added to the disc. Slot 1 is deleted before launch so nothing can be
  loaded by accident.

* **Screen recognition, not press counting.** Fixed cadences drifted onto the
  Controller Configuration screen (frame `_sw_08.png`). `navigate.reach` now
  classifies the live screen and only advances when it is safe.

* **The console's own framebuffer is the measurement.** Window grabs captured
  the desktop (once: a chat window), so they are not evidence. Savestate PNGs
  are independent of window focus. F8 snapshots are used only for navigation,
  where a single dropped frame is harmless.

* **The wrap is the count.** Pressing Left cycles the carousel; the number of
  distinct NAME-crop states up to the first repeat is the number of selectable
  tracks.

Usage:
    python tools/count_tracks.py <image> <tag> [--max 40] [--sweep 3]
"""
import argparse
import io
import os
import sys
import time

import numpy as np

sys.path.insert(0, 'tools')
import keys
import navigate
import race_from_select as rfs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')

# NAME text region, as fractions of the 640x480 Track Selection frame.
NAME = (0.30, 0.24, 0.78, 0.42)


def zipped_png(path):
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            pick = next((n for n in z.namelist()
                         if n.lower().endswith('.png')), None)
            return z.read(pick) if pick else None
    except (zipfile.BadZipFile, OSError, PermissionError):
        return None


def grey_bytes(data, size=(320, 240)):
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(data)).convert('L').resize(size),
                      dtype=np.int16)


def snapshot(tag, n, settle=2.2):
    """F1 -> slot 1 -> return (path, grey array) from the console itself."""
    before = os.path.getmtime(rfs.SLOT1) if os.path.exists(rfs.SLOT1) else 0.0
    for _ in range(3):
        keys.press('f1')
        time.sleep(settle)
        if os.path.exists(rfs.SLOT1) and os.path.getmtime(rfs.SLOT1) > before:
            data = zipped_png(rfs.SLOT1)
            if data:
                dst = os.path.join(SHOTS, 'ct2_%s_%02d.png' % (tag, n))
                with open(dst, 'wb') as f:
                    f.write(data)
                return dst, grey_bytes(data)
        time.sleep(0.4)
    return None, None


def crop(g, frac):
    h, w = g.shape
    x0, y0, x1, y1 = frac
    return g[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]


def group_of(c, seen, tol=6.0):
    for i, ref in enumerate(seen):
        if float(np.abs(c - ref).mean()) < tol:
            return i
    return None


def main(image, tag, max_presses=40, sweep=3, boot_wait=22.0, gap=1.25):
    print('=' * 66)
    print('counting selectable tracks on a FRESH boot: %s' % image)
    print('=' * 66)

    for p in (rfs.SLOT1, rfs.SLOT1 + '.backup'):
        if os.path.exists(p):
            os.remove(p)

    frame, history = navigate.reach(image, boot_wait=boot_wait)
    print('navigator screen sequence: %s\n' % ' '.join(history))

    names, order, frames = [], [], []
    p, g = snapshot(tag, 0)
    if g is not None:
        c = crop(g, NAME)
        names.append(c)
        order.append(0)
        frames.append(p)
        print('   0  group  0  (1 distinct)')

    for n in range(1, max_presses + 1):
        keys.press('left')
        time.sleep(gap)
        p, g = snapshot(tag, n)
        if g is None:
            print('  %2d  no snapshot' % n)
            continue
        c = crop(g, NAME)
        gi = group_of(c, names)
        if gi is None:
            names.append(c)
            gi = len(names) - 1
        order.append(gi)
        frames.append(p)
        print('  %2d  group %2d  (%d distinct so far)'
              % (n, gi, len(names)))
        if len(order) >= 2 * sweep + 2 and order[-sweep:] == order[-2 * sweep:-sweep]:
            print('  -> wrap detected: last %d groups repeat the %d before'
                  % (sweep, sweep))
            break

    print('\n== result for %s ==' % os.path.basename(image))
    print('  distinct selectable tracks: %d' % len(names))
    print('  cycle: %s' % order[:len(names) + 1])
    return len(names), frames, order


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--max', type=int, default=40)
    ap.add_argument('--sweep', type=int, default=3)
    ap.add_argument('--boot-wait', type=float, default=22.0)
    a = ap.parse_args()
    main(a.image, a.tag, a.max, a.sweep, a.boot_wait)
