"""Save a savestate from inside the race, so EE RAM can be inspected.

The actor table only exists once the track is loaded, so a probe state must be
taken during the race. Sequence mirrors race_det.py (the schedule proven to
reach gameplay from the language-select state):

    load menu state -> enter (English) -> N x Cross -> hold Cross -> F1

Usage:
    python probe_state.py <image> <out.p2s> [--press 22] [--settle 6.0]
"""
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import keys
import menu_state
import step

SHOTS = os.path.join(ROOT, '02_derived', 'shots')
STATE_DIR = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\sstates'
SLOT1 = os.path.join(STATE_DIR, 'SLES-50120 (A9908033).01.p2s')


def run(image, out, presses=22, tap=2.4, settle=6.0):
    menu_state.load(image)
    time.sleep(0.6)
    keys.tap('enter')
    print('  enter -> English')
    for i in range(presses):
        time.sleep(tap)
        keys.tap('k')
        if (i + 1) % 5 == 0:
            print('  press %d' % (i + 1))

    # let the track finish streaming and the actor table populate
    print('  settling %.1f s for track load' % settle)
    time.sleep(settle)

    step.grab_png(os.path.join(SHOTS, '_probe_state.png'))
    keys.tap('f1')
    time.sleep(2.5)
    shutil.copy2(SLOT1, out)
    print('  state written to %s (%d b)' % (out, os.path.getsize(out)))


def main(argv):
    image, out = argv[0], argv[1]
    opt = {'--press': 22, '--settle': 6.0}
    for k in list(opt):
        if k in argv:
            opt[k] = type(opt[k])(argv[argv.index(k) + 1])
    run(image, out, opt['--press'], 2.4, opt['--settle'])


if __name__ == '__main__':
    main(sys.argv[1:])
