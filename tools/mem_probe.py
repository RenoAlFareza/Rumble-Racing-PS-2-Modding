"""Read the game's own actor table out of Emotion Engine RAM.

Why this exists
---------------
Pixel comparison cannot answer "did my TRK edit take effect": the car is not on
rails, so frame N shows a different piece of track on every run and
retail-vs-retail drift reaches 40 mean luma. Every visual verdict was therefore
unfounded.

Ground truth is cheaper. A PCSX2 savestate (.p2s) is a ZIP holding
`eeMemory.bin`, the full 32 MB of Emotion Engine RAM. Once the game has parsed
a track, each actor's XYZ triple sits in that RAM as three little-endian floats
at a stable address. So:

    put an actor somewhere distinctive in the TRK
    boot the game, reach the race, take a savestate
    search RAM for those exact floats

If the new coordinates are present the game consumed the edit. That is a
discrete yes/no, immune to camera drift.

Findings this is built on (verified on SE1, retail):
    actor  40  (  8.613034, 0.026615,  -44.042980) -> 0x009a9680
    actor 100  (-24.357407, 1.266724, -224.675735) -> 0x009a7bf0
    actor 158  (107.075165, 1.259430, -162.755585) -> 0x009a5670
    actor 159  (113.021400, 1.259430, -165.055038) -> 0x009a54e0
The addresses cluster in 0x9a5xxx-0x9a9xxx, i.e. one contiguous actor table.

Note: PCSX2 writes savestates with zstd (zip method 93), which Python's zipfile
cannot decompress, so extraction shells out to 7-Zip.

Usage:
    python mem_probe.py find  <state.p2s> x y z [x y z ...]
    python mem_probe.py table <state.p2s> [--lo 0x9a4000] [--hi 0x9aa000]
    python mem_probe.py actors <state.p2s> <TRK>
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np

SEVENZIP = r'C:\Program Files\7-Zip\7z.exe'


def ee_memory(state):
    """Full 32 MB of EE RAM from a .p2s savestate."""
    tmp = tempfile.mkdtemp(prefix='ee')
    out = os.path.join(tmp, 'eeMemory.bin')
    subprocess.run([SEVENZIP, 'e', state, '-o' + tmp, 'eeMemory.bin', '-y'],
                   check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    with open(out, 'rb') as f:
        return f.read()


def words(mem):
    return np.frombuffer(mem, dtype=np.float32, count=len(mem) // 4)


def find(mem, triples, tol=0.01):
    """Offset of every float triple matching (x, y, z) within `tol`."""
    w = words(mem)
    n = len(w)
    out = {}
    for (x, y, z) in triples:
        # mask non-finite words first: abs(nan - x) warns and never matches
        with np.errstate(invalid='ignore'):
            cand = np.nonzero(np.abs(w[:n - 2] - np.float32(x)) <= tol)[0]
        hits = []
        for p in cand:
            fy = float(w[p + 1])
            fz = float(w[p + 2])
            if abs(fy - y) <= tol and abs(fz - z) <= tol:
                hits.append(int(p) * 4)
        out[(x, y, z)] = hits
    return out


def hexdump_floats(mem, lo, hi, stride=4):
    """Print a RAM window as u32 + float columns so the table shape is visible."""
    for off in range(lo, hi, stride * 4):
        chunk = mem[off:off + stride * 4]
        if len(chunk) < stride * 4:
            break
        u = struct.unpack('<%dI' % stride, chunk)
        f = struct.unpack('<%df' % stride, chunk)
        print('%08x  %s  %s' % (
            off,
            ' '.join('%08x' % v for v in u),
            ' '.join('%9.3f' % v if abs(v) < 1e7 else '%9.2e' % v for v in f)))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['find', 'table', 'actors'])
    ap.add_argument('state')
    ap.add_argument('rest', nargs='*')
    ap.add_argument('--tol', type=float, default=0.01)
    ap.add_argument('--lo', type=lambda s: int(s, 0), default=0x9a4000)
    ap.add_argument('--hi', type=lambda s: int(s, 0), default=0x9aa000)
    a = ap.parse_args(argv)

    mem = ee_memory(a.state)
    print('eeMemory.bin %d bytes from %s' % (len(mem), os.path.basename(a.state)))

    if a.cmd == 'find':
        vals = [float(v) for v in a.rest]
        if len(vals) % 3:
            raise SystemExit('give coordinates in triples')
        res = find(mem, [tuple(vals[i:i + 3]) for i in range(0, len(vals), 3)],
                   a.tol)
        for t, hits in res.items():
            print('%-42s %2d hit(s) %s' % (
                '(%.6f, %.6f, %.6f)' % t, len(hits),
                ' '.join('0x%08x' % h for h in hits[:8])))
        return

    if a.cmd == 'table':
        hexdump_floats(mem, a.lo, a.hi)
        return

    if a.cmd == 'actors':
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import surgical
        res, _ = surgical.load(a.rest[0])
        triples, meta = [], []
        for r in res:
            if r.asset != 'Cact':
                continue
            x, y, z = struct.unpack_from('<fff', r.data, 16)
            triples.append((x, y, z))
            meta.append((r.index, struct.unpack_from('<I', r.data, 12)[0]))
        hits = find(mem, triples, a.tol)
        got = sum(1 for t in triples if hits[t])
        print('%d/%d actors found in RAM' % (got, len(triples)))
        for (x, y, z), (idx, atype) in zip(triples, meta):
            h = hits[(x, y, z)]
            print('  idx %3d type %3d  %s  0x%08x' % (
                idx, atype, 'FOUND' if h else '  -- ', h[0] if h else 0))
        return


if __name__ == '__main__':
    main(sys.argv[1:])
