"""EA SHOC LZ compressor -- inverse of tools/decompress.py.

Token grammar (re-derived from the decoder, verified by round-trip):
  literal run : b0 = 0x88 | ((n>>8)&7), b1 = n&0xFF, then n bytes     n = 1..2047
  byte repeat : b0 = 0x88 | (m<<4) | hu, b1 = reps-3
                dist = m | (hu<<3), m in 1..7, dist 1..63, reps 3..258
                (m == 0 is the literal token, so dist must not be a multiple of 8)
  copy        : b0 = (ln<<4) | ((off>>8)&0x0F), b1 = off&0xFF
                ln 0..6 -> copy_len = ln+3            (3..9)
                ln 7    -> extra byte L, copy_len = L+10   (10..265)
                off = 1..4095

Overlapping copies (off < copy_len) are supported by the decoder's word-copy
paths and mean standard periodic LZ extension: dst[i] = dst[i-off].
"""
MIN_MATCH = 3
MAX_MATCH = 265
MAX_DIST = 4095
MAX_LIT = 2047
MIN_REP = 3
MAX_REP = 258
MAX_REPD = 63
HASH_BITS = 16
HASH_SIZE = 1 << HASH_BITS
NIL = -1
HASH_MASK = HASH_SIZE - 1


def _emit_lit(out, data, start, n):
    while n > 0:
        k = min(n, MAX_LIT)
        out.append(0x88 | ((k >> 8) & 7))
        out.append(k & 0xFF)
        out += data[start:start + k]
        start += k
        n -= k


def _emit_copy(out, off, length):
    """Emit a copy of `length` bytes from distance `off`; returns leftover."""
    while length >= MIN_MATCH:
        n = min(length, MAX_MATCH)
        ln = n - 3
        if ln < 7:
            out.append((ln << 4) | ((off >> 8) & 0x0F))
            out.append(off & 0xFF)
        else:
            out.append((7 << 4) | ((off >> 8) & 0x0F))
            out.append(off & 0xFF)
            out.append(n - 10)
        length -= n
    return length


def _emit_rep(out, dist, reps):
    out.append(0x88 | ((dist & 7) << 4) | ((dist >> 3) & 7))
    out.append(reps - 3)


class _LZ:
    def __init__(self, data):
        self.d = data
        self.n = len(data)
        self.head = [NIL] * HASH_SIZE
        self.prev = [NIL] * self.n

    def h(self, i):
        d = self.d
        return ((d[i] << 10) ^ (d[i + 1] << 5) ^ d[i + 2]) & HASH_MASK

    def insert(self, i):
        if i + MIN_MATCH <= self.n:
            k = self.h(i)
            self.prev[i] = self.head[k]
            self.head[k] = i

    def find(self, i, max_chain, nice_len):
        """Best (len, off) at i.

        Overlap (off < len) is NOT usable: the decoder's word-copy paths read
        from src_start+copy_len, i.e. past the write cursor, so they only
        reproduce a plain forward copy when off >= len.
        """
        d = self.d
        n = self.n
        best_len = 0
        best_off = 0
        limit = i - MAX_DIST
        if limit < 0:
            limit = 0
        ml_max = n - i
        if ml_max > MAX_MATCH:
            ml_max = MAX_MATCH
        cand = self.head[self.h(i)]
        chain = max_chain
        while cand >= 0 and cand >= limit and chain:
            off = i - cand
            cap = ml_max if ml_max < off else off      # off >= len
            l = 0
            if cap >= MIN_MATCH and d[cand + best_len] == d[i + best_len]:
                while l < cap and d[cand + l] == d[i + l]:
                    l += 1
            if l > best_len:
                best_len = l
                best_off = off
                if l >= nice_len or l >= cap:
                    break
            cand = self.prev[cand]
            chain -= 1
        return best_len, best_off


def compress(data, level=4):
    n = len(data)
    out = bytearray()
    if n == 0:
        return bytes(out)
    lz = _LZ(data)
    max_chain = (16, 64, 192, 512, 1024)[min(max(level, 1), 5) - 1]
    nice_len = (32, 64, 128, 192, 265)[min(max(level, 1), 5) - 1]

    lit_start = 0
    i = 0
    while i < n:
        # byte-repeat run (dist must not be a multiple of 8)
        rep_len = 0
        rep_dist = 1
        if i > 0 and i + MIN_REP <= n:
            b = data[i]
            if data[i - 1] == b or True:
                run = 1
                lim = min(MAX_REP, n - i)
                while run < lim and data[i + run] == b:
                    run += 1
                if run >= MIN_REP:
                    d = 1
                    hi = min(MAX_REPD, i)
                    while d <= hi:
                        if (d & 7) and data[i - d] == b:
                            break
                        d += 1
                    if d <= hi and (d & 7):
                        rep_len, rep_dist = run, d

        best_len, best_off = (0, 0)
        if i + MIN_MATCH <= n:
            best_len, best_off = lz.find(i, max_chain, nice_len)

        if rep_len > best_len and rep_len >= MIN_REP:
            if lit_start < i:
                _emit_lit(out, data, lit_start, i - lit_start)
            k = 0
            while k < rep_len:
                r = min(rep_len - k, MAX_REP)
                if r < MIN_REP:
                    _emit_lit(out, data, i + k, rep_len - k)
                    break
                _emit_rep(out, rep_dist, r)
                k += r
            for p in range(i, i + rep_len):
                lz.insert(p)
            lit_start = i + rep_len
            i += rep_len
        elif best_len >= MIN_MATCH:
            if lit_start < i:
                _emit_lit(out, data, lit_start, i - lit_start)
            left = _emit_copy(out, best_off, best_len)
            for p in range(i, i + best_len):
                lz.insert(p)
            if left:
                _emit_lit(out, data, i + best_len - left, left)
                lit_start = n
            else:
                lit_start = i + best_len
            i += best_len
        else:
            lz.insert(i)
            i += 1

    if lit_start < n:
        _emit_lit(out, data, lit_start, n - lit_start)
    return bytes(out)


if __name__ == '__main__':
    import sys, struct, time
    sys.path.insert(0, 'tools')
    from decompress import decompress
    from resources import TrackFile

    trk = sys.argv[1] if len(sys.argv) > 1 else '02_derived/raw/DATA/LOCBL/BL1.TRK'
    tf = TrackFile(trk)
    todo = [ch for ch in tf.chunks if ch.sub == 'Rdat' and ch.meta]
    print(f'{len(todo)} LZ chunks')
    for lvl in (3, 5):
        tot_orig = tot_new = 0
        fails = []
        t0 = time.time()
        for ch in todo:
            sd = ch.payload[12:]
            out_size = struct.unpack_from('<I', sd, 0)[0]
            orig = sd[4:]
            data = decompress(orig, out_size)
            mine = compress(data, lvl)
            back = decompress(mine, out_size)
            if back != data:
                fails.append((ch.meta, len(data)))
            tot_orig += len(orig)
            tot_new += len(mine)
        print(f'  level {lvl}: orig {tot_orig:,} -> mine {tot_new:,} '
              f'({tot_new / max(tot_orig, 1) * 100:.1f}%)  fails={len(fails)}  '
              f'{time.time() - t0:.1f}s')
        for f in fails[:3]:
            print('     FAIL', f)
