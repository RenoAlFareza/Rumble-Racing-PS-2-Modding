"""Build a bootable disc image with a modified track .TRK.

The modded .TRK must be byte-for-byte the same length as the retail one, so this
is a pure in-place overwrite of that file's bytes: no extent patching, no
volume-space change, no ISO rebuild.

    python tools/build_disc.py <mod.trk> <out.bin> [DATA/LOCSE/SE1.TRK]
"""
import sys, os, shutil, hashlib, json
sys.path.insert(0, 'tools')
from iso_edit import EditableDisc, USIZE

MASTER = '01_master/Rumble Racing (Europe) (En,Fr,De).bin'
TRK_PATH = 'DATA/LOCSE/SE1.TRK'


def sha1(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def build(mod_trk, out_bin, master=MASTER, trk_path=TRK_PATH):
    new = open(mod_trk, 'rb').read()
    d = EditableDisc(master)
    ent = d.find(trk_path)
    if not ent:
        raise SystemExit(f'{trk_path} not found on master')

    orig = d.read_file(ent)
    print(f'{trk_path}: lba {ent["lba"]}  retail {len(orig):,} b  mod {len(new):,} b')
    if len(new) != len(orig):
        raise SystemExit(f'size changed ({len(orig)} -> {len(new)}); '
                         'use iso_edit.relocate instead of an in-place write')
    if new == orig:
        raise SystemExit('mod is byte-identical to retail - nothing to write')

    print(f'copying master -> {out_bin}')
    shutil.copyfile(master, out_bin)

    print(f'writing {len(new):,} b at lba {ent["lba"]}')
    d2 = EditableDisc(out_bin)
    d2.write_user(ent['lba'], new)

    # verify by reading the file back out of the finished image
    d3 = EditableDisc(out_bin)
    back = d3.read_file(d3.find(trk_path))
    ok = back == new
    print(f'read-back: {len(back):,} b  match={ok}')

    # sanity: the rest of the filesystem still parses
    from iso9660 import Disc, pvd, walk
    disc = Disc(out_bin)
    root_lba, root_size = pvd(disc)
    files = [f for f in walk(disc, root_lba, root_size) if not f['dir']]
    trk = [f for f in files if f['path'].endswith(os.path.basename(trk_path))]
    print(f'iso walk: {len(files)} files; {os.path.basename(trk_path)} at lba '
          f'{trk[0]["lba"] if trk else "MISSING"}  size {trk[0]["size"] if trk else 0:,}')
    print(f'master sha1 {sha1(master)}')
    print(f'output sha1 {sha1(out_bin)}  ({os.path.getsize(out_bin):,} b)')
    return ok


def _walk(disc, lba=None, prefix=''):
    """Minimal recursive directory walk yielding (path, dirs, files)."""
    root = disc.find('/') if lba is None else None
    yield from _walk_dir(disc, 22, '')


def _walk_dir(disc, lba, prefix):
    dirs, files = [], []
    for name, is_dir, elba, size in _entries(disc, lba):
        if name in ('.', '..'):
            continue
        p = prefix + '/' + name
        if is_dir:
            dirs.append(p)
            yield from _walk_dir(disc, elba, p)
        else:
            files.append(p)
    yield prefix or '/', dirs, files


def _entries(disc, lba):
    raw = disc.user(lba, 1)
    out = []
    off = 0
    while off < len(raw):
        ln = raw[off]
        if ln == 0:
            break
        rec = raw[off:off + ln]
        elba = int.from_bytes(rec[2:6], 'little')
        size = int.from_bytes(rec[10:14], 'little')
        flags = rec[25]
        nlen = rec[32]
        name = rec[33:33 + nlen].decode('latin-1').split(';')[0]
        out.append((name, bool(flags & 2), elba, size))
        off += ln
        if len(out) > 200:
            break
    return out


if __name__ == '__main__':
    mod = sys.argv[1] if len(sys.argv) > 1 else '02_derived/SE1_obstacles.TRK'
    out = sys.argv[2] if len(sys.argv) > 2 else '02_derived/RR_se1.bin'
    trk = sys.argv[3] if len(sys.argv) > 3 else TRK_PATH
    if not build(mod, out, trk_path=trk):
        raise SystemExit('VERIFY FAILED')
    print('OK')
