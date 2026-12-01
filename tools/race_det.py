"""Deterministic race comparison driven from the language-select savestate.

Why this is the right harness
-----------------------------
Booting and walking the front-end with wall-clock key presses is not
reproducible: PCSX2's startup cost varies by seconds between runs, so the same
schedule lands on the race once and on the controller-config screen the next
time. That made every "the mod did nothing" comparison meaningless.

A savestate removes the problem: the emulator state after `F3` is byte
identical on every run, so all downstream timing is deterministic. The state
used here is taken at the *language select* screen, i.e. before any track is
loaded, so a modded disc still reads its own track afterwards.

Sequence from the state (proven on retail):
    enter  -> English
    24 x Cross at 2.4 s     (EA logo, intro, menu, 1 Player, confirm)
    hold Cross              (accelerate) while capturing frames

Usage:
    python race_det.py <image> <tag> [--press 24] [--tap 2.4]
                       [--frames 10] [--gap 2.0]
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


def run(image, tag, presses=24, tap=2.4, frames=10, gap=2.0,
        settle=0.6):
    menu_state.load(image)
    time.sleep(settle)
    keys.tap('enter')
    print('  enter -> English')
    for i in range(presses):
        time.sleep(tap)
        keys.tap('k')
        if (i + 1) % 6 == 0:
            print('  press %d' % (i + 1))
    vk, scan, ext = keys.VK['k']
    keys._send(vk, scan, ext, False)
    out = []
    try:
        for i in range(frames):
            p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
            step.grab_png(p)
            out.append(p)
            print('  %s  %d b' % (os.path.basename(p),
                                  os.path.getsize(p)))
            time.sleep(gap)
    finally:
        keys._send(vk, scan, ext, True)
    return out


def main(argv):
    image, tag = argv[0], argv[1]
    opt = {'--press': 24, '--tap': 2.4, '--frames': 10, '--gap': 2.0}
    for k in list(opt):
        if k in argv:
            opt[k] = type(opt[k])(argv[argv.index(k) + 1])
    run(image, tag, opt['--press'], opt['--tap'],
        opt['--frames'], opt['--gap'])


if __name__ == '__main__':
    main(sys.argv[1:])
