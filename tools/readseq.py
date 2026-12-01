"""Chronological disc-read timeline: which file was being read when.

`reads.py` aggregates counts, which hides ordering. Ordering is the whole
answer to "what does the front-end load next", so this prints the sequence of
file transitions with the emulator timestamp of each.

Run a route with reads-on (verbose CDVD logging), quit, then call this with the
same image to map LBAs back to paths.
"""
import re
import sys
import os

sys.path.insert(0, 'tools')
from iso9660 import Disc, pvd, walk  # noqa: E402

LOG = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt'
RX = re.compile(r'\[\s*(\d+),(\d+)\]\s*CDRead: Reading Sector (\d+) \((\d+) Blocks')

TRK = '02_derived/trk'


def table(image):
    d = Disc(image)
    rl, rs = pvd(d)
    rows = []
    for e in walk(d, rl, rs):
        if e['dir']:
            continue
        rows.append((e['lba'], e['lba'] + (e['size'] + 2047) // 2048, e['path'], e['size']))
    rows.sort()
    return rows


def label_for(lba, rows):
    lo, hi = 0, len(rows) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        a, b, p, s = rows[mid]
        if lba < a:
            hi = mid - 1
        elif lba >= b:
            lo = mid + 1
        else:
            return p
    return '<system/other LBA %d>' % lba


def main(image):
    if not os.path.exists(LOG):
        raise SystemExit('no log')
    rows = table(image)
    seq = []
    for line in open(LOG, errors='replace'):
        m = RX.search(line)
        if not m:
            continue
        sec, frac, lba, blocks = (int(m.group(1)), int(m.group(2)),
                                  int(m.group(3)), int(m.group(4)))
        p = label_for(lba, rows)
        t = sec + frac / 10000.0
        seq.append((t, lba, blocks, p))
    print('reads parsed: %d' % len(seq))
    print('%-9s %-10s %s' % ('time', 'sector', 'file'))
    prev = None
    for t, lba, blocks, p in seq:
        if p != prev:
            print('%-9.2f %-10d %s' % (t, lba, p))
            prev = p
    print('\n--- last 5 reads ---')
    for t, lba, blocks, p in seq[-5:]:
        print('%.2f  sector %d (+%d)  %s' % (t, lba, blocks, p))


if __name__ == '__main__':
    main(sys.argv[1])
