"""Proof that looking changes nothing: runs the app's reading side on the REAL folders and compares every file before and after.
Run it by hand: python tests/readonly.py. It never applies, saves, installs or checks for updates. Private files are listed, not opened.
Not compared: the chat histories, because the agents write in them all the time (this one too). The app opens them only to read."""
import hashlib, json, os, sys, tempfile, threading, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from core import disk, private, scan
from core.config import Config, default_settings

def shot(roots):
    """{path: (size, date, hash)}. Links are written down with their target and never followed."""
    out, todo = {}, []
    def walk(p, rel, hashes):
        with os.scandir(disk.long(p)) as entries:
            for e in entries:
                r = f"{rel}\\{e.name}"; q = f"{p}\\{e.name}"
                if disk.is_link(q): out[q] = ("link", disk.target(q)); continue
                if r.lower().endswith("notebooklm\\data"): continue
                s = e.stat(follow_symlinks=False)
                if e.is_dir(): out[q] = ("folder",); walk(q, r, hashes); continue
                out[q] = (s.st_size, s.st_mtime_ns, None)
                if hashes and not private.hidden(r.lstrip("\\")): todo.append(q)
    for r, hashes in roots:
        if os.path.isfile(r): out[str(r)] = (os.path.getsize(r), os.stat(r).st_mtime_ns, hashlib.sha256(disk.read(r)).hexdigest())
        elif os.path.isdir(r): walk(str(r), "", hashes)
    def digest(q):
        with open(disk.long(q), "rb") as f: return q, hashlib.file_digest(f, "sha256").hexdigest()
    with ThreadPoolExecutor(8) as pool:
        for q, h in pool.map(digest, todo): out[q] = (*out[q][:2], h)
    return out

def main():
    app = Path(__file__).parent.parent; raw = json.loads(default_settings(app).read_text("utf-8")); tmp = tempfile.TemporaryDirectory(prefix="sm-readonly-"); raw["data"] = tmp.name + "\\data"; settings = Path(tmp.name) / "settings.json"; settings.write_text(json.dumps(raw), "utf-8"); cfg = Config(settings); os.makedirs(cfg.data, exist_ok=True)
    assert str(cfg.data).lower().startswith(tmp.name.lower()), cfg.data
    roots = [(p, p != cfg.backups) for p in (cfg.skills, cfg.vault, cfg.archive, cfg.scripts, cfg.toggle, cfg.backups, *(f for _, f in cfg.links), cfg.skill_lock, *(r["file"] for r in cfg.routers))]   # the backups: size and date only
    t = time.time(); before = shot(roots); print("Hashed: every file the app may open, except in the backups (size and date only).", flush=True); print(f"Before: {len(before)} files, folders and links, {sum(v[0] for v in before.values() if isinstance(v[0], int)) / 1e9:.2f} GB, {time.time() - t:.0f} s")
    from server import App
    a = App(cfg); board = a.board({}); found = Counter(s["place"] for s in board["skills"]); a.archive({}); a.reads["mentions"]({}); a.reads["sizes"]({}); a.undo_preview({}) if board["undo"] else None; opened = files = 0; refused = []
    for s in board["skills"]:
        a.writes["skill"]({"skill": s["name"]}); opened += 1
        try:
            for f in a.texts.files({"skill": s["name"]}): a.texts.open({"skill": s["name"]}, f); files += 1
        except Exception as e: refused.append(f"{s['name']}: {e}")
    free = next(s for s in board["skills"] if s["place"] == "daily" and not s["locked"]); topic = cfg.topics() and next(iter(cfg.topics())); lines = a.review({"changes": [{"kind": "move", "skill": free["name"], "to": topic}], "answers": {}})
    while a.jobs.get("usage", {}).get("running"): time.sleep(.5)
    use = a.usage.read(); print(f"Read: {opened} skills, {files} text files, {len(refused)} refused, a Review of one move, {len(use['rows'])} rows of use."); [print("  refused", r) for r in refused]
    ok = True
    for place in ("daily", *cfg.topics()):
        folder = cfg.folder(place); real = [e.name for e in os.scandir(folder) if e.is_dir() and not disk.is_link(e.path) and not e.name.startswith(".") and e.name != "synced"]; same = len(real) == found[place]; ok &= same; print(f"  {place}: the app shows {found[place]}, the disk has {len(real)}{'' if same else '  <-- DIFFERENT'}")
    after = shot(roots); diff = [(k, before.get(k), after.get(k)) for k in sorted({*before, *after}) if before.get(k) != after.get(k)]
    print(f"After: {len(after)} files, folders and links. Different: {len(diff)}"); [print("  changed", *d) for d in diff[:40]]; print("PROOF OK" if ok and not diff else "NOT OK"); return 0 if ok and not diff else 1

if __name__ == "__main__": code = main(); sys.stdout.flush(); os._exit(code)
