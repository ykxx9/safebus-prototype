import csv
import os
import tempfile
import threading
try:
    from filelock import FileLock
except ImportError:
    _THREAD_LOCKS = {}
    class FileLock:
        def __init__(self, path):
            self._lock = _THREAD_LOCKS.setdefault(path, threading.Lock())
        def __enter__(self):
            self._lock.acquire()
            return self
        def __exit__(self, *args):
            self._lock.release()

# Each CSV has a corresponding lock file
LOCK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
if not os.path.isdir(LOCK_DIR):
    os.makedirs(LOCK_DIR, exist_ok=True)

def _lock_path(csv_path):
    return csv_path + '.lock'

def read_csv(path):
    if not os.path.exists(path):
        return []
    lock = FileLock(_lock_path(path))
    with lock:
        with open(path, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = [r for r in reader]
    # leave values as strings; boolean strings are kept as 'true'/'false'
    return rows

def write_csv(path, rows):
    # atomic write: write to temp then replace
    if rows is None:
        rows = []
    headers = []
    if rows:
        # union of keys
        keys = {}
        for r in rows:
            keys.update(dict.fromkeys(r.keys()))
        headers = list(keys)
    else:
        headers = []
    lock = FileLock(_lock_path(path))
    with lock:
        dirn = os.path.dirname(path)
        os.makedirs(dirn, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dirn)
        with os.fdopen(fd, 'w', newline='', encoding='utf-8') as f:
            if headers:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writeheader()
                for r in rows:
                    writer.writerow(r)
            else:
                f.write('')
        os.replace(tmp, path)

def append_csv(path, row):
    # read existing rows, append, write back atomically
    rows = read_csv(path)
    rows.append(row)
    write_csv(path, rows)
