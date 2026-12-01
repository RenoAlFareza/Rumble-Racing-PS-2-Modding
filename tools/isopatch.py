"""Patch bytes INSIDE a MODE2/2352 disc image without rebuilding the ISO.

Rumble Racing (Europe) is CD-ROM, TRACK 01 MODE2/2352:
  each 2352-byte sector = 12 sync + 4 header + 8 subheader + 2048 user + 280 pad
  user data starts at byte 24.

A file's logical offset -> sector = lba + off//2048, byte = 24 + off%2048.
Because our edits are same-size, the ISO needs NO rebuild at all -- the
filesystem, the file table, every byte outside the edited range stays identical.
"""
import struct, sys, json

SYNC = 12; HDR = 4; SUB = 8
UDATA = SYNC + HDR + SUB          # 24
USIZE = 2048
SECTOR = 2352

def read_at(f, lba, off, n, size):
    """Read n bytes of a file starting at logical offset off."""
    out = bytearray()
    p = off
    while len(out) < n:
        s = lba + p // USIZE
        bo = UDATA + (p % USIZE)
        take = min(USIZE - (p % USIZE), n - len(out))
        f.seek(s * SECTOR + bo)
        out += f.read(take)
        p += take
    return bytes(out)

def write_at(f, lba, off, data):
    p = off
    i = 0
    while i < len(data):
        s = lba + p // USIZE
        bo = UDATA + (p % USIZE)
        take = min(USIZE - (p % USIZE), len(data) - i)
        f.seek(s * SECTOR + bo)
        f.write(data[i:i+take])
        p += take; i += take

if __name__ == '__main__':
    # self-test: read the first 8 bytes of BL1.TRK from the master and compare
    src = sys.argv[1]
    with open(src, 'rb') as f:
        f.seek(0)
        pvd = f.read(0)
        head = read_at(f, 148148, 0, 8, None)
        print('BL1.TRK first 8 bytes from ISO:', head.hex(), head)
        f.seek(148148 * SECTOR)
        sec = f.read(USIZE)
        print('raw sector head:', sec[:8].hex())
