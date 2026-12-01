"""Boot a disc image in PCSX2 and walk to the 1-player menu, capturing frames.

Used to compare the modded image against the retail master: identical key
sequences, identical timing, so any behavioural difference is the mod's.

Usage: python bootwalk.py <image> <tag>
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('KEYMODE', 'vk')

import step  # noqa: E402
from keys import focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(2.5)


def boot(image, wait=38):
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    print('booted pid %d; waiting %ds' % (p.pid, wait))
    time.sleep(wait)
    focus()
    return p


def burst(tag, frames=6, gap=1.0):
    """Capture a frame every `gap` seconds; hashes reveal state changes."""
    out = []
    for i in range(frames):
        path = os.path.join(SHOTS, '%s_f%02d.png' % (tag, i))
        w, h, digest = step.grab_png(path)
        print('  %s f%02d %s' % (tag, i, digest))
        out.append((path, digest))
        time.sleep(gap)
    return out


if __name__ == '__main__':
    image = sys.argv[1]
    tag = sys.argv[2]
    killall()
    boot(image)
    burst(tag + '_boot', 2, 0.5)
