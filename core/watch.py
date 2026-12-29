"""Notices changes made outside the app, and says them in plain words. It never writes to the skills."""
import json, os, threading, time
from datetime import datetime
from core import disk, scan

class Watcher:
    def __init__(self, cfg):
        self.cfg, self.file, self.lock, self.version, self.news, self.last = cfg, cfg.data / "last-seen.json", threading.Lock(), 1, [], 0
        try: self.old = json.loads(disk.read(self.file) or b"null")
        except ValueError: self.old = None
        self.look(True, "start")

    def look(self, now=False, kind="change"):
        """Compare the disk with the last picture. At most every 4 seconds, unless now is set."""
        with self.lock:
            if now or time.monotonic() - self.last > 4: self._take(kind)
    def absorb(self, own):
        """After the app's own change. own: its skills and files, which aren't news. The rest still is."""
        with self.lock: self._take("change", own)
    def bump(self):
        """Tell open windows to load the board again."""
        with self.lock: self.version += 1

    def _take(self, kind, own=()):
        try:
            new = scan.snapshot(self.cfg); old = self.old and {k: dict(v) for k, v in self.old.items()}; topics = self.cfg.topics()
            for k in ("skills", "indexes") if old else ():
                for n in old[k].keys() | new[k].keys():
                    if (n if k == "skills" or n not in topics else os.path.normcase(self.cfg.index_file(n, topics))) not in own: continue
                    if n in new[k]: old[k][n] = new[k][n]
                    else: del old[k][n]
            lines = scan.changes(self.cfg, old, new) if old else []
        except (OSError, ValueError, KeyError): return  # another program is in the middle of a change: look again next time
        self.last = time.monotonic()
        if new == self.old: return
        self.old = new; self.version += 1; disk.write(self.file, json.dumps(new).encode())
        if lines: self.news = self.news[-49:] + [{"id": self.version, "kind": kind, "time": f"{datetime.now():%H:%M}", "lines": lines}]
