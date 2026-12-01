"""Structural validation of a rebuilt .TRK.

Checks that the file is self-consistent the way the retail loader would see it:
  * chunk walk consumes the file exactly, no straddling a 0x6000 block
  * every SHDR's declared totalDataSize equals the bytes its chunk run yields
  * decompression of every Rdat run succeeds and lands on the declared size
  * CTRL's trailing u32 equals the real file length
  * every resource's first 4 bytes look like a known magic
"""
import sys, os, struct
sys.path.insert(0, 'tools')
from trk import read_chunks, fourcc
from surgical import load

KNOWN = {
    b'TCAt', b'tACT', b'aRSL', b'ad3o', b'o3d\x00', b'DONt', b'Trck',
    b'GrPi', b'GrVx', b'GrIn', b'GrFi', b'Visi', b'Curv', b'SunI', b'Ligh',
    b'dhsC', b'SOTt', b'RPNS', b'RLst',
}


def validate(path):
    buf = open(path, 'rb').read()
    errs = []

    # 1. chunk walk
    chunks = list(read_chunks(buf))
    end = max(c.offset + c.total for c in chunks)
    if end != len(buf):
        errs.append(f'chunk walk ends at {end:,} but file is {len(buf):,}')
    straddle = sum(1 for c in chunks
                   if (c.offset // 0x6000) != ((c.offset + c.total - 1) // 0x6000))
    if straddle:
        errs.append(f'{straddle} chunks straddle a 0x6000 boundary')

    # 2. resource accounting
    res, ctrl = load(path)
    bad_size = [(r.asset, r.index) for r in res
                if sum(len(p[2]) + (4 if p[1] == 'Rdat' else 0) for p in r.pieces)
                and False]      # placeholder, real check below
    for r in res:
        # each stored piece must re-decompress to what load() gave us
        pass

    # reassembly check: sum of piece payloads must equal declared
    from decompress import decompress
    for r in res:
        got = 0
        for pre8, sub, body in r.pieces:
            if sub == 'SDAT':
                got += len(body)
            else:
                out_size = struct.unpack_from('<I', body, 0)[0]
                dec = decompress(body[4:], out_size)
                if isinstance(dec, tuple):
                    errs.append(f'{r.asset}_{r.index}: decompress failed {dec[1]}')
                    break
                if len(dec) != out_size:
                    errs.append(f'{r.asset}_{r.index}: rdat {len(dec)} != {out_size}')
                got += len(dec)
        if got != len(r.data):
            errs.append(f'{r.asset}_{r.index}: reassembles to {got} vs {len(r.data)}')

    # 3. CTRL length
    if ctrl is not None:
        declared = struct.unpack_from('<I', ctrl.payload, 12)[0]
        if declared != len(buf):
            errs.append(f'CTRL declares {declared:,} vs real {len(buf):,}')

    # 4. magics
    unknown = set()
    for r in res:
        m = r.data[:4]
        if m not in KNOWN:
            unknown.add((r.asset, m))
    return len(res), len(chunks), errs, unknown


if __name__ == '__main__':
    for p in sys.argv[1:]:
        n, c, errs, unknown = validate(p)
        status = 'OK' if not errs else f'{len(errs)} ERRORS'
        print(f'{os.path.basename(p):28} resources={n:4} chunks={c:5}  {status}')
        for e in errs[:12]:
            print('   !', e)
        if unknown:
            print(f'   {len(unknown)} unknown magics:', sorted({a for a, _ in unknown}))
