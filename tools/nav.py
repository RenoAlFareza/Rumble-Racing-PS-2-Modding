"""Wait-then-press navigation with downscaled captures.

The front-end load takes ~15 s after language selection, so fixed-delay key
presses land while the loader is still busy and get swallowed. This helper
waits for a real settle (identical frames for `stable` samples) before pressing,
and writes half-size PNGs so inspecting many frames stays cheap.

Usage: python nav.py <image> <tag> <step> [<step> ...]
  step = wait:SECONDS | press:KEY | hold:KEY:SECONDS | shot:NAME
"""
import os
import struct
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('KEYMODE', 'vk')

import step  # noqa: E402
from keys import _send, VK, focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def save_scaled(path, scale=2):
    """Capture and write a 1/scale PNG (pure zlib, no third-party modules)."""
    w, h, bgra = step.grab_bgra()
    ow, oh = w // scale, h // scale
    rows = bytearray()
    for y in range(oh):
        rows.append(0)
        src = (y * scale) * w * 4
        line = bytearray(ow * 3)
        for x in range(ow):
            o = src + (x * scale) * 4
            line[x * 3] = bgra[o + 2]
            line[x * 3 + 1] = bgra[o + 1]
            line[x * 3 + 2] = bgra[o]
        rows += line

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', ow, oh, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(rows), 6))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)
    return ow, oh, os.path.getsize(path)


def tap(key, hold=0.08, settle=0.6):
    vk, scan, ext = VK[key]
    _send(vk, scan, ext, False)
    time.sleep(hold)
    _send(vk, scan, ext, True)
    time.sleep(settle)


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)


def boot(image, wait=42):
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    print('boot pid=%d wait=%ds' % (p.pid, wait))
    time.sleep(wait)
    focus()
    return p


def settle(tag, max_wait=40, stable=3, gap=1.0):
    """Block until `stable` consecutive identical frames, or timeout."""
    prev = None
    same = 0
    t0 = time.time()
    while time.time() - t0 < max_wait:
        w, h, bgra = step.grab_bgra()
        d = zlib.crc32(bgra)
        same = same + 1 if d == prev else 0
        prev = d
        if same >= stable - 1:
            print('  settled after %.1fs' % (time.time() - t0))
            return True
        time.sleep(gap)
    print('  NOT settled after %ds (menu animation?)' % max_wait)
    return False


def main():
    image, tag = sys.argv[1], sys.argv[2]
    steps = sys.argv[3:]
    killall()
    boot(image)
    n = 0
    for s in steps:
        kind, _, rest = s.partition(':')
        if kind == 'wait':
            time.sleep(float(rest))
        elif kind == 'press':
            print('press %s' % rest)
            tap(rest)
        elif kind == 'hold':
            key, secs = rest.split(':')
            vk, scan, ext = VK[key]
            _send(vk, scan, ext, False)
            time.sleep(float(secs))
            _send(vk, scan, ext, True)
            print('held %s for %ss' % (key, secs))
        elif kind == 'shot':
            p = os.path.join(SHOTS, '%s_%s.png' % (tag, rest))
            ow, oh, size = save_scaled(p)
            print('  shot %s (%dx%d, %d b)' % (rest, ow, oh, size))
            n += 1
        elif kind == 'settle':
            settle(tag)
        else:
            raise SystemExit('bad step %r' % s)


if __name__ == '__main__':
    main()
