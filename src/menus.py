"""Menu reader: reads the Destiny 2 window with OCR and lets you move
through the text with the arrow keys and click it with Enter.

Keys (only while the game window is in front and the reader is on):
  Up / Down        previous / next row: reads the whole row, and puts the
                   focus on the item in it nearest the one you were on
  Left / Right     previous / next item
  Home / End       first / last item
  Enter            click the item
  Ctrl+Shift+A     read everything on the screen
  Ctrl+Shift+S     read the screen again now
  Ctrl+Shift+M     menu reader on / off (off: arrows and Enter go to the game)
  Ctrl+Shift+Q     quit Destiny 2 Access

How it keeps up: a small thumbnail of the window is taken four times a
second. OCR (about 1.5 seconds) runs only when the thumbnail has changed and
then held still, so animations settle first and the arrow keys never wait.
"""
import queue
import time

import mouse
import screen
from keyhook import KeyHook
from log import log
from speech import speak

VK_RETURN, VK_HOME, VK_END = 0x0D, 0x24, 0x23
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28
VK_A, VK_M, VK_Q, VK_S = 0x41, 0x4D, 0x51, 0x53

TICK = 0.25        # seconds between thumbnails
CHANGED = 6.0      # thumbnail difference that means the screen changed
STILL = 2.5        # difference between two thumbnails in a row that means it stopped moving
SAME_SCREEN = 0.6  # share of text two reads must have in common to be one screen
CHROME_TOP = 0.035     # the front end's top tab bar...
CHROME_BOTTOM = 0.04   # ...and bottom chat bar, as a share of the window height
ANNOUNCE_MAX = 8


def _key(text):
    """Text compared loosely, so small OCR wobbles between reads don't count."""
    return "".join(c for c in text.lower() if c.isalnum())


def _overlap(a, b):
    ta, tb = {_key(i.text) for i in a}, {_key(i.text) for i in b}
    if not ta and not tb:
        return 1.0
    return len(ta & tb) / max(len(ta), len(tb))


