"""Reach the race by the proven press schedule, then HOLD the throttle.

Why this exists
---------------
`walklong.py` reaches gameplay but only *taps* Cross, so the car barely moves
and a lap takes minutes -- useless for judging whether scenery changed.
`race_state.py view()` holds Cross properly but loads a savestate, and a
savestate freezes the track's RAM copy, so it cannot test disc edits.

This script walks the front-end with the schedule proven on retail
(press Cross every 2.4 s), then holds Cross down continuously while grabbing
frames. It deliberately does no automatic race detection: HUD text detection
proved unreliable across video modes, so the frames are left for inspection.

Usage:
    python drive_hold.py <image> <tag> [--enter 38] [--pre 58]
                         [--hold 26] [--gap 2.0] [--press-gap 2.4]
"""
import os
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


def hold(key, seconds, tag, gap, every_probe=None):
    """Hold `key` down for `seconds`, grabbing a frame every `gap` seconds."""
    vk, scan, ext = keys.VK[key]
    keys._send(vk, scan, ext, False)
    out = []
    t0 = time.time()
    i = 0
    try:
        while time.time() - t0 < seconds:
            time.sleep(gap)
            p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
            step.grab_png(p)
            out.append(p)
            print('  %s  t+%5.1fs  %d bytes' % (os.path.basename(p),
                                                time.time() - t0,
                                                os.path.getsize(p)))
            i += 1
    finally:
        keys._send(vk, scan, ext, True)
    return out


def main(argv):
    image = argv[0]
    tag = argv[1]
    opt = {'--enter': 38.0, '--pre': 58.0, '--hold': 26.0,
           '--gap': 2.0, '--press-gap': 2.4}
    for k in list(opt):
        if k in argv:
            opt[k] = float(argv[argv.index(k) + 1])

    launch(image)
    time.sleep(opt['--enter'])
    n = int(opt['--pre'] / opt['--press-gap'])
    print('walking front-end: %d Cross presses' % n)
    for i in range(n):
        keys.tap('k')
        time.sleep(opt['--press-gap'])
    print('holding throttle for %.0fs' % opt['--hold'])
    frames = hold('k', opt['--hold'], tag, opt['--gap'])
    print('captured %d frames: %s' % (len(frames), ', '.join(
        os.path.basename(p) for p in frames)))


if __name__ == '__main__':
    main(sys.argv[1:])
