"""Dense timeline capture: identical key script, one frame per second.

Produces a hash/brightness timeline so the exact moment two runs diverge is
visible, plus saved frames to inspect. Same timing for both images => the
difference between runs is the disc content, not input jitter.

Usage: python dense.py <image> <tag> <keep_seconds> <key_script>
  key_script = comma list: "enter@8,k@26" -> press key at t=8s, t=26s
"""
import os
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('KEYMODE', 'vk')

import nav  # noqa: E402
import step  # noqa: E402
from keys import _send, VK, focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)


def brightness(bgra):
    """Cheap mean luma on a sparse sample (every 997th pixel)."""
    total = 0
    n = 0
    for i in range(0, len(bgra) - 4, 4 * 997):
        total += bgra[i] + bgra[i + 1] + bgra[i + 2]
        n += 3
    return total / max(n, 1)


def main():
    image, tag = sys.argv[1], sys.argv[2]
    duration = float(sys.argv[3])
    events = []
    if len(sys.argv) > 4 and sys.argv[4]:
        for item in sys.argv[4].split(','):
            key, _, at = item.partition('@')
            events.append((float(at), key.strip()))
    events.sort()

    killall()
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    boot_at = time.time()
    print('boot pid=%d' % p.pid)
    # Poll for the emulator window itself. Screen brightness is useless as a
    # ready signal because a bright desktop wallpaper trips it immediately.
    ready = False
    while time.time() - boot_at < 90:
        try:
            focus()
            ready = True
            break
        except SystemExit:
            time.sleep(1.0)
    if not ready:
        raise SystemExit('emulator window never appeared')
    print('window up after %.1fs' % (time.time() - boot_at))
    # Let the disc spin up and the front-end settle before the clock starts.
    time.sleep(30)
    focus()
    t0 = time.time()
    print('timeline starts now')

    prev = 0
    while time.time() - t0 < duration:
        el = time.time() - t0
        while events and events[0][0] <= el:
            _, key = events.pop(0)
            vk, scan, ext = VK[key]
            _send(vk, scan, ext, False)
            time.sleep(0.08)
            _send(vk, scan, ext, True)
            print('  t=%5.1fs  PRESS %s' % (el, key))
        w, h, bgra = step.grab_bgra()
        d = zlib.crc32(bgra)
        path = os.path.join(SHOTS, '%s_t%03d.png' % (tag, int(el)))
        nav.save_scaled(path, 2)
        mark = '  CHANGED' if d != prev else ''
        print('  t=%5.1fs  luma=%5.1f  %s%s' % (el, brightness(bgra), d, mark))
        prev = d
        time.sleep(max(0.0, 1.0 - (time.time() - t0 - el)))


if __name__ == '__main__':
    main()
