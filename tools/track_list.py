"""Walk the Track Selection list and photograph every entry.

The ELF names DA4.TRK but the retail disc has no such file. If the front-end
builds its track list from that same name table, DA4 should appear as a
selectable entry -- and cycling the list with the D-pad will show it.

This tool loads the Track-Selection savestate anchor (which is safe: it holds
no track geometry, so a modded disc is still read fresh), then presses Left
repeatedly, grabbing a frame after each press so every visible track name is
captured. Left is used because the screen's own footer says "Change Track" on
the shoulder buttons; the D-pad also moves the list and is bound to the arrow
keys in PCSX2.ini.

Usage:
    python tools/track_list.py <image> <tag> [--key left] [--presses 12]
"""
import argparse
import os
import sys
import time

sys.path.insert(0, 'tools')
import keys
import race_from_select
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')


def main(image, tag, anchor, key='left', presses=12, gap=1.4):
    race_from_select.launch(image)
    race_from_select.load_anchor(anchor)
    time.sleep(1.5)

    p = os.path.join(SHOTS, 'tl_%s_00.png' % tag)
    step.grab_game(p)
    print('  %s' % p)

    for i in range(presses):
        keys.press(key)
        time.sleep(gap)
        p = os.path.join(SHOTS, 'tl_%s_%02d.png' % (tag, i + 1))
        step.grab_game(p)
        print('  after %-5s %s' % (key, p))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--anchor', default=os.path.join(
        ROOT, '02_derived', 'ram', 'vm_04.p2s'))
    ap.add_argument('--key', default='left')
    ap.add_argument('--presses', type=int, default=12)
    a = ap.parse_args()
    main(a.image, a.tag, a.anchor, a.key, a.presses)
