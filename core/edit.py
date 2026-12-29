"""The text editor's side on the disk: which files can be opened, saving without touching other lines, and every older version."""
import bisect, difflib, hashlib, json, os, re
from collections import Counter
from datetime import datetime
from pathlib import Path
from core import disk, private, scan
from core.config import ARCHIVE, Problem

LIMIT = 400_000
BOM, BREAK = "\ufeff", re.compile("(\r\n|\r|\n)")

def plain(text): return BREAK.sub("\n", text)

def split(text):
    """[line, its own line break], the last one without a break."""
    p = BREAK.split(text); return [[p[i], p[i + 1] if i + 1 < len(p) else ""] for i in range(0, len(p), 2)]

def anchors(a, b):
    """Pairs of lines that are surely the same: not blank, once in each text, and in the same order."""
    ca, cb = Counter(a), Counter(b); at = {l: j for j, l in enumerate(b) if cb[l] == 1}; ends, last, before = [], [], {}
    for i, l in enumerate(a):
        if not l.strip() or ca[l] != 1 or l not in at: continue
        j = at[l]; k = bisect.bisect_left(ends, j); ends[k:k + 1] = [j]; last[k:k + 1] = [(i, j)]; before[(i, j)] = last[k - 1] if k else None   # the longest chain in order
    out, p = [], last[-1] if last else None
    while p: out.append(p); p = before[p]
    return out[::-1]

def join(old, new):
    """The new text (with \\n) as bytes for this file. Lines that didn't change keep their own line break, and so does the BOM."""
    raw = old.decode("utf-8"); bom = BOM if raw.startswith(BOM) else ""; was = split(raw[len(bom):]); now = new.split("\n"); ends = Counter(e for _, e in was if e)
    usual = ends.most_common(1)[0][0] if ends else "\n"; a = [l for l, _ in was]; keep = [None] * len(now); i0 = j0 = 0
    for i, j in [*anchors(a, now), (len(a), len(now))]:
        while i0 < i and j0 < j and a[i0] == now[j0]: keep[j0] = was[i0][1]; i0 += 1; j0 += 1
        i9, j9 = i, j
        while i9 > i0 and j9 > j0 and a[i9 - 1] == now[j9 - 1]: i9 -= 1; j9 -= 1; keep[j9] = was[i9][1]
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a[i0:i9], now[j0:j9], autojunk=False).get_opcodes():
            for k in range(min(i2 - i1, j2 - j1)) if op in ("equal", "replace") else (): keep[j0 + j1 + k] = was[i0 + i1 + k][1]
        if i < len(a) and j < len(now): keep[j] = was[i][1]
        i0, j0 = i + 1, j + 1
    out = "".join(l + ("" if i == len(now) - 1 else keep[i] or usual) for i, l in enumerate(now))
    return (bom + out).encode("utf-8")

def header(cfg, name, text):
    """What agents need at the top of a SKILL.md, and is missing. Only warns."""
    m = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(\n|$)", text, re.S); out = []
    if not m: return ["The part between the two --- lines at the top is missing or broken. Agents can't find a skill without it."]
    found = re.search(r"^name:[ \t]*(.*)$", m[1], re.M); given = found and found[1].strip().strip("\"'")
    if not given: out.append("The name is missing at the top. Agents can't find a skill without it.")
    elif given != name: out.append(f"The name at the top is \"{given}\", but the folder is called {name}. Agents may not find it.")
    about = re.search(r"^description:[ \t]*(.*(?:\n[ \t]+.*)*)", m[1], re.M)
    if not about or not re.sub(r"^[>|][+-]?", "", about[1].strip()).strip("\"' \n"): out.append("The description is missing at the top. Agents read it to decide when to use this skill.")
    return out

def lines_changed(a, b):
    ops = [o for o in difflib.SequenceMatcher(None, a.split("\n"), b.split("\n"), autojunk=False).get_opcodes() if o[0] != "equal"]
    return sum(o[4] - o[3] for o in ops), sum(o[2] - o[1] for o in ops)

def readable(data):
    if data is None: raise Problem("This file isn't there anymore, so nothing was saved. Your text is still in the window.")
    try: data.decode("utf-8")
    except UnicodeDecodeError: raise Problem("This file isn't saved as UTF-8 text anymore, so nothing was saved. Your text is still in the window.") from None

