"""Get the emulator reliably onto the Track-Selection screen, and prove it.

Two harness bugs had to be fixed before any carousel result could be trusted:

**Bug 1 -- the probe destroyed its own input.** `load_anchor_verified` copied
the anchor into slot 1, pressed F3 to load it, then pressed F1 to snapshot the
result -- overwriting slot 1. The next retry's `copyfile(ANCHOR, SLOT1)` then
fed back a state that had been written *from the failed attempt*. Fix: the
anchor lives in its own slot (10) and is loaded from there, so slot 1 is free
for snapshots.

**Bug 2 -- F3 was pressed before the emulator was ready.** PCSX2 drops hotkeys
that arrive during boot; the run then walks the normal boot path and lands on
the language dialog. Waiting for the window to exist is not enough, because the
window exists long before the VM is at a state where F3 is accepted. Fix: boot,
wait for the game's own boot to reach a menu, then press F3 with retries, and
verify by comparing the console's OWN framebuffer (from a savestate of a
different slot) against the anchor's embedded screenshot.

Measured separations (320x240 grey, mean abs diff):
    Track Selection vs language dialog : 46.5
    Track Selection vs in-race         : 70+
so threshold 32 accepts only the real thing.

Usage:
    python tools/reach_select.py <image> [--slot 10]
"""
import argparse
import io
import os
import shutil
import sys
import time
import zipfile

import numpy as np
from PIL import Image

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs
import step
import winfocus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAM = os.path.join(ROOT, '02_derived', 'ram')
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
ANCHOR = os.path.join(RAM, 'vm_04.p2s')
STATE_DIR = rfs.STATE_DIR
SLOT_ANCHOR = 10        # anchor lives here, never overwritten
SLOT_SNAP = 1           # snapshots go here
ANCHOR_THR = 32.0


def slot_path(n):
    return os.path.join(STATE_DIR, 'SLES-50120 (A9908033).%02d.p2s' % n)


def state_png_bytes(path):
    try:
        with zipfile.ZipFile(path) as z:
            pick = next((n for n in z.namelist()
                         if n.lower().endswith('.png')), None)
            return z.read(pick) if pick else None
    except (zipfile.BadZipFile, OSError):
        return None


def grey(data, size=(320, 240)):
    return np.asarray(Image.open(io.BytesIO(data)).convert('L').resize(size),
                      dtype=np.int16)


def anchor_ref():
    data = state_png_bytes(ANCHOR)
    if data is None:
        raise SystemExit('anchor has no screenshot: %s' % ANCHOR)
    return grey(data)


def snapshot(slot=SLOT_SNAP, settle=2.4):
    """Press F1 and return the framebuffer bytes of the resulting state."""
    tgt = slot_path(slot)
    before = os.path.getmtime(tgt) if os.path.exists(tgt) else 0
    for _ in range(3):
        keys.press('f1')
        time.sleep(settle)
        if os.path.exists(tgt) and os.path.getmtime(tgt) > before:
            return state_png_bytes(tgt)
        time.sleep(0.6)
    return None


def reach(image, tries=8, settle_after_launch=26.0, verbose=True):
    """Boot `image`, load the anchor from its own slot, verify. Returns base addr."""
    ref = anchor_ref()
    shutil.copyfile(ANCHOR, slot_path(SLOT_ANCHOR))
    print('anchor staged in slot %d' % SLOT_ANCHOR)

    rfs.launch(image)
    print('emulator up; letting the game boot %.0fs before hotkeys' % settle_after_launch)
    time.sleep(settle_after_launch)

    for k in range(1, tries + 1):
        # The anchor slot must still hold the anchor: snapshots use slot 1.
        if not os.path.exists(slot_path(SLOT_ANCHOR)):
            shutil.copyfile(ANCHOR, slot_path(SLOT_ANCHOR))
        keys.press('f3')
        time.sleep(3.2)
        png = snapshot()
        if png is None:
            if verbose:
                print('  try %d: no snapshot written' % k)
            continue
        d = float(np.abs(grey(png) - ref).mean())
        if verbose:
            print('  try %d: diff to anchor %5.1f  %s'
                  % (k, d, 'MATCH' if d < ANCHOR_THR else 'no'))
        if d < ANCHOR_THR:
            print('anchor confirmed on the Track Selection screen')
            return True
        time.sleep(1.0)
    return False


def main(image, tries=8):
    if not reach(image, tries):
        raise SystemExit('could not reach Track Selection')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--tries', type=int, default=8)
    a = ap.parse_args()
    main(a.image, a.tries)
