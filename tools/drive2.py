"""Test whether holding Cross (k) accelerates, and capture the road while it does.

The previous drive test held W (left stick up) and the car only crawled, so the
throttle binding is in question. This holds Cross down after the race starts and
samples frames, printing how much each frame differs from the previous one: a
real acceleration makes successive frames differ a lot, a stationary car does
not.

    python drive2.py <image> <tag> [--start 84] [--hold 20]
"""
import argparse
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, 'tools')
os.environ.setdefault('KEYMODE', 'vk')

import step  # noqa: E402
from keys import VK, _send, focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)
    time.sleep(3)


def wait_window(timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            focus()
            return True
        except SystemExit:
            time.sleep(0.5)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--enter', type=float, default=38.0)
    ap.add_argument('--start', type=float, default=84.0)
    ap.add_argument('--hold', type=float, default=24.0)
    ap.add_argument('--key', default='k')
    a = ap.parse_args()

    killall()
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', a.image])
    if not wait_window():
        raise SystemExit('no window')
    t0 = time.time()
    while time.time() - t0 < a.enter:
        time.sleep(0.2)
    focus()
    step.tap('enter', hold=0.09)
    print('%.1fs language' % (time.time() - t0))
    while time.time() - t0 < a.start:
        focus()
        step.tap('k', hold=0.09)
        time.sleep(2.9)
    print('%.1fs assuming race start' % (time.time() - t0))

    vk, scan, ext = VK[a.key]
    frames = []
    n = 0
    focus()
    _send(vk, scan, ext, False)          # hold throttle down
    try:
        end = time.time() + a.hold
        while time.time() < end:
            step.grab_png(os.path.join(SHOTS, '%s_%03d.png' % (a.tag, n)))
            img = np.asarray(Image.open(os.path.join(
                SHOTS, '%s_%03d.png' % (a.tag, n))).convert('L'), dtype=np.int16)
            if frames:
                d = np.abs(img - frames[-1])
                print('%.1fs  %s_%03d  dluma=%.2f  pix>40=%d'
                      % (time.time() - t0, a.tag, n, d.mean(), int((d > 40).sum())))
            else:
                print('%.1fs  %s_%03d  (first)' % (time.time() - t0, a.tag, n))
            frames.append(img)
            n += 1
            time.sleep(1.6)
    finally:
        _send(vk, scan, ext, True)
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)


if __name__ == '__main__':
    main()
