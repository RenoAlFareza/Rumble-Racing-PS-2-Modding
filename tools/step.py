"""Stepwise key driver with per-step screenshots.

Each token is one action; a screenshot is saved after every token so a key that
does nothing is visible as an unchanged hash. Fixture: PCSX2 running Rumble
Racing full-screen, keyboard pad bindings from PCSX2.ini [Pad1].

Usage: python step.py "down" "left" "k" "wait:2" ...
"""
import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keys import VK, _send, focus  # noqa: E402

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

OUT = r'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'
SRCCOPY = 0x00CC0020


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wt.DWORD), ('biWidth', wt.LONG),
                ('biHeight', wt.LONG), ('biPlanes', wt.WORD),
                ('biBitCount', wt.WORD), ('biCompression', wt.DWORD),
                ('biSizeImage', wt.DWORD), ('biXPelsPerMeter', wt.LONG),
                ('biYPelsPerMeter', wt.LONG), ('biClrUsed', wt.DWORD),
                ('biClrImportant', wt.DWORD)]


def grab_bgra(rect=None):
    """Capture the virtual screen (or `rect` = (x, y, w, h)) into a bytearray."""
    if rect:
        sx, sy, sw, sh = rect
    else:
        sx = sy = 0
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
    hdc_screen = user32.GetDC(0)
    hdc = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, sw, sh)
    gdi32.SelectObject(hdc, hbmp)
    gdi32.BitBlt(hdc, 0, 0, sw, sh, hdc_screen, sx, sy, SRCCOPY)
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = sw
    bi.biHeight = -sh          # top-down
    bi.biPlanes = 1
    bi.biBitCount = 32
    bi.biCompression = 0       # BI_RGB
    buf = ctypes.create_string_buffer(sw * sh * 4)
    gdi32.GetDIBits(hdc, hbmp, 0, sh, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc)
    user32.ReleaseDC(0, hdc_screen)
    return sw, sh, bytes(buf)


def write_png(path, w, h, bgra):
    """Minimal PNG writer, no third-party modules."""
    import struct
    import zlib
    rows = bytearray()
    stride = w * 4
    for y in range(h):
        rows.append(0)
        line = bgra[y * stride:(y + 1) * stride]
        # BGRA -> RGB
        rgb = bytearray(w * 3)
        rgb[0::3] = line[2::4]
        rgb[1::3] = line[1::4]
        rgb[2::3] = line[0::4]
        rows += rgb

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(rows), 6))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


def grab_png(path):
    w, h, bgra = grab_bgra()
    write_png(path, w, h, bgra)
    return w, h, hashlib.sha256(bgra).hexdigest()[:16]


def game_rect(hwnd):
    """Return (x, y, w, h) of a window, or None."""
    r = wt.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(r)):
        return None
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, w, h


def grab_game(path, title_part='Rumble'):
    """Focus the emulator window and capture *its client area* (not the desktop).

    A plain desktop grab silently captures whatever is on top -- during this
    session that was the chat window, which made several runs look like the game
    had frozen on a menu. Capturing the game window's own rect after forcing it
    to the foreground makes the frame unambiguous.
    """
    import winfocus

    hit = winfocus.find_window(title_part) or winfocus.find_window('PCSX2')
    if not hit:
        return grab_png(path)
    hwnd = hit['hwnd'] if isinstance(hit, dict) else hit
    winfocus.force_foreground(hwnd)
    time.sleep(0.25)
    rect = game_rect(hwnd)
    if not rect:
        return grab_png(path)
    w, h, bgra = grab_bgra(rect)
    write_png(path, w, h, bgra)
    return w, h, hashlib.sha256(bgra).hexdigest()[:16]


def tap(name, hold=0.09):
    vk, scan, ext = VK[name.lower()]
    _send(vk, scan, ext, False)
    time.sleep(hold)
    _send(vk, scan, ext, True)
    time.sleep(0.03)


def main(tokens):
    os.makedirs(OUT, exist_ok=True)
    focus()
    for i, tok in enumerate(tokens):
        tok = tok.strip()
        if not tok:
            continue
        if tok.startswith('wait:'):
            time.sleep(float(tok.split(':', 1)[1]))
            continue
        if tok == 'shot':
            p = os.path.join(OUT, 'shot%02d.png' % i)
            w, h, digest = grab_png(p)
            print('%-12s -> %s  %s' % (tok, os.path.basename(p), digest))
            continue
        if tok.startswith('hold:'):
            # hold:key:seconds - for accelerating in race
            _, key, secs = tok.split(':')
            vk, scan, ext = VK[key.lower()]
            _send(vk, scan, ext, False)
            time.sleep(float(secs))
            _send(vk, scan, ext, True)
            time.sleep(0.05)
        else:
            tap(tok)
        time.sleep(1.2)
        p = os.path.join(OUT, 'step%02d_%s.png' % (i, tok.replace(':', '_')))
        w, h, digest = grab_png(p)
        print('%-12s -> %s  %s' % (tok, os.path.basename(p), digest))


if __name__ == '__main__':
    main(sys.argv[1:])
