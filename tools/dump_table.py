"""Dump the one real track-table region: around ELF file offset 0x0f10a0.

`find_trk_names.py` showed exactly seven .TRK strings are referenced by
pointers, all inside 0x0f10a0..0x0f10b4, and that DA4.TRK is referenced
NOWHERE. Either the table is short by one entry (DA4 was cut from the list,
not just from the disc), or the entries are not plain vaddrs.

This dumps the surrounding words both ways -- raw hex and resolved strings --
so the table's shape, length and stride are visible instead of guessed.

Usage:
    python tools/dump_table.py [start] [end]
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import iso_edit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, '01_master', 'Rumble Racing (Europe) (En,Fr,De).bin')
ELF_PATH = 'SLES_501.20;1'
BASE = 0x00100000


def load_elf(path=MASTER):
    d = iso_edit.EditableDisc(path)
    ent = d.find(ELF_PATH)
    return d.read_file(ent)


def resolve(elf, v):
    off = v - BASE
    if not (0 <= off < len(elf)) or off < 0x0e0000:
        return None
    end = elf.find(b'\x00', off)
    if end < 0 or end - off > 40:
        return None
    raw = elf[off:end]
    if len(raw) < 3 or any(c < 32 or c > 126 for c in raw):
        return None
    return raw.decode('latin-1')


def main(lo=0x0f0f00, hi=0x0f1120):
    elf = load_elf()
    print('ELF %d b   window 0x%06x..0x%06x' % (len(elf), lo, hi))
    print('%-8s %-10s %-12s %s' % ('file', 'word', 'vaddr', 'resolved'))
    for off in range(lo, hi, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        s = resolve(elf, v)
        mark = '  <== STRING' if s else ''
        print('0x%06x 0x%08x 0x%08x  %-22s%s'
              % (off, v, v, repr(s) if s else '', mark))

    print('\n== all pointers into the 0x1ec650..0x1ec710 string blob ==')
    target_lo, target_hi = 0x1ec640, 0x1ec720
    found = []
    for off in range(0, len(elf) - 3, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        if target_lo <= v < target_hi:
            found.append((off, v, resolve(elf, v)))
    for off, v, s in found:
        print('  0x%06x -> 0x%08x  %r' % (off, v, s))
    print('  total: %d' % len(found))

    print('\n== context: 24 words before and after the pointer run ==')
    for off in range(0x0f1090, 0x0f10e0, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        print('  0x%06x  0x%08x  %r' % (off, v, resolve(elf, v)))


if __name__ == '__main__':
    lo = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x0f0f00
    hi = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x0f1120
    main(lo, hi)
