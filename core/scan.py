"""Reads the disk: skills and where they live, health problems, old copies in the archive, and what changed since last time. Changes nothing."""
import csv, functools, hashlib, io, os, re, time
from datetime import datetime
from pathlib import Path
from core import disk, indexes
from core.config import ARCHIVE, DAILY, Problem

def steady(read):
    """Another program can move a folder while it is being read. Then the whole read starts again."""
    @functools.wraps(read)
    def work(*a, **k):
        for wait in (.02, .05, .1, .2, .4, .8, None):
            try: return read(*a, **k)
            except FileNotFoundError:
                if wait is None: raise Problem("Another program is moving skills right now. Wait a moment and try again.") from None
                time.sleep(wait)
    return work

_heads = {}  # {path: (size, date, description)}, so a file is read again only when it changed

def _description(cfg, file):
    try: s = os.lstat(file)
    except OSError: return None
    if disk.is_link(file): return None
    key = str(file); old = _heads.get(key)
    if old and old[:2] == (s.st_size, s.st_mtime_ns): return old[2]
    text = (disk.read(file) or b"").decode("utf-8", "replace")
    _heads[key] = (s.st_size, s.st_mtime_ns, cfg.description(text))
    return _heads[key][2]

def folders(cfg, root):
    """Skill folders of one place, without links and things that aren't skills."""
    if not root.is_dir(): return []
    return sorted((e for e in os.scandir(root) if e.is_dir() and not disk.is_link(e.path) and not cfg.ignored(e.name)), key=lambda e: e.name)

def entry(cfg, name, place, folder):
    folder = Path(folder); text = _description(cfg, folder / "SKILL.md"); inner = []
    if (folder / "skills").is_dir() and not disk.is_link(folder / "skills"):
        inner = sorted(e.name for e in os.scandir(folder / "skills") if e.is_dir() and not disk.is_link(e.path) and os.path.isfile(e.path + "/SKILL.md"))
    if text is None:
        if not inner: inner = sorted(e.name for e in os.scandir(folder) if e.is_dir() and not disk.is_link(e.path) and os.path.isfile(e.path + "/SKILL.md"))
        text = f"A pack with {len(inner)} skills inside: {', '.join(inner)}." if inner else "This folder has no SKILL.md."
    return {"name": name, "place": place, "folder": str(folder), "description": text, "inner": inner, "pack": bool(inner), "locked": cfg.locked(name)}

@steady
def everything(cfg):
    """Every skill folder, also when a name exists twice."""
    return [entry(cfg, e.name, place, e.path) for place in (DAILY, *cfg.topics()) for e in folders(cfg, cfg.folder(place))]

def skills(cfg):
    out = {}
    for s in everything(cfg): out.setdefault(s["name"], s)
    return out

def link_state(cfg, name, folder):
    """[(agent, link, "good" | "missing" | "broken" | "folder")] for a skill of the daily list."""
    out = []
    for agent, root in cfg.links:
        p = root / name
        out.append((agent, p, "missing" if not disk.there(p) else "folder" if not disk.is_link(p) else "good" if disk.points_to(p, folder) else "broken"))
    return out

@steady
def health(cfg, found):
    topics, out, all_ = cfg.topics(), [], everything(cfg)
    def add(kind, skill, place, text): out.append({"kind": kind, "skill": skill, "place": place, "text": text})
    seen, told = {}, set()
    for s in all_:
        low = s["name"].lower()
        if low in seen: add("two places", s["name"], s["place"], f"{s['name']} is in {cfg.label(seen[low], topics)} and in {cfg.label(s['place'], topics)}. Agents may read the wrong one.")
        seen.setdefault(low, s["place"])
        inside = link_inside(s["folder"])
        if inside: add("link inside", s["name"], s["place"], f"{s['name']} has a link inside ({inside}) that can lead to other folders. The app won't open or move it.")
        if s["place"] == DAILY:
            for agent, p, state in link_state(cfg, s["name"], s["folder"]):
                told.add((agent, s["name"]))
                if state == "missing": add("missing link", s["name"], DAILY, f"{agent} can't see {s['name']}: its link is missing.")
                if state == "broken": add("broken link", s["name"], DAILY, f"{agent} has a link for {s['name']} that points to another place.")
                if state == "folder": add("real folder", s["name"], DAILY, f"{agent} has its own copy of {s['name']} instead of a link, so it can be an old version.")
    names = {s["name"] for s in all_}; inner = {i for s in all_ for i in s["inner"]}
    for agent, root in cfg.links:
        for e in (os.scandir(root) if root.is_dir() else ()):
            if cfg.ignored(e.name) or (agent, e.name) in told: continue
            if disk.is_link(e.path):
                if not os.path.isdir(e.path): add("broken link", e.name, DAILY, f"{agent} has a link for {e.name}, but the skill isn't there anymore.")
                elif not disk.points_to(e.path, cfg.skills / e.name): add("broken link", e.name, DAILY, f"{agent} has a link for {e.name} that doesn't lead to the daily list.")
            elif e.is_dir() and not disk.there(cfg.skills / e.name): add("real folder", e.name, DAILY, f"{agent} has its own copy of {e.name} in its skill folder, so it uses that one.")
    for t in topics:
        text = (disk.read(cfg.index_file(t, topics)) or b"").decode("utf-8", "replace")
        for s in all_:
            if s["place"] == t and not indexes.listed(text, s["name"]): add("not in index", s["name"], t, f"{s['name']} isn't in the {topics[t]['label']} index, so agents won't find it.")
        for i, n in indexes.slots(text):
            if n not in names and n not in inner: add("index line without skill", n, t, f"Line {i + 1} of the {topics[t]['label']} index names {n}, but there is no such skill.")
    return out

