"""Prove, offline, what the DA4 disc actually contains.

Three separate claims need evidence before booting anything:

  1. `/DATA/LOCDA` holds real directory records for DA4.TRK and DA4.LSC,
  2. those records point at bytes identical to DA3's,
  3. the ELF really does carry "DA4.TRK" as a name.

Note on offsets: the `.bin` is raw MODE2/2352, so a "file offset" quoted from
an ELF dump is an offset inside the ELF file, *not* inside the image. The ELF
has to be pulled out through ISO9660 first, then parsed at its own offset
(the ELF is loaded at vaddr 0x00100000, so vaddr - 0x100000 == file offset).

Usage:
    python tools/inspect_da4.py [image]
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import iso_edit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, '01_master', 'Rumble Racing (Europe) (En,Fr,De).bin')
LOCDA = 'DATA/LOCDA'
ELF_PATH = 'SLES_501.20;1'
ELF_VADDR_BASE = 0x00100000
NAME_TABLE_OFF = 0x0f0600


def iso_name(ent):
    return ent['name'].decode('latin-1') if isinstance(ent['name'], bytes) \
        else ent['name']


def elf_from(image):
    d = iso_edit.EditableDisc(image)
    ent = d.find(ELF_PATH)
    if not ent:
        raise SystemExit('%s not found in %s' % (ELF_PATH, image))
    return d.read_file(ent)


def resolve(blob, vaddr):
    off = vaddr - ELF_VADDR_BASE
    if not (0 <= off < len(blob)):
        return None
    end = blob.find(b'\x00', off)
    if end < 0 or end - off > 64:
        return None
    raw = blob[off:end]
    if not raw or any(c < 32 or c > 126 for c in raw):
        return None
    return raw.decode('latin-1')


def name_table(blob, off=NAME_TABLE_OFF, count=32):
    out = []
    for i in range(count):
        v = struct.unpack_from('<I', blob, off + i * 4)[0]
        out.append((off + i * 4, v, resolve(blob, v)))
    return out


def main(image=None):
    image = image or os.path.join(ROOT, '02_derived', 'RR_da4.bin')
    elf = elf_from(MASTER)
    print('== ELF %s from master disc (%d b) ==' % (ELF_PATH, len(elf)))
    print('   magic %s  entry 0x%08x'
          % (elf[:4], struct.unpack_from('<I', elf, 24)[0]))

    rows = name_table(elf)
    names = [s for _, _, s in rows if s]
    print('\n   pointer table at file offset 0x%06x:' % NAME_TABLE_OFF)
    for foff, v, s in rows:
        if s:
            print('     %06x  vaddr %08x  %r' % (foff, v, s))
        else:
            print('     %06x  vaddr %08x  --' % (foff, v))

    print('\n   * DA4.TRK present in ELF: %s' % ('DA4.TRK' in names))
    print('   * DA3.TRK present in ELF: %s' % ('DA3.TRK' in names))
    print('   * names found: %d' % len(names))

    print('\n== disc directory %s ==' % LOCDA)
    print('   image: %s (%d b)' % (image, os.path.getsize(image)))
    d = iso_edit.EditableDisc(image)
    root = d.find(LOCDA)
    if not root:
        raise SystemExit('LOCDA missing from image')
    ents, _data = d._dir_entries(root['lba'], root['size'])
    used = 0
    by_name = {}
    for e in ents:
        nm = iso_name(e)
        used = max(used, e['rec_off'] + e['rec_len'])
        if not nm:
            continue
        by_name[nm.upper()] = e
        print('   %-16s lba %-7d %9d b  flags %d'
              % (nm, e['lba'], e['size'], e['flags']))
    print('   directory bytes used: %d / %d (slack %d)'
          % (used, root['size'], root['size'] - used))

    blobs = {}
    for name in ('DA3.TRK;1', 'DA4.TRK;1', 'DA3.LSC;1', 'DA4.LSC;1'):
        e = by_name.get(name.upper())
        print('\n   %-12s -> %s' % (name, 'MISSING' if not e else
                                    'lba %d, %d b' % (e['lba'], e['size'])))
        if e:
            b = d.read_file(e)
            blobs[name.upper()] = b
            print('     head: %s' % b[:32].hex())
            print('     magic: %r' % b[:4])

    for a, b in (('DA3.TRK;1', 'DA4.TRK;1'), ('DA3.LSC;1', 'DA4.LSC;1')):
        x, y = blobs.get(a.upper()), blobs.get(b.upper())
        if x is not None and y is not None:
            print('\n   %s == %s: %s  (%d b vs %d b)'
                  % (a, b, x == y, len(x), len(y)))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None)
