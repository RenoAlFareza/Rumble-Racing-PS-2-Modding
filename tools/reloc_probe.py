"""Does the game read a file that has been moved to fresh sectors?

Relocating a grown `.TRK` is the gateway to every geometry mod, and the earlier
attempts all failed the same way: the disc-read trace stopped after the
directory lookup and never touched the new extent. Two possible causes:

  A. the emulated drive refuses the appended sectors (header/subheader/EDC), or
  B. the game does read them but my acceptance test was looking at the wrong
     track (the attract demo loads DA3, not SE1).

This isolates (A) from (B) with a file the game *cannot* run without:
`DATA/OPENING/SPLASH1.LSC`, read on every boot at t=19.66 s. If the log shows a
read at the relocated LBA, relocation works.

Usage:
    python tools/reloc_probe.py [--file DATA/OPENING/SPLASH1.LSC;1]
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, 'tools')
import iso_edit

MASTER = '01_master/Rumble Racing (Europe) (En,Fr,De).bin'
LOG = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt'
RX = r'CDRead: Reading Sector (\d+)'


def relocate(image_target, path, out):
    shutil.copyfile(MASTER, out)
    d = iso_edit.EditableDisc(out)
    ent = d.find(path)
    if not ent:
        raise SystemExit('%s not found' % path)
    orig = d.read_file(ent)
    new_lba = iso_edit.relocate(out, path, new_data=orig)
    return dict(old=ent['lba'], old_size=ent['size'], new=new_lba,
                nbytes=len(orig))


def read_lbas():
    import re
    rx = re.compile(RX)
    out = []
    for line in open(LOG, errors='replace'):
        m = rx.search(line)
        if m:
            out.append(int(m.group(1)))
    return out


def main(path):
    out = '02_derived/RR_reloc_probe.bin'
    info = relocate(None, path, out)
    print('relocated %s: %d (size %d) -> %d'
          % (path, info['old'], info['old_size'], info['new']))

    import menu_state
    print('\nbooting the image to generate a read trace...')
    menu_state.load(out, tries=2)
    import time
    time.sleep(12.0)
    os.system('taskkill /f /im pcsx2-qt.exe >nul 2>&1')

    lbas = read_lbas()
    at_new = sum(1 for x in lbas if info['new'] <= x < info['new'] + 64)
    near_old = sum(1 for x in lbas if info['old'] <= x < info['old'] + 64)
    print('\ntotal CD reads in log: %d' % len(lbas))
    print('reads at the RELOCATED extent (%d..): %d' % (info['new'], at_new))
    print('reads at the ORIGINAL extent (%d..): %d' % (info['old'], near_old))
    if at_new:
        print('RESULT: relocation WORKS -- the drive serves the moved sectors.')
    else:
        print('RESULT: the game never reads the relocated file.')
    return at_new > 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', default='DATA/OPENING/SPLASH1.LSC;1')
    a = ap.parse_args()
    main(a.file)
