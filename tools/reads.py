"""Record which files the game actually reads from the disc during a run.

Enable `CdvdVerboseReads` in PCSX2.ini first; PCSX2 then logs every CDVD read.
We aggregate the logged LBAs and map them back to ISO9660 files via the walk,
so we can see which .TRK the emulator streamed for a given menu route.

Usage: python reads.py <image.bin> <tag> <seconds> ['enter@2,k@16,k@28']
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

# PCSX2 prints e.g. "CDVD Read: LBA 148148, 16 sectors" (format varies by
# version), so accept any line mentioning a sector/LBA and pull the numbers.
PAT = re.compile(r'(?:lba|sector)\D{0,12}(\d+)', re.I)


def killall():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)
    time.sleep(3)


def files_by_lba(image):
    d = Disc(image)
    root_lba, root_size = pvd(d)
    out = []
    for e in walk(d, root_lba, root_size):
        if e['dir']:
            continue
        out.append((e['path'], e['lba'], e['size']))
    return out


def main(image, tag, seconds, script=''):
    killall()
    if os.path.exists(LOG):
        os.remove(LOG)
    plan = {}
    for tok in script.split(','):
        if not tok or '@' not in tok:
            continue
        k, t = tok.split('@')
        plan.setdefault(float(t), []).append(k)
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    print('boot pid=%d' % p.pid)
    boot = time.time()
    while time.time() - boot < 90:
        try:
            focus()
            break
        except SystemExit:
            time.sleep(1.0)
    time.sleep(30)
    focus()
    t0 = time.time()
    done = set()
    while time.time() - t0 < seconds:
        el = time.time() - t0
        for t in sorted(plan):
            if t <= el and t not in done:
                done.add(t)
                for k in plan[t]:
                    step.tap(k, hold=0.09)
        time.sleep(0.2)
    step.grab_png(os.path.join(SHOTS, tag + '_final.png'))
    time.sleep(0.5)
    # PCSX2 buffers emulog writes; the file is only complete once the process
    # has exited, so terminate first and only then read it.
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'], capture_output=True)
    # Give PCSX2 time to flush and close the log file after termination.
    time.sleep(3.0)
    text = open(LOG, 'r', errors='replace').read() if os.path.exists(LOG) else ''
    hits = [int(m.group(1)) for m in PAT.finditer(text)]
    print('log bytes=%d  lba mentions=%d' % (len(text), len(hits)))
    if not hits:
        # Show what the CDVD lines actually look like, so the pattern can be fixed.
        lines = [l for l in text.splitlines() if 'cdvd' in l.lower()][:10]
        print('sample CDVD lines:')
        for l in lines:
            print('  ' + l)
    table = files_by_lba(image)
    table.sort(key=lambda r: r[1])
    counts = {}
    for lba in hits:
        for path, flba, size in table:
            end = flba + (size + 2047) // 2048
            if flba <= lba < end:
                counts[path] = counts.get(path, 0) + 1
                break
        else:
            counts['<unmapped LBA %d>' % lba] = counts.get('<unmapped LBA %d>' % lba, 0) + 1
    print('files touched:')
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print('  %6d  %s' % (v, k))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]),
         sys.argv[4] if len(sys.argv) > 4 else '')
