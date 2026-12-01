"""Find the code that reads the track-name blob at vaddr 0x001EC64C.

The blob is addressed by *computed* offset, not by a pointer table (scanning
every word for a pointer to it finds nothing, and scanning for a pointer to the
small table at 0x1F10A0 finds nothing either). MIPS has no 32-bit absolute
load: an address like 0x001EC64C is always built as

    lui   $r, 0x001e
    addiu $r, $r, 0xc64c

so the way to find the reader is to decode those pairs and keep the ones whose
sum lands in the track-name region. Anything in that region is either the
`lui`/`addiu` that forms the base, or a base plus a small immediate.

This prints the candidates with their surrounding instructions and, for each,
the nearest following constant that could be a loop count (the number of
track groups).

Usage:
    python tools/find_track_reader.py [lo] [hi]
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import inspect_da4 as m

BASE = 0x00100000
NAME_LO, NAME_HI = 0x001EC600, 0x001EC720
TRACK_TABLE = 0x001F10A0          # the 6-pointer table BL1/.../DA3
WANT_LO, WANT_HI = 0x001EC000, 0x001F3000


def decode(elf, off):
    """Return (mnemonic, detail, target) for the instructions we care about."""
    w = struct.unpack_from('<I', elf, off)[0]
    op = w >> 26
    rs = (w >> 21) & 31
    rt = (w >> 16) & 31
    imm = w & 0xFFFF
    simm = imm - 0x10000 if imm & 0x8000 else imm
    if op == 0x0F:                       # lui
        return 'lui', '$%d, 0x%04x' % (rt, imm), (imm << 16)
    if op == 0x09:                       # addiu
        return 'addiu', '$%d, $%d, %d' % (rt, rs, simm), simm
    if op == 0x0D:                       # ori
        return 'ori', '$%d, $%d, 0x%04x' % (rt, rs, imm), imm
    if op == 0x08:                       # addi
        return 'addi', '$%d, $%d, %d' % (rt, rs, simm), simm
    if op == 0x23:                       # lw
        return 'lw', '$%d, %d($%d)' % (rt, simm, rs), simm
    if op == 0x2B:                       # sw
        return 'sw', '$%d, %d($%d)' % (rt, simm, rs), simm
    if op == 0x24:                       # lbu
        return 'lbu', '$%d, %d($%d)' % (rt, simm, rs), simm
    if op == 0x25:                       # lhu
        return 'lhu', '$%d, %d($%d)' % (rt, simm, rs), simm
    if op == 0x0C:                       # andi
        return 'andi', '$%d, $%d, 0x%04x' % (rt, rs, imm), imm
    if op == 0x0A:                       # slti
        return 'slti', '$%d, $%d, %d' % (rt, rs, simm), simm
    if op == 0x0B:                       # sltiu
        return 'sltiu', '$%d, $%d, %d' % (rt, rs, simm), simm
    if op == 0x04:                       # beq
        return 'beq', '$%d, $%d, %d' % (rs, rt, simm), simm
    if op == 0x05:                       # bne
        return 'bne', '$%d, $%d, %d' % (rs, rt, simm), simm
    if op == 0x00 and rt == 0:
        funct = w & 0x3F
        sh = (w >> 6) & 31
        names = {0x00: 'sll', 0x02: 'srl', 0x08: 'jr', 0x21: 'addu',
                 0x23: 'subu', 0x2B: 'sltu', 0x2A: 'slt', 0x18: 'mult',
                 0x12: 'mflo', 0x10: 'mfhi'}
        if funct in (0x21, 0x23, 0x2A, 0x2B):
            rd = (w >> 11) & 31
            return names[funct], '$%d, $%d, $%d' % (rd, rs, (w >> 16) & 31), None
        if funct == 0x00:
            rd = (w >> 11) & 31
            return 'sll', '$%d, $%d, %d' % (rd, (w >> 16) & 31, sh), None
        if funct == 0x02:
            rd = (w >> 11) & 31
            return 'srl', '$%d, $%d, %d' % (rd, (w >> 16) & 31, sh), None
        if funct == 0x08:
            return 'jr', '$%d' % rs, None
    return 'other', '0x%08x' % w, None


def scan(elf):
    """All lui/addiu pairs whose combined value lands in the wanted window."""
    hits = []
    n = len(elf) // 4
    for i in range(n - 3):
        off = i * 4
        mn, txt, val = decode(elf, off)
        if mn != 'lui' or val is None:
            continue
        hi = val
        # addiu/ori that completes it, within 8 instructions
        for j in range(i + 1, min(i + 9, n)):
            o2 = j * 4
            mn2, txt2, v2 = decode(elf, o2)
            if mn2 in ('addiu', 'ori') and v2 is not None:
                full = (hi + (v2 if v2 >= 0 else v2 & 0xFFFFFFFF)) & 0xFFFFFFFF
                if not (WANT_LO <= full <= WANT_HI):
                    # also try unsigned wrap for addiu of a negative imm
                    continue
                hits.append((off, o2, full, txt, txt2))
                break
            if mn2 == 'lui':
                break
    return hits


def show(elf, off, back=6, fwd=14):
    lo = max(0, off - back * 4)
    for o in range(lo, min(len(elf) - 3, off + fwd * 4), 4):
        mn, txt, _v = decode(elf, o)
        mark = ' >>' if o == off else '   '
        print('  %s 0x%06x (vaddr 0x%06x)  %-6s %s'
              % (mark, o, o + BASE, mn, txt))


def main():
    elf = m.elf_from(m.MASTER)
    print('ELF %d b, .text assumed at vaddr 0x%06x' % (len(elf), BASE))

    hits = scan(elf)
    print('\n== %d lui/addiu pairs resolving into 0x%06x..0x%06x =='
          % (len(hits), WANT_LO, WANT_HI))
    for off, o2, full, t1, t2 in hits:
        kind = 'NAME-BLOB' if NAME_LO <= full <= NAME_HI else (
            'track-table' if abs(full - TRACK_TABLE) < 0x40 else '')
        print('  0x%06x/%06x -> vaddr 0x%08x  %s | %s  %s'
              % (off, o2, full, t1, t2, kind))

    print('\n== context for each NAME-BLOB hit ==')
    for off, o2, full, t1, t2 in hits:
        if NAME_LO <= full <= NAME_HI:
            print('\n-- hit at 0x%06x forming 0x%08x --' % (off, full))
            show(elf, off)

    print('\n== context for each track-table hit ==')
    for off, o2, full, t1, t2 in hits:
        if abs(full - TRACK_TABLE) < 0x40:
            print('\n-- hit at 0x%06x forming 0x%08x --' % (off, full))
            show(elf, off)


if __name__ == '__main__':
    main()
