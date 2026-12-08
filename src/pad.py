"""A virtual Xbox 360 controller (ViGEmBus), the way DS4Windows and Steam make one.

Destiny 2 ignores simulated keyboard and mouse input (SendInput, posted
window messages), so the mod presses buttons on a virtual controller instead.
The game sees it as a controller plugged in; nothing touches the game itself.

Needs the ViGEmBus driver (Nefarius Virtual Gamepad Emulation Bus) and
vigem\\ViGEmClient.dll.
"""
import ctypes
import os
import threading
import time

from log import log

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Buttons (XUSB_GAMEPAD_*)
DPAD_UP, DPAD_DOWN, DPAD_LEFT, DPAD_RIGHT = 0x0001, 0x0002, 0x0004, 0x0008
START, BACK = 0x0010, 0x0020
LEFT_THUMB, RIGHT_THUMB = 0x0040, 0x0080
LB, RB = 0x0100, 0x0200
A, B, X, Y = 0x1000, 0x2000, 0x4000, 0x8000


class XUSB_REPORT(ctypes.Structure):
    _fields_ = [("wButtons", ctypes.c_ushort), ("bLeftTrigger", ctypes.c_ubyte),
                ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
                ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short),
                ("sThumbRY", ctypes.c_short)]


class Pad:
    def __init__(self):
        dll = ctypes.CDLL(os.path.join(ROOT, "vigem", "ViGEmClient.dll"))
        dll.vigem_alloc.restype = ctypes.c_void_p
        dll.vigem_connect.argtypes = [ctypes.c_void_p]
        dll.vigem_connect.restype = ctypes.c_uint
        dll.vigem_target_x360_alloc.restype = ctypes.c_void_p
        dll.vigem_target_add.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        dll.vigem_target_add.restype = ctypes.c_uint
        dll.vigem_target_remove.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        dll.vigem_target_free.argtypes = [ctypes.c_void_p]
        dll.vigem_disconnect.argtypes = [ctypes.c_void_p]
        dll.vigem_free.argtypes = [ctypes.c_void_p]
        dll.vigem_target_x360_update.argtypes = [ctypes.c_void_p, ctypes.c_void_p, XUSB_REPORT]
        dll.vigem_target_x360_update.restype = ctypes.c_uint
        self._dll = dll
        self._client = dll.vigem_alloc()
        err = dll.vigem_connect(self._client)
        if err != 0x20000000:  # VIGEM_ERROR_NONE
            raise OSError(f"ViGEmBus not reachable (0x{err:08X}); is the driver installed?")
        self._target = dll.vigem_target_x360_alloc()
        err = dll.vigem_target_add(self._client, self._target)
        if err != 0x20000000:
            raise OSError(f"Could not plug in the virtual controller (0x{err:08X})")
        self._report = XUSB_REPORT()
        self._lock = threading.Lock()
        log("PAD virtual Xbox 360 controller plugged in")

    def _send(self):
        self._dll.vigem_target_x360_update(self._client, self._target, self._report)

    def press(self, button, hold=0.08):
        """Press and release a button (or several, OR-ed together)."""
        with self._lock:
            self._report.wButtons |= button
            self._send()
            time.sleep(hold)
            self._report.wButtons &= ~button & 0xFFFF
            self._send()

    def stick(self, which, x, y, seconds):
        """Hold a stick at (x, y), each -1.0 to 1.0, for a while, then let go."""
        to_short = lambda v: int(max(-1.0, min(1.0, v)) * 32767)
        with self._lock:
            if which == "left":
                self._report.sThumbLX, self._report.sThumbLY = to_short(x), to_short(y)
            else:
                self._report.sThumbRX, self._report.sThumbRY = to_short(x), to_short(y)
            self._send()
            time.sleep(seconds)
            if which == "left":
                self._report.sThumbLX = self._report.sThumbLY = 0
            else:
                self._report.sThumbRX = self._report.sThumbRY = 0
            self._send()

    def close(self):
        try:
            self._dll.vigem_target_remove(self._client, self._target)
            self._dll.vigem_target_free(self._target)
            self._dll.vigem_disconnect(self._client)
            self._dll.vigem_free(self._client)
        except Exception:
            pass


if __name__ == "__main__":
    # Test: python src/pad.py a  (plugs in, waits for the game to notice, presses A)
    import sys
    names = {"a": A, "b": B, "x": X, "y": Y, "start": START, "back": BACK, "lb": LB, "rb": RB,
             "up": DPAD_UP, "down": DPAD_DOWN, "left": DPAD_LEFT, "right": DPAD_RIGHT}
    pad = Pad()
    time.sleep(2)
    for arg in sys.argv[1:]:
        if arg.startswith("wait:"):
            time.sleep(float(arg[5:]))
        else:
            pad.press(names[arg])
            time.sleep(0.3)
    time.sleep(1)
    pad.close()
