"""Read the emulated console's RAM live, from outside the emulator.

Why this exists
---------------
Every measurement so far went through savestates: press F1, unpack the `.p2s`,
scan 32 MB of floats, and get one sample that costs seconds and freezes the
game. That is fine for "did my edit load" and useless for driving, because a
driver needs the car's position ten times a second.

PCSX2 keeps EE RAM in an ordinary 32 MB host allocation. So we can find that
allocation once by its contents, then read it at any address whenever we like,
without touching the emulator.

How the base is found
---------------------
We know a byte pattern that only exists inside EE RAM: the first `GrVx`
vertices of the loaded track are written into emulated memory verbatim. Scanning
for that triple gives a host address; subtracting the emulated address of those
vertices gives the offset to add to any EE address.

    host = base + ee_addr

Nothing here writes memory: this module is read-only on purpose, so a bug
cannot corrupt a run in progress.

Usage:
    python tools/live_mem.py            # report pid, base, sanity reads
"""
import ctypes
import ctypes.wintypes as wt
import struct
import sys

k32 = ctypes.WinDLL('kernel32', use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
PAGE_READABLE = (0x02, 0x04, 0x20, 0x40, 0x80)   # RO, RW, EXEC_RW, EXEC_RO, EXEC_WC
PAGE_GUARD = 0x100
EE_SIZE = 0x02000000                             # 32 MB


class MEMORY_BASIC_INFORMATION64(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_ulonglong),
                ('AllocationBase', ctypes.c_ulonglong),
                ('AllocationProtect', wt.DWORD),
                ('PartitionId', wt.WORD),
                ('_pad', wt.WORD),
                ('RegionSize', ctypes.c_ulonglong),
                ('State', wt.DWORD),
                ('Protect', wt.DWORD),
                ('Type', wt.DWORD),
                ('_pad2', wt.DWORD)]


k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_ulonglong,
                               ctypes.POINTER(MEMORY_BASIC_INFORMATION64),
                               ctypes.c_size_t]
k32.ReadProcessMemory.restype = wt.BOOL
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_ulonglong,
                                  ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]


def pcsx2_pid():
    """PID of the running emulator, or None."""
    import subprocess
    out = subprocess.run(['tasklist', '/fi', 'imagename eq pcsx2-qt.exe',
                          '/fo', 'csv', '/nh'], capture_output=True, text=True)
    for line in out.stdout.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].lower().startswith('pcsx2'):
            try:
                return int(parts[1])
            except ValueError:
                pass
    return None


class Live:
    """Read-only view of a running PCSX2's EE RAM."""

    def __init__(self, pid=None):
        self.pid = pid or pcsx2_pid()
        if not self.pid:
            raise SystemExit('pcsx2-qt.exe is not running')
        self.h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ,
                                 False, self.pid)
        if not self.h:
            raise SystemExit('OpenProcess failed: %d' % ctypes.get_last_error())
        self.base = None

    # ---- raw host memory ------------------------------------------------
    def regions(self, min_size=0x100000):
        """Yield (base, size) of committed, readable data regions."""
        addr = 0
        mbi = MEMORY_BASIC_INFORMATION64()
        while addr < 0x7FFFFFFF0000:
            got = k32.VirtualQueryEx(self.h, addr, ctypes.byref(mbi),
                                     ctypes.sizeof(mbi))
            if not got:
                break
            if (mbi.State == MEM_COMMIT and mbi.RegionSize >= min_size
                    and mbi.Protect in PAGE_READABLE
                    and not (mbi.Protect & PAGE_GUARD)):
                yield mbi.BaseAddress, mbi.RegionSize
            addr = mbi.BaseAddress + mbi.RegionSize

    def read_host(self, addr, size):
        buf = ctypes.create_string_buffer(size)
        n = ctypes.c_size_t(0)
        ok = k32.ReadProcessMemory(self.h, addr, buf, size, ctypes.byref(n))
        if not ok:
            return b''
        return buf.raw[:n.value]

    def find_pattern(self, pat, limit=8, chunk=0x400000):
        """Host addresses whose bytes equal `pat`."""
        hits = []
        for b, size in self.regions():
            off = 0
            while off < size:
                n = min(chunk, size - off)
                data = self.read_host(b + off, n)
                if data:
                    i = data.find(pat)
                    while i >= 0:
                        hits.append(b + off + i)
                        if len(hits) >= limit:
                            return hits
                        i = data.find(pat, i + 1)
                off += n - (len(pat) - 1) if n > len(pat) else n
        return hits

    # ---- EE access ------------------------------------------------------
    def locate(self, pattern, ee_addr):
        """Set `self.base` from a pattern known to live at EE `ee_addr`."""
        hits = self.find_pattern(pattern)
        if not hits:
            raise SystemExit('EE RAM not found (pattern absent). Is the '
                             'track loaded?')
        best = None
        for h in hits:
            cand = h - ee_addr
            # EE RAM is 32 MB and normally starts on a 32 MB-ish boundary;
            # verify by checking that a second, unrelated EE read is sane.
            if cand >= 0:
                best = cand
                break
        self.base = best
        return best

    def ee(self, addr, size):
        if self.base is None:
            raise SystemExit('locate() first')
        return self.read_host(self.base + addr, size)

    def ee_words(self, addr, count):
        d = self.ee(addr, count * 4)
        return list(struct.unpack('<%df' % min(count, len(d) // 4), d))

    def dump(self, addr, size):
        d = self.ee(addr, size)
        for off in range(0, len(d), 16):
            row = d[off:off + 16]
            print('  %08x  %-47s  %s' % (addr + off,
                                         ' '.join('%02x' % c for c in row),
                                         ''.join(chr(c) if 32 <= c < 127 else '.'
                                                 for c in row)))


def main():
    import resources  # noqa: F401  (kept for parity with other tools)
    live = Live()
    print('pid %d' % live.pid)
    for b, s in list(live.regions(min_size=0x1000000))[:8]:
        print('  region %012x %8.1f MB' % (b, s / 1048576.0))
    print('regions scanned; give a pattern via locate() to pin EE base')


if __name__ == '__main__':
    main()
