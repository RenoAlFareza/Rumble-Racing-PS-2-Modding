"""gmd ('Trck') parse: ground collision mesh = GrIn / GrVx / GrPi."""
import struct, sys
sys.path.insert(0, 'tools')
from trk import fourcc

def chunks(buf, start=0, end=None):
    end = len(buf) if end is None else end
    pos = start
    while pos + 8 <= end:
        tag = fourcc(buf[pos:pos+4])
        sz = struct.unpack_from('<I', buf, pos+4)[0]
        if sz < 8 or pos + sz > end:
            break
        yield tag, pos, sz
        pos += sz

if __name__ == '__main__':
    b = open(sys.argv[1], 'rb').read()
    for tag, off, sz in chunks(b):
        print(f'--- {tag} @0x{off:06x} size={sz} payload={sz-8}')
        p = b[off+8: off+sz]
        # print first 48 bytes of payload with int/float guesses
        print('   hex:', p[:48].hex())
        ints = struct.unpack_from('<12I', p, 0)
        flts = struct.unpack_from('<12f', p, 0)
        print('   u32:', ints)
        print('   f32:', [round(x,3) for x in flts])
        print()
