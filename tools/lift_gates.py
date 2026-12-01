"""Lift-only test: keep every live gate at its retail X/Z, raise Y by 8 m.

Decisive because a giant arch hoisted 8 m into the air cannot be confused with
anything, and X/Z are untouched, so culling/sector questions do not arise.
If the start view is unchanged, Cact XYZ is not the render transform at all.
"""
import struct, sys
sys.path.insert(0, 'tools')
import surgical

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
res, ctrl = surgical.load(TRK)
gates = [r.index for r in res if r.asset == 'Cact'
         and struct.unpack_from('<I', r.data, 12)[0] == 96]
by = {r.index: bytes(r.data) for r in res if r.asset == 'Cact'}
patches = {}
for idx in gates:
    x, y, z = struct.unpack_from('<fff', by[idx], 16)
    d = bytearray(by[idx])
    struct.pack_into('<fff', d, 16, x, y + 8.0, z)
    patches[('Cact', idx)] = bytes(d)
print('raised %d gates by 8 m in Y' % len(gates))
b = surgical.rebuild(TRK, patches=patches)
orig = open(TRK, 'rb').read()
assert len(b) == len(orig)
print('diff bytes', sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_LIFT.TRK', 'wb').write(b)