class Editor:
    """target is {"skill": name}, {"topic": name} for its index, or {"copy": code} for an old copy in the archive."""
    def __init__(self, cfg, engine): self.cfg, self.engine, self.unlocked, self.root, self.hook = cfg, engine, set(), cfg.backups / "skill-manager-history", lambda what: None

    # ---- what can be opened
    def _folder(self, t):
        """(key for the history, folder, read-only reason, locked)"""
        if not isinstance(t, dict) or len(t) != 1 or not all(isinstance(v, str) for v in t.values()): raise Problem("The app doesn't know this text. Reload the window.")
        kind, name = next(iter(t.items()))
        if kind == "skill":
            s = scan.skills(self.cfg).get(name)
            if not s: raise Problem("This skill isn't there anymore. The board will update by itself.")
            lock = self.cfg.locked(name); return name, s["folder"], None, lock and name not in self.unlocked and lock
        if kind == "copy":
            c = next((c for c in scan.archive(self.cfg) if c["code"] == name), None)
            if not c: raise Problem("This old copy isn't in the archive anymore.")
            return c["skill"], c["folder"], "Old copies can only be read. Restore it to change it.", None
        raise Problem("The app doesn't know this text. Reload the window.")
    @scan.steady
    def files(self, t):
        """The .md files of a skill, SKILL.md first."""
        name, folder, *_ = self._folder(t)
        try: all_ = disk.files(folder, private.SKIP)
        except disk.LinkInside as e: raise Problem(f"{name} has a link inside ({e}) that can lead to other folders, so the app won't open it.") from None
        found = [r for r, e in all_ if r.lower().endswith(".md") and not private.hidden(f"{name}\\{r}")]
        return [r.replace("\\", "/") for r in sorted(found, key=lambda r: (r != "SKILL.md", r != "README.md", r.count("\\"), r.lower()))]
    def _find(self, t, file):
        """(key, path, read-only reason, locked). Only names the app has just seen on the disk get through."""
        if isinstance(t, dict) and isinstance(t.get("topic"), str) and len(t) == 1:
            topics = self.cfg.topics()
            if t["topic"] not in topics: raise Problem("This topic isn't there anymore.")
            p = self.cfg.index_file(t["topic"], topics)
            if disk.is_link(p) or disk.is_link(p.parent): raise Problem("This index is a link to another place, so the app won't open it.")
            return f"index {t['topic']}", p, None, None
        name, folder, why, lock = self._folder(t)
        if not isinstance(file, str) or file not in self.files(t): raise Problem("This file isn't in the skill anymore, or the app doesn't open files like this.")
        return name, Path(folder) / file, why, lock

    def open(self, t, file):
        key, path, why, lock = self._find(t, file); data = disk.read(path)
        if data is None: raise Problem("This file isn't there anymore.")
        if why is None and len(data) > LIMIT: why = "This file is very big, so the app only shows it."
        try: text = data.decode("utf-8")
        except UnicodeDecodeError: text, why = data.decode("utf-8", "replace"), "This file isn't saved as UTF-8 text, so changing it here could damage it."
        saves = [] if "copy" in t else self._log(key, path.name if "topic" in t else file)
        return {"text": plain(text.removeprefix(BOM))[:2_000_000], "hash": disk.digest(data), "readonly": why, "locked": lock or None, "versions": len(saves), "first": "skill" in t and not self._any(key), "path": str(path)}

    def own(self, t, file):
        """What a save touches, so the app doesn't report its own change as news."""
        key, path, *_ = self._find(t, file); return key, os.path.normcase(path)
    def check(self, t, file, text):
        """Problems worth knowing before saving. They never block it."""
        return header(self.cfg, t["skill"], text) if isinstance(t, dict) and isinstance(t.get("skill"), str) and file == "SKILL.md" and isinstance(text, str) else []

    def unlock(self, name):
        """Text only, for this skill, until the app closes. Moving, archiving and updating ask cfg.locked and stay locked."""
        if not isinstance(name, str) or not self.cfg.locked(name) or name not in scan.skills(self.cfg): raise Problem("This skill isn't locked.")
        self.unlocked.add(name)

    # ---- versions
    def _place(self, key, file): return self.root / key / (hashlib.sha256(file.lower().encode()).hexdigest()[:10] + "-" + re.sub(r"[^\w.-]", "_", file)[-60:])
    def _log(self, key, file):
        data = disk.read(self._place(key, file) / "versions.json"); return json.loads(data) if data else []
    def _any(self, key): d = self.root / key; return d.is_dir() and any(d.iterdir())
    def _keep(self, folder, data):
        """A version is stored once, by its content, and never changed after."""
        os.makedirs(disk.long(folder), exist_ok=True); p = folder / f"{disk.digest(data)[:20]}.md"
        if disk.read(p) != data: disk.write(p, data)
    def _add(self, folder, log, kind, data, was):
        text = lambda b: plain(b.decode("utf-8", "replace")); more, less = lines_changed(text(was), text(data)) if was is not None else (0, 0)
        log.append({"id": len(log) + 1, "time": f"{datetime.now():%Y-%m-%d %H:%M}", "kind": kind, "hash": disk.digest(data), "more": more, "less": less}); disk.write(folder / "versions.json", json.dumps(log, indent=1).encode())

    def versions(self, t, file):
        key, path, *_ = self._find(t, file); return self._log(key, path.name if "topic" in t else file)[::-1]
    def _version(self, t, file, id_):
        key, path, *_ = self._find(t, file); name = path.name if "topic" in t else file; log = self._log(key, name); v = next((v for v in log if v["id"] == id_), None)
        data = v and disk.read(self._place(key, name) / f"{v['hash'][:20]}.md")
        if not data and not (v and data == b"") or disk.digest(data) != v["hash"]: raise Problem("This version isn't in the backup folder anymore, or it was changed there.")
        return log, v, data
    def version(self, t, file, id_):
        """An older text, and what changed in it since the version before."""
        log, v, data = self._version(t, file, id_); before = next((x for x in reversed(log) if x["id"] < id_), None); text = lambda b: plain(b.decode("utf-8", "replace").removeprefix(BOM))
        old = text(self._version(t, file, before["id"])[2]) if before else ""
        return {"text": text(data), "diff": "\n".join(difflib.unified_diff(old.split("\n"), text(data).split("\n"), lineterm="", n=2)) if before else ""}

    # ---- saving
    def save(self, t, file, text, base):
        if not isinstance(text, str) or not isinstance(base, str) or "\r" in text: raise Problem("The text didn't arrive complete. Nothing was saved. Try again.")
        try: text.encode("utf-8")
        except UnicodeEncodeError: raise Problem("There is a broken character in the text, so nothing was saved. Undo your last paste and try again.") from None
        return self._write(t, file, base, lambda now: join(now, text), "saved")
    def back(self, t, file, id_, base):
        """Going back is a new version, so nothing is lost."""
        data = self._version(t, file, id_)[2]; return self._write(t, file, base, lambda now: data, "back")

    def _conflict(self, disk_now, make):
        text = lambda b: plain(b.decode("utf-8", "replace").removeprefix(BOM)); theirs, mine = text(disk_now), text(make(disk_now))
        return {"conflict": True, "text": theirs, "hash": disk.digest(disk_now), "diff": "\n".join(difflib.unified_diff(theirs.split("\n"), mine.split("\n"), "", "", lineterm="", n=2))}
    def _write(self, t, file, base, make, kind):
        with self.engine.alone():
            if self.engine.unfinished(): raise Problem("An earlier change stopped halfway. Finish it or go back first. Your text is still in the window.")
            key, path, why, lock = self._find(t, file)
            if why: raise Problem(why)
            if lock: raise Problem(f"{key} is locked. {lock} Press Unlock first.")
            self.engine.quick_toggle(); self.cfg.guard(path); now = disk.read(path); name = path.name if "topic" in t else file
            readable(now)
            if len(now) > LIMIT: raise Problem("This file is too big to change here.")
            if disk.digest(now) != base: return self._conflict(now, make)
            new = make(now)
            if new == now: return {"hash": base}
            if len(new) > LIMIT: raise Problem(f"The text is too big: the app saves up to {LIMIT:,} bytes. Nothing was saved, and your text is still in the window.")
            if not self.cfg.backups.is_dir(): raise Problem(f"The backup folder isn't there: {self.cfg.backups}. Connect that drive and try again. Nothing was saved, and your text is still in the window.")
            try:
                folder = self._place(key, name); log = self._log(key, name); self._keep(folder, now)
                if not log or log[-1]["hash"] != base: self._add(folder, log, "outside" if log else "start", now, disk.read(folder / f"{log[-1]['hash'][:20]}.md") if log else None)
                self._keep(folder, new); self.hook("kept")
                last = disk.read(path)
                readable(last)
                if last != now: return self._conflict(last, make)
                try: disk.write(path, new, now)
                except disk.Changed: last = disk.read(path); readable(last); return self._conflict(last, make)
                self.hook("written"); self._add(folder, log, kind, new, now)
            except OSError as e: raise Problem(f"The text could not be saved ({e.strerror or e}). The file is as it was, and your text is still in the window.") from e
        return {"hash": disk.digest(new)}
