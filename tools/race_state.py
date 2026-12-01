"""Deterministic in-race capture via PCSX2 savestates.

PCSX2 savestates key off the game CRC (SLES-50120 / A9908033), not the disc
image, so a state saved while racing on the retail disc loads identically on
any modded disc built from the same ELF.

  python race_state.py make <image> [out.p2s]      # boot to race, press F1
  python race_state.py view <image> <tag> [n]      # load slot 1, capture frames

The front-end walk mirrors tools/walklong.py, which is the only schedule proven
to reach real gameplay (lap timer visible): Enter at 38 s, then Cross every
3 s. Race footage appears around 100-110 s.
"""
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keys
import step

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SDIR = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\sstates'
SLOT1 = os.path.join(SDIR, 'SLES-50120 (A9908033).01.p2s')
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def kill():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)


def launch(image):
    kill()
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    for _ in range(120):
        if keys.find('Rumble') or keys.find('PCSX2'):
            keys.focus()
            return True
        time.sleep(0.5)
    return False


def make(image, out='02_derived/race_start.p2s'):
    """Boot the disc, walk the front-end, and save a mid-race state."""
    if not launch(image):
        raise SystemExit('no PCSX2 window')
    time.sleep(38)
    keys.tap('enter')
    t0 = time.time()
    n = 0
    while time.time() - t0 < 76:
        keys.tap('k')
        n += 1
        time.sleep(3.0)
    print('pressed Cross %d times, now saving state' % n)
    time.sleep(0.5)
    keys.tap('f1')
    time.sleep(2.0)
    if not os.path.exists(SLOT1):
        raise SystemExit('savestate was not written')
    shutil.copy(SLOT1, out)
    step.grab_png(os.path.join(SHOTS, '_state_probe.png'))
    print('state saved -> %s (%d b)' % (out, os.path.getsize(out)))


def view(image, tag, frames=6, gap=1.5):
    """Load slot 1 and capture `frames` frames while holding throttle."""
    if not os.path.exists(SLOT1):
        raise SystemExit('no slot-1 savestate; run: race_state.py make <image>')
    if not launch(image):
        raise SystemExit('no PCSX2 window')
    time.sleep(9)
    keys.tap('f3')           # load slot 1
    time.sleep(3.0)
    keys.tap('k')            # commit: start accelerating
    time.sleep(0.3)
    vk, scan, ext = keys.VK['k']
    keys._send(vk, scan, ext, False)          # hold Cross down
    for i in range(frames):
        p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
        step.grab_png(p)
        print('%s_%02d written' % (tag, i))
        time.sleep(gap)
    keys._send(vk, scan, ext, True)
    return 0


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'make':
        make(sys.argv[2], sys.argv[3] if len(sys.argv) > 3
             else '02_derived/race_start.p2s')
    elif cmd == 'view':
        view(sys.argv[2], sys.argv[3],
             int(sys.argv[4]) if len(sys.argv) > 4 else 6)
    else:
        raise SystemExit(__doc__)
