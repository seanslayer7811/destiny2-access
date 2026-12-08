"""Log file in %LOCALAPPDATA%\\Destiny 2 Access. The previous two runs are kept."""
import os
import threading
import time

LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA", "."), "Destiny 2 Access")
LOG_PATH = os.path.join(LOG_DIR, "d2-access.log")

_lock = threading.Lock()
_file = None


def _open():
    global _file
    os.makedirs(LOG_DIR, exist_ok=True)
    prev = LOG_PATH.replace(".log", "-previous.log")
    prev2 = LOG_PATH.replace(".log", "-previous2.log")
    try:
        if os.path.exists(prev):
            os.replace(prev, prev2)
        if os.path.exists(LOG_PATH):
            os.replace(LOG_PATH, prev)
    except OSError:
        pass
    _file = open(LOG_PATH, "a", encoding="utf-8")


def log(message):
    with _lock:
        if _file is None:
            _open()
        stamp = time.strftime("%H:%M:%S")
        _file.write(f"{stamp} {message}\n")
        _file.flush()
