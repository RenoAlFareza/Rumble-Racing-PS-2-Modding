"""Control experiment: relocate SE1.TRK with its ORIGINAL bytes.

If the track still loads, ISO relocation works and any failure in a geometry
mod is the mod's fault. If it does not load, relocation itself is broken and
no geometry mod can be tested yet.

Run: python tools/reloc_control.py [--bytes unchanged|mound]
"""
import shutil
import sys

sys.path.insert(0, 'tools')
import capture_race
import iso_edit

MASTER = '01_master/Rumble Racing (Europe) (En,Fr,De).bin'
ISO_PATH = 'DATA/LOCSE/SE1.TRK;1'
RETAIL_TRK = '02_derived/trk/DATA_LOCSE_SE1.TRK'
MOUND_TRK = '02_derived/SE1_MOUND.TRK'


def main(which='unchanged'):
    src = RETAIL_TRK if which == 'unchanged' else MOUND_TRK
    out = ('02_derived/RR_reloc_ok.bin' if which == 'unchanged'
           else '02_derived/RR_reloc_mound.bin')
    data = open(src, 'rb').read()
    print('%s: %d bytes' % (src, len(data)))

    shutil.copyfile(MASTER, out)
    iso_edit.relocate(out, ISO_PATH, new_data=data)

    # Read it straight back through the filesystem to prove the image is sane.
    d = iso_edit.EditableDisc(out)
    ent = d.find(ISO_PATH)
    got = d.read_file(ent)
    print('read back: lba=%d size=%d identical=%s'
          % (ent['lba'], ent['size'], got == data))

    print('\nsweeping for a track load...')
    capture_race.main(out, '02_derived/ram/rc_' + which, 20, 30)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'unchanged')
