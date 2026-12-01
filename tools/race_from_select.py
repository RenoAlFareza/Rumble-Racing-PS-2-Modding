"""Reach a race deterministically from a Track-Selection savestate.

Why this exists
---------------
Absolute press schedules drift: the same `press at t=80,88,...` sequence reached
SE1 on the retail disc at t=141 s but overshot into Game Options -> controller
Configuration on the relocated mound disc, because boot/streaming timing differs
by a few seconds. Any comparison built on wall-clock presses is therefore
unreliable across discs.

The fix is an anchor that is *before* the track loads. The `vm_*.p2s` states
captured during the mound verification are exactly that: they sit on the Track
Selection screen with True Grits (SE1) highlighted, and they contain no `GrVx`
vertices at all (measured 0/40 for both SE1 and DA3). So loading one is safe --
it cannot freeze track RAM the way a mid-race state does -- and the only input
needed afterwards is a single Cross to confirm the selection.

Contrast with a mid-race savestate, which is NOT usable: it embeds the track's
RAM copy, so disc edits never take effect.

Usage:
    python tools/race_from_select.py <image> <tag> --trk <path.TRK> \
        [--anchor 02_derived/ram/vm_04.p2s] [--wait 90]
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, 'tools')
import capture_race
import keys
import mem_probe
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
RAM = os.path.join(ROOT, '02_derived', 'ram')
EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
STATE_DIR = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\sstates'
SLOT1 = os.path.join(STATE_DIR, 'SLES-50120 (A9908033).01.p2s')


def launch(image):
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3.0)
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    for _ in range(120):
        time.sleep(0.5)
        if keys.find('Rumble') or keys.find('PCSX2'):
            return True
    raise SystemExit('emulator window never appeared')


def load_anchor(anchor, tries=4):
    """Copy the anchor over slot 1, boot, and prove F3 actually took effect.

    An F3 that arrives before PCSX2 is ready is silently dropped; the run then
    walks the normal boot flow and lands somewhere unrelated, which reads as a
    mod failure but is a harness failure. Verification is a luminance compare
    against the state's own embedded screenshot (Screenshot.png), downscaled
    from the live window grab.
    """
    from PIL import Image
    import numpy as np

    ref = os.path.join(RAM, '_anchor_ref.png')
    if not os.path.exists(ref):
        import zipfile
        with zipfile.ZipFile(anchor) as z:
            with open(ref, 'wb') as f:
                f.write(z.read('Screenshot.png'))

    shutil.copyfile(anchor, SLOT1)
    R = np.asarray(Image.open(ref).convert('L'), dtype=np.int16)

    for k in range(tries):
        keys.press('f3')
        time.sleep(3.0)
        p = os.path.join(RAM, '_anchor_probe.png')
        step.grab_game(p)
        L = np.asarray(Image.open(p).convert('L').resize(
            (R.shape[1], R.shape[0])), dtype=np.int16)
        d = float(np.abs(L - R).mean())
        print('  f3 attempt %d: mean diff to anchor %.1f' % (k + 1, d))
        if d < 52.0:
            print('  anchor loaded (track selection screen)')
            return True
    print('  WARNING: anchor never matched; continuing anyway')
    return False


def probe(trk_verts, tag, n, t0):
    p = os.path.join(SHOTS, '_sel_%s_%02d.png' % (tag, n))
    step.grab_game(p)
    keys.press('f1')
    time.sleep(2.5)
    if not os.path.exists(SLOT1):
        return None, p
    state = os.path.join(RAM, '_sel_%s.p2s' % tag)
    shutil.copyfile(SLOT1, state)
    found, total = capture_race.track_loaded(state, trk_verts)
    print('  t=%5.1fs  target vertices %d/%d' % (time.time() - t0, found, total))
    return (found, total), p


def main(image, tag, trk, anchor, wait=90.0, step_s=3.0):
    trk_verts = capture_race.gmd_vertices(trk)
    if not trk_verts:
        raise SystemExit('no GrVx in %s' % trk)
    print('target: %d vertices from %s' % (len(trk_verts), trk))

    launch(image)
    load_anchor(anchor)

    t0 = time.time()
    keys.press('k')          # Cross confirms the highlighted track
    print('confirmed track selection; polling for the collision mesh')

    n = 0
    while time.time() - t0 < wait:
        time.sleep(step_s)
        n += 1
        res, p = probe(trk_verts, tag, n, t0)
        if res and res[0] == res[1]:
            out = os.path.join(RAM, '%s_race.p2s' % tag)
            shutil.copyfile(os.path.join(RAM, '_sel_%s.p2s' % tag), out)
            print('CONFIRMED: %s loaded at t=%.1fs' % (trk, time.time() - t0))
            print('  frame: %s' % p)
            print('  state: %s' % out)
            return out
    print('never loaded %s in %.0fs' % (trk, wait))
    return None


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--trk', required=True)
    ap.add_argument('--anchor', default=os.path.join(RAM, 'vm_04.p2s'))
    ap.add_argument('--wait', type=float, default=90.0)
    ap.add_argument('--step', type=float, default=3.0)
    a = ap.parse_args()
    main(a.image, a.tag, a.trk, a.anchor, a.wait, a.step)
