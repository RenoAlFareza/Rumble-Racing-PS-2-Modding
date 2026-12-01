"""Run the same carousel walk on TWO discs and compare track counts.

A single walk cannot distinguish "the game only has 15 tracks" from
"the walk missed one". Two discs walked by identical code, from the identical
anchor, with identical keys, can: if retail and modded both expose the same
number of distinct selections, the DA4 file changed nothing observable in the
front-end; if the modded disc exposes one more, the 16th slot works.

Only the *number of distinct name-crop states* is compared, because that is the
quantity that answers the question. Absolute frames are kept for eyeballing.

Usage:
    python tools/compare_carousel.py --a <retail.bin> <tagA> \
                                     --b <modded.bin> <tagB> [--presses 20]
"""
import argparse
import os
import sys

sys.path.insert(0, 'tools')
import carousel_verified as cv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def summarize(rows, label):
    """Number of distinct NAME states and where any non-select screen appears."""
    groups = {}
    for r in rows:
        groups.setdefault(r.get('name_grp', 0), []).append(r['n'])
    print('\n== %s ==' % label)
    print('  presses sampled : %d' % len(rows))
    print('  distinct NAME states: %d' % len(groups))
    print('  order of first appearance: %s'
          % sorted((min(v), k) for k, v in groups.items()))
    elsewhere = [r['n'] for r in rows if r['anchor_diff'] >= 32]
    print('  samples not on Track Selection: %s' % (elsewhere or 'none'))
    return len(groups)


def main(a_image, a_tag, b_image, b_tag, presses, key):
    rows_a = cv.run(a_image, a_tag, key=key, presses=presses)
    n_a = summarize(rows_a, 'retail %s' % a_tag)

    rows_b = cv.run(b_image, b_tag, key=key, presses=presses)
    n_b = summarize(rows_b, 'modded %s' % b_tag)

    print('\n================ VERDICT ================')
    print('  retail distinct states: %d' % n_a)
    print('  modded distinct states: %d' % n_b)
    if n_b > n_a:
        print('  -> the modded disc exposes MORE selections '
              '(%+d): the DA4 slot is reachable' % (n_b - n_a))
    elif n_b == n_a:
        print('  -> identical count; adding DA4.TRK did not add a selectable '
              'track (the count/list is not built from the file alone)')
    else:
        print('  -> modded disc exposes FEWER selections (%+d); '
              'something regressed' % (n_b - n_a))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--a', nargs=2, required=True, metavar=('IMAGE', 'TAG'))
    ap.add_argument('--b', nargs=2, required=True, metavar=('IMAGE', 'TAG'))
    ap.add_argument('--presses', type=int, default=20)
    ap.add_argument('--key', default='q')
    a = ap.parse_args()
    main(a.a[0], a.a[1], a.b[0], a.b[1], a.presses, a.key)
