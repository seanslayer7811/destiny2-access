"""Send keys the way a keyboard would (SendInput with scan codes), for testing.

The reader's own keyboard hook sees these too, so this drives the mod as well
as the game. Only sends while Destiny 2 is the window in front.

Usage: python tools/sendkey.py KEY [KEY ...]
  KEY is a name (enter, esc, up, down, left, right, home, end, tab, space,
  f1..f12, a..z, 0..9), optionally with ctrl+/shift+/alt+, or wait:SECONDS.
  hold:KEY:SECONDS holds a key down.
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import screen  # noqa: E402

user32 = ctypes.windll.user32
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x8

# name: (virtual key, scan code, extended)
KEYS = {
    "enter": (0x0D, 0x1C, False), "esc": (0x1B, 0x01, False), "tab": (0x09, 0x0F, False),
    "space": (0x20, 0x39, False), "backspace": (0x08, 0x0E, False),
    "up": (0x26, 0x48, True), "down": (0x28, 0x50, True), "left": (0x25, 0x4B, True),
    "right": (0x27, 0x4D, True), "home": (0x24, 0x47, True), "end": (0x23, 0x4F, True),
    "pageup": (0x21, 0x49, True), "pagedown": (0x22, 0x51, True),
    "ctrl": (0x11, 0x1D, False), "shift": (0x10, 0x2A, False), "alt": (0x12, 0x38, False),
}
for n, sc in zip(range(1, 13), [0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44, 0x57, 0x58]):
    KEYS[f"f{n}"] = (0x6F + n, sc, False)
for ch, sc in zip("qwertyuiop", range(0x10, 0x1A)):
    KEYS[ch] = (ord(ch.upper()), sc, False)
for ch, sc in zip("asdfghjkl", range(0x1E, 0x27)):
    KEYS[ch] = (ord(ch.upper()), sc, False)
for ch, sc in zip("zxcvbnm", range(0x2C, 0x33)):
    KEYS[ch] = (ord(ch.upper()), sc, False)
for ch, sc in zip("1234567890", range(0x02, 0x0C)):
    KEYS[ch] = (ord(ch), sc, False)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def _send(name, up):
    vk, sc, ext = KEYS[name]
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_EXTENDEDKEY if ext else 0) | (KEYEVENTF_KEYUP if up else 0)
    inp = INPUT(type=1)
    inp.ki = KEYBDINPUT(vk, sc, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def press(chord, hold=0.06):
    parts = chord.lower().split("+")
    for p in parts:
        _send(p, False)
        time.sleep(0.02)
    time.sleep(hold)
    for p in reversed(parts):
        _send(p, True)
        time.sleep(0.02)


def main():
    hwnd = screen.find_window()
    if not hwnd:
        sys.exit("Destiny 2 is not running")
    if not screen.is_foreground(hwnd):
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.5)
        if not screen.is_foreground(hwnd):
            sys.exit("Destiny 2 is not in front; nothing sent")
    for arg in sys.argv[1:]:
        if arg.startswith("wait:"):
            time.sleep(float(arg[5:]))
        elif arg.startswith("hold:"):
            _, key, secs = arg.split(":")
            press(key, float(secs))
        else:
            press(arg)
        time.sleep(0.15)


if __name__ == "__main__":
    main()
