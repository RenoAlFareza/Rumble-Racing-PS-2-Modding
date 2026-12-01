"""Live disc-read probe: watch which file the game is loading, in real time.

Verbose CDVD logging makes PCSX2 print every sector read. Mapping those LBAs
back to ISO9660 paths gives a reliable progress signal that no amount of screen
guessing can match:

  * the front-end menu is reached exactly when /DATA/FEND/FE2.TRK is read
  * a race is loading exactly when /DATA/LOC**/XX1.TRK is read

So instead of fixed sleeps, this waits for the real event and then acts.

    python probe.py <image> <tag> [--until PATH_SUBSTRING] [--keys 'k@+2,down@+3']

--keys offsets are seconds after the trigger fires (not after boot).
"""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, 'tools')
os.environ.setdefault('KEYMODE', 'vk')

from iso9660 import Disc, pvd, walk  # noqa: E402
import step  # noqa: E402
from keys import focus  # noqa: E402

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
LOG = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'
RX = re.compile(r'CDRead: Reading Sector (\d+) \((\d+) Blocks')


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)
    time.sleep(3)


def file_table(image):
    d = Disc(image)
    rl, rs = pvd(d)
    rows = []
    for e in walk(d, rl, rs):
        if e['dir']:
            continue
        rows.append((e['lba'], e['lba'] + (e['size'] + 2047) // 2048, e['path']))
    rows.sort()
    return rows


def label(lba, rows):
    lo, hi = 0, len(rows) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        a, b, p = rows[mid]
        if lba < a:
            hi = mid - 1
        elif lba >= b:
            lo = mid + 1
        else:
            return p
    return None


def reads_so_far(offset):
    """Return (new_offset, [(sector, file_or_None), ...]) for lines since offset."""
    if not os.path.exists(LOG):
        return offset, []
    with open(LOG, 'rb') as f:
        f.seek(offset)
        chunk = f.read()
    out = []
    for m in RX.finditer(chunk.decode('latin-1', 'replace')):
        out.append((int(m.group(1)), int(m.group(2))))
    return offset + len(chunk), out


def main(image, tag, until=None, keys=''):
    rows = file_table(image)
    killall()
    if os.path.exists(LOG):
        os.remove(LOG)
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    print('boot pid=%d' % p.pid)
    t0 = time.time()
    while time.time() - t0 < 90:
        try:
            focus()
            break
        except SystemExit:
            time.sleep(0.5)

    plan = []
    for tok in keys.split(','):
        if '@+' not in tok:
            continue
        k, t = tok.split('@+')
        plan.append((float(t), k))
    plan.sort()

    off = 0
    prev = None
    trigger_at = None
    done = []
    shots = 0
    while time.time() - t0 < 300:
        off, new = reads_so_far(off)
        for sec, blocks in new:
            path = label(sec, rows)
            if path is None or path == prev:
                continue
            prev = path
            print('  %6.1fs  %s' % (time.time() - t0, path))
            if until and until in path and trigger_at is None:
                trigger_at = time.time()
                print('  >>> TRIGGER %s' % path)
        if trigger_at is not None:
            el = time.time() - trigger_at
            for t, k in plan:
                if el >= t and (t, k) not in done:
                    done.append((t, k))
                    print('  press %s (+%.1fs)' % (k, el))
                    step.tap(k, hold=0.09)
                    time.sleep(0.35)
                    step.grab_png(os.path.join(SHOTS, '%s_%02d_%s.png' % (tag, shots, k)))
                    shots += 1
            if plan and len(done) == len(plan) and el > plan[-1][0] + 6:
                break
        else:
            if int(time.time() - t0) % 15 == 0:
                step.grab_png(os.path.join(SHOTS, '%s_poll.png' % tag))
        time.sleep(0.4)
    step.grab_png(os.path.join(SHOTS, '%s_end.png' % tag))
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)


if __name__ == '__main__':
    args = sys.argv[1:]
    image, tag = args[0], args[1]
    until = None
    keys = ''
    i = 2
    while i < len(args):
        if args[i] == '--until':
            until = args[i + 1]
            i += 2
        elif args[i] == '--keys':
            keys = args[i + 1]
            i += 2
        else:
            i += 1
    main(image, tag, until, keys)
