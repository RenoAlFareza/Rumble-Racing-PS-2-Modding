"""Extract individual resources from a .TRK using the SHDR table + SHOC data."""
import struct, sys, os, hashlib
sys.path.insert(0, 'tools')
from trk import read_chunks, fourcc
from decompress import decompress

class TrackFile:
    def __init__(self, path):
        self.path = path
        self.buf = open(path, 'rb').read()
        self.chunks = read_chunks(self.buf)
        self.shdrs = [c for c in self.chunks if c.sub == 'SHDR']

    def data_for(self, shdr):
        """Concatenate following SHOCs until totalDataSize is reached."""
        m = shdr.meta
        need = m['totalDataSize']
        out = bytearray()
        i = shdr.index + 1
        guard = 0
        while i < len(self.chunks) and len(out) < need:
            guard += 1
            if guard > 100000: raise RuntimeError('guard')
            c = self.chunks[i]
            if c.tag == 'SHOC':
                sd = c.payload[12:]
                if c.sub == 'SDAT':
                    out += sd
                elif c.sub == 'Rdat':
                    d = decompress(sd[4:], c.meta['outBufferSize'])
                    if d is None or isinstance(d, tuple):
                        print(f'  !! decompress failed for chunk {c.index}: {d}')
                        return bytes(out)
                    out += d
                i += 1
            else:
                i += 1
        return bytes(out[:need])

    def resources(self):
        for s in self.shdrs:
            yield s, self.data_for(s)

if __name__ == '__main__':
    tf = TrackFile(sys.argv[1])
    print(f'{sys.argv[1]}: {len(tf.shdrs)} SHDR resources')
    from collections import Counter
    print(Counter(s.meta['asset'] for s in tf.shdrs))
