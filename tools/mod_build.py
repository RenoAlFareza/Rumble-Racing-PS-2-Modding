"""Build a playable BL1 (So Refined) mod that scatters extra obstacles on the road.

The only resource touched is `Cact` (actor instances). Two techniques:

  1. MOVE existing type-2 actors (visible props with a real o3d model, no
     physics payload: 92 bytes = tACT + aRSL) onto the racing line.
  2. INSERT new Cact resources by copying an existing type-2 actor and
     changing its XYZ + aRSL model index. New resources get fresh asset
     indices from the gaps (110, 121, 311, 326).

Both are safe because Cact is raw (SDAT) on BL1, so nothing needs to be
recompressed and every write is a same-size float patch.

Ground height comes from tools/ground.py, which raycasts the gmd GrPi quad
mesh (48,842 triangles).
"""
import sys, struct, json, math, os
sys.path.insert(0, 'tools')
from resources import TrackFile

BL1 = '02_derived/trk/DATA_LOCBL_BL1.TRK'


def nested(d):
    out = []
    pos = 0
    while pos + 8 <= len(d):
        tag = bytes(d[pos:pos + 4][::-1]).decode('latin-1')
        size = struct.unpack_from('<I', d, pos + 4)[0]
        if size < 8 or pos + size > len(d):
            break
        out.append((tag, size, d[pos + 8:pos + size]))
        pos += size
    return out


def build_cact(asset_id, atype, xyz, aRSL_name, aRSL_index, tail_payload=None):
    """Clone a type-2 Cact, replacing asset id, position and model reference.

    A type-2 actor is exactly two nested chunks:
      tACT (56 b payload) = u32 assetId, u32 actorType, f32 X, f32 Y, f32 Z,
                            28 b of type-specific flags
      aRSL (20 b payload) = u32 assetId, fourcc modelType, u32 modelIndex,
                            fourcc 'NULL' filler
    """
    if tail_payload is None:
        tail_payload = bytes.fromhex(
            '80010000010001000000000000000000'
            '140000000101ae00ffffffff00000000' '00000000')
    x, y, z = xyz
    tact = struct.pack('<IIfff', asset_id, atype, x, y, z) + tail_payload
    t = b'tACT'[::-1] + struct.pack('<I', 8 + len(tact)) + tact
    arsl = (struct.pack('<I', asset_id) + aRSL_name[::-1].encode('latin-1') +
            struct.pack('<I', aRSL_index) + b'NULL'[::-1] + b'\x00' * 4)
    a = b'aRSL'[::-1] + struct.pack('<I', 8 + len(arsl)) + arsl
    return t + a


def read_actors(path=BL1):
    tf = TrackFile(path)
    rows = []
    for sh in tf.shdrs:
        if sh.meta['asset'] != 'Cact':
            continue
        d = tf.data_for(sh)
        n = nested(d)
        payload = n[0][2]
        asset_id, atype = struct.unpack_from('<II', payload, 0)
        x, y, z = struct.unpack_from('<fff', payload, 8)
        ref = n[1][2] if len(n) > 1 else b'\x00' * 12
        name = ref[4:8][::-1].decode('latin-1')
        refidx = struct.unpack_from('<I', ref, 8)[0] if len(ref) >= 12 else 0
        rows.append(dict(index=sh.meta['assetIndex'], asset_id=asset_id,
                         atype=atype, x=x, y=y, z=z, ref=name, refidx=refidx,
                         raw=d))
    return rows


if __name__ == '__main__':
    acts = read_actors()
    print(f'{len(acts)} actors')
    t2 = [a for a in acts if a['atype'] == 2]
    print(f'{len(t2)} type-2 props, models: '
          f'{sorted(set((a["ref"], a["refidx"]) for a in t2))[:8]}')
    a = t2[0]
    rebuilt = build_cact(a['asset_id'], a['atype'], (a['x'], a['y'], a['z']),
                         a['ref'], a['refidx'])
    print(f'rebuild test: {len(rebuilt)}b vs orig {len(a["raw"])}b  '
          f'IDENTICAL={rebuilt == a["raw"]}')
