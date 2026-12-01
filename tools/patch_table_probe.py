"""Test whether the Track-Selection list is built from the ELF name table.

Why this is the right next experiment
-------------------------------------
The fresh-boot measurement proved that adding `DA4.TRK` to the disc does *not*
add a 16th selectable track (retail 15, modded 15, identical names). So the
front-end is not enumerating the disc directory. The remaining question is
whether it walks the 16-slot name table at file `0x0F0600` at all, or keeps its
own list elsewhere.

That is testable with a single byte. The table holds the string `DA3.TRK`
(file `0x0EC6F0`). Changing its `'3'` to a `'4'` makes the table name
`DA4.TRK` twice and leaves `DA3.TRK` unreferenced, without changing any file
size, any offset, or any directory record.

    table reads it       -> the carousel changes (a duplicate entry, or an entry
                            that loads DA4's bytes in DA3's place)
    table is dead text   -> the carousel is unchanged, proving the list comes
                            from somewhere else

Either outcome is decisive, and it costs one scripted run instead of a Ghidra
session.

Usage:
    python tools/patch_table_probe.py [--out 02_derived/RR_tblprobe.bin]
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, 'tools')
import inspect_da4 as m
import iso_edit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, '01_master', 'Rumble Racing (Europe) (En,Fr,De).bin')
ELF_PATH = 'SLES_501.20;1'
DA3_STRING_FILE = 0x0EC6F0        # 'DA3.TRK' inside the name-table string blob


def build(out):
    elf = bytearray(m.elf_from(MASTER))
    off = DA3_STRING_FILE
    before = bytes(elf[off:off + 7])
    assert before == b'DA3.TRK', 'expected DA3.TRK at 0x%06x, got %r' % (off, before)
    elf[off + 2] = ord('4')             # 'DA3.TRK' -> 'DA4.TRK'
    after = bytes(elf[off:off + 7])
    print('name table string patched: %r -> %r' % (before, after))
    print('  (file offset 0x%06x; every other byte in the ELF unchanged)' % off)

    shutil.copyfile(MASTER, out)
    iso_edit.relocate(out, ELF_PATH, new_data=bytes(elf))
    print('wrote %s (%d b)' % (out, os.path.getsize(out)))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, '02_derived',
                                                  'RR_tblprobe.bin'))
    a = ap.parse_args()
    build(a.out)
