"""Deterministic menu experiment built on PCSX2 savestates.

Fixed-delay key presses land on different screens between runs because boot,
logo and intro timing all vary. A savestate taken at the main menu removes that
variable: both the retail and the modded image start from the exact same
console state, so anything that differs afterwards comes from disc content.

The savestate keys off the game's CRC (A9908033), not the disc image, so a
state saved on the retail disc loads on the modded disc too - the ELF is
byte-identical in both.

    python exp.py make <image> <out_state>
    python exp.py test <state> <image> <tag> [press_key@seconds,...]

Presses are emitted with a per-second frame grab, so a dead key shows up as an
unchanged CRC instead of being silently ignored.
"""
import os
import shutil
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('KEYMODE', 'vk')

import step  # noqa: E402
from keys import VK, _send, focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'
STATES = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\sstates'
SLOT1 = os.path.join(STATES, 'SLES-50120 (A9908033).01.p2s')


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)
    time.sleep(3)


def tap(key, hold=0.09, settle=0.35):
    vk, scan, ext = VK[key]
    _send(vk, scan, ext, False)
    time.sleep(hold)
    _send(vk, scan, ext, True)
    time.sleep(settle)


def wait_window(timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            focus()
            return time.time() - t0
        except SystemExit:
            time.sleep(0.5)
    raise SystemExit('emulator window never appeared')


def boot(image):
    killall()
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    print('boot pid=%d' % p.pid)
    print('window after %.1fs' % wait_window())
    return p


def shot(name):
    p = os.path.join(SHOTS, name + '.png')
    w, h, digest = step.grab_png(p)
    print('  shot %-18s %dx%d  %s' % (name, w, h, digest))
    return digest


def bright():
    """Mean luma, so we can tell a black screen from a menu."""
    w, h, bgra = step.grab_bgra()
    total = 0
    n = 0
    for i in range(0, len(bgra), 4 * 97):
        total += bgra[i] + bgra[i + 1] + bgra[i + 2]
        n += 3
    return total / max(n, 1)


def wait_static(need=3, timeout=180, gap=1.5):
    """Poll until the frame stops changing, which means we are on a menu.

    The intro and the loading screens animate constantly; both in-game menus are
    static. This avoids guessing fixed delays that differ per machine speed.
    """
    prev = None
    same = 0
    t0 = time.time()
    while time.time() - t0 < timeout:
        w, h, digest = step.grab_png(os.path.join(SHOTS, '_poll.png'))
        if digest == prev:
            same += 1
            if same >= need - 1:
                return time.time() - t0, digest
        else:
            same = 0
            prev = digest
        time.sleep(gap)
    raise SystemExit('screen never settled')


def make(image, out):
    """Boot to the main menu and freeze the console there."""
    boot(image)
    # ~35 s of logos and FMV before the game's own language dialog appears.
    time.sleep(35)
    focus()
    tap('enter', settle=1.0)      # dismiss the language dialog
    print('waiting for the intro to end and a menu to settle...')
    el, digest = wait_static()
    print('static frame after %.1fs: %s' % (el, digest))
    shot('make_menu')
    # F1 is a PCSX2 hotkey, so it works no matter how the pads are bound.
    tap('f1', settle=2.0)
    if not os.path.exists(SLOT1):
        raise SystemExit('savestate not written: %s' % SLOT1)
    shutil.copyfile(SLOT1, out)
    print('state %s (%d b)' % (out, os.path.getsize(out)))
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)


def test(state, image, tag, script=''):
    plan = {}
    for tok in script.split(','):
        if '@' not in tok:
            continue
        k, t = tok.split('@')
        plan.setdefault(float(t), []).append(k)
    if image:
        boot(image)
        focus()
    shutil.copyfile(state, SLOT1)
    tap('f3', settle=2.5)             # load slot 1 -> main menu, deterministic
    shot(tag + '_menu')
    t0 = time.time()
    done = set()
    prev = None
    i = 0
    while time.time() - t0 < 20:
        el = time.time() - t0
        for t in sorted(plan):
            if t <= el and t not in done:
                done.add(t)
                for k in plan[t]:
                    print('  press %s at %.1fs' % (k, el))
                    tap(k, settle=0.3)
        d = shot('%s_%02d' % (tag, i))
        if d == prev:
            print('    (static frame)')
        prev = d
        i += 1
        time.sleep(1.0)
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'make':
        make(sys.argv[2], sys.argv[3])
    elif mode == 'test':
        test(sys.argv[2], sys.argv[3], sys.argv[4],
             sys.argv[5] if len(sys.argv) > 5 else 'k@1')
    else:
        raise SystemExit(__doc__)
