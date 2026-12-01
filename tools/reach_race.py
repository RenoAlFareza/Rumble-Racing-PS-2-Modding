"""Reach a *player* race and prove which track loaded, using EE RAM.

Two lessons from this session are baked in here:

1. Pressing NOTHING does not reach a player race. The front-end falls through
   into the attract-mode demo, which plays a race on DA3 with no HUD. A
   trace confirmed it: master disc, no keys -> /DATA/LOCDA/DA3.TRK at 117.8s.
   The player's race is only reached by pressing Cross through the menus
   (language -> 1 Player -> Single Race -> car), which is why the dense
   schedules in earlier traces landed on /DATA/LOCSE/SE1.TRK.

2. Start/Enter does not confirm the language dialog. Measured frame diff
   after `enter` is 0.04 (nothing happens) and after Cross it is 149.33.

So: select the language with Cross, then press Cross on a steady cadence, and
after every press check EE RAM for the *target track's own* GrVx vertices.
RAM presence is scale-invariant ground truth: it cannot be confused with a
menu, a fade, an attract demo on a different track, or a help screen.

Usage:
    python tools/reach_race.py <image> <tag> --trk <path.TRK> \
        [--wait 170] [--step 3] [--cadence 3.0]
"""
import argparse
import os
import shutil
import sys
import time

sys.path.insert(0, 'tools')
import capture_race
import keys
import mem_probe
import menu_state
import step

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, '02_derived', 'shots')
RAM = os.path.join(ROOT, '02_derived', 'ram')
STATE_DIR = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\sstates'
SLOT1 = os.path.join(STATE_DIR, 'SLES-50120 (A9908033).01.p2s')


def verts_of(trk):
    """First 40 GrVx vertices of `trk`, read straight out of the file."""
    return capture_race.gmd_vertices(trk)


def probe(trk_verts, tag, n, t0):
    """Grab a frame + savestate, then report how many target verts are in RAM."""
    p = os.path.join(SHOTS, '_reach_%s_%02d.png' % (tag, n))
    step.grab_game(p)
    keys.press('f1')
    time.sleep(2.5)
    if not os.path.exists(SLOT1):
        return None, p
    state = os.path.join(RAM, '_reach_%s.p2s' % tag)
    shutil.copyfile(SLOT1, state)
    found, total = capture_race.track_loaded(state, trk_verts)
    print('  t=%5.1fs  target vertices %d/%d' % (time.time() - t0,
                                                found, total))
    return (found, total), p


def main(image, tag, trk, wait=170.0, step_s=3.0, cadence=3.0, schedule=None):
    trk_verts = verts_of(trk)
    if not trk_verts:
        raise SystemExit('no GrVx in %s' % trk)
    print('target: %d vertices from %s' % (len(trk_verts), trk))

    menu_state.load(image)            # proves F3 actually landed

    if schedule:
        # Sparse timed presses. A steady cadence walks into Game Options ->
        # controller configuration and parks there; the route that actually
        # reaches a player race is: Cross once for English, then Cross to skip
        # the intro, then Cross on 1 Player. Measured on this game as 2/16/28 s.
        print('sparse schedule at %s' % (schedule,))
        t0 = time.time()
        n = 0
        for want in schedule:
            while time.time() - t0 < want:
                time.sleep(0.2)
            keys.press('k')
            n += 1
            _, p = probe(trk_verts, tag, n, t0)
            done = _
            if done and done[0] == done[1]:
                return finish(tag, trk, p, time.time() - t0)
        print('schedule exhausted; polling for the track to finish loading')
        while time.time() - t0 < wait:
            time.sleep(step_s)
            n += 1
            res, p = probe(trk_verts, tag, n, t0)
            if res and res[0] == res[1]:
                return finish(tag, trk, p, time.time() - t0)
        print('never loaded %s in %.0fs' % (trk, wait))
        return None

    keys.press('k')                     # Cross confirms the language dialog
    if cadence <= 0:
        print('language chosen with Cross; pressing NOTHING (attract demo)')
    else:
        print('language chosen with Cross; pressing Cross every %.1fs'
              % cadence)

    t0 = time.time()
    n = 0
    next_press = time.time() + cadence if cadence > 0 else None
    while time.time() - t0 < wait:
        time.sleep(step_s)
        n += 1
        if next_press is not None and time.time() >= next_press:
            keys.press('k')
            next_press = time.time() + cadence
        res, p = probe(trk_verts, tag, n, t0)
        if res and res[0] == res[1]:
            return finish(tag, trk, p, time.time() - t0)
    print('never loaded %s in %.0fs' % (trk, wait))
    return None


def finish(tag, trk, frame, elapsed):
    out = os.path.join(RAM, '%s_race.p2s' % tag)
    shutil.copyfile(os.path.join(RAM, '_reach_%s.p2s' % tag), out)
    print('CONFIRMED: %s loaded at t=%.1fs' % (trk, elapsed))
    print('  frame: %s' % frame)
    print('  state: %s' % out)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('tag')
    ap.add_argument('--trk', required=True)
    ap.add_argument('--wait', type=float, default=170.0)
    ap.add_argument('--step', type=float, default=3.0)
    ap.add_argument('--cadence', type=float, default=3.0)
    ap.add_argument('--schedule', default=None,
                    help='comma-separated press times, e.g. 2,16,28')
    a = ap.parse_args()
    sched = ([float(x) for x in a.schedule.split(',')]
             if a.schedule else None)
    main(a.image, a.tag, a.trk, a.wait, a.step, a.cadence, sched)
