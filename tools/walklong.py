"""Long, screenshot-dense menu walk to reach actual gameplay.

Earlier drives stopped inside the opening FMV and mistook it for gameplay: the
intro movie is racing footage, so the retail and modded discs look identical
there. This presses Cross on a fixed cadence while saving a numbered frame
before and after each press, so the sequence of real screens is recoverable
afterwards without guessing delays.

  python walklong.py <image> <tag> [--enter 22] [--every 2.5] [--total 120]
"""
import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, 'tools')
os.environ.setdefault('KEYMODE', 'vk')

import step  # noqa: E402
from keys import focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)
    time.sleep(3)


def wait_window(timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            focus()
            return
        except SystemExit:
            time.sleep(0.5)
    raise SystemExit('no window')


def luma(bgra):
    tot = 0
    n = 0
    for i in range(0, len(bgra), 4 * 61):
        tot += bgra[i] + bgra[i + 1] + bgra[i + 2]
        n += 3
    return tot / max(n, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--enter', type=float, default=0.0,
                    help='seconds after window to press Enter for language select')
    ap.add_argument('--every', type=float, default=2.5)
    ap.add_argument('--total', type=float, default=120.0)
    ap.add_argument('--key', default='k')
    a = ap.parse_args()

    killall()
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', a.image])
    print('boot pid=%d' % p.pid)
    wait_window()
    t0 = time.time()
    if a.enter:
        while time.time() - t0 < a.enter:
            time.sleep(0.25)
        focus()
        step.tap('enter', hold=0.09)
        print('%.1fs enter' % (time.time() - t0))

    n = 0
    next_press = time.time() + a.every
    while time.time() - t0 < a.total:
        el = time.time() - t0
        name = '%s_%03d' % (a.tag, n)
        w, h, bgra = step.grab_bgra()
        step.grab_png(os.path.join(SHOTS, name + '.png'))
        print('%.1fs  %s  luma=%.1f' % (el, name, luma(bgra)))
        n += 1
        if time.time() >= next_press:
            focus()
            step.tap(a.key, hold=0.09)
            print('%.1fs  press %s' % (el, a.key))
            next_press += a.every
        time.sleep(1.0)
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)


if __name__ == '__main__':
    main()
