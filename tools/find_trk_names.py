"""Find where track-name strings really live inside the ELF.

The goal notes locate a "track name table" at ELF file offset 0x0f0600. That
is false, and the mistake matters: the table at 0x0f0600 is a list of pointers
into a concatenated blob of *controller-binding labels* in German
("Lenken", "Bremsen", "Beschleunigen", "Handbremse/Hupe"). Reading it as a
track list invents DA1/DA2/DA3/DA4 entries that are not there.

So this tool answers the question honestly: for every NNN.TRK string anywhere
in the ELF, where is it, what points at it, and does DA4.TRK exist at all?

Usage:
    python tools/find_trk_names.py
"""
import os
import re
import struct
import sys

sys.path.insert(0, 'tools')
import iso_edit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, '01_master', 'Rumble Racing (Europe) (En,Fr,De).bin')
ELF_PATH = 'SLES_501.20;1'
ELF_VADDR_BASE = 0x00100000


def load_elf():
    d = iso_edit.EditableDisc(MASTER)
    ent = d.find(ELF_PATH)
    if not ent:
        raise SystemExit('%s not found' % ELF_PATH)
    return d.read_file(ent)


def main():
    elf = load_elf()
    print('ELF %d b' % len(elf))

    pat = re.compile(rb'[A-Z0-9]{2,4}\d?\.TRK')
    hits = []
    for m in pat.finditer(elf):
        s = m.group().decode('latin-1')
        hits.append((m.start(), s))

    print('\n== every *.TRK string in the ELF: %d ==' % len(hits))
    for off, s in hits:
        print('  file 0x%06x  vaddr 0x%06x  %-10s  ctx %r'
              % (off, off + ELF_VADDR_BASE, s, elf[max(0, off - 12):off + 16]))

    print('\n== all strings in the 0x0ec500..0x0ec800 window ==')
    lo, hi = 0x0ec500, 0x0ec800
    i = lo
    while i < hi:
        if 32 <= elf[i] < 127:
            j = i
            while j < hi and 32 <= elf[j] < 127:
                j += 1
            if j - i >= 3:
                print('  0x%06x  %r' % (i, elf[i:j].decode('latin-1')))
            i = j
        else:
            i += 1

    # Who points at each .TRK string? Scan every 4-byte word for the vaddr.
    print('\n== pointer references to each .TRK string ==')
    words = {}
    for off in range(0, len(elf) - 3, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        words.setdefault(v, []).append(off)
    for off, s in hits:
        v = off + ELF_VADDR_BASE
        refs = words.get(v, [])
        print('  %-10s vaddr 0x%06x  referenced at %s'
              % (s, v, ', '.join('0x%06x' % r for r in refs[:8]) or 'NOWHERE'))

    print('\n== DA4 anywhere in the ELF ==')
    for m in re.finditer(rb'DA4', elf):
        print('  file 0x%06x  ctx %r' % (m.start(), elf[m.start() - 16:m.start() + 24]))
    if not re.search(rb'DA4', elf):
        print('  no "DA4" byte sequence at all')

    print('\n== "DA" bare strings and table-shaped runs ==')
    for m in re.finditer(rb'DA\x00', elf):
        off = m.start()
        nxt = elf[off + 3:off + 19]
        if re.match(rb'[A-Z0-9]{2,4}\d?\x00', nxt):
            print('  file 0x%06x  vaddr 0x%06x  -> %r'
                  % (off, off + ELF_VADDR_BASE, nxt.split(b'\x00')[0]))


if __name__ == '__main__':
    main()