class MenuReader:
    def __init__(self):
        self.enabled = True
        self.items = []
        self.index = 0
        self.hwnd = None
        self.rect = None
        self.commands = queue.Queue()
        self.running = True
        self.hook = KeyHook(self._on_key)
        self._read_thumb = None   # thumbnail of the picture the items came from
        self._prev_thumb = None   # the thumbnail before this one
        self._after_click = False

    # ---- keyboard (hook thread: decide fast, work elsewhere) ----

    def _on_key(self, vk, ctrl, shift, alt):
        if not screen.is_foreground(self.hwnd):
            return False
        if ctrl and shift and not alt:
            command = {VK_M: "toggle", VK_Q: "quit", VK_A: "read_all", VK_S: "rescan"}.get(vk)
            if command:
                self.commands.put(command)
                return True
            return False
        if not self.enabled or ctrl or shift or alt:
            return False
        command = {VK_LEFT: "prev", VK_RIGHT: "next", VK_UP: "row_up", VK_DOWN: "row_down",
                   VK_HOME: "first", VK_END: "last", VK_RETURN: "click"}.get(vk)
        if command:
            self.commands.put(command)
            return True
        return False

    # ---- worker thread ----

    def run(self):
        speak("Destiny 2 Access started")
        log("START menu reader")
        self.hook.start()
        while self.running:
            try:
                command = self.commands.get(timeout=TICK)
            except queue.Empty:
                command = None
            try:
                self._tick(command)
            except Exception as e:
                log(f"ERROR {type(e).__name__}: {e}")
        self.hook.stop()
        log("STOP")

    def _tick(self, command):
        hwnd = screen.find_window()
        if hwnd != self.hwnd:
            self.hwnd = hwnd
            self.items, self._read_thumb, self._prev_thumb = [], None, None
            log(f"WINDOW {hwnd}")
        if not hwnd:
            return
        if command:
            log(f"KEY {command}")
            self._do(command)
        elif self.enabled and screen.is_foreground(hwnd):
            self._watch()

    def _watch(self):
        shot = screen.capture(self.hwnd)
        if shot is None:
            return
        rect, bgra = shot
        thumb = screen.thumbnail(bgra)
        changed = screen.difference(thumb, self._read_thumb)
        still = screen.difference(thumb, self._prev_thumb)
        self._prev_thumb = thumb
        if (changed > CHANGED or self._after_click) and still < STILL:
            log(f"READ changed={changed:.1f} still={still:.1f}")
            self._after_click = False
            self._read(rect, bgra, thumb, announce=True)

    def _read(self, rect, bgra, thumb, announce):
        started = time.perf_counter()
        new_items = screen.read(rect, bgra)
        took = (time.perf_counter() - started) * 1000
        self.rect, self._read_thumb = rect, thumb
        old_items = self.items
        same = _overlap(old_items, new_items) >= SAME_SCREEN
        current = old_items[self.index] if old_items and self.index < len(old_items) else None
        self.items = new_items
        log(f"SCREEN {'same' if same else 'new'}, {len(new_items)} items in {took:.0f} ms "
            f"({screen.stats['recognised']} of {screen.stats['boxes']} boxes recognised): "
            + " | ".join(i.text for i in new_items))
        if not new_items:
            self.index = 0
            return
        if same and current is not None:
            # Same screen: keep the focus on the same text if it is still there.
            matches = [k for k, i in enumerate(new_items) if _key(i.text) == _key(current.text)]
            self.index = min(matches, key=lambda k: abs(k - self.index)) if matches \
                else min(self.index, len(new_items) - 1)
            return
        # A new screen or a dialog: say what appeared (not the bars that are always
        # there) and put the focus on it.
        old_keys = {_key(i.text) for i in old_items}
        fresh = [k for k, i in enumerate(new_items)
                 if _key(i.text) not in old_keys and not self._is_chrome(i)]
        if not fresh:
            fresh = [k for k, i in enumerate(new_items) if not self._is_chrome(i)]
        self.index = fresh[0] if fresh else 0
        if announce:
            shown = [new_items[k].text for k in fresh[:ANNOUNCE_MAX]] or [new_items[0].text]
            speak(". ".join(shown))

    def _is_chrome(self, item):
        if item.icon:
            return True
        if not self.rect or not screen.in_front_end(self.items):
            return False
        top, height = self.rect[1], self.rect[3]
        rel = (item.y + item.h / 2 - top) / height
        return rel < CHROME_TOP or rel > 1 - CHROME_BOTTOM

    def _read_now(self, announce=False):
        shot = screen.capture(self.hwnd)
        if shot is None:
            return
        rect, bgra = shot
        self._read(rect, bgra, screen.thumbnail(bgra), announce)

    def _do(self, command):
        if command == "quit":
            speak("Destiny 2 Access off")
            self.running = False
        elif command == "toggle":
            self.enabled = not self.enabled
            speak("Menu reader on" if self.enabled else "Menu reader off")
            self._read_thumb = None  # read the screen fresh when turned on
        elif command == "rescan":
            self._read_now()
            self._speak_current()
        elif command == "read_all":
            if not self.items:
                self._read_now()
            speak(". ".join(i.text for i in self.items) or "No text found")
        elif command in ("row_up", "row_down"):
            if not self.items:
                self._read_now()
            if not self.items:
                speak("No text found")
                return
            self._move_row(-1 if command == "row_up" else 1)
        elif command in ("prev", "next", "first", "last"):
            if not self.items:
                self._read_now()
            if not self.items:
                speak("No text found")
                return
            n = len(self.items)
            self.index = {"prev": (self.index - 1) % n, "next": (self.index + 1) % n,
                          "first": 0, "last": n - 1}[command]
            self._speak_current(point=True)
        elif command == "click":
            if not self.items:
                speak("No text found")
                return
            item = self.items[self.index]
            log(f"CLICK {item.text!r} at {item.center}")
            mouse.click(*item.center)
            # Read again once the screen settles, even if it barely changed
            # (a checkbox or a selected tab).
            self._after_click = True
            self._prev_thumb = None

    def _move_row(self, step):
        current = self.items[self.index]
        rows = sorted({i.row for i in self.items})
        pos = rows.index(current.row)
        target = rows[(pos + step) % len(rows)]
        members = [k for k, i in enumerate(self.items) if i.row == target]
        cx = current.center[0]
        self.index = min(members, key=lambda k: abs(self.items[k].center[0] - cx))
        mouse.move(*self.items[self.index].center)
        texts = [self.items[k].text for k in members]
        if len(texts) == 1:
            speak(texts[0])
        else:
            # The focused item first, then the rest of the row in order.
            focus = self.items[self.index].text
            rest = [t for k, t in zip(members, texts) if k != self.index]
            speak(", ".join([focus] + rest))

    def _speak_current(self, point=False):
        if not self.items:
            speak("No text found")
            return
        item = self.items[self.index]
        if point:
            mouse.move(*item.center)  # hover, like a sighted player would
        speak(f"{item.text}, {self.index + 1} of {len(self.items)}")


def already_running():
    """One reader at a time: a second one would answer every key twice."""
    import ctypes
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    main.mutex = kernel32.CreateMutexW(None, False, "Local\\Destiny2Access")
    return kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


def main():
    if already_running():
        log("Another copy is already running; this one stops")
        speak("Destiny 2 Access is already running")
        return
    reader = MenuReader()
    try:
        reader.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
