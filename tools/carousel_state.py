"""Walk the Track-Selection carousel using the emulator's OWN framebuffer.

Why screenshots were the wrong instrument
-----------------------------------------
Every capture so far went through a Win32 window grab. When the emulator loses
the foreground (another window pops up), `step.grab_game` silently falls back to
capturing whatever is on top -- during this session that was the chat window.
The result is a folder of frames that "all changed" and a conclusion that the
selection moved, when in fact nothing about the game was recorded at all.

A savestate carries the machine's own framebuffer as `Screenshot.png` inside the
`.p2s` zip. Extracting that is independent of window focus, of other windows,
and of the desktop composition. So:

    press the carousel key -> F1 (save slot 1) -> copy slot 1 -> unzip

is a measurement of the console, not of the desktop. F1 does need the game to
have focus for the key to land, and `keys.press` verifies focus immediately
before each press and raises if it cannot hold it, so a stolen focus is an
error instead of a silent bad frame.

State size is a second, independent signal: a menu state is ~2.5 MB, a race
state is 8-11 MB. A jump in size means the selection was confirmed into a race.

Usage:
    python tools/carousel_state.py <image> <tag> [--key q] [--presses 20]
"""
import argparse
import os
import shutil
import sys
import time
import zipfile

sys.path.insert(0, 'tools')
import keys
import race_from_select as rfs
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
RAM = os.path.join(ROOT, '02_derived', 'ram')


def save_state(tag, n, slot=rfs.SLOT1):
    """Press F1, then return the path of the state file that was written."""
    keys.press('f1')
    time.sleep(2.4)
    if not os.path.exists(slot):
        return None
    dst = os.path.join(RAM, 'cs_%s_%02d.p2s' % (tag, n))
    shutil.copyfile(slot, dst)
    return dst


def state_frame(state, out_png):
    """Extract the machine's own framebuffer from a savestate."""
    try:
        with zipfile.ZipFile(state) as z:
            names = z.namelist()
            pick = None
            for cand in ('Screenshot.png', 'screenshot.png', 'Screen.png'):
                if cand in names:
                    pick = cand
                    break
            if pick is None:
                pick = next((n for n in names if n.lower().endswith('.png')), None)
            if pick is None:
                return None
            with open(out_png, 'wb') as f:
                f.write(z.read(pick))
        return out_png
    except zipfile.BadZipFile:
        return None


def run(image, tag, key='q', presses=18, gap=1.4):
    rfs.launch(image)
    rfs.load_anchor(os.path.join(rfs.RAM, 'vm_04.p2s'))
    print('anchor loaded')
    time.sleep(1.5)

    print('\n  %-4s %-12s %-10s %s' % ('n', 'state MB', 'frame', 'note'))
    rows = []
    for n in range(presses + 1):
        if n:
            keys.press(key)
            time.sleep(gap)
        st = save_state(tag, n)
        if st is None:
            print('  %-4d  no state written (F1 did not land)' % n)
            continue
        mb = os.path.getsize(st) / 1048576.0
        png = os.path.join(SHOTS, 'cs_%s_%02d.png' % (tag, n))
        got = state_frame(st, png)
        note = '' if got else 'NO SCREENSHOT IN STATE'
        print('  %-4d %-12.2f %-10s %s'
              % (n, mb, os.path.basename(png) if got else '-', note))
        rows.append((n, mb, png if got else None))

    print('\n== state sizes ==')
    for n, mb, png in rows:
        print('  %2d  %6.2f MB  %s' % (n, mb, os.path.basename(png) if png else '-'))
    sizes = [mb for _, mb, _ in rows]
    if sizes:
        print('  min %.2f  max %.2f  spread %.2f MB'
              % (min(sizes), max(sizes), max(sizes) - min(sizes)))
        big = [n for n, mb, _ in rows if mb > 5.0]
        print('  states >5 MB (race-sized): %s' % (big or 'none'))
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--key', default='q')
    ap.add_argument('--presses', type=int, default=18)
    ap.add_argument('--gap', type=float, default=1.4)
    a = ap.parse_args()
    run(a.image, a.tag, a.key, a.presses, a.gap)
