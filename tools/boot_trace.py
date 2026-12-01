"""Clean-boot read trace: which sectors does the game actually fetch?

`menu_state.load` restores a savestate of the front-end, which deliberately
skips the intro movies -- so any relocation test driven by it sees zero reads
of `SPLASH1.LSC` either way and proves nothing.

This boots the disc from cold, presses nothing, waits for the intro to play,
then kills the emulator and counts reads inside both the original and the
relocated extent of one file.

Usage:
    python tools/boot_trace.py <image> <old_lba> <new_lba> [--wait 40]
"""
import argparse
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, 'tools')
import keys

EXE = r'C:\Program Files\PCSX2\pcsx2-qt.exe'
LOG = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt'
RX = re.compile(r'CDRead: Reading Sector (\d+)')


def wait_window(timeout=90.0):
    """Poll for the emulator window; it may still be titled 'PCSX2 v2.8.2'."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        hit = keys.find('Rumble') or keys.find('PCSX2')
        if hit:
            return hit
        time.sleep(0.5)
    return None


def boot_and_wait(image, wait=40.0, press_after=None, schedule=None):
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(3)
    try:
        os.remove(LOG)
    except OSError:
        pass
    p = subprocess.Popen([EXE, '-fullscreen', '-fastboot', image])
    # The window only becomes 'Rumble Racing' once the ELF sets its title, so
    # do not require that name here -- absence of a window is not fatal for a
    # read trace, the emulator runs regardless of focus.
    hit = wait_window()
    print('  window: %r' % (hit[1] if hit else None))
    if schedule:
        t0 = time.time()
        for want in schedule:
            while time.time() - t0 < want:
                time.sleep(0.2)
            keys.focus(any_of=('Rumble', 'PCSX2'))
            keys.tap('k')
            print('  Cross at +%.0fs' % want)
        time.sleep(max(0.0, wait - (time.time() - t0)))
    else:
        if press_after is not None:
            # The game idles on its own language dialog and reads nothing
            # further until Cross is pressed; Start/Enter does nothing there.
            time.sleep(press_after)
            keys.focus(any_of=('Rumble', 'PCSX2'))
            keys.tap('k')
            print('  pressed Cross at +%.0fs to leave the language dialog'
                  % press_after)
        time.sleep(wait)
    subprocess.run(['taskkill', '/f', '/im', 'pcsx2-qt.exe'],
                   capture_output=True)
    time.sleep(2)
    p.poll()
    return LOG


def lbas(log):
    out = []
    with open(log, errors='replace') as f:
        for line in f:
            m = RX.search(line)
            if m:
                out.append(int(m.group(1)))
    return out


def main(image, old, new, wait, span=64, press_after=None):
    log = boot_and_wait(image, wait, press_after)
    seq = lbas(log)
    at_new = sum(1 for x in seq if new <= x < new + span)
    at_old = sum(1 for x in seq if old <= x < old + span)
    print(image)
    print('  total CD reads: %d' % len(seq))
    print('  reads at original extent %d..%d : %d' % (old, old + span, at_old))
    print('  reads at relocated extent %d..%d : %d' % (new, new + span, at_new))
    if at_new:
        print('  RESULT: the drive serves relocated sectors -- RELOCATION WORKS')
    elif at_old:
        print('  RESULT: it still read the ORIGINAL extent (directory patch not seen)')
    else:
        print('  RESULT: file was not read at all in this window')
    return at_new


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('old', type=int)
    ap.add_argument('new', type=int)
    ap.add_argument('--wait', type=float, default=40.0)
    ap.add_argument('--press-after', type=float, default=None,
                    help='seconds to wait before tapping Cross on the '
                         'language dialog (needed for a cold boot)')
    a = ap.parse_args()
    main(a.image, a.old, a.new, a.wait, press_after=a.press_after)
