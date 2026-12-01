"""Cycle the Track-Selection carousel with the shoulder buttons and photograph it.

Why the previous attempt told us nothing
----------------------------------------
`track_list.py` pressed arrow keys twelve times and every frame still read
"True Grits" (SE1). That is not evidence the game hides a 16th track: the
selection screen's footer binds *track change* to the shoulder buttons, while
the arrow keys move menu focus. In `tools/keys.py`, L1 = `q` and R1 = `e`.

So this walker presses the keys the screen actually documents, captures a frame
per press, and -- crucially -- also reports a frame hash, so "nothing happened"
is distinguishable from "the carousel wrapped around to the same entry".

The carousel has a finite number of entries, so wrapping is expected and is
itself the measurement: the number of distinct non-repeating states up to the
wrap is the number of selectable tracks.

Usage:
    python tools/carousel.py <image> <tag> [--key q] [--presses 20] [--gap 1.6]
"""
import argparse
import hashlib
import os
import sys
import time

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')


def digest(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:12]


def run(image, tag, key='q', presses=20, gap=1.6, settle=1.5):
    rfs.launch(image)
    rfs.load_anchor(os.path.join(rfs.RAM, 'vm_04.p2s'))
    print('anchor loaded; starting carousel walk with %r' % key)
    time.sleep(settle)

    shots = []
    p = os.path.join(SHOTS, 'car_%s_00.png' % tag)
    step.grab_game(p)
    d0 = digest(p)
    shots.append((0, None, d0))
    print('  press 0  %s  %s' % (os.path.basename(p), d0))

    for i in range(presses):
        keys.press(key)
        time.sleep(gap)
        p = os.path.join(SHOTS, 'car_%s_%02d.png' % (tag, i + 1))
        step.grab_game(p)
        d = digest(p)
        shots.append((i + 1, key, d))
        print('  press %d  %-12s %s  %s'
              % (i + 1, os.path.basename(p), d,
                 'SAME' if d == shots[-2][2] else 'changed'))

    print('\n== summary ==')
    uniq = []
    for i, k, d in shots:
        if not uniq or uniq[-1][1] != d:
            uniq.append((i, d))
    print('  presses: %d   distinct consecutive frame states: %d'
          % (presses, len(uniq)))
    for i, d in uniq:
        print('    state after press %2d  %s' % (i, d))
    return shots


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--key', default='q', help='q=L1, e=R1')
    ap.add_argument('--presses', type=int, default=20)
    ap.add_argument('--gap', type=float, default=1.6)
    a = ap.parse_args()
    run(a.image, a.tag, a.key, a.presses, a.gap)
