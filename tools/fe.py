"""One measurement mechanism for the whole front-end: the savestate screenshot.

Why consolidate
---------------
Earlier tools mixed two sources: F8 snapshots for navigation and F1 savestates
for measurement. F8 writes into a OneDrive-synced `snaps/` folder and became
unreliable mid-session (files locked, then none produced at all), which made
runs report "no snapshot" while the game was fine on screen. Savestates have
been dependable throughout, so everything now uses them:

    press F1  ->  slot 1 is rewritten  ->  read Screenshot.png from the zip

Two details that caused false "no state" reports and are handled here:

1. **F1 is not instant.** A full EE savestate is ~10 MB; with backup enabled
   PCSX2 can take several seconds. Polling the slot's mtime for up to 8 s is
   reliable, whereas a fixed 2.2 s wait intermittently missed the write and
   looked like the emulator had stopped responding.
2. **Slot 1 must exist to be overwritten safely.** The anchor is never staged
   here at all -- this tool only ever *writes* slot 1, so it cannot clobber an
   anchor it depends on.

Usage:
    python tools/fe.py <image> <tag> [--max 40]
"""
import argparse
import io
import os
import sys
import time
import zipfile

import numpy as np
from PIL import Image

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
MATCH = 12.0
NAME = (0.30, 0.24, 0.78, 0.42)


def zipped_png(path):
    try:
        with zipfile.ZipFile(path) as z:
            pick = next((n for n in z.namelist()
                         if n.lower().endswith('.png')), None)
            return z.read(pick) if pick else None
    except (zipfile.BadZipFile, OSError, PermissionError):
        return None


def grey(data, size=(320, 240)):
    return np.asarray(Image.open(io.BytesIO(data)).convert('L').resize(size),
                      dtype=np.int16)


def crop(g, frac):
    h, w = g.shape
    x0, y0, x1, y1 = frac
    return g[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]


def load_refs():
    refs = {}
    for name, fn in (('language', '_sw_00.png'),
                     ('select', '_anchor_vm_04.png'),
                     ('config', '_sw_08.png')):
        p = os.path.join(SHOTS, fn)
        if os.path.exists(p):
            refs[name] = grey(open(p, 'rb').read())
    return refs


def snapshot(tag, n, poll=8.0):
    """Press F1 and wait (by polling) for the state to be rewritten."""
    slot = rfs.SLOT1
    before = os.path.getmtime(slot) if os.path.exists(slot) else 0.0
    keys.press('f1')
    t0 = time.time()
    while time.time() - t0 < poll:
        time.sleep(0.5)
        if os.path.exists(slot):
            try:
                if os.path.getmtime(slot) > before + 1e-6:
                    data = zipped_png(slot)
                    if data:
                        dst = os.path.join(SHOTS, 'fe_%s_%02d.png' % (tag, n))
                        with open(dst, 'wb') as f:
                            f.write(data)
                        return dst, grey(data)
            except OSError:
                pass
    return None, None


def classify(g, refs):
    if not refs:
        return 'unknown', 999.0
    d = {k: float(np.abs(g - r).mean()) for k, r in refs.items()}
    best = min(d, key=d.get)
    return (best if d[best] <= MATCH else 'unknown'), d[best]


def reach(image, tag, max_steps=24, boot_wait=22.0, settle=2.0):
    refs = load_refs()
    rfs.launch(image)
    print('booted; waiting %.0fs' % boot_wait)
    time.sleep(boot_wait)

    seen = []
    for step in range(max_steps + 1):
        p, g = snapshot('%s_nav' % tag, step)
        if g is None:
            print('  %2d  no state' % step)
            time.sleep(1.0)
            continue
        kind, d = classify(g, refs)
        seen.append(kind)
        print('  %2d  %-9s (d=%5.1f)  %s' % (step, kind, d,
                                             os.path.basename(p)))
        if kind == 'select':
            print('\nREACHED Track Selection after %d steps' % step)
            return p, g, seen
        if step == max_steps:
            break
        keys.press('l' if kind == 'config' else 'k')
        time.sleep(settle)
    raise SystemExit('never reached Track Selection; saw: %s' % ' '.join(seen))


def main(image, tag, max_presses=40, sweep=3, boot_wait=22.0, gap=1.2):
    print('=' * 66)
    print('tracks on FRESH boot: %s' % image)
    print('=' * 66)
    for p in (rfs.SLOT1, rfs.SLOT1 + '.backup'):
        if os.path.exists(p):
            os.remove(p)

    p, g, seen = reach(image, tag, boot_wait=boot_wait)
    print('screen sequence: %s\n' % ' '.join(seen))

    names = [crop(g, NAME)]
    order = [0]
    print('   0  group  0  (1 distinct)')

    for n in range(1, max_presses + 1):
        keys.press('left')
        time.sleep(gap)
        p, g = snapshot(tag, n)
        if g is None:
            print('  %2d  no state' % n)
            continue
        c = crop(g, NAME)
        gi = next((i for i, ref in enumerate(names)
                   if float(np.abs(c - ref).mean()) < 6.0), None)
        if gi is None:
            names.append(c)
            gi = len(names) - 1
        order.append(gi)
        print('  %2d  group %2d  (%d distinct)' % (n, gi, len(names)))
        if len(order) >= 2 * sweep + 2 and order[-sweep:] == order[-2 * sweep:-sweep]:
            print('  -> wrap: last %d repeat the %d before' % (sweep, sweep))
            break

    print('\n== %s ==' % os.path.basename(image))
    print('  selectable tracks: %d' % len(names))
    print('  cycle: %s' % order[:len(names) + 1])
    return len(names), names, order


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--max', type=int, default=40)
    ap.add_argument('--sweep', type=int, default=3)
    ap.add_argument('--boot-wait', type=float, default=22.0)
    a = ap.parse_args()
    main(a.image, a.tag, a.max, a.sweep, a.boot_wait)
