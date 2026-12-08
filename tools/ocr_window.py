"""Print what the OCR reads in the Destiny 2 window, item by item with its box.

Usage: python tools/ocr_window.py [--save]
  --save  also writes the capture to %TEMP%\\d2-capture.png
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import screen  # noqa: E402

hwnd = screen.find_window()
if not hwnd:
    sys.exit("Destiny 2 is not running")
shot = screen.capture(hwnd)
if shot is None:
    sys.exit("Could not capture the window")
rect, bgra = shot
if "--save" in sys.argv:
    from PIL import Image
    path = os.path.join(os.environ["TEMP"], "d2-capture.png")
    Image.fromarray(bgra[:, :, 2::-1]).save(path)
    print("saved", path)
print("client rect", rect)
screen.read(rect, bgra)  # load the models
t = time.perf_counter()
items = screen.read(rect, bgra)
print(f"{len(items)} items in {(time.perf_counter() - t) * 1000:.0f} ms")
for i in items:
    print(f"{i.x:5} {i.y:5} {i.w:4}x{i.h:<3} {i.text}")
