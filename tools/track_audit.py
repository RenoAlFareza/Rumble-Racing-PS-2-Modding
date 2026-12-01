"""Report, per track, how Cact is stored and how much room there is to work.

Two facts decide what a track can accept:
  * if Cact is SDAT (raw) a modified actor can be written in place, and new
    actors can be appended without touching the compressor
  * if Cact is Rdat (LZ) any edit forces a recompress, so the file grows and
    must be relocated to fresh disc sectors

Also reports the highest Cact index (where new actors may start) and how many
type-2 props (visible models) the track already has to clone.
"""
import sys, os, struct, json
sys.path.insert(0, 'tools')
from resources import TrackFile
from cnet import parse_buf
from collections import Counter

TRK = '02_derived/trk'
OUT = '02_derived/track_audit.json'


def enc_of(tf, shdr):
    """Look at the data chunks backing this SHDR: 'LZ' if any is Rdat."""
    need = shdr.meta['totalDataSize']
    got = 0
    i = shdr.index + 1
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
    return 'LZ' if lz else 'raw'


def actor_rows(tf):
    rows = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        # tACT header: magic, size, assetId, actorType
        atype, = struct.unpack_from('<I', d, 12)
        x, y, z = struct.unpack_from('<fff', d, 16)
        # aRSL is the second nested chunk: assetId, modelType fourcc, modelIndex
        size0, = struct.unpack_from('<I', d, 4)
        ref = d[size0 + 12:size0 + 16][::-1].decode('latin-1', 'replace')
        refidx, = struct.unpack_from('<I', d, size0 + 16)
        rows.append(dict(index=sh.meta['assetIndex'], atype=atype,
                         x=x, y=y, z=z, ref=ref, refidx=refidx, size=len(d)))
    return rows


def main():
    audit = {}
    for name in sorted(os.listdir(TRK)):
        if not name.endswith('.TRK'):
            continue
        path = os.path.join(TRK, name)
        tf = TrackFile(path)
        enc = Counter()
        for sh in tf.shdrs:
            enc[(sh.meta['asset'], enc_of(tf, sh))] += 1
        cact_enc = 'LZ' if enc.get(('Cact', 'LZ')) else ('raw' if enc.get(('Cact', 'raw')) else '-')
        acts = actor_rows(tf)
        props = [a for a in acts if a['atype'] == 2]
        nets = []
        for sh in tf.shdrs:
            if sh.meta['asset'] != 'Cnet':
                continue
            d = parse_buf(tf.data_for(sh))
            ns = d['nodes']
            walk = sum(((ns[i + 1]['x'] - ns[i]['x']) ** 2 + (ns[i + 1]['z'] - ns[i]['z']) ** 2) ** 0.5
                       for i in range(len(ns) - 1))
            big = sum(1 for i in range(len(ns) - 1)
                      if ((ns[i + 1]['x'] - ns[i]['x']) ** 2 + (ns[i + 1]['z'] - ns[i]['z']) ** 2) ** 0.5 > 60)
            nets.append(dict(index=sh.meta['assetIndex'], nodes=len(ns),
                             metres=round(walk, 1), big=big))
        max_idx = max((a['index'] for a in acts), default=0)
        other_max = max((sh.meta['assetIndex'] for sh in tf.shdrs if sh.meta['asset'] != 'Cact'),
                        default=0)
        audit[name] = dict(
            cact_enc=cact_enc, actors=len(acts), props=len(props),
            max_cact_idx=max_idx, max_other_idx=other_max,
            prop_models=sorted(set(a['ref'].strip() + ':' + str(a['refidx']) for a in props)),
            nets=nets, size=os.path.getsize(path))
        print(f'{name:24s} Cact={cact_enc:3s} actors={len(acts):3d} props={len(props):3d} '
              f'maxCact={max_idx:3d} maxOther={other_max:3d} '
              f'nets={[(n["index"], n["metres"], n["big"]) for n in nets]}')
    json.dump(audit, open(OUT, 'w'), indent=1)
    print('wrote', OUT)


if __name__ == '__main__':
    main()
