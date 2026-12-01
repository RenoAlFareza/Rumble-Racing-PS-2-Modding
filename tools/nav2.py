"""Interactive-ish driver: keeps PCSX2 focused and steps through screens.

Captures a half-size frame after each action so each decision is visible.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('KEYMODE', 'vk')

import nav  # noqa: E402
import step  # noqa: E402
from keys import focus  # noqa: E402


def main():
    tag = sys.argv[1]
    steps = sys.argv[2:]
    focus()
    i = 0
    for s in steps:
        kind, _, rest = s.partition(':')
        if kind == 'wait':
            time.sleep(float(rest))
            continue
        if kind == 'press':
            nav.tap(rest)
        elif kind == 'hold':
            key, secs = rest.split(':')
            from keys import VK, _send
            vk, scan, ext = VK[key]
            _send(vk, scan, ext, False)
            time.sleep(float(secs))
            _send(vk, scan, ext, True)
        elif kind == 'settle':
            nav.settle(tag)
        p = os.path.join(nav.SHOTS, '%s_%02d_%s.png' % (tag, i, rest or 'shot'))
        ow, oh, size = nav.save_scaled(p)
        print('%-16s -> %s (%dx%d)' % (s, os.path.basename(p), ow, oh))
        i += 1


if __name__ == '__main__':
    main()
