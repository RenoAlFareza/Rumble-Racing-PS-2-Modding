"""Sentinel test: move actor 40 (a type-96 gate that PROVABLY reaches RAM at
0x009a9680) to an unmistakable coordinate, then check whether RAM shows the new
value or the retail value.  This separates 'edit ignored' from 'edit loaded but
not rendered'."""
import struct, sys
sys.path.insert(0, 'tools')
import surgical

TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
res, ctrl = surgical.load(TRK)
by = {r.index: bytes(r.data) for r in res if r.asset == 'Cact'}

# distinctive but plausible: on the road, ~24 m past the start line
SENT = (12.345678, 6.54321, -47.89012)
d = bytearray(by[40])
struct.pack_into('<fff', d, 16, *SENT)
b = surgical.rebuild(TRK, patches={('Cact', 40): bytes(d)})
orig = open(TRK, 'rb').read()
assert len(b) == len(orig)
print('sentinel', SENT, '-> TRK patched, diff bytes',
      sum(1 for i in range(len(b)) if b[i] != orig[i]))
open('02_derived/SE1_SENT.TRK', 'wb').write(b)
