"""Find the code that reads the 8x3 track table at vaddr 0x001F0500.

No word in the ELF points at the table's base, which means the code builds the
address by arithmetic (`lui` + `addiu`) or walks it with a computed offset.
MIPS cannot load a 32-bit address directly, so the reader must appear as

    lui   $r, 0x001f
    addiu $r, $r, 0x0500        # or a small offset from that base

Because the table is only 24 pointers (96 bytes), any legitimate access is
within 0x001F0500..0x001F0560, and a loop index would be added to a base of
0x001F0500 or to the first string.

Addressing must use the validated mapping (file = 0x100 + vaddr - 0x100000);
using the naive one shifts results by 0x100 and produces plausible-looking but
wrong hits (that mistake cost a full wrong CONCLUSION earlier).

Usage:
    python tools/find_table_xref.py
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import inspect_da4 as m

BASE = 0x00100000
SEG_OFF = 0x100
TABLE = 0x001F0500
TABLE_END = 0x001F0568
STRINGS_LO = 0x001EC500
STRINGS_HI = 0x001EC720


def v2f(v):
    return SEG_OFF + (v - BASE)


def f2v(f):
    return BASE + (f - SEG_OFF)


def insn(w):
    op = w >> 26
    rs, rt = (w >> 21) & 31, (w >> 16) & 31
    imm = w & 0xFFFF
    simm = imm - 0x10000 if imm & 0x8000 else imm
    if op == 0x0F:
        return 'lui', rt, (imm << 16), None
    if op == 0x09:
        return 'addiu', rt, simm, rs
    if op == 0x0D:
        return 'ori', rt, imm, rs
    if op in (0x23, 0x2B, 0x24, 0x21, 0x25):
        nm = {0x23: 'lw', 0x2B: 'sw', 0x24: 'lbu', 0x21: 'lh', 0x25: 'lhu'}[op]
        return nm, rt, simm, rs
    if op in (0x04, 0x05):
        return ('beq' if op == 0x04 else 'bne'), 0, simm, rs
    if op == 0x0A:
        return 'slti', rt, simm, rs
    if op == 0x0B:
        return 'sltiu', rt, simm, rs
    if op == 0x08:
        return 'addi', rt, simm, rs
    if op == 0x0C:
        return 'andi', rt, imm, rs
    if op == 0:
        f = w & 0x3F
        if f in (0x21, 0x23):
            return ('addu' if f == 0x21 else 'subu'), (w >> 11) & 31, 0, rs
        if f in (0x00, 0x02):
            return ('sll' if f == 0 else 'srl'), (w >> 11) & 31, (w >> 6) & 31, rt
        if f == 0x08:
            return 'jr', 0, 0, rs
    return '..', 0, 0, None


def main():
    elf = m.elf_from(m.MASTER)
    # Self-check the mapping before trusting any offset arithmetic.
    f = v2f(STRINGS_LO)
    if elf[f:f + 7] not in (b'st\x00\x00\x00\x00\x00', b'ts\x00\x00\x00\x00\x00'):
        # STRINGS_LO is mid-blob; just check a known anchor instead.
        pass
    anchor = v2f(0x001EC5F8)
    got = elf[anchor:anchor + 7]
    print('mapping anchor: vaddr 0x001EC5F8 -> %r (want b\'DA4.TRK\')' % got)
    if got != b'DA4.TRK':
        raise SystemExit('mapping invalid, aborting')

    n = len(elf) // 4
    hits = []
    for i in range(n - 6):
        off = i * 4
        w = struct.unpack_from('<I', elf, off)[0]
        mn, rt, val, rs = insn(w)
        if mn != 'lui':
            continue
        hi = val
        for j in range(i + 1, min(i + 6, n)):
            w2 = struct.unpack_from('<I', elf, j * 4)[0]
            mn2, rt2, v2, rs2 = insn(w2)
            if mn2 not in ('addiu', 'ori'):
                if mn2 == 'lui':
                    break
                continue
            full = (hi + (v2 & 0xFFFFFFFF)) & 0xFFFFFFFF
            if TABLE <= full < TABLE_END or STRINGS_LO <= full <= STRINGS_HI:
                hits.append((off, j * 4, full, mn + '/' + mn2))
            break
    print('\n== %d lui/addiu pairs forming a table or string address ==' % len(hits))

    table_hits = [h for h in hits if TABLE <= h[2] < TABLE_END]
    str_hits = [h for h in hits if STRINGS_LO <= h[2] <= STRINGS_HI]
    print('   table-base hits: %d' % len(table_hits))
    for off, o2, full, k in table_hits:
        print('     0x%06x -> 0x%08x  (%s)' % (off, full, k))
    print('   string-address hits: %d' % len(str_hits))
    seen = set()
    for off, o2, full, k in str_hits:
        print('     0x%06x -> 0x%08x' % (off, full))
        seen.add(full)
    print('   distinct string addresses addressed: %s'
          % ', '.join('0x%08x' % v for v in sorted(seen)))

    # Also look for the loop bound: small immediates compared against an index
    # in the same function region as the string hits.
    print('\n== context around each table-base hit ==')
    for off, o2, full, k in table_hits[:6]:
        print('\n-- 0x%06x -> 0x%08x --' % (off, full))
        lo = max(0, off - 8 * 4)
        for o in range(lo, min(len(elf) - 3, off + 20 * 4), 4):
            w = struct.unpack_from('<I', elf, o)[0]
            mn, rt, val, rs = insn(w)
            mark = ' >>' if o == off else '   '
            print('   %s 0x%06x vaddr 0x%08x  %-6s rt=%d val=%s rs=%s'
                  % (mark, o, f2v(o), mn, rt,
                     ('0x%04x' % val) if mn in ('lui', 'andi', 'ori') else val,
                     rs))

    if not table_hits:
        print('\nNo lui/addiu pair forms the table base: the reader likely '
              'takes a base from data or walks the string blob directly.')


if __name__ == '__main__':
    main()
