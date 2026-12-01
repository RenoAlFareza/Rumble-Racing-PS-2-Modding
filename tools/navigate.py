"""Navigate the front-end by RECOGNISING the screen, not by counting presses.

Why this replaces fixed press schedules
--------------------------------------
Two earlier runs pressed Cross on a fixed cadence and ended up on **Controller
Configuration** instead of Track Selection (captured in `_sw_08.png`). The
project already documented this drift: boot and streaming time vary between
discs, so the same press count lands on different screens. A schedule therefore
cannot be trusted to compare two discs.

This navigator keeps a set of reference images, classifies the current screen by
nearest-reference distance, and only then decides what to press:

    language dialog   -> Cross (pick English)
    intro / attract   -> Cross
    controller config -> Circle (back out) then Cross
    track selection   -> STOP, report

It stops the instant Track Selection is recognised, because another Cross there
would start a race and destroy the measurement.

Thresholds come from measured pairwise distances between references
(lang-select 46.5, lang-ctrl 49.3, select-ctrl 39.0), so 12.0 is comfortably
inside "this is exactly this screen" and far below "some other screen".

Usage:
    python tools/navigate.py <image> [--max 24]
"""
import argparse
import glob
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
SNAPS = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\snaps'
MATCH = 12.0

REFS = {
    'language': os.path.join(SHOTS, '_sw_00.png'),
    'select': os.path.join(SHOTS, '_anchor_vm_04.png'),
    'config': os.path.join(SHOTS, '_sw_08.png'),
}


def grey(path, size=(320, 240)):
    return np.asarray(Image.open(path).convert('L').resize(size),
                      dtype=np.int16)


def load_refs():
    out = {}
    for k, p in REFS.items():
        if os.path.exists(p):
            out[k] = grey(p)
    missing = set(REFS) - set(out)
    if missing:
        print('  (missing refs, cannot detect: %s)' % ', '.join(missing))
    return out


def clear_snaps():
    for p in glob.glob(os.path.join(SNAPS, '*.png')):
        try:
            os.remove(p)
        except OSError:
            pass


def shot(tag, wait=1.7):
    """F8 -> copy the new PNG out (retrying while OneDrive holds it locked)."""
    before = set(glob.glob(os.path.join(SNAPS, '*.png')))
    for _ in range(2):
        keys.press('f8')
        time.sleep(wait)
        new = set(glob.glob(os.path.join(SNAPS, '*.png'))) - before
        if new:
            src = sorted(new, key=os.path.getmtime)[-1]
            dst = os.path.join(SHOTS, 'nav_%s.png' % tag)
            for _ in range(14):
                try:
                    data = open(src, 'rb').read()
                    if len(data) > 1000:
                        with open(dst, 'wb') as f:
                            f.write(data)
                        return dst
                except (PermissionError, FileNotFoundError, OSError):
                    pass
                time.sleep(0.35)
            return None
        time.sleep(0.4)
    return None


def classify(path, refs):
    g = grey(path)
    d = {k: float(np.abs(g - r).mean()) for k, r in refs.items()}
    best = min(d, key=d.get)
    if d[best] > MATCH:
        return 'unknown', d[best], d
    return best, d[best], d


def reach(image, max_steps=24, boot_wait=22.0, settle=2.2):
    refs = load_refs()
    clear_snaps()
    rfs.launch(image)
    print('booted; waiting %.0fs' % boot_wait)
    time.sleep(boot_wait)

    history = []
    for step in range(max_steps + 1):
        p = shot('%02d' % step)
        if not p:
            print('  %2d  no screenshot' % step)
            time.sleep(1.0)
            continue
        kind, dist, alld = classify(p, refs)
        history.append(kind)
        print('  %2d  %-9s (d=%5.1f)  %s'
              % (step, kind, dist, os.path.basename(p)))

        if kind == 'select':
            print('\nREACHED Track Selection after %d steps' % step)
            return p, history

        if step == max_steps:
            break

        if kind == 'config':
            # Back out of the controller-config screen, then re-enter the flow.
            keys.press('l')       # Circle
            time.sleep(settle)
        elif kind in ('language', 'unknown'):
            keys.press('k')       # Cross
            time.sleep(settle)
        else:
            keys.press('k')
            time.sleep(settle)

    raise SystemExit('never reached Track Selection; screen sequence: %s'
                     % ' '.join(history))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--max', type=int, default=24)
    ap.add_argument('--boot-wait', type=float, default=22.0)
    a = ap.parse_args()
    reach(a.image, a.max, a.boot_wait)
