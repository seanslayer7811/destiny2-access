"""Find the Destiny 2 window, capture it, and read its text with OCR.

Nothing here touches the game process: it is a picture of the window, the
same thing streaming software takes.

Destiny 2 runs BattlEye, so this matters: the mod never opens the game
process, its memory or its files.

OCR is RapidOCR (PaddleOCR models on ONNX Runtime), as in StarCraft2 Access,
where Windows' own OCR kept missing short words on their own.
"""
import ctypes
import ctypes.wintypes as wt
import re
from dataclasses import dataclass

import mss
import numpy as np

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

# Physical pixels everywhere, so OCR boxes and mouse clicks agree.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()

GAME_EXE = "destiny2.exe"
MIN_SCORE = 0.6  # OCR confidence below this is usually artwork

kernel32 = ctypes.windll.kernel32
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [_WNDENUMPROC, wt.LPARAM]
kernel32.OpenProcess.restype = wt.HANDLE
_cached_hwnd = None


def _exe_of(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1].lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def find_window():
    """The game's main window, found by its program (destiny2.exe), not its title.

    Only the window handle and the program name are asked for: the game
    process itself is never opened for reading.
    """
    global _cached_hwnd
    if _cached_hwnd and user32.IsWindow(_cached_hwnd) and user32.IsWindowVisible(_cached_hwnd):
        return _cached_hwnd
    found = []

    def check(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4) \
                and _exe_of(hwnd) == GAME_EXE:  # 4 = GW_OWNER: skip owned popups
            r = wt.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(r))
            if r.right > 200 and r.bottom > 200:
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(_WNDENUMPROC(check), 0)
    _cached_hwnd = found[0] if found else None
    return _cached_hwnd


def is_foreground(hwnd):
    return hwnd is not None and user32.GetForegroundWindow() == hwnd


def client_rect(hwnd):
    """The window's client area in screen coordinates: (left, top, width, height)."""
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


@dataclass
class Item:
    text: str
    x: int  # screen coordinates of the box
    y: int
    w: int
    h: int
    icon: bool = False  # a picture button we named ourselves
    row: int = 0        # which visual row it sits in (set by sort_reading_order)

    @property
    def center(self):
        return self.x + self.w // 2, self.y + self.h // 2


# ---------------------------------------------------------------- capture

PW_CLIENTONLY = 1
PW_RENDERFULLCONTENT = 2


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


def _print_window(hwnd, width, height):
    """The window's own pixels, even where other windows cover it."""
    hdc_win = user32.GetDC(hwnd)
    hdc = gdi32.CreateCompatibleDC(hdc_win)
    bmp = gdi32.CreateCompatibleBitmap(hdc_win, width, height)
    old = gdi32.SelectObject(hdc, bmp)
    try:
        if not user32.PrintWindow(hwnd, hdc, PW_CLIENTONLY | PW_RENDERFULLCONTENT):
            return None
        info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0,
                                0, 0, 0, 0, 0)
        buf = np.empty((height, width, 4), dtype=np.uint8)
        lines = gdi32.GetDIBits(hdc, bmp, 0, height, buf.ctypes.data_as(ctypes.c_void_p),
                                ctypes.byref(info), 0)
        return buf if lines == height else None
    finally:
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc)
        user32.ReleaseDC(hwnd, hdc_win)


def _blank(bgra):
    return not bgra[::37, ::37, :3].any()


def capture(hwnd):
    """(rect, BGRA array) of the game window, or None when no good picture was had."""
    rect = client_rect(hwnd)
    left, top, width, height = rect
    if width <= 0 or height <= 0:
        return None
    # PrintWindow on the game sometimes hands back a black frame; try again.
    for _ in range(4):
        bgra = _print_window(hwnd, width, height)
        if bgra is not None and not _blank(bgra):
            return rect, bgra
    # Still nothing: take the screen, but only if the game is the window on it.
    if not is_foreground(hwnd):
        return None
    with mss.mss() as sct:
        shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
        return rect, np.asarray(shot, dtype=np.uint8).reshape(shot.height, shot.width, 4)


