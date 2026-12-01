"""Walk to a race in PCSX2 and capture a timestamped frame series.

Comparison tool: run the exact same sequence against the retail master and the
modded image. Any divergence in the frame series is attributable to the mod,
because the only input is the same single Cross press.

Usage: python walk.py <image> <tag> [--race]
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('KEYMODE', 'vk')

import step  # noqa: E402
from keys import _send, VK, focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)


def boot(image, wait):
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    print('boot pid=%d wait=%ds' % (p.pid, wait))
    time.sleep(wait)
    focus()
    return p


def tap(key, hold=0.08, settle=0.5):
    vk, scan, ext = VK[key]
    _send(vk, scan, ext, False)
    time.sleep(hold)
    _send(vk, scan, ext, True)
    time.sleep(settle)


def series(tag, n, gap):
    """Capture n frames `gap` seconds apart; report hash transitions only."""
    prev = None
    for i in range(n):
        path = os.path.join(SHOTS, '%s_%03d.png' % (tag, i))
        w, h, digest = step.grab_png(path)
        mark = '  <-- changed' if digest != prev else ''
        print('  t=%5.1fs  %s%s' % (i * gap, digest, mark))
        prev = digest
        time.sleep(gap)


def main():
    image, tag = sys.argv[1], sys.argv[2]
    race = '--race' in sys.argv
    killall()
    boot(image, 42)
    print('\n-- language screen: Enter picks English --')
    tap('enter', settle=3.0)
    series(tag + '_lang', 3, 1.0)
    print('\n-- main menu: single Cross on "1 Player" --')
    tap('k', hold=0.06, settle=0.2)
    series(tag + '_cross', 14, 1.0)
    if race:
        print('\n-- second Cross (confirm whatever is highlighted) --')
        tap('k', hold=0.06, settle=0.2)
        series(tag + '_cross2', 14, 1.0)


if __name__ == '__main__':
    main()
