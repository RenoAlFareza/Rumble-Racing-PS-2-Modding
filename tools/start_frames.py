"""Capture the start-line frames, where the car CANNOT move.

Why this exists
---------------
Every comparison so far was invalid because the car is not on rails: the same
schedule reaches the race at a slightly different moment each run, so frame N
shows a different piece of track and the pixel diff is dominated by travel.
Measured retail-vs-retail drift reached 40 mean luma -- as large as any
retail-vs-mod difference.

The start line removes the variable entirely: during the countdown the car is
stationary, the camera is fixed, and the clock reads 00:00.00. Anything the mod
places on the road immediately ahead MUST be visible in that frame, and two
retail runs must be pixel-identical.

Usage:
    python start_frames.py <image> <tag> [--press 19] [--frames 12] [--gap 0.7]

Then compare with:
    python start_diff.py <tagA> <tagB>
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import keys
import menu_state
import step

SHOTS = os.path.join(ROOT, '02_derived', 'shots')


def run(image, tag, presses=19, tap=2.4, frames=12, gap=0.7):
    """Walk to just before the race, then grab frames WITHOUT holding Cross."""
    menu_state.load(image)
    time.sleep(0.6)
    keys.tap('enter')
    print('  enter -> English')
    for i in range(presses):
        time.sleep(tap)
        keys.tap('k')
        if (i + 1) % 5 == 0:
            print('  press %d' % (i + 1))

    out = []
    for i in range(frames):
        p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
        step.grab_png(p)
        out.append(p)
        print('  %s  %d b' % (os.path.basename(p), os.path.getsize(p)))
        time.sleep(gap)
    return out


def main(argv):
    image, tag = argv[0], argv[1]
    opt = {'--press': 19, '--frames': 12, '--gap': 0.7}
    for k in list(opt):
        if k in argv:
            opt[k] = type(opt[k])(argv[argv.index(k) + 1])
    run(image, tag, opt['--press'], 2.4, opt['--frames'], opt['--gap'])


if __name__ == '__main__':
    main(sys.argv[1:])
