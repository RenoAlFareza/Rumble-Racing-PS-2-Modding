"""Round-trip gate across every track: parse -> rebuild -> must be byte-identical."""
import sys, os, glob, hashlib, time
sys.path.insert(0, 'tools')
from trk import read_chunks
from trk_write import rebuild

def main(pattern='02_derived/trk/*.TRK'):
    files = sorted(glob.glob(pattern))
    ok = fail = 0
    t0 = time.time()
    for f in files:
        buf = open(f, 'rb').read()
        try:
            ch = read_chunks(buf)
            mine = rebuild([(c.tag, c.payload) for c in ch])
        except Exception as e:
            print(f'  ERROR {os.path.basename(f)}: {e}')
            fail += 1
            continue
        same = mine == buf
        ok += same
        fail += (not same)
        name = os.path.basename(f)
        extra = ''
        if not same:
            d = next((i for i in range(min(len(mine), len(buf)))
                      if mine[i] != buf[i]), None)
            extra = f'  first diff 0x{d:x}' if d is not None else '  length only'
            if d is not None:
                extra += f'\n     orig {buf[d-8:d+24].hex()}\n     mine {mine[d-8:d+24].hex()}'
        print(f'  {"OK  " if same else "FAIL"} {name:<24} {len(buf):>11,} '
              f'chunks={len(ch):<5}{extra}')
    print(f'\n{ok}/{len(files)} byte-identical  ({time.time()-t0:.1f}s)')

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '02_derived/trk/*.TRK')
