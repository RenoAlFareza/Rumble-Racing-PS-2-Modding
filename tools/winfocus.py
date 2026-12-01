"""Diagnose and fix window focus for synthetic key injection.

`SetForegroundWindow` is refused by Windows when the calling process is not
already the foreground process -- it returns without error and the keys go to
whatever window really has focus. The trace line
`focused 'PCSX2 v2.8.2' hwnd=7801178 fg=394524` is exactly that failure: hwnd
and fg differ, so every tap landed somewhere else.

The fix is the documented AttachThreadInput dance: attach our input queue to
the current foreground thread, take focus, then detach. Also enumerate all
top-level windows so we can see which one is really the game.
"""
import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]


def title_of(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if not n:
        return ''
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def list_windows(visible_only=True):
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, lparam):
        vis = bool(user32.IsWindowVisible(hwnd))
        if visible_only and not vis:
            return True
        t = title_of(hwnd)
        if t:
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            out.append(dict(hwnd=hwnd, title=t, pid=pid.value,
                            fg=(hwnd == user32.GetForegroundWindow())))
        return True

    user32.EnumWindows(cb, 0)
    return out


def find_window(title_part):
    """First visible window whose title contains `title_part`, or None."""
    needle = title_part.lower()
    for w in list_windows():
        if needle in w['title'].lower():
            return w
    return None


def force_foreground(hwnd, tries=6):
    """Take the foreground with AttachThreadInput, verifying each attempt."""
    for k in range(tries):
        fg = user32.GetForegroundWindow()
        if fg == hwnd:
            return True
        fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        mine = kernel32.GetCurrentThreadId()
        attached = False
        if fg_thread and fg_thread != mine:
            attached = bool(user32.AttachThreadInput(mine, fg_thread, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.ShowWindow(hwnd, 9)          # SW_RESTORE
            ok = user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(mine, fg_thread, False)
        time.sleep(0.3)
        if user32.GetForegroundWindow() == hwnd:
            print('  force_foreground: took focus on attempt %d (ret=%s)'
                  % (k + 1, ok))
            return True
    print('  force_foreground: FAILED after %d attempts, fg=%d'
          % (tries, user32.GetForegroundWindow()))
    return False


if __name__ == '__main__':
    fg = user32.GetForegroundWindow()
    print('foreground hwnd = %d (%r)' % (fg, title_of(fg)))
    print('top-level visible windows:')
    for w in list_windows():
        print('  hwnd=%-10d pid=%-7d fg=%-5s %r'
              % (w['hwnd'], w['pid'], w['fg'], w['title']))
