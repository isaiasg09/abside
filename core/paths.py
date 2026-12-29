"""Full paths of a moved skill that are written inside skills: finds them, and plans "Fix paths", which is its own Apply.

data/old-paths.json remembers where each moved skill used to be, so the warning stays until it is fixed or closed.
"""
import json, os, re, threading
from concurrent.futures import ThreadPoolExecutor
from core import disk, plan as planner, private, scan
from core.config import ARCHIVE, DAILY, Problem

SEP = r"(?:\\\\|\\|/)"; END = r"(?![\w-]|\.[\w-])"; LIMIT = 1_000_000
BINARY = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mov", ".webm", ".mp3", ".wav", ".woff", ".woff2", ".ttf", ".otf", ".zip", ".gz", ".pdf", ".glb", ".blend", ".exe", ".dll", ".pyc", ".ico", ".hdr", ".wasm")
MAYBE = re.compile(rb"(?:skills|skill-vault)(?:\\|/)")
_seen, _reading, _lock = {}, threading.Lock(), threading.Lock()  # {file: (size, date, whether it names a skill folder at all)}

# ---- one text
def _parts(cfg, folder): return os.path.relpath(folder, cfg.home).split(os.sep)  # shortcut: skills must be under the home folder, change this if settings.json ever puts them elsewhere

def _patterns(cfg, name, olds, daily_too):
    home = SEP.join(map(re.escape, str(cfg.home).split("\\")))
    head = rf"((?i:(?<![A-Za-z0-9]){home})|(?<![\w~.])~|\$HOME)({SEP})"
    places = [*olds, *([root / name for _, root in cfg.links] if daily_too else [])]
    bodies = "|".join(SEP.join(map(re.escape, _parts(cfg, p))) for p in places) or r"(?!)"
    return re.compile(rf"{head}(?:{bodies}){END}"), re.compile(rf"(?<![\w.-])(?:{bodies}){END}")

def replace(cfg, text, name, olds, new):
    """(new text, whether a short path is left that only a person can judge). new None: only looks. Slashes stay as they were written."""
    daily_too = any(disk.same(os.path.dirname(o), cfg.skills) for o in olds) and not (new and disk.same(os.path.dirname(new), cfg.skills))
    full, short = _patterns(cfg, name, olds, daily_too)
    rest = full.sub("", text)
    def fixed(m):
        seps = re.findall(SEP, m[0][len(m[1]):]); return m[1] + "".join((seps[i] if i < len(seps) else seps[-1]) + p for i, p in enumerate(_parts(cfg, new)))
    out = full.sub(fixed, text) if new else text
    return out, bool(short.search(rest)) or not new and rest != text

# ---- all skills
def _files(cfg):
    """[(skill, place in the skill, file)] of text files that name some skill folder. The first time takes long, later only changed files are read."""
    todo = []
    for place in (DAILY, *cfg.topics()):
        for e in scan.folders(cfg, cfg.folder(place)):
            if e.name.lower() in map(str.lower, cfg.raw["never_restore"]): continue
            try: inside = disk.files(e.path, private.SKIP)
            except (disk.LinkInside, OSError): continue
            for rel, f in inside:
                s = f.stat()
                if s.st_size <= LIMIT and not rel.lower().endswith(BINARY) and not private.hidden(f"{e.name}\\{rel}"): todo.append((e.name, rel, os.path.join(e.path, rel), s.st_size, s.st_mtime_ns))
    def look(x):
        old = _seen.get(x[2])
        if not old or old[:2] != x[3:5]:
            try: data = disk.read(x[2]) or b""
            except OSError: return False
            old = _seen[x[2]] = (*x[3:5], bool(MAYBE.search(data)) and b"\0" not in data)
        return old[2]
    with _reading, ThreadPoolExecutor(8) as ex: return [x[:3] for x, ok in zip(todo, ex.map(look, todo)) if ok]