_links = {}
def link_inside(folder):
    """The first link inside a skill, or None. Folder dates change when an entry is added, so unchanged folders come from memory."""
    todo = [str(folder)]
    while todo:
        d = todo.pop()
        try: when = os.stat(disk.long(d)).st_mtime_ns
        except OSError: continue
        if _links.get(d, (0,))[0] != when:
            subs, bad = [], None
            with os.scandir(disk.long(d)) as es:
                for e in es:
                    if e.is_symlink() or e.is_junction(): bad = e.name; break
                    if e.is_dir(): subs.append(d + "\\" + e.name)
            _links[d] = (when, bad, subs)
        _, bad, subs = _links[d]
        if bad: return os.path.relpath(d + "\\" + bad, folder)
        todo += subs
    return None

def stamp(text):
    m = re.search(r"(\d{4}-\d\d-\d\d)(?:-(\d\d)(\d\d)\d\d(?!\d))?", text)
    return m and m[1] + (f" {m[2]}:{m[3]}" if m[2] else "")

def log_rows(cfg):
    """{folder in the archive: (date or None, origin)}. The log has two row orders: the first column says which."""
    out = {}
    for r in csv.reader(io.StringIO((disk.read(cfg.log) or b"").decode("utf-8-sig", "replace"))):
        if len(r) != 5 or r[0] == "origin": continue
        dated = re.fullmatch(r"\d{4}-\d\d-\d\d.*", r[0])
        out[os.path.normcase(r[3] if dated else r[4])] = (r[0], r[2]) if dated else (None, r[0])
    return out

@steady
def archive(cfg):
    """Every old copy that can be restored, newest first."""
    out, log = [], log_rows(cfg); never = {n.lower() for n in cfg.raw["never_restore"]}
    dirs = lambda p: [e for e in os.scandir(p) if e.is_dir() and not disk.is_link(e.path) and not cfg.ignored(e.name)]
    has = lambda e: os.path.isfile(e.path + "/SKILL.md")
    def add(e, batch, group=None):
        if cfg.locked(e.name) or e.name.lower() in never: return
        date, origin = log.get(os.path.normcase(e.path), (None, None))
        rel = os.path.relpath(e.path, cfg.archive)
        out.append({"code": hashlib.sha256(rel.lower().encode()).hexdigest()[:16], "skill": e.name, "batch": batch, "origin": origin or group or re.sub(r"-?\d{4}-\d\d-\d\d(-\d{6})?-?", " ", batch).strip(),
                    "date": stamp(batch) or date or datetime.fromtimestamp(e.stat().st_mtime).strftime("%Y-%m-%d"), "folder": e.path})
    for b in dirs(cfg.archive) if cfg.archive.is_dir() else ():
        for e in dirs(b.path):
            if has(e): add(e, b.name); continue
            kids = dirs(e.path); good = [k for k in kids if has(k)]
            if good and re.search(r"\.(agents|claude|gemini).*skills$", e.name):  # copies from a project, one level deeper
                for k in good: add(k, b.name, e.name)
            else: add(e, b.name)
    return sorted(out, key=lambda c: (c["date"], c["skill"]), reverse=True)

def snapshot(cfg):
    """A cheap picture of the setup, to notice changes made outside the app."""
    topics = cfg.topics(); out = {"skills": {}, "indexes": {}}
    for place in (DAILY, *topics):
        for e in folders(cfg, cfg.folder(place)):
            try: s = os.stat(e.path + "/SKILL.md"); mark = f"{s.st_size}-{s.st_mtime_ns}"
            except OSError: mark = ""
            links = "".join(x[2][0] for x in link_state(cfg, e.name, e.path)) if place == DAILY else ""
            out["skills"].setdefault(e.name, [place, mark, links])
    for t in topics:
        try: s = os.stat(cfg.index_file(t, topics)); out["indexes"][t] = f"{s.st_size}-{s.st_mtime_ns}"
        except OSError: out["indexes"][t] = ""
    return out

def changes(cfg, a, b):
    """Plain sentences for the difference between two pictures."""
    topics, out = cfg.topics(), []; L = lambda p: cfg.label(p, topics)
    x, y = a["skills"], b["skills"]
    for n in sorted(x.keys() | y.keys()):
        if n not in x: out.append(f"{n} was added to {L(y[n][0])}.")
        elif n not in y: out.append(f"{n} is gone from {L(x[n][0])}.")
        elif x[n][0] != y[n][0]: out.append(f"{n} moved from {L(x[n][0])} to {L(y[n][0])}.")
        elif x[n][1] != y[n][1]: out.append(f"{n} was edited or updated.")
        elif x[n][2] != y[n][2]: out.append(f"The links of {n} changed.")
    for t in b["indexes"]:
        if t not in a["indexes"]: out.append(f"The topic {L(t)} was added.")
        elif a["indexes"][t] != b["indexes"][t]: out.append(f"The {L(t)} index was edited.")
    return out

def sizes(cfg):
    """{name: bytes on the disk}, from the list of files only. None when a skill has a link inside and can't be measured."""
    out = {}
    for n, s in skills(cfg).items():
        try: out[n] = sum(e.stat(follow_symlinks=False).st_size for _, e in disk.files(s["folder"]))
        except (disk.LinkInside, OSError): out[n] = None
    return out
