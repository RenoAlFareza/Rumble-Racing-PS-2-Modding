"""Resolve the ELF track table at vaddr 0x001F0500 using the REAL mapping.

Why this tool exists: an earlier pass assumed `file = vaddr - 0x100000`. The
program header says PT_LOAD has p_offset 0x100 and p_vaddr 0x00100000, so the
correct relation is

    file = 0x100 + (vaddr - 0x00100000)

Being wrong by 0x100 silently shifted every resolved string by one table entry,
which made a correct track table look like a run of German button labels. This
tool therefore states the mapping it uses, prints it, and checks it against
three independently known strings before trusting anything.

What the table is
-----------------
At vaddr 0x001F0500 there are 24 consecutive pointers, laid out as eight
records of three: [group id, track 1, track 2].

    DA DA1.TRK DA2.TRK
    MA MA1.TRK MA2.TRK
    ...
    JT JT1.TRK JT2.TRK
    DA DA3.TRK DA4.TRK     <- eighth record, group reused

The last record reuses the "DA" group id and names DA3/DA4, which is exactly
what the original session notes claimed. So DA4.TRK *is* in the engine's track
table, and the disc is simply missing the file.

Usage:
    python tools/read_track_table.py
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import inspect_da4 as m

BASE = 0x00100000
SEG_OFF = 0x100                 # p_offset of the loadable segment
TABLE_VADDR = 0x001F0500
TABLE_ENTRIES = 24


def f2v(foff):
    return BASE + (foff - SEG_OFF)


def v2f(vaddr):
    return SEG_OFF + (vaddr - BASE)


def cstr(elf, vaddr, maxlen=64):
    f = v2f(vaddr)
    if not (0 <= f < len(elf)):
        return None
    end = elf.find(b'\x00', f)
    if end < 0 or end - f > maxlen:
        return None
    raw = elf[f:end]
    if not raw or any(c < 32 or c > 126 for c in raw):
        return None
    return raw.decode('latin-1')


def main():
    elf = m.elf_from(m.MASTER)
    print('mapping: file = 0x%x + (vaddr - 0x%08x)' % (SEG_OFF, BASE))

    print('\n== mapping self-check against known strings ==')
    checks = [(0x0EC650, 'DA1.TRK'), (0x0EC6F0, 'DA3.TRK'),
              (0x0EC6F8, 'DA4.TRK'), (0x0EC6C8, 'SE1.TRK')]
    ok = True
    for foff, want in checks:
        got = cstr(elf, f2v(foff))
        good = got == want
        ok &= good
        print('  file 0x%06x -> vaddr 0x%08x -> %-10r  %s'
              % (foff, f2v(foff), got, 'OK' if good else 'MISMATCH'))
    print('  mapping validated: %s' % ok)
    if not ok:
        raise SystemExit('mapping is wrong; refusing to interpret the table')

    print('\n== table at vaddr 0x%08x (file 0x%06x) =='
          % (TABLE_VADDR, v2f(TABLE_VADDR)))
    f0 = v2f(TABLE_VADDR)
    recs = []
    for r in range(TABLE_ENTRIES // 3):
        vals = struct.unpack_from('<3I', elf, f0 + r * 12)
        strs = [cstr(elf, v) for v in vals]
        recs.append(strs)
        print('  rec %d @file 0x%06x  %-4s %-10s %-10s'
              % (r, f0 + r * 12,
                 repr(strs[0]), repr(strs[1]), repr(strs[2])))

    print('\n== verdict ==')
    trks = [s for rec in recs for s in rec[1:] if s and s.endswith('.TRK')]
    print('  .TRK names in table: %d' % len(trks))
    print('  includes DA4.TRK:    %s' % ('DA4.TRK' in trks))
    print('  record 7 (last):     %s' % (recs[7],))
    dup = [s for s in trks if trks.count(s) > 1]
    print('  duplicates:          %s' % (sorted(set(dup)) or 'none'))

    print('\n== every word referencing 0x001F0500 (who uses the table) ==')
    hits = []
    for off in range(0, len(elf) - 3, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        if 0x001F0500 <= v <= 0x001F0568:
            hits.append((off, v))
    print('  %d references' % len(hits))
    for off, v in hits[:20]:
        print('    file 0x%06x (vaddr 0x%08x) -> 0x%08x %r'
              % (off, f2v(off), v, cstr(elf, v)))

    print('\n== words that are pointers to any .TRK string (sanity) ==')
    tgt = {f2v(o): s for o, s in [(0x0EC650, 'DA1.TRK'), (0x0EC658, 'DA2.TRK'),
                                  (0x0EC6C8, 'SE1.TRK'), (0x0EC6F0, 'DA3.TRK'),
                                  (0x0EC6F8, 'DA4.TRK')]}
    for off in range(0, len(elf) - 3, 4):
        v = struct.unpack_from('<I', elf, off)[0]
        if v in tgt:
            print('  file 0x%06x -> %-10s' % (off, tgt[v]))


if __name__ == '__main__':
    main()