def find(cfg, moved):
    """moved: {skill: (old folders, folder now or None)}. One entry for each file and what would change in it."""
    out = []
    for skill, rel, path in _files(cfg) if moved else ():
        data = disk.read(path)
        try: old = data.decode("utf-8")
        except (UnicodeDecodeError, AttributeError): continue
        new, names, left, gone = old, [], False, False
        for n, (olds, now) in moved.items():
            if n not in old: continue
            text, by_hand = replace(cfg, new, n, olds, now)
            if text != new or by_hand: names.append(n)
            new, left, gone = text, left or by_hand, gone or by_hand and not now
        if not names: continue
        a, b = old.split("\n"), new.split("\n"); lines = [{"line": i + 1, "old": x.strip()[:400], "new": y.strip()[:400]} for i, (x, y) in enumerate(zip(a, b)) if x != y]
        short = [{"line": i + 1, "old": x.strip()[:400]} for i, x in enumerate(b) if left and any(replace(cfg, x, n, *moved[n])[1] for n in names)]
        hand = "This skill is locked, so this file is yours to fix by hand." if cfg.locked(skill) else "The skill is in the archive, so there is no new path." if gone else "Only short paths, which can mean a folder of a project. Fix them by hand if they mean this skill." if not lines else None
        out.append({"id": f"{skill}/{rel}".replace("\\", "/"), "skill": skill, "file": rel.replace("\\", "/"), "path": path, "names": names, "lines": lines, "short": short, "hand": hand, "data": (data, new.encode())})
    return sorted(out, key=lambda f: f["id"])

def for_moves(cfg, moves):
    """What Review shows before a move: files that will have a wrong path after it. moves: {skill: (from, to)}"""
    return find(cfg, {n: ([cfg.folder(a) / n], None if b == ARCHIVE else cfg.folder(b) / n) for n, (a, b) in moves.items() if a != ARCHIVE})

# ---- the "wrong paths" mark
def _load(cfg): data = disk.read(cfg.data / "old-paths.json"); return json.loads(data) if data else {}
def _save(cfg, all_): disk.write(cfg.data / "old-paths.json", json.dumps(all_, indent=1).encode())

def note(cfg, steps):
    """After every Apply and Undo: remember the places that skills left."""
    moves = [s for s in steps if s["op"] == "move"]
    with _lock:
        all_ = _load(cfg)
        for s in moves:
            m = all_.setdefault(os.path.basename(s["to"]), {"from": [], "closed": False}); m["closed"] = False; archive = str(cfg.archive).lower()
            m["from"] = [f for f in dict.fromkeys([*m["from"], s["from"]]) if not disk.same(f, s["to"]) and not f.lower().startswith(archive)]
        for m in all_.values(): m.pop("files", None)  # must be counted again
        _save(cfg, {n: m for n, m in all_.items() if m["from"]})

def _moved(cfg, names):
    all_, here = _load(cfg), scan.skills(cfg)
    return {n: (all_[n]["from"], here[n]["folder"] if n in here else None) for n in names if n in all_}

def refresh(cfg):
    """Count the files for each moved skill. Slow the first time, so the server runs it in the background."""
    moved = _moved(cfg, _load(cfg)); found = find(cfg, moved)
    with _lock:
        all_ = _load(cfg)
        for n, (_, now) in moved.items():
            if n in all_: all_[n] |= {"files": sum(n in f["names"] for f in found), "fixable": sum(n in f["names"] and not f["hand"] for f in found), "here": now is not None}
        _save(cfg, all_)
    return marks(cfg)

def marks(cfg):
    """{skill: {"files", "can_fix", "show"}} for skills whose old paths are still written somewhere."""
    return {n: {"files": m["files"], "can_fix": m["here"] and m["fixable"] > 0, "show": not m["closed"]} for n, m in _load(cfg).items() if m.get("files")}

def close(cfg, name):
    with _lock:
        all_ = _load(cfg)
        if name in all_: all_[name]["closed"] = True; _save(cfg, all_)

def plan(cfg, names, leave_out=()):
    """The steps of Fix paths, for the engine."""
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names) or not isinstance(leave_out, (list, tuple)): raise Problem("The list isn't valid. Reload the window.")
    b = planner.Builder(cfg); found = find(cfg, _moved(cfg, names))
    for f in found:
        if not f["hand"] and f["id"] not in leave_out: b.texts[f["path"]] = list(f.pop("data")); b.watch["files"].append(f["path"])
        else: f.pop("data")
    steps = b.steps(); others = sorted({f["skill"] for f in found if not f["hand"] and f["id"] not in leave_out} - set(names))
    return {"title": f"Fix paths of {', '.join(names[:3])}", "files": found, "others": others, "lines": [], "problems": [] if steps else ["There is nothing to fix."], "steps": steps, "blobs": b.blobs, "backup": [], "watch": b.watch,
            "seen": planner.hashlib.sha256((json.dumps([names, sorted(leave_out)]) + planner.fingerprint(cfg, b.watch)).encode()).hexdigest()}
