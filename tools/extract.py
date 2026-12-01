"""Extract files from the BIN (ISO9660, MODE2/2352) into 02_derived/."""
import sys, os, hashlib, json, time
sys.path.insert(0, 'tools')
from iso9660 import Disc, pvd, walk, SECTOR, UDATA, USIZE

BIN = '01_master/Rumble Racing (Europe) (En,Fr,De).bin'
OUT = '02_derived/raw'

def read_file(disc, lba, size):
    buf = bytearray()
    n = (size + USIZE - 1) // USIZE
    for i in range(n):
        buf += disc.sector(lba + i)
    return bytes(buf[:size])

def main(targets):
    d = Disc(BIN)
    lba, size = pvd(d)
    ents = walk(d, lba, size)
    by_path = {e['path']: e for e in ents if not e['dir']}
    manifest = []
    for p in targets:
        if p not in by_path:
            print(f'  MISSING {p}'); continue
        e = by_path[p]
        rel = p.lstrip('/')
        dst = os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        t0 = time.time()
        data = read_file(d, e['lba'], e['size'])
        with open(dst, 'wb') as f:
            f.write(data)
        sha = hashlib.sha256(data).hexdigest()
        manifest.append({'path': p, 'lba': e['lba'], 'size': e['size'], 'sha256': sha})
        print(f'  {p:<32} {e["size"]:>10}  {time.time()-t0:5.1f}s  {sha[:16]}')
    with open('02_derived/manifest.json', 'w') as f:
        json.dump({'source_bin': BIN, 'files': manifest}, f, indent=2)
    print(f'\n{len(manifest)} files extracted -> {OUT}')

if __name__ == '__main__':
    # start small: one track that a human can actually lap
    main([
        '/SYSTEM.CNF',
        '/SLES_501.20',
        '/DATA/LOCBL/BL1.TRK',
        '/DATA/LOCBL/BL2.TRK',
        '/DATA/LOCSE/SE1.TRK',
        '/GLBLDATA.PS2',
    ])
