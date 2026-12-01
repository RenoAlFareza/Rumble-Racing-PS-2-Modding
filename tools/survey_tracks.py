"""Survey every track: path networks, prop counts, asset index headroom.

The first reachable race in the front-end is not necessarily the track we
modded, so before building anything we need to know, per track, which path
network is a clean drivable loop (usable for obstacle placement), how many
visible props exist, and what the highest Cact index is (insert headroom).

Output: a table on stdout plus 02_derived/track_survey.json.
"""
import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cnet  # noqa: E402
import mod_build  # noqa: E402
import surgical  # noqa: E402

ROOT = os.path.dirname(HERE)
TRK_DIR = os.path.join(ROOT, '02_derived', 'trk')
OUT = os.path.join(ROOT, '02_derived', 'track_survey.json')


def loop_quality(nodes):
    """Walk nodes in storage order; big hops mean the order is scrambled."""
    total = 0.0
    big = 0
    hops = []
    for a, b in zip(nodes, nodes[1:]):
        d = math.dist((a['x'], a['z']), (b['x'], b['z']))
        hops.append(d)
        total += d
        if d > 60:
            big += 1
    hops.sort()
    median = hops[len(hops) // 2] if hops else 0.0
    return total, big, median


def main():
    rows = []
    for name in sorted(os.listdir(TRK_DIR)):
        if not name.endswith('.TRK'):
            continue
        path = os.path.join(TRK_DIR, name)
        try:
            res, _ctrl = surgical.load(path)
        except Exception as exc:                      # noqa: BLE001
            print('%-24s LOAD FAILED: %s' % (name, exc))
            continue
        by_asset = {}
        for r in res:
            by_asset.setdefault(r.asset, []).append(r)

        nets = []
        for r in by_asset.get('Cnet', []):
            try:
                net = cnet.parse_buf(r.data)
            except Exception:                          # noqa: BLE001
                continue
            total, big, median = loop_quality(net['nodes'])
            nets.append({'index': r.index, 'n': len(net['nodes']),
                         'len': round(total, 1), 'big_hops': big,
                         'median': round(median, 2)})

        cact_idx = sorted(r.index for r in by_asset.get('Cact', []))
        props = 0
        for r in by_asset.get('Cact', []):
            # Nested chunks: tACT header is [magic 4][size 4][assetId 4][type 4]
            if len(r.data) >= 16 and struct.unpack_from('<I', r.data, 12)[0] == 2:
                props += 1

        best = None
        for n in nets:
            if n['big_hops'] == 0 and n['n'] > 20:
                best = n
                break

        rows.append({
            'file': name,
            'size': os.path.getsize(path),
            'resources': len(res),
            'cact_count': len(cact_idx),
            'cact_max_index': cact_idx[-1] if cact_idx else 0,
            'type2_props': props,
            'nets': nets,
            'clean_net': best['index'] if best else None,
            'clean_len': best['len'] if best else None,
            'assets': sorted(by_asset),
        })

    hdr = '%-24s %6s %4s %4s %6s %5s  %s'
    print(hdr % ('file', 'MB', 'res', 'prop', 'maxIdx', 'net', 'loop(len m, big hops)'))
    for r in rows:
        nets = ' '.join('%d:%s/%d' % (n['index'], n['len'], n['big_hops'])
                        for n in r['nets'][:4])
        print('%-24s %6.1f %4d %4d %6d %5s  %s'
              % (r['file'].replace('.TRK', ''),
                 r['size'] / 1e6, r['resources'], r['type2_props'],
                 r['cact_max_index'], r['clean_net'], nets))

    with open(OUT, 'w') as f:
        json.dump(rows, f, indent=1)
    print('\nwrote %s' % OUT)


if __name__ == '__main__':
    main()
