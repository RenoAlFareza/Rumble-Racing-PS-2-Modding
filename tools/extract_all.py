"""Extract every track .TRK from the disc to 02_derived/trk/."""
import sys, os, json, hashlib
sys.path.insert(0, 'tools')
from iso9660 import Disc, pvd, walk

MASTER = '01_master/Rumble Racing (Europe) (En,Fr,De).bin'
OUT = '02_derived/trk'

def main():
    os.makedirs(OUT, exist_ok=True)
    d = Disc(MASTER)
    lba, size = pvd(d)
    ents = walk(d, lba, size)
    trk = [e for e in ents if not e['dir'] and e['path'].upper().endswith('.TRK')]
    man = []
    for e in sorted(trk, key=lambda x: x['path']):
        data = d.read(e['lba'], e['size'])
        name = e['path'].strip('/').replace('/', '_')
        open(os.path.join(OUT, name), 'wb').write(data)
        man.append(dict(path=e['path'], lba=e['lba'], size=e['size'],
                        file=name, sha256=hashlib.sha256(data).hexdigest()))
        print(f"  {e['path']:<28} {e['size']:>9,}  -> {name}")
    json.dump(man, open('02_derived/trk_manifest.json', 'w'), indent=1)
    print(f'{len(man)} TRK files extracted to {OUT}')

if __name__ == '__main__':
    main()
