"""Reach Track Selection on a FRESH boot, with no savestate anywhere.

Why the anchor invalidates the previous carousel measurement
-----------------------------------------------------------
`vm_04.p2s` was captured on the **retail** disc. A savestate restores the
machine's RAM, and the front-end caches its track list there. So loading that
anchor and then adding DA4.TRK to the disc can never show a 16th entry: the
15-entry list was already built before the state was taken. This is the same
class of problem the project already documented for mid-race states ("the state
embeds the track's RAM copy, so disc edits never take effect") -- it just also
applies to the menu's list.

The only trustworthy way to ask "does the modded disc expose another track" is
to boot the modded disc and walk to Track Selection with no savestate at all.

How arrival is detected
-----------------------
Repeated Cross presses walk the boot flow (language -> intro -> 1 Player ->
Single Race -> car -> track selection). After every press the console's own
framebuffer is compared against the anchor's Track Selection screenshot; the
layout is fixed, so a difference under 32 means we are on that screen. Pressing
stops the moment it is detected, because another Cross there would start a race.

Usage:
    python tools/reach_select_fresh.py <image> <tag> [--presses 14]
"""
import argparse
import os
import shutil
import sys
import time

import numpy as np

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs
import walk_select as ws

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')


def ensure_no_state():
    """Remove slot 1 so nothing can be loaded accidentally during the run."""
    for p in (rfs.SLOT1, rfs.SLOT1 + '.backup'):
        if os.path.exists(p):
            os.remove(p)


def main(image, tag, presses=14, boot_wait=20.0, gap=3.0):
    ref = ws.grey(ws.zipped_png(ws.ANCHOR))
    ensure_no_state()
    print('slot 1 cleared; booting fresh (no savestate will be loaded)')

    rfs.launch(image)
    print('booted; waiting %.0fs for the language dialog' % boot_wait)
    time.sleep(boot_wait)

    print('\n  %-3s %-9s %-9s %s' % ('n', 'diff', 'change', 'file'))
    prev = None
    found = None
    for n in range(presses + 1):
        p, g = ws.snapshot('fresh_%s' % tag, n)
        if g is None:
            print('  %-3d  no snapshot' % n)
            continue
        d = float(np.abs(g - ref).mean())
        ch = 0.0 if prev is None else float(np.abs(g - prev).mean())
        prev = g
        on_select = d < ws.THR
        print('  %-3d %-9.1f %-9.1f %s %s'
              % (n, d, ch, os.path.basename(p),
                 '<-- TRACK SELECTION' if on_select else ''))
        if on_select:
            found = p
            break
        if n < presses:
            keys.press('k')
            time.sleep(gap)

    if not found:
        raise SystemExit('never reached Track Selection in %d presses' % presses)
    print('\nreached Track Selection on a FRESH boot: %s' % found)
    return found


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--presses', type=int, default=14)
    ap.add_argument('--boot-wait', type=float, default=20.0)
    ap.add_argument('--gap', type=float, default=3.0)
    a = ap.parse_args()
    main(a.image, a.tag, a.presses, a.boot_wait, a.gap)