def thumbnail(bgra):
    """A tiny grey picture for telling whether the screen changed."""
    h, w = bgra.shape[:2]
    small = bgra[:: max(1, h // 90), :: max(1, w // 160), :3].astype(np.int16)
    return small.mean(axis=2)


def difference(a, b):
    """0 for the same picture; around 2 for the animated backgrounds; 10+ for a new screen."""
    if a is None or b is None or a.shape != b.shape:
        return 255.0
    return float(np.abs(a - b).mean())


# ---------------------------------------------------------------- OCR

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        # 8 threads measured twice as fast as "all cores" next to the running game.
        _engine = RapidOCR(intra_op_num_threads=8, rec_batch_num=6)
    return _engine


# Recognised text by what its box looks like. Most of a screen stays the same
# between reads, so only boxes that look new go through recognition.
_rec_cache = {}
_REC_CACHE_MAX = 4000
stats = {"boxes": 0, "recognised": 0}


def _crop_key(crop):
    h, w = crop.shape[:2]
    if h == 0 or w == 0:
        return None
    th = 16
    tw = max(1, min(256, round(w * th / h)))
    ys = (np.arange(th) * h // th)
    xs = (np.arange(tw) * w // tw)
    small = crop[ys][:, xs].mean(axis=2) // 32  # 8 grey levels
    return (w // 3, h // 3, small.astype(np.uint8).tobytes())


def _ocr(rgb):
    """[(box, text, score)] with boxes in the picture's own pixels."""
    eng = _get_engine()
    raw_h, raw_w = rgb.shape[:2]
    img, ratio_h, ratio_w = eng.preprocess(rgb)
    op_record = {"preprocess": {"ratio_h": ratio_h, "ratio_w": ratio_w}}
    img, op_record = eng.maybe_add_letterbox(img, op_record)
    dt_boxes, _ = eng.auto_text_det(img)
    if dt_boxes is None:
        return []
    boxes = eng._get_origin_points(dt_boxes, op_record, raw_h, raw_w)
    crops = eng.get_crop_img_list(img, dt_boxes)
    found = [(box, crop, _crop_key(crop)) for box, crop in zip(boxes, crops)]
    found = [f for f in found if f[2] is not None]
    if len(_rec_cache) > _REC_CACHE_MAX:
        _rec_cache.clear()
    todo = list({key: crop for _, crop, key in found if key not in _rec_cache}.items())
    if todo:
        rec_res, _ = eng.text_rec([crop for _, crop in todo], True)
        for (key, crop), res in zip(todo, rec_res):
            _rec_cache[key] = (_add_spaces(res[0], res[2], crop), float(res[1]))
    stats["boxes"], stats["recognised"] = len(found), len(todo)
    return [(box.tolist(), *_rec_cache[key]) for box, _, key in found]


SPACE_WIDTH = 0.2  # an empty stretch this wide (share of the line height) is a word gap


def _blank_runs(crop):
    """Centres (in crop pixels) of the empty stretches between letters that are
    wide enough to be word gaps. The text is whatever differs from the
    background, so light-on-dark and dark-on-light both work."""
    grey = crop.astype(np.int16).mean(axis=2)
    h, w = grey.shape
    border = np.concatenate([grey[0], grey[-1], grey[:, 0], grey[:, -1]])
    diff = np.abs(grey - np.median(border))
    peak = diff.max()
    if peak < 30:
        return []
    ink = (diff[int(h * 0.15):max(int(h * 0.85), int(h * 0.15) + 1)] > max(30, peak * 0.4)).any(axis=0)
    runs, start = [], None
    for x, has_ink in enumerate(ink):
        if not has_ink and start is None:
            start = x
        elif has_ink and start is not None:
            if start > 0 and x - start >= h * SPACE_WIDTH:
                runs.append((start + x) / 2)
            start = None
    return runs


def _add_spaces(text, info, crop):
    """Put back the spaces the OCR drops in this font ("cansafely", "toTitleScreen").

    The OCR gives each letter's position only roughly (8 pixels at a time), but
    the picture shows exactly where the gaps between words are. A space goes in
    wherever a word-sized gap sits between two letters written together.
    """
    try:
        ncols = float(info[0])
        cols = [c for word in info[2] for c in word]
        if len(cols) != len(text) or ncols <= 0:
            return text
        w = crop.shape[1]
        xs = [(c + 0.5) * w / ncols for c in cols]
        gaps = _blank_runs(crop)
    except Exception:
        return text
    if not gaps:
        return text
    out = [text[0]] if text else []
    for i in range(1, len(text)):
        a, b = text[i - 1], text[i]
        if a != " " and b != " " and any(xs[i - 1] < g < xs[i] for g in gaps):
            out.append(" ")
        out.append(b)
    return "".join(out)


def _merge_paragraphs(items):
    """Lines of one wrapped paragraph become one item, so it reads as a sentence.

    A line joins the one above when it starts at the same left edge, is the same
    size, follows closely, and the line above is long (it wrapped). Short lines
    one under another, like the entries of a menu, stay separate.
    """
    items = sorted(items, key=lambda i: (i.y, i.x))
    merged = []
    for item in items:
        for prev in reversed(merged[-6:]):
            gap = item.y - (prev.last_y + prev.last_h)
            if (abs(item.x - prev.x) <= prev.last_h * 0.6
                    and 0.75 <= item.h / prev.last_h <= 1.33
                    and -prev.last_h * 0.3 <= gap <= prev.last_h * 0.7
                    and prev.last_w >= prev.last_h * 12):
                prev.text = f"{prev.text} {item.text}"
                right = max(prev.x + prev.w, item.x + item.w)
                prev.w = right - prev.x
                prev.h = item.y + item.h - prev.y
                prev.last_y, prev.last_h, prev.last_w = item.y, item.h, item.w
                break
        else:
            item.last_y, item.last_h, item.last_w = item.y, item.h, item.w
            merged.append(item)
    return merged


def read(rect, bgra):
    """OCR a captured window. Returns Items in reading order."""
    rgb = np.ascontiguousarray(bgra[:, :, 2::-1])
    result = _ocr(rgb)
    off_x, off_y = rect[0], rect[1]
    items = []
    for box, text, score in result:
        if score < MIN_SCORE:
            continue
        text = fix_text(text.strip())
        if not _worth_reading(text):
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append(Item(text, int(min(xs)) + off_x, int(min(ys)) + off_y,
                          int(max(xs) - min(xs)), int(max(ys) - min(ys))))
    # Logos and artwork come out as very tall "text"; real text is never that big.
    if items:
        heights = sorted(i.h for i in items)
        median = heights[len(heights) // 2]
        items = [i for i in items if i.h <= median * 3]
    items = _merge_paragraphs(items)
    items += icon_items(items, rect)
    return sort_reading_order(items)


def _worth_reading(text):
    # Drop single stray glyphs that OCR finds in artwork.
    letters = sum(c.isalnum() for c in text)
    return letters >= 2 or text.isdigit()


def sort_reading_order(items):
    """Top to bottom; items whose vertical centres are close count as one row."""
    items = sorted(items, key=lambda i: i.y + i.h / 2)
    rows = []
    for item in items:
        cy = item.y + item.h / 2
        if rows:
            ref = rows[-1][0]
            if abs(cy - (ref.y + ref.h / 2)) <= max(ref.h, item.h) * 0.6:
                rows[-1].append(item)
                continue
        rows.append([item])
    ordered = []
    for n, row in enumerate(rows):
        for item in sorted(row, key=lambda i: i.x):
            item.row = n
            ordered.append(item)
    return ordered


# ---------------------------------------------------------------- icons

# Picture-only buttons, named by where they sit (none measured yet for
# Destiny 2). Positions are from a window corner in units of the window
# height, because the game's interface scales with the height.
# (label, corner, from the side, from top or bottom)
ICONS = []


def in_front_end(items):
    """StarCraft2 Access hid the front end's fixed bars; Destiny 2 has none known yet."""
    return False


def icon_items(items, rect):
    return []


# ---------------------------------------------------------------- text fixes

# Things the OCR gets wrong in this game's font.
OCR_FIXES = [
    (r"^[^\w\"'(\[]+(?=[A-Za-z])", ""),   # a key picture in front of a prompt: "@Accept"
    (r"(?<=[a-z])l(?=t\b)", "'"),         # Donlt -> Don't
    (r"\b0K\b", "OK"),
    (r",(?=[A-Za-z])", ", "),             # "Save,or" -> "Save, or"
]
# Run-together words the gap check misses. Extend as they turn up in the log.
JOINED = {
    "CROSSSAVE": "CROSS SAVE",
}


def _fix_caps(text):
    """Small capitals come out as "YOUr GUaRDIAN": a line that is nearly all
    capitals is all capitals."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) >= 4 and sum(c.isupper() for c in letters) >= len(letters) * 0.7:
        return text.upper()
    return text


def fix_text(text):
    text = _fix_caps(text)
    for pattern, repl in OCR_FIXES:
        text = re.sub(pattern, repl, text)
    return " ".join(JOINED.get(word, word) for word in text.split(" "))
