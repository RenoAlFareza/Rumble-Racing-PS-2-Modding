"""Drive the mound disc from the Track-Selection anchor and grab driving frames.

Why this exists
---------------
`race_from_select.py` proves the collision mesh reaches RAM, but RAM is not a
picture. The mound raises the road by up to 2.5 m over s=40..110 m of the lap;
to see it we must actually drive over that stretch. The anchor makes the run
deterministic: same state, same single Cross, same streaming, so the lap clock
at frame N is reproducible between retail and the mound disc.

Retail is captured with the identical script so the two columns can be compared
at equal lap times rather than at equal wall-clock offsets.

Usage:
    python tools/show_mound.py <image> <tag> [--frames 14] [--gap 1.6]
"""
import argparse
import os
import shutil
import sys
import time

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')


def run(image, tag, anchor, frames=14, gap=1.6, settle=9.0):
    rfs.launch(image)
    rfs.load_anchor(anchor)
    keys.press('k')               # confirm the highlighted track
    print('confirmed; waiting %.1fs for the track to stream' % settle)
    time.sleep(settle)

    vk, scan, ext = keys.VK['k']
    keys.press('k')               # be sure the throttle is live
    keys._send(vk, scan, ext, False)   # hold Cross down
    try:
        for i in range(frames):
            p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
            step.grab_game(p)
            print('  frame %02d  %s' % (i, p))
            time.sleep(gap)
    finally:
        keys._send(vk, scan, ext, True)    # release Cross


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--anchor', default=os.path.join(rfs.RAM, 'vm_04.p2s'))
    ap.add_argument('--frames', type=int, default=14)
    ap.add_argument('--gap', type=float, default=1.6)
    ap.add_argument('--settle', type=float, default=9.0)
    a = ap.parse_args()
    run(a.image, a.tag, a.anchor, a.frames, a.gap, a.settle)
