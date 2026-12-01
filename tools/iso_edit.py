"""Relocate a file to the end of a MODE2/2352 disc image and update its
directory record -- both little- and big-endian copies -- plus the PVD
volume-space size, so the grown image stays a valid ISO9660 volume.

This is what unlocks geometry mods: the .TRK can grow instead of having to be
re-compressed into exactly the bytes the original occupied.
"""
import struct, sys

SECTOR = 2352
UDATA = 24
USIZE = 2048

# A MODE2/Form1 sector: 12-byte sync, 3-byte BCD MSF, mode byte, 8-byte
# subheader, then 2048 bytes of user data and the EDC/ECC tail.
_SYNC = b'\x00' + b'\xff' * 10 + b'\x00'
_SUBHEADER = b'\x00\x00\x08\x00\x00\x00\x08\x00'
MODE2_FORM1 = 2


def _bcd(v):
    return ((v // 10) << 4) | (v % 10)


def _msf(lba):
    """Sector address as minutes:seconds:frames, BCD, relative to the
    disc's 150-sector lead-in. Verified against the master image at LBA
    16 (00 02 16), 31678 (07 04 28) and 296606 (65 56 56)."""
    t = lba + 150
    m, rest = divmod(t, 4500)
    s, f = divmod(rest, 75)
    return bytes([_bcd(m), _bcd(s), _bcd(f)])


def _mode2_sector(lba, data=b'', last=False):
    """Build one MODE2/Form1 sector carrying `data` (padded with zeros).

    `last` sets the submode byte to 0x89 (EOR+EOF) instead of 0x08, matching
    the master image: every sector of a file is 0x08 except the final one.
    """
    sub = b'\x00\x00\x89\x00\x00\x00\x89\x00' if last else _SUBHEADER
    head = _SYNC + _msf(lba) + bytes([MODE2_FORM1]) + sub
    assert len(head) == UDATA
    return head + data.ljust(USIZE, b'\x00') + b'\x00' * (SECTOR - UDATA - USIZE)


class EditableDisc:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            self.f = f
            self.size = f.seek(0, 2)
        self.sectors = self.size // SECTOR

    # ---------- raw access ----------
    def user(self, lba, n=1):
        """Read n sectors of user data, skipping each sector's 304-byte header."""
        out = []
        with open(self.path, 'rb') as f:
            for k in range(n):
                f.seek((lba + k) * SECTOR + UDATA)
                out.append(f.read(USIZE))
        return b''.join(out)

    def write_user(self, lba, data):
        """Write data into the user-data area of consecutive sectors,
        preserving the 24-byte sector headers/subheaders."""
        with open(self.path, 'r+b') as f:
            n = (len(data) + USIZE - 1) // USIZE
            for k in range(n):
                chunk = data[k * USIZE:(k + 1) * USIZE]
                f.seek((lba + k) * SECTOR + UDATA)
                f.write(chunk.ljust(USIZE, b'\x00'))

    def write_file(self, lba, data):
        """Write a complete file as valid MODE2/Form1 sectors.

        Unlike write_user this regenerates every sector header, so it is the
        correct call for freshly appended sectors: it stamps the right MSF
        address per sector and marks the final one EOR+EOF (0x89).
        """
        n = (len(data) + USIZE - 1) // USIZE
        sectors = []
        for k in range(n):
            chunk = data[k * USIZE:(k + 1) * USIZE]
            sectors.append(_mode2_sector(lba + k, chunk, last=(k == n - 1)))
        with open(self.path, 'r+b') as f:
            f.seek(lba * SECTOR)
            f.write(b''.join(sectors))
        return n

    # ---------- filesystem ----------
    def _dir_entries(self, lba, size):
        data = self.user(lba, (size + USIZE - 1) // USIZE)
        out = []
        i = 0
        while i < len(data):
            rl = data[i]
            if rl == 0:
                i = (i // USIZE + 1) * USIZE
                continue
            rec = data[i:i + rl]
            out.append(dict(rec_off=i, rec_len=rl,
                            lba=struct.unpack_from('<I', rec, 2)[0],
                            size=struct.unpack_from('<I', rec, 10)[0],
                            flags=rec[25],
                            name=rec[33:33 + rec[32]]))
            i += rl
        return out, data

    def find(self, path):
        """path like 'DATA/LOCBL/BL1.TRK;1' -> (dir_lba, dir_size, rec_off, rec_len)"""
        parts = [p for p in path.split('/') if p]
        parts = [p.split(';')[0] for p in parts]
        root_lba = struct.unpack_from('<I', self.user(16), 156 + 2)[0]
        root_size = struct.unpack_from('<I', self.user(16), 156 + 10)[0]
        cur = (root_lba, root_size)
        rec_off = 0
        for idx, p in enumerate(parts):
            ents, _ = self._dir_entries(*cur)
            hit = None
            for e in ents:
                nm = e['name'].decode('latin-1')
                if nm.split(';')[0].upper() == p.upper():
                    hit = e
                    break
            if hit is None:
                return None
            rec_off = hit['rec_off']
            if idx == len(parts) - 1 or hit['flags'] & 2 == 0:
                return dict(dir_lba=cur[0], dir_size=cur[1], rec_off=rec_off,
                            rec_len=hit['rec_len'], lba=hit['lba'], size=hit['size'])
            cur = (hit['lba'], hit['size'])
        return None

    def patch_extent(self, dir_lba, rec_off, new_lba, new_size):
        """Directory records store every multi-byte field twice: LE then BE.

        `rec_off` is an offset into the *concatenated* user data of the
        directory, so it has to be translated back into a real image offset.
        A naive `dir_lba * SECTOR + UDATA + rec_off` ignores the 304-byte
        header of every sector after the first and silently writes into the
        wrong place whenever the record is past the first 2048 bytes.
        """
        sec = dir_lba + rec_off // USIZE
        within = rec_off % USIZE
        base = sec * SECTOR + UDATA + within
        with open(self.path, 'r+b') as f:
            f.seek(base + 2)
            f.write(struct.pack('<I', new_lba) + struct.pack('>I', new_lba))
            f.seek(base + 10)
            f.write(struct.pack('<I', new_size) + struct.pack('>I', new_size))

    def patch_volume_space(self, n_sectors):
        with open(self.path, 'r+b') as f:
            f.seek(16 * SECTOR + UDATA + 80)
            f.write(struct.pack('<I', n_sectors) + struct.pack('>I', n_sectors))

    def append_sectors(self, n):
        """Grow the image by n blank MODE2/Form1 sectors.

        Blank means "zero user data", NOT "zero bytes". A real optical sector
        always carries a 12-byte sync pattern, a BCD MSF address, the mode byte
        and an 8-byte subheader; the emulated drive rejects sectors that lack
        them. The first relocation attempt appended all-zero 2352-byte blocks
        and the game silently never read the relocated file.
        """
        blanks = b''.join(_mode2_sector(self.sectors + k) for k in range(n))
        with open(self.path, 'ab') as f:
            f.write(blanks)
        self.sectors += n
        self.size += len(blanks)
        return self.sectors - n

    def read_file(self, entry):
        n = (entry['size'] + USIZE - 1) // USIZE
        return self.user(entry['lba'], n)[:entry['size']]

    def add_file(self, dir_path: str, filename: str, data: bytes) -> int:
        """Append a new file and register its ISO9660+XA record inside dir_path."""
        d_ent = self.find(dir_path)
        if not d_ent:
            raise FileNotFoundError(f"Directory not found in ISO9660: {dir_path}")
        ents, dir_data = self._dir_entries(d_ent['lba'], d_ent['size'])
        fname = filename.upper()
        if ';' not in fname:
            fname += ';1'
        tpl_ent = next((e for e in reversed(ents) if (e['flags'] & 2) == 0), None)
        if not tpl_ent:
            raise ValueError(f"No file template record in ISO9660 directory: {dir_path}")
        tpl = dir_data[tpl_ent['rec_off']:tpl_ent['rec_off'] + tpl_ent['rec_len']]
        t_nlen = tpl[32]
        xa_off = 33 + t_nlen + (1 if t_nlen % 2 == 0 else 0)
        xa_tail = tpl[xa_off:]

        need = (len(data) + USIZE - 1) // USIZE
        new_lba = self.append_sectors(need)
        self.write_file(new_lba, data)

        name_b = fname.encode('ascii')
        pad = b'\x00' if (len(name_b) % 2 == 0) else b''
        rec_len = 33 + len(name_b) + len(pad) + len(xa_tail)
        if rec_len % 2 != 0 or rec_len > 254:
            raise ValueError(f"Invalid ISO9660 record length {rec_len} for {fname}")

        rec = bytearray(rec_len)
        rec[:33] = tpl[:33]
        rec[0] = rec_len
        struct.pack_into('<I', rec, 2, new_lba)
        struct.pack_into('>I', rec, 6, new_lba)
        struct.pack_into('<I', rec, 10, len(data))
        struct.pack_into('>I', rec, 14, len(data))
        rec[25] = 0
        rec[32] = len(name_b)
        rec[33:] = name_b + pad + xa_tail

        ins_off = ents[-1]['rec_off'] + ents[-1]['rec_len']
        sec_end = (ins_off // USIZE + 1) * USIZE
        if ins_off + rec_len > sec_end:
            raise ValueError(
                f"Directory {dir_path} sector full ({ins_off} + {rec_len} > {sec_end})"
            )
        sec = d_ent['lba'] + ins_off // USIZE
        within = ins_off % USIZE
        with open(self.path, 'r+b') as f:
            f.seek(sec * SECTOR + UDATA + within)
            f.write(rec)

        self.patch_volume_space(self.sectors)
        print(f'{dir_path}/{fname}: NEW -> {new_lba}  ({len(data):,} b, {need} sectors)')
        return new_lba


def relocate(image, path, new_data=None):
    """Move one file's data to fresh sectors at the end of the image.

    The appended region is written with `write_file`, not `write_user`: every
    sector needs its own sync, MSF address and subheader, and the final sector
    must be marked EOR+EOF (0x89). Append-time all-zero blocks made the
    emulated drive treat the data as audio and the game never read it.
    """
    d = EditableDisc(image)
    ent = d.find(path)
    if not ent:
        raise SystemExit(f'{path} not found')
    data = d.read_file(ent) if new_data is None else new_data
    need = (len(data) + USIZE - 1) // USIZE
    new_lba = d.append_sectors(need)
    d.write_file(new_lba, data)
    d.patch_extent(ent['dir_lba'], ent['rec_off'], new_lba, len(data))
    d.patch_volume_space(d.sectors)
    print(f'{path}: {ent["lba"]} -> {new_lba}  ({len(data):,} b, {need} sectors)')
    print(f'  volume space now {d.sectors:,} sectors')
    return new_lba


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'info':
        d = EditableDisc(sys.argv[2])
        e = d.find(sys.argv[3])
        print(e)
    elif cmd == 'relocate':
        relocate(sys.argv[2], sys.argv[3])
