"""Capture REAL race frames with a HUD-gated wait, so timing drift can't lie.

Earlier harnesses pressed Cross on a fixed schedule. If the front-end was slow
the frame landed on a menu (car select, controller config) and the run was
silently invalid -- that produced several false "the mod does nothing" results.

This harness instead keeps pressing Cross until tools/hud.py reports that the
lap timer is on screen, then captures. So it either records actual gameplay or
raises; it never returns a menu frame.

  python race_walk.py <image> <tag> [--frames 8] [--gap 1.6] [--max 150]
                       [--enter 38] [--need 260]
  python race_walk.py --drive <image> <tag> ...   # also hold throttle
                                                  # (default: coast, so the
                                                  #  camera stays put)

Layout: 02_derived/shots/<tag>_<NN>.png, all frames guaranteed to be race HUD.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hud2 as hud
import keys
import step

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
SHOTS = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'


def kill():
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)


def launch(image):
    kill()
    subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    for _ in range(120):
        if keys.find('Rumble') or keys.find('PCSX2'):
            keys.focus()
            return True
        time.sleep(0.5)
    raise SystemExit('PCSX2 window never appeared')


def walk(image, tag, frames=8, gap=1.6, maxt=150, enter=38, need=0.55,
         drive=True):
    os.makedirs(SHOTS, exist_ok=True)
    launch(image)
    time.sleep(enter)
    keys.tap('enter')

    probe = os.path.join(SHOTS, '_probe_%s.png' % tag)
    t0 = time.time()
    press = 0
    race_at = None
    keep = []
    while time.time() - t0 < maxt:
        keys.tap('k')
        press += 1
        time.sleep(2.4)
        step.grab_png(probe)
        a, b = hud.score(probe)
        if press % 4 == 0:
            kp = os.path.join(SHOTS, '_p_%s_%02d.png' % (tag, press))
            os.replace(probe, kp)
            keep.append(kp)
            step.grab_png(probe)
        print('  press %2d t=%5.1fs lap=%.2f tot=%.2f' %
              (press, time.time() - t0, a, b))
        if hud.is_race(probe, need):
            race_at = time.time() - t0
            break
    if race_at is None:
        raise SystemExit('never reached a race HUD in %ds (pressed %d times)'
                         % (maxt, press))
    print('race HUD at t+%.1fs after %d Cross presses' % (race_at, press))

    if drive:
        vk, scan, ext = keys.VK['k']
        keys._send(vk, scan, ext, False)     # hold throttle

    out = []
    for i in range(frames):
        p = os.path.join(SHOTS, '%s_%02d.png' % (tag, i))
        step.grab_png(p)
        a, b = hud.score(p)
        out.append(p)
        print('%s_%02d  lap=%.2f tot=%.2f  %s' %
              (tag, i, a, b, 'RACE' if hud.is_race(p, need) else '??'))
        time.sleep(gap)

    if drive:
        keys._send(vk, scan, ext, True)
    try:
        os.remove(probe)
    except OSError:
        pass
    return out


if __name__ == '__main__':
    args = list(sys.argv[1:])
    drive = True
    if args and args[0] == '--drive':
        drive = True
        args = args[1:]
    if len(args) < 2:
        raise SystemExit(__doc__)
    kw = {}
    for flag, cast in (('--frames', int), ('--gap', float), ('--max', int),
                       ('--enter', int), ('--need', float)):
        if flag in args:
            i = args.index(flag)
            kw[flag[2:]] = cast(args[i + 1])
            del args[i:i + 2]
    walk(args[0], args[1], drive=drive, **kw)
