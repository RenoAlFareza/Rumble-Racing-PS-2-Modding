"""Decide whether the collision-mesh edit actually reaches game RAM.

Two corrections over the first attempt:

1.  GrVx data starts at subchunk_offset + 16, not + 8 (the same 8-byte flags +
    16-byte bounds preamble the other gmd subchunks carry).  Sampling at +8
    yields zero raised vertices even though bump_ground raised 3325.
2.  The acceptance test must sample vertices that were actually raised.  The
    mound sits at s=40..110 m along the lap while the first 40 GrVx vertices
    are elsewhere, so retail and modded files are identical there.

A raised vertex is unambiguous evidence: if the game consumed the edited gmd
then the new Y is resident in EE RAM and the retail Y is not.
"""
import os
import struct
import subprocess
import sys
import time

import boot_trace
import keys
import mem_probe

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SLOT1 = os.path.join(os.path.expanduser('~'), 'OneDrive', 'Dokumen', 'PCSX2',
                     'sstates', 'SLES-50120 (A9908033).01.p2s')
RETAIL_GMD = os.path.join(ROOT, '02_derived', 'SE1', 'gmd_1.bin')
MOUND_GMD = os.path.join(ROOT, '02_derived', 'SE1_MOUND_gmd.bin')


def grvx_span(buf):
    """Return (data_start, count) for the GrVx vertex array."""
    pos = 0
    while pos + 8 <= len(buf):
        size = struct.unpack_from('<I', buf, pos + 4)[0]
        if size < 8:
            break
        if buf[pos:pos + 4] == b'xVrG':          # reversed 'GrVx'
            return pos + 16, (size - 16) // 16
        pos += size
    raise RuntimeError('no GrVx')


def verts(path):
    buf = open(path, 'rb').read()
    start, n = grvx_span(buf)
    return [struct.unpack_from('<3f', buf, start + i * 16) for i in range(n)]


def raised_pairs(want=24, thr=0.5):
    a = verts(RETAIL_GMD)
    b = verts(MOUND_GMD)
    assert len(a) == len(b), (len(a), len(b))
    pairs = [(a[i], b[i]) for i in range(len(a)) if abs(b[i][1] - a[i][1]) > thr]
    if not pairs:
        raise SystemExit('no raised vertices -- mound edit not present')
    step = max(1, len(pairs) // want)
    return pairs[::step][:want], len(pairs)


def probe(tag):
    keys.focus(any_of=('Rumble', 'PCSX2'))
    keys.tap('f1')
    time.sleep(2.0)
    dst = os.path.join(ROOT, '02_derived', 'ram', 'vm_%s.p2s' % tag)
    with open(SLOT1, 'rb') as src, open(dst, 'wb') as out:
        out.write(src.read())
    return dst


def main(image, wait=170.0, first=90.0, step=5.0):
    pairs, total = raised_pairs()
    print('raised vertices: %d   sampling %d' % (total, len(pairs)))
    print('first sample retail -> mound: %s -> %s' % (pairs[0][0], pairs[0][1]))

    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)
    # NOTE: boot_trace.boot_and_wait always taskkills the emulator on return,
    # so it cannot be used to merely launch.  Start the process directly.
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    boot_trace.wait_window()
    t0 = time.time()
    fired = set()
    schedule = [2] + list(range(58, 124, 6))
    n = 0
    decided = False
    while time.time() - t0 < wait:
        el = time.time() - t0
        for s in schedule:
            if s <= el < s + 1.0 and s not in fired:
                keys.focus(any_of=('Rumble', 'PCSX2'))
                keys.tap('k')
                fired.add(s)
        if el >= first and n * step < (wait - first):
            due = first + n * step
            if el >= due:
                st = probe('%02d' % n)
                n += 1
                mem = mem_probe.ee_memory(st)
                nh = sum(1 for _, new in pairs
                         if mem_probe.find(mem, [new], tol=0.01).get(new))
                oh = sum(1 for old, _ in pairs
                         if mem_probe.find(mem, [old], tol=0.01).get(old))
                print('  t=%-5.0fs  mound %2d/%d   retail %2d/%d'
                      % (el, nh, len(pairs), oh, len(pairs)))
                if nh or oh:
                    print('  DECIDED at %s' % st)
                    decided = True
                    break
        time.sleep(0.3)
    if not decided:
        print('  no sample contained SE1 collision vertices')
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)


if __name__ == '__main__':
    img = sys.argv[1] if len(sys.argv) > 1 else '02_derived/RR_mound.bin'
    main(img)
