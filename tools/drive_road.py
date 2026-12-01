"""Drive the car and capture frames, to check the track for visible changes.

Holding W (left-stick up) is the throttle binding, so the car pulls away from
the grid and the frames show successive stretches of road. Frames are captured
before the first input and then on a fixed cadence while throttle is held.

    python drive_road.py <image> <tag> [--enter 38] [--total 130] [--every 2.0]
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
    ap.add_argument('--total', type=float, default=130.0)
    ap.add_argument('--every', type=float, default=2.0)
    ap.add_argument('--start', type=float, default=84.0,
                    help='approx seconds at which the race starts')
    a = ap.parse_args()

    killall()
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', a.image])
    if not wait_window():
        raise SystemExit('window never appeared')
    t0 = time.time()
    while time.time() - t0 < a.enter:
        time.sleep(0.2)
    focus()
    step.tap('enter', hold=0.09)
    print('%.1fs language' % (time.time() - t0))

    # walk the menus on the proven cadence until race start
    while time.time() - t0 < a.start:
        focus()
        step.tap('k', hold=0.09)
        time.sleep(2.9)

    # now drive: hold throttle, grab frames
    n = 0
    while time.time() - t0 < a.total:
        focus()
        # press W and keep it down across the sampling window
        from keys import VK, _send
        vk, scan, ext = VK['w']
        _send(vk, scan, ext, False)
        w, h, bgra = step.grab_bgra()
        name = '%s_%03d' % (a.tag, n)
        step.grab_png(os.path.join(SHOTS, name + '.png'))
        print('%.1fs  %s' % (time.time() - t0, name))
        n += 1
        time.sleep(a.every)
        _send(vk, scan, ext, True)
        time.sleep(0.05)

    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)


if __name__ == '__main__':
    main()
