"""One clean, self-checking scan: every word that points into the track-name blob.

An earlier broad scan reported only 6 such pointers while the table at file
0x0F0600 visibly contains 24. Both cannot be true. Rather than pick one, this
tool prints, for every candidate word, the *exact* target string, and it
re-verifies the file<->vaddr mapping before and after. If the count disagrees
with the table's own contents, the scan itself is broken and the output says so.

Usage:
    python tools/scan_ptrs.py
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import inspect_da4 as m

BASE = 0x00100000
SEG_OFF = 0x100
BLOB_LO, BLOB_HI = 0x001EC500, 0x001EC800


def v2f(v):
    return SEG_OFF + (v - BASE)


def cstr(elf, v):
    f = v2f(v)
    if not (0 <= f < len(elf)):
        return None
    end = elf.find(b'\x00', f)
    if end < 0 or end - f > 48:
        return None
    raw = elf[f:end]
    if not raw or any(c < 32 or c > 126 for c in raw):
        return None
    return raw.decode('latin-1')


def main():
    elf = m.elf_from(m.MASTER)
    print('ELF %d b' % len(elf))

    # Mapping self-check, before and after the scan.
    for tag, v, want in (('pre', 0x001EC5F8, b'DA4.TRK'),
                         ('pre', 0x001EC550, b'DA1.TRK')):
        got = elf[v2f(v):v2f(v) + len(want)]
        print('  mapping[%s] vaddr 0x%08x -> %r (want %r) %s'
              % (tag, v, got, want, 'OK' if got == want else 'BAD'))

    hits = []
    for off in range(0, len(elf) - 3, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        if BLOB_LO <= v < BLOB_HI:
            hits.append((off, v, cstr(elf, v)))

    print('\n== words pointing into 0x%08x..0x%08x: %d =='
          % (BLOB_LO, BLOB_HI, len(hits)))
    for off, v, s in hits:
        print('  file 0x%06x  vaddr 0x%08x  -> 0x%08x  %r'
              % (off, v2f(off), v, s))

    # Cross-check against the table we already decoded.
    print('\n== cross-check against table at file 0x0F0600 ==')
    table_words = []
    for i in range(24):
        off = 0x0F0600 + i * 4
        v = struct.unpack_from('<I', elf, off)[0]
        table_words.append((off, v))
        if not (BLOB_LO <= v < BLOB_HI):
            print('  !! table word %d at 0x%06x = 0x%08x is OUTSIDE the blob'
                  % (i, off, v))
    table_set = {v for _, v in table_words}
    hit_set = {v for _, v, _ in hits}
    print('  table targets: %d, distinct %d' % (len(table_words), len(table_set)))
    print('  scan targets:  %d' % len(hits))
    print('  table targets missing from scan: %s'
          % sorted('0x%08x' % v for v in (table_set - hit_set)))
    print('  scan targets not in table: %s'
          % sorted('0x%08x' % v for v in (hit_set - table_set)))

    print('\n== post mapping self-check ==')
    got = elf[v2f(0x001EC5F8):v2f(0x001EC5F8) + 7]
    print('  vaddr 0x001EC5F8 -> %r  %s'
          % (got, 'OK' if got == b'DA4.TRK' else 'BAD'))

    # Does any word equal the table's own base address?
    print('\n== words equal to table base 0x001F0500 ==')
    n = 0
    for off in range(0, len(elf) - 3, 4):
        if struct.unpack_from('<I', elf, off)[0] == 0x001F0500:
            print('  file 0x%06x' % off)
            n += 1
    print('  %d' % n)


if __name__ == '__main__':
    main()
