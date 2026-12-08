"""Move the mouse and click, the way a real mouse would (SendInput)."""
import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.windll.user32

INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("_pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def move(x, y):
    user32.SetCursorPos(int(x), int(y))


def _button(flags):
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def click(x, y):
    move(x, y)
    time.sleep(0.05)
    # A tiny wiggle so the game sees the pointer arrive and highlights the button.
    move(x + 1, y)
    time.sleep(0.03)
    move(x, y)
    time.sleep(0.05)
    _button(MOUSEEVENTF_LEFTDOWN)
    time.sleep(0.04)
    _button(MOUSEEVENTF_LEFTUP)
