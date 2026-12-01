"""Send real scan-code keystrokes to the focused window (SDL-friendly).

SendKeys often gets ignored by SDL2/Qt apps; SendInput with KEYEVENTF_SCANCODE
produces the same hardware-level events as a physical keyboard.
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

user32 = ctypes.windll.user32

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

# 'vk' is the ONLY mode PCSX2/Qt actually receives (proven empirically):
# scancode-only events flip GetAsyncKeyState but never reach the emulated pad.
# Kept switchable in case another target behaves differently.
MODE = os.environ.get('KEYMODE', 'vk')

# virtual-key -> (scan code, extended)
VK = {
    'up': (0x26, 0x48, True),
    'down': (0x28, 0x50, True),
    'left': (0x25, 0x4B, True),
    'right': (0x27, 0x4D, True),
    'enter': (0x0D, 0x1C, False),
    'esc': (0x1B, 0x01, False),
    'space': (0x20, 0x39, False),
    'backspace': (0x08, 0x0E, False),
    'k': (0x4B, 0x25, False),   # Cross
    'l': (0x4C, 0x26, False),   # Circle
    'j': (0x4A, 0x24, False),   # Square
    'i': (0x49, 0x17, False),   # Triangle
    'q': (0x51, 0x10, False),   # L1
    'e': (0x45, 0x12, False),   # R1
    'w': (0x57, 0x11, False),
    'a': (0x41, 0x1E, False),
    's': (0x53, 0x1F, False),
    'd': (0x44, 0x20, False),
    'f1': (0x70, 0x3B, False),   # save state to selected slot
    'f2': (0x71, 0x3C, False),   # next save-state slot
    'f3': (0x72, 0x3D, False),   # load state from selected slot
    'f4': (0x73, 0x3E, False),
    'f5': (0x74, 0x3F, False),
    'f6': (0x75, 0x40, False),
    'f7': (0x76, 0x41, False),
    'f8': (0x77, 0x42, False),   # PCSX2 screenshot -> <userdir>/snaps/*.png
    'f9': (0x78, 0x43, False),
    # PCSX2 hotkeys that need shifted variants (SaveStateToSlot etc. use these)
    'shift-f2': (0x71, 0x3C, False),
    'tab': (0x09, 0x0F, False),
    'period': (0xBE, 0x34, False),
    'plus': (0xBB, 0x0D, False),
    'minus': (0xBD, 0x0C, False),
}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.POINTER(wt.ULONG))]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD),
                ('dwFlags', wt.DWORD), ('time', wt.DWORD),
                ('dwExtraInfo', ctypes.POINTER(wt.ULONG))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wt.DWORD), ('wParamL', wt.WORD),
                ('wParamH', wt.WORD)]


class _INPUTunion(ctypes.Union):
    # The union MUST carry every member: sizeof(INPUT) has to equal the
    # Windows ABI value (40 on x64, driven by MOUSEINPUT), otherwise
    # SendInput rejects the call with ERROR_INVALID_PARAMETER.
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', wt.DWORD), ('u', _INPUTunion)]


def _send(vk, scan, extended, up, mode=None):
    mode = mode or MODE
    if mode == 'scancode':
        flags = KEYEVENTF_SCANCODE
        if extended:
            flags |= KEYEVENTF_EXTENDEDKEY
        if up:
            flags |= KEYEVENTF_KEYUP
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.u.ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0,
                              dwExtraInfo=None)
    else:
        # VK mode: let Windows map the virtual key itself. Some Qt builds
        # ignore synthetic events that carry only a scan code.
        flags = 0
        if extended:
            flags |= KEYEVENTF_EXTENDEDKEY
        if up:
            flags |= KEYEVENTF_KEYUP
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.u.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0,
                              dwExtraInfo=None)
    n = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    if n != 1:
        raise OSError('SendInput failed: %d' % ctypes.get_last_error())


def tap(name, hold=0.08, gap=0.0):
    vk, scan, ext = VK[name.lower()]
    _send(vk, scan, ext, False)
    time.sleep(hold)
    _send(vk, scan, ext, True)
    if gap:
        time.sleep(gap)


def press(name, hold=0.08, title_part='Rumble'):
    """Tap a key, re-asserting focus first, and fail loudly if it slipped.

    The game window can lose the foreground mid-run (another app pops up) and
    then every synthetic key goes nowhere while the harness happily reports
    progress. Verifying immediately before each press is the only reliable
    ordering, because focus can be stolen at any time.
    """
    import winfocus

    hit = find(title_part) or find('PCSX2')
    if not hit:
        raise SystemExit('game window vanished before %r' % (name,))
    hwnd, _ = hit
    if user32.GetForegroundWindow() != hwnd:
        winfocus.force_foreground(hwnd)
    if user32.GetForegroundWindow() != hwnd:
        raise SystemExit('could not hold focus on hwnd=%d for %r' % (hwnd, name))
    tap(name, hold)
    return hwnd


def find(title_part='Rumble'):
    """Return (hwnd, title) for the first visible window matching, else None."""
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if title_part.lower() in buf.value.lower():
                found.append((hwnd, buf.value))
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def focus(title_part='Rumble', any_of=('Rumble', 'PCSX2')):
    """Focus the game window and VERIFY it actually holds the foreground.

    SetForegroundWindow can silently refuse, leaving the keys going to some
    other window; a run then looks like "the game ignored my Enter" when in
    fact the game never saw it. winfocus.force_foreground does the
    AttachThreadInput dance and confirms the result, and we prefer the window
    whose title is the game itself over a stale 'PCSX2' shell window.
    """
    import winfocus

    hit = None
    for want in (title_part,) + tuple(any_of):
        hit = find(want)
        if hit:
            break
    if not hit:
        raise SystemExit('no window matching %r' % (title_part,))
    hwnd, title = hit

    if not winfocus.force_foreground(hwnd):
        # One more chance: the game may be under a different title than the
        # first match (a stale PCSX2 window can shadow it).
        best = None
        for w in winfocus.list_windows():
            if 'rumble' in w['title'].lower():
                best = w['hwnd']
                break
        if best and best != hwnd:
            hwnd = best
            winfocus.force_foreground(hwnd)
    print('focused %r hwnd=%d fg=%d ok=%s' %
          (title, hwnd, user32.GetForegroundWindow(),
           user32.GetForegroundWindow() == hwnd))
    return hwnd


if __name__ == '__main__':
    print('sizeof(INPUT) =', ctypes.sizeof(INPUT))
    if len(sys.argv) > 1 and sys.argv[1] == 'focus':
        focus()
        sys.exit(0)
    seq = sys.argv[1]
    focus()
    for tok in seq.split(','):
        tok = tok.strip()
        if not tok:
            continue
        if tok.startswith('wait:'):
            time.sleep(float(tok.split(':', 1)[1]))
        elif tok.startswith('hold:'):
            pass
        else:
            tap(tok)
            print('tap', tok)
    time.sleep(0.6)
