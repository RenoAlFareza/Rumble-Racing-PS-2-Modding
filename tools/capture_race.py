"""Capture an in-race savestate, verified by track data actually being in RAM.

Why this exists
---------------
The key schedule drifts: the same press count lands on the race one run and on
the controller configuration screen the next. A screenshot cannot be checked
automatically, but the collision mesh can: once SE1 is loaded, its `GrVx`
vertices are sitting in Emotion Engine RAM. So the acceptance test for a
capture is "are the track's own vertices present?", and `press` count is swept
until that is true.

This is the scale-invariant race detector the HUD text could not provide.
"""
import os
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mem_probe
import menu_state
import probe_state

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'


def gmd_vertices(trk=TRK):
    """First N vertices of the track's collision mesh, straight from the TRK."""
    import surgical
    res, _ctrl = surgical.load(trk)
    for r in res:
        if r.asset != 'gmd ':
            continue
        buf = bytes(r.data)
        pos = 0
        while pos + 8 <= len(buf):
            tag = buf[pos:pos + 4][::-1].decode('latin-1')
            size = struct.unpack_from('<I', buf, pos + 4)[0]
            if size < 8:
                return []
            if tag == 'GrVx':
                start = pos + 16          # 8 chunk header + 8 payload header
                count = (size - 16) // 16
                return [struct.unpack_from('<fff', buf, start + i * 16)
                        for i in range(min(count, 40))]
            pos += size
    return []


def track_loaded(state, verts):
    """True when the track's collision vertices are resident in EE RAM."""
    mem = mem_probe.ee_memory(state)
    hits = mem_probe.find(mem, verts)
    found = sum(1 for v in verts if hits.get(v))
    return found, len(verts)


def capture(image, out, presses, settle=6.0):
    probe_state.run(image, out, presses=presses, settle=settle)


def main(image, out_prefix, lo=18, hi=30):
    verts = gmd_vertices()
    if not verts:
        raise SystemExit('could not read GrVx from %s' % TRK)
    print('reference: %d collision vertices from %s' % (len(verts), TRK))
    for presses in range(lo, hi + 1, 2):
        out = '%s_p%d.p2s' % (out_prefix, presses)
        print('\n-- trying %d presses --' % presses)
        capture(image, out, presses)
        found, total = track_loaded(out, verts)
        print('   track vertices in RAM: %d/%d' % (found, total))
        if found == total:
            print('   RACE CONFIRMED at %d presses -> %s' % (presses, out))
            return out
        os.remove(out)
    raise SystemExit('no press count in %d..%d loaded the track' % (lo, hi))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2],
         int(sys.argv[3]) if len(sys.argv) > 3 else 18,
         int(sys.argv[4]) if len(sys.argv) > 4 else 30)
