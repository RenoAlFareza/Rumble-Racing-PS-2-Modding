"""Dump every resource from a .TRK to a folder + an index JSON."""
import struct, sys, os, json, hashlib, time
sys.path.insert(0, 'tools')
from resources import TrackFile

def main(trk, outdir):
    t0 = time.time()
    tf = TrackFile(trk)
    os.makedirs(outdir, exist_ok=True)
    index = []
    seen = {}
    for shdr, data in tf.resources():
        m = shdr.meta
        asset = m['asset'].strip()
        idx = m['assetIndex']
        key = f'{asset}_{idx}'
        seen[key] = seen.get(key, 0) + 1
        name = key if seen[key] == 1 else f'{key}_{seen[key]}'
        dst = os.path.join(outdir, name + '.bin')
        with open(dst, 'wb') as f:
            f.write(data)
        index.append({'name': name, 'asset': asset, 'index': idx,
                      'shocIndex': shdr.index, 'shocOffset': shdr.offset,
                      'declaredSize': m['totalDataSize'], 'actualSize': len(data),
                      'sha256': hashlib.sha256(data).hexdigest()[:16]})
    with open(os.path.join(outdir, '_index.json'), 'w') as f:
        json.dump(index, f, indent=2)
    print(f'{len(index)} resources -> {outdir}  ({time.time()-t0:.1f}s)')
    from collections import Counter
    for k, v in Counter(i['asset'] for i in index).most_common():
        sizes = [i['actualSize'] for i in index if i['asset'] == k]
        print(f'  {k:<6} x{v:<4} sizes {min(sizes)}..{max(sizes)}')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
