"""Input diagnostics: click into the window, then test key delivery.

The SendInput call succeeds at the OS level (async key state goes down), yet
the game ignores it. Two candidates: the render surface never took focus, or
PCSX2's Qt layer swallows the event. Sending a PCSX2 hotkey (F1 = save state)
tells the two apart: if a Qt toast appears, keys reach the app and the problem
is downstream in the pad/SDL binding.
"""
import ctypes
import ctypes.wintypes as wt
import sys
import time

sys.path.insert(0, __file__.rsplit('\\', 1)[0])
from keys import VK, _send, focus  # noqa: E402

user32 = ctypes.windll.user32

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD),
                ('dwFlags', wt.DWORD), ('time', wt.DWORD),
                ('dwExtraInfo', ctypes.POINTER(wt.ULONG))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.POINTER(wt.ULONG))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wt.DWORD), ('wParamL', wt.WORD), ('wParamH', wt.WORD)]


class _U(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', wt.DWORD), ('u', _U)]


def click(x, y):
    """Absolute normalised coordinates, 0..65535."""
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    nx = int(x * 65535 / max(sw - 1, 1))
    ny = int(y * 65535 / max(sh - 1, 1))
    for flags in (MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE,
                  MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP):
        inp = INPUT(type=0)
        inp.u.mi = MOUSEINPUT(nx, ny, 0, flags, 0, None)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.05)


def report():
    """What does Windows think has focus right now?"""
    hwnd = user32.GetForegroundWindow()
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    print('foreground hwnd=%d tid=%d title=%r' % (hwnd, tid, buf.value))
    fk = user32.GetFocus()
    print('  focus hwnd=%d class=%r' % (fk, _cls(fk)))
    print('  foreground thread == focus thread:',
          user32.GetWindowThreadProcessId(fk, None) == tid)
    return hwnd


def _cls(hwnd):
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, b, 256)
    return b.value


if __name__ == '__main__':
    focus()
    report()
    hwnd = user32.GetForegroundWindow()
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    cx = pt.x + (r.right - r.left) // 2
    cy = pt.y + (r.bottom - r.top) // 2
    print('client centre screen=(%d,%d)' % (cx, cy))
    click(cx, cy)
    report()
    print('--- sending F1 (PCSX2 save state hotkey) ---')
    _send(0x70, 0x3B, False, False)
    time.sleep(0.1)
    _send(0x70, 0x3B, False, True)
    time.sleep(1.5)
    print('done')
