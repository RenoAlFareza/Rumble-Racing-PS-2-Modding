"""Add the missing `DA4.TRK` (and its loading screen) to the disc.

The ELF carries a table of track-name strings at file offset 0x0f0600; the
eighth group names "DA", "DA3.TRK", "DA4.TRK", but /DATA/LOCDA on the disc
holds only DA1, DA2, DA3. So DA4 is a sixteenth track the engine still knows
the name of and that was cut before release.

This tool does the cheapest possible thing: copy DA3's bytes into a new
`DA4.TRK` and `DA4.LSC`, append ISO9660 directory records for them, and leave
everything else untouched. If the engine will load a sixteenth track at all,
this proves it, and it needs no format work whatsoever.

The LOCDA directory is 2048 bytes and only 542 are used, so the new records fit
without moving or rewriting any existing entry. ISO9660 wants records sorted by
name but the shipped directory is already unsorted (DA1, DA2, DA3, DA.AV,
DA1.LSC, ...), so appending at the end is consistent with what the game ships
and expects.

Usage:
    python tools/add_da4.py [--src DA3|DA1|DA2] [--out 02_derived/RR_da4.bin]
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, 'tools')
import iso_edit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, '01_master', 'Rumble Racing (Europe) (En,Fr,De).bin')
LOCDA = 'DATA/LOCDA'


def mk_record(name, lba, size, date7, flags=0):
    """Build one ISO9660 directory record (LE+BE duplicated fields)."""
    n = len(name)
    rl = 33 + n
    rl += rl & 1                       # records are padded to even length
    rec = bytearray(rl)
    rec[0] = rl
    rec[1] = 0
    struct.pack_into('<I', rec, 2, lba)
    struct.pack_into('>I', rec, 6, lba)
    struct.pack_into('<I', rec, 10, size)
    struct.pack_into('>I', rec, 14, size)
    rec[18:25] = date7
    rec[25] = flags
    rec[26] = 0
    rec[27] = 0
    struct.pack_into('<H', rec, 28, 1)
    struct.pack_into('>H', rec, 30, 1)
    rec[32] = n
    rec[33:33 + n] = name.encode('latin-1')
    return bytes(rec)


def add_file(d, dir_path, name, data, date7, flags=0):
    """Write `data` to fresh sectors and append a directory record for it."""
    dir_ent = d.find(dir_path)
    if not dir_ent:
        raise SystemExit('%s not found' % dir_path)
    ents, _ = d._dir_entries(dir_ent['lba'], dir_ent['size'])
    used = 0
    for e in ents:
        used = max(used, e['rec_off'] + e['rec_len'])
    rec = mk_record(name, 0, len(data), date7, flags)
    if used + len(rec) > dir_ent['size']:
        raise SystemExit('no room in %s: used %d, need %d more (cap %d)'
                         % (dir_path, used, len(rec), dir_ent['size']))

    need = (len(data) + iso_edit.USIZE - 1) // iso_edit.USIZE
    new_lba = d.append_sectors(need)
    d.write_file(new_lba, data)

    rec = mk_record(name, new_lba, len(data), date7, flags)
    sec = dir_ent['lba'] + used // iso_edit.USIZE
    within = used % iso_edit.USIZE
    with open(d.path, 'r+b') as f:
        f.seek(sec * iso_edit.SECTOR + iso_edit.UDATA + within)
        f.write(rec)
    print('  + %-14s lba %-7d %10d b  (record at off %d, %d b)'
          % (name, new_lba, len(data), used, len(rec)))
    return new_lba


def main(src='DA3', out=None):
    out = out or os.path.join(ROOT, '02_derived', 'RR_da4.bin')
    import shutil
    shutil.copyfile(MASTER, out)

    d = iso_edit.EditableDisc(out)
    print('source track: %s' % src)
    trk_ent = d.find('%s/%s.TRK;1' % (LOCDA, src))
    lsc_ent = d.find('%s/%s.LSC;1' % (LOCDA, src))
    trk = d.read_file(trk_ent)
    lsc = d.read_file(lsc_ent) if lsc_ent else None
    print('  %s.TRK %d b, %s.LSC %s'
          % (src, len(trk), src, '%d b' % len(lsc) if lsc else 'missing'))

    # Copy the recording date from the source record so the new entries look
    # like siblings of the tracked they mirror.
    _, data = d._dir_entries(d.find(LOCDA)['lba'], d.find(LOCDA)['size'])
    src_off = trk_ent['rec_off']
    date7 = bytes(data[src_off + 18:src_off + 25])

    add_file(d, LOCDA, 'DA4.TRK;1', trk, date7)
    if lsc:
        add_file(d, LOCDA, 'DA4.LSC;1', lsc, date7)

    d.patch_volume_space(d.sectors)
    print('wrote %s  (%d b, %d sectors, volume space %d)'
          % (out, d.size, d.sectors, d.sectors))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default='DA3', choices=['DA1', 'DA2', 'DA3'])
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    main(a.src, a.out)
