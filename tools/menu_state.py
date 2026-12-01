"""Menu-anchored savestate: the durable fix for timing drift.

Problem it solves
-----------------
Reaching the race by a fixed key schedule is fragile: PCSX2 boot time shifts
by several seconds between runs, so "-pre 58" lands on the race one run and on
the controller-config screen the next. Every visual comparison then becomes
unreliable because the two discs were not compared at the same screen.

A savestate taken at the main menu is safe to reuse across discs: it holds the
front-end RAM only (FE2.TRK is already resident), so loading it on a modded
disc still reads the modded track fresh. (A savestate taken *mid-race* is not
safe: it freezes the track's RAM copy inside the state, so disc edits never
take effect.)

Savestates are keyed by game CRC (A9908033), not by disc image, so one menu
state works for retail and every modded build.

Usage:
    python menu_state.py make   [image]      # boot, wait, F1, copy slot 1
    python menu_state.py shot   <image> <tag>  # load menu state, capture menu
    python menu_state.py race   <image> <tag> [n] [gap]  # load, press to race
"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import keys
import step

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
STATE_DIR = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\sstates'
SLOT1_NAME = 'SLES-50120 (A9908033).01.p2s'
SLOT1 = os.path.join(STATE_DIR, SLOT1_NAME)
STASH = os.path.join(ROOT, '02_derived', 'menu_state.p2s')

MASTER = os.path.join(ROOT, '01_master',
                      'Rumble Racing (Europe) (En,Fr,De).bin')


def launch(image):
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    for _ in range(120):
        if keys.find('Rumble') or keys.find('PCSX2'):
            break
        time.sleep(0.5)
    return keys.focus(any_of=('Rumble', 'PCSX2'))


def make(image=MASTER, wait=72.0):
    """Boot to the front-end menu and stash a savestate of it."""
    launch(image)
    time.sleep(30)
    keys.tap('enter')          # language select -> English
    time.sleep(wait - 30)
    p = os.path.join(SHOTS, '_menu_probe.png')
    step.grab_png(p)
    keys.tap('f1')             # save state to slot 1
    time.sleep(2.5)
    if not os.path.exists(SLOT1):
        raise SystemExit('slot 1 was not written: %s' % SLOT1)
    shutil.copy2(SLOT1, STASH)
    print('menu state saved: %s  (%d b)' % (STASH, os.path.getsize(STASH)))
    print('probe frame:      %s' % p)


def load(image, extra_wait=9.0, tries=6):
    """Boot `image`, load the stashed menu state, and PROVE it loaded.

    An F3 that arrives before PCSX2 is ready is silently dropped; the run then
    walks the normal boot flow and ends up on the configuration screen, which
    looks like a mod failure but is a harness failure.

    Verification cannot rely on the screen going static: the language screen
    has an animated background. Instead the live frame is compared against the
    reference frame captured when the state was made, with a loose threshold
    (the background animates, the layout does not).
    """
    if not os.path.exists(STASH):
        raise SystemExit('run: python menu_state.py make')
    if not os.path.exists(REF):
        raise SystemExit('missing reference frame %s -- re-run make' % REF)
    shutil.copy2(STASH, SLOT1)
    launch(image)
    time.sleep(extra_wait)
    probe = os.path.join(SHOTS, '_load_probe.png')
    for attempt in range(1, tries + 1):
        keys.tap('f3')
        time.sleep(3.0)
        step.grab_png(probe)
        d = _mean_diff(probe, REF)
        print('  f3 attempt %d: mean diff to reference %.1f' % (attempt, d))
        if d < 24.0:
            print('  state loaded (matches reference)')
            return
        time.sleep(1.5)
    print('  WARNING: never matched the reference frame; result may be invalid')


REF = os.path.join(ROOT, '02_derived', 'shots', '_menu_probe.png')


def _mean_diff(a, b):
    """Mean absolute luminance difference between two PNGs (0 = identical)."""
    from PIL import Image
    import numpy as np
    A = np.asarray(Image.open(a).convert('L'), dtype=np.int16)
    B = np.asarray(Image.open(b).convert('L'), dtype=np.int16)
    if A.shape != B.shape:
        return 999.0
    return float(np.abs(A - B).mean())


def shoot(image, tag, frames=4, gap=1.2):
    load(image)
    out = []
    for i in range(frames):
        p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
        step.grab_png(p)
        out.append(p)
        print('  %s' % os.path.basename(p))
        time.sleep(gap)
    return out


def race(image, tag, presses=4, gap=4.0, frames=10, frame_gap=2.0):
    """From the menu state, press Cross to start a race, then hold throttle."""
    load(image)
    for i in range(presses):
        keys.tap('k')
        print('  press %d' % (i + 1))
        time.sleep(gap)
    # hold Cross (accelerate) while capturing
    vk, scan, ext = keys.VK['k']
    keys._send(vk, scan, ext, False)
    out = []
    try:
        for i in range(frames):
            p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
            step.grab_png(p)
            out.append(p)
            print('  %s  %d bytes' % (os.path.basename(p),
                                      os.path.getsize(p)))
            time.sleep(frame_gap)
    finally:
        keys._send(vk, scan, ext, True)
    return out


def main(argv):
    cmd = argv[0] if argv else 'help'
    if cmd == 'make':
        make(argv[1] if len(argv) > 1 else MASTER)
    elif cmd == 'shot':
        shoot(argv[1], argv[2], int(argv[3]) if len(argv) > 3 else 4)
    elif cmd == 'race':
        n = int(argv[3]) if len(argv) > 3 else 4
        race(argv[1], argv[2], presses=n)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
