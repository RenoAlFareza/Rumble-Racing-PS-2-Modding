"""Detailed look at one track: nets, props, encodings, and where the big hops are.

The front-end picks a fixed first race, so the mod has to target the track the
game actually loads. This prints everything needed to choose the loop to sample.

    python inspect_track.py SE1
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
from resources import TrackFile  # noqa: E402
from cnet import parse_buf  # noqa: E402


def enc_counts(tf):
    """Per-resource encoding: LZ if any backing chunk is Rdat."""
    out = {}
    for sh in tf.shdrs:
        need = sh.meta['totalDataSize']
        got = 0
        i = sh.index + 1
        lz = False
        while i < len(tf.chunks) and got < need:
            c = tf.chunks[i]
            if c.tag == 'SHOC':
                if c.sub == 'Rdat':
                    lz = True
                    got += c.meta['outBufferSize']
                elif c.sub == 'SDAT':
                    got += len(c.payload) - 12
            i += 1
        out[(sh.meta['asset'], sh.meta['assetIndex'])] = 'LZ' if lz else 'raw'
    return out


def main(code):
    path = '02_derived/trk/DATA_LOC%s_%s.TRK' % (code[:2], code)
    tf = TrackFile(path)
    enc = enc_counts(tf)
    cacts = [(k[1], v) for k, v in enc.items() if k[0] == 'Cact']
    raw = sum(1 for _, v in cacts if v == 'raw')
    print('%s: %d bytes, %d resources, Cact %d (%d raw, %d LZ)'
          % (code, len(tf.buf), len(tf.shdrs), len(cacts), raw, len(cacts) - raw))

    props = 0
    models = {}
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        atype = struct.unpack_from('<I', d, 12)[0]
        if atype != 2:
            continue
        props += 1
        s0 = struct.unpack_from('<I', d, 4)[0]
        ref = d[s0 + 12:s0 + 16][::-1].decode('latin-1', 'replace').strip()
        idx = struct.unpack_from('<I', d, s0 + 16)[0]
        models[(ref, idx)] = models.get((ref, idx), 0) + 1
    print('  type-2 props: %d, models: %s' % (props, sorted(models.items())[:12]))

    print('  nets:')
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cnet':
            continue
        d = parse_buf(tf.data_for(sh))
        ns = d['nodes']
        hops = []
        for i in range(len(ns) - 1):
            dx = ns[i + 1]['x'] - ns[i]['x']
            dz = ns[i + 1]['z'] - ns[i]['z']
            hops.append((dx * dx + dz * dz) ** 0.5)
        total = sum(hops)
        big = [(i, round(h, 1)) for i, h in enumerate(hops) if h > 60]
        close = ((ns[0]['x'] - ns[-1]['x']) ** 2 + (ns[0]['z'] - ns[-1]['z']) ** 2) ** 0.5
        print('    net%d  nodes=%3d  len=%7.1fm  median=%5.2f  close=%6.1fm  '
              'big=%s' % (d['net'], len(ns), total,
                          sorted(hops)[len(hops) // 2] if hops else 0, close, big[:8]))
        print('         widths %s  y %s' % (
            sorted(set(round(n['w'], 2) for n in ns))[:5],
            (round(min(n['y'] for n in ns), 1), round(max(n['y'] for n in ns), 1))))


if __name__ == '__main__':
    for code in sys.argv[1:]:
        main(code)
