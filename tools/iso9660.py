"""Read a PS2 CD MODE2/2352 BIN as an ISO9660 filesystem without converting."""
import struct, sys

SECTOR = 2352
UDATA  = 24          # 12 sync + 4 header + 8 subheader
USIZE  = 2048

class Disc:
    def __init__(self, path):
        self.f = open(path, 'rb')
        self.f.seek(0, 2)
        self.size = self.f.tell()

    def sector(self, lba):
        self.f.seek(lba * SECTOR + UDATA)
        return self.f.read(USIZE)

    def read(self, lba, length):
        out = []
        n = (length + USIZE - 1) // USIZE
        for i in range(n):
            out.append(self.sector(lba + i))
        return b''.join(out)[:length]

def pvd(disc):
    d = disc.sector(16)
    if d[1:6] != b'CD001':
        raise SystemExit(f'not ISO9660 at sector 16: {d[1:6]!r}')
    lba  = struct.unpack_from('<I', d, 156 + 2)[0]
    size = struct.unpack_from('<I', d, 156 + 10)[0]
    return lba, size

def parse_dir(disc, lba, size, path=''):
    data = disc.read(lba, size)
    out = []
    i = 0
    while i < len(data):
        rec_len = data[i]
        if rec_len == 0:
            # advance to next sector boundary
            i = (i // USIZE + 1) * USIZE
            if i >= len(data):
                break
            continue
        rec = data[i:i+rec_len]
        ext_lba  = struct.unpack_from('<I', rec, 2)[0]
        ext_size = struct.unpack_from('<I', rec, 10)[0]
        flags    = rec[25]
        name_len = rec[32]
        name     = rec[33:33+name_len]
        if name_len == 1 and name in (b'\x00', b'\x01'):
            i += rec_len
            continue
        nm = name.decode('latin-1')
        if nm.endswith(';1'):
            nm = nm[:-2]
        if '.' in nm:
            nm = nm.rsplit('.', 1)[0] + '.' + nm.rsplit('.', 1)[1]
        out.append({'name': nm, 'lba': ext_lba, 'size': ext_size,
                    'dir': bool(flags & 2), 'path': f'{path}/{nm}'})
        i += rec_len
    return out

def walk(disc, lba, size, path='', depth=0, maxdepth=9, acc=None):
    if acc is None: acc = []
    for e in parse_dir(disc, lba, size, path):
        acc.append(e)
        if e['dir'] and depth < maxdepth:
            walk(disc, e['lba'], e['size'], e['path'], depth+1, maxdepth, acc)
    return acc

if __name__ == '__main__':
    d = Disc(sys.argv[1])
    lba, size = pvd(d)
    print(f'PVD root: lba={lba} size={size}')
    ents = walk(d, lba, size)
    dirs = [e for e in ents if e['dir']]
    files = [e for e in ents if not e['dir']]
    print(f'dirs={len(dirs)} files={len(files)}')
    print('\n--- top level dirs ---')
    for e in dirs:
        if e['path'].count('/') == 1:
            print(f"  {e['name']:<20} lba={e['lba']}")
    trk = [e for e in files if e['name'].upper().endswith('.TRK')]
    print(f'\n--- .TRK files: {len(trk)} ---')
    for e in sorted(trk, key=lambda x: x['path']):
        print(f"  {e['path']:<28} lba={e['lba']:<8} size={e['size']}")
