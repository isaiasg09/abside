"""Does a plan: checks, backup, steps, going back after a failure, recovery after a stop, and Undo.

Each step can be recognized on disk as "before" or "after", and each has a reverse. Before the first step, the backup folder holds
the skills, the old and new texts, and journal.json. A line is written before and after each step, so the next start knows where it stopped.
"""
import json, os, shutil, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from core import disk, indexes, paths, plan as planner, scan
from core.config import ARCHIVE, Problem

class Changed(Problem):
    """Something changed after Review. Nothing was done; the window shows a new Review."""
class ByHand(Problem):
    """The app stopped, because going on could overwrite newer work."""

ORDER = {"mkdir": 0, "move": 1, "unlink": 2, "link": 2, "write": 3, "log": 4, "unlog": 4, "rmdir": 5}
REVERSE = {"mkdir": "rmdir", "rmdir": "mkdir", "unlink": "link", "link": "unlink", "log": "unlog", "unlog": "log"}

def python(): return str(Path(sys.executable).with_name("python.exe"))

def run_script(cfg, file, *args, timeout=60):
    """One of the user's own scripts, with its home folder set to the one in the settings."""
    env = {**os.environ, "USERPROFILE": str(cfg.home), "HOME": str(cfg.home), "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([python(), str(file), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=Path(file).parent, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

def reverse(steps):
    out = []
    for s in reversed(steps):
        if s["op"] == "move": out.append({**s, "from": s["to"], "to": s["from"]})
        elif s["op"] == "write": out.append({**s, "old": s["new"], "new": s["old"], "old_hash": s["new_hash"], "new_hash": s["old_hash"]})
        else: out.append({**s, "op": REVERSE[s["op"]]})
    return sorted(out, key=lambda s: ORDER[s["op"]])

Untouched = disk.Changed  # the step found something else there and did nothing

def rows(s): return (b"\n" + (disk.read(s["path"]) or b"")).count(("\n" + s["row"] + "\r\n").encode())

def state(s):
    """Where one step stands on disk: "before", "after" or "other"."""
    op = s["op"]
    if op == "move":
        a, b = (os.path.isdir(s[k]) and not disk.is_link(s[k]) for k in ("from", "to"))
        return "before" if a and not disk.there(s["to"]) else "after" if b and not disk.there(s["from"]) else "other"
    if op in ("link", "unlink"):
        now = "there" if disk.points_to(s["path"], s["target"]) else "other" if disk.there(s["path"]) else "gone"
        return "other" if now == "other" else "after" if (now == "there") == (op == "link") else "before"
    if op == "write":
        now = disk.digest(disk.read(s["path"])); return "before" if now == s["old_hash"] else "after" if now == s["new_hash"] else "other"
    if op in ("log", "unlog"):
        n = rows(s); return "other" if n > 1 else "after" if (n == 1) == (op == "log") else "before"
    if op == "mkdir": return "before" if not disk.there(s["path"]) else "after" if os.path.isdir(s["path"]) else "other"
    return "after" if not disk.there(s["path"]) else "before" if os.path.isdir(s["path"]) and not os.listdir(s["path"]) else "other"

def what(s): return s.get("path") or s["from"]

def check(steps):
    """Whether these steps can run one after another from here. Returns the first obstacle in plain words, or None."""
    key = lambda p: os.path.normcase(os.path.abspath(p)); gone, made = set(), set()
    exists = lambda p: key(p) in made or disk.there(p) and key(p) not in gone
    for s in steps:
        op = s["op"]
        if op == "move":
            if not exists(s["from"]) or key(s["from"]) not in made and (not os.path.isdir(s["from"]) or disk.is_link(s["from"])): return f"The folder {s['from']} isn't there anymore."
            if exists(s["to"]): return f"There is already something in {s['to']}."
            if not exists(os.path.dirname(s["to"])): return f"The folder {os.path.dirname(s['to'])} isn't there."
            for p, a, b in ((s["from"], gone, made), (s["to"], made, gone)): a.add(key(p)); b.discard(key(p))
        elif op == "mkdir":
            if exists(s["path"]): return f"There is already something in {s['path']}."
            made.add(key(s["path"]))
        elif op == "rmdir":
            if disk.there(s["path"]) and (not os.path.isdir(s["path"]) or disk.is_link(s["path"])): return f"There is something else in {s['path']}."
            if os.path.isdir(s["path"]) and any(key(os.path.join(s["path"], n)) not in gone for n in os.listdir(s["path"])): return f"There is something new in {s['path']}."
        elif op in ("link", "unlink"):
            if state(s) == "other": return f"{s['path']} was changed by another program."
        elif op == "write":
            if state(s) != "before": return f"{s['path']} was changed by another program."
        elif rows(s) > 1: return "The archive log has the same row twice."
    return None

class Engine:
    def __init__(self, cfg, hook=lambda *a: None):
        self.cfg, self.hook, self.lock, self.file = cfg, hook, threading.Lock(), cfg.data / "history.json"
        for h in (all_ := self.history()):
            if h["status"] == "preparing": h["status"] = "cancelled"; self._save(all_)

    # ---- the list of what was done
    def history(self):
        data = disk.read(self.file); return json.loads(data) if data else []
    def _save(self, all_): disk.write(self.file, json.dumps(all_[-200:], ensure_ascii=False, indent=1).encode())
    def _mark(self, id_, **new):
        all_ = self.history()
        for h in all_:
            if h["id"] == id_: h.update(new)
        self._save(all_)

    def unfinished(self):
        """The Apply that stopped halfway, with what can be done about it."""
        h = next((h for h in self.history() if h["status"] in ("open", "going back", "by hand")), None)
        if not h: return None
        return {**h, "folder": str(self.cfg.backups / h["id"]), "choices": {"open": ["finish", "back"], "going back": ["back"], "by hand": []}[h["status"]]}

    def busy(self): return self.lock.locked()
    def alone(self):
        engine = self
        class Alone:
            def __enter__(self):
                if not engine.lock.acquire(blocking=False): raise Problem("The app is still doing another change. Wait until it finishes, then try again.")
            def __exit__(self, *a): engine.lock.release()
        return Alone()

    OLD = "Your skills are switched to the old setup. Switch back to \"vault\" with SKILL-TOGGLE first. Nothing was changed."
    def quick_toggle(self):
        """For saving a text: the same sign toggle.py looks at, without the second it takes to start it. shortcut: knows where toggle.py keeps its state, use _toggle if that changes."""
        if disk.there(self.cfg.toggle.parent / "store/state.json"): raise Problem(self.OLD)
    def _toggle(self):
        try: out = run_script(self.cfg, self.cfg.toggle, "status").stdout
        except (OSError, subprocess.TimeoutExpired): out = ""
        if "Current setup: vault" in out: return
        if "Current setup: before" in out: raise Problem(self.OLD)
        raise Problem("The app couldn't check which setup is on (toggle.py didn't answer). Nothing was changed.")

    # ---- Apply
    def apply(self, changes, answers, seen): return self.run(lambda stamp: planner.build(self.cfg, changes, answers, stamp), seen, "apply")

    def run(self, build, seen, kind, of=None):
        """build(stamp) gives the plan. It is made again here, so a change since Review is noticed."""
        with self.alone():
            if self.unfinished(): raise Problem("An earlier change stopped halfway. Finish it or go back first.")
            stamp = f"{datetime.now():%Y-%m-%d-%H%M%S}"; n = 1
            while (self.cfg.backups / f"skill-manager-{stamp}").exists() or any(self.cfg.archive.glob(f"manager-{stamp}-*")): n += 1; stamp = f"{stamp[:17]}-{n}"
            p = build(stamp)
            if p["problems"]: raise Problem(p["problems"][0] + " Nothing was changed.")
            if p["seen"] != seen: raise Changed("Something changed since you looked at the Review. Look at the new version, then apply again. Nothing was changed.")
            if any(l["open"] for l in p["lines"]): raise Problem("Some index lines still need you. Decide each one in Review first. Nothing was changed.")
            self._toggle(); steps = p["steps"]; id_ = f"skill-manager-{stamp}"; folder = self.cfg.backups / id_
            for s in steps:
                for k in ("path", "from", "to"):
                    if k in s: self.cfg.guard(s[k])
                if s["op"] == "move" and os.stat(s["from"]).st_dev != os.stat(self.cfg.skills).st_dev: raise Problem("The skills are on different drives, so a safe move isn't possible. Nothing was changed.")
                name = os.path.basename(s["from"]) if s["op"] == "move" else self.cfg.skill_of(s["path"]) if s["op"] == "write" else None
                if name and (reason := self.cfg.locked(name)): raise Problem(f"{name} is locked. {reason} Nothing was changed.")
            if bad := check(steps): raise Problem(f"{bad} Nothing was changed.")
            if not self.cfg.backups.is_dir(): raise Problem(f"The backup folder isn't there: {self.cfg.backups}. Connect that drive and try again. Nothing was changed.")
            need = sum(disk.size(f) for f in p["backup"]) + sum(map(len, p["blobs"].values())) + 500_000_000
            if shutil.disk_usage(self.cfg.backups).free < need: raise Problem(f"There isn't enough space for the backup. It needs {need / 1e9:.1f} GB free on {self.cfg.backups.anchor}. Nothing was changed.")
            self._save(self.history() + [{"id": id_, "kind": kind, "of": of, "title": p["title"], "time": f"{datetime.now():%Y-%m-%d %H:%M}", "status": "preparing"}])
            try:
                self.hook("preparing", 0); self._backup(folder, p, kind); self.hook("backed up", 0)
                if build(stamp)["seen"] != seen: raise Changed("Something changed while the backup was being made. Look at the new Review, then apply again. Nothing was changed.")
            except Exception as e:
                self._mark(id_, status="cancelled")
                if isinstance(e, OSError): raise Problem(f"The backup could not be made ({e.strerror or e}). Nothing was changed.") from e
                raise
            self._mark(id_, status="open")
            try: self._do(folder, steps, "step"); self.hook("finished", 0)
            except Exception as e: self._go_back(id_, folder, e); raise Problem(f"{self._why(e)} Everything is back as it was.") from e
            return self._finish(id_)

    def _finish(self, id_):
        all_ = self.history(); h = next(h for h in all_ if h["id"] == id_); h["status"] = "done"
        for x in all_:
            if h["kind"] == "undo" and x["id"] == h["of"]: x["status"] = "undone"
        self._save(all_)  # both at once: a stop in between would block Undo
        paths.note(self.cfg, json.loads(disk.read(self.cfg.backups / id_ / "journal.json"))["steps"]); return h

    def _why(self, e):
        s = getattr(e, "step", None)
        if isinstance(e, PermissionError) and s: return f"Windows didn't let the app change {what(s)}. A program probably has a file open there. Close it and try again."
        return f"This step failed: {what(s)} ({getattr(e, 'strerror', None) or e})." if s else f"It failed: {getattr(e, 'strerror', None) or e}."

    def _backup(self, folder, p, kind):
        os.mkdir(folder); os.mkdir(folder / "text")
        for n, data in p["blobs"].items(): disk.write(folder / "text" / n, data)
        if any(s["op"] in ("log", "unlog") for s in p["steps"]): disk.write(folder / "text" / self.cfg.log.name, disk.read(self.cfg.log) or b"")
        if p["backup"]: os.mkdir(folder / "skills")
        copies = {}  # {name in the backup: original}. Two folders with the same name get different names here
        for src in p["backup"]:
            base = name = os.path.basename(src); n = 1
            while name.lower() in map(str.lower, copies): n += 1; name = f"{base}-{n}"
            copies[name] = src; self._copy(src, folder / "skills" / name)
        words = {"mkdir": "Create folder", "rmdir": "Remove the empty folder", "move": "Move", "unlink": "Remove link", "link": "Create link", "log": "Add row", "unlog": "Remove row"}
        def word(s): return words[s["op"]] if s["op"] != "write" else "Create text" if s["old"] is None else "Remove text" if s["new"] is None else "Change text"
        lines = [f"{word(s)}: " + (f"{s['from']}  ->  {s['to']}" if s["op"] == "move" else f"{s['path']}  (points to {s['target']})" if "target" in s else f"{s['path']}  (old text: text\\{s['old']})" if s.get("old") else f"{s['path']}  {s.get('row', '')}") for s in p["steps"]]
        disk.write(folder / "WHAT-CHANGED.txt", (f"{p['title']}\r\n\r\nSteps, in this order. To go back by hand, do the opposite from the last to the first. If the app stopped halfway, the last ones may not have happened: skip those.\r\n\r\n" + "\r\n".join(lines) + "\r\n\r\n" + "".join(f"skills\\{n}  is the copy of  {src}\r\n" for n, src in copies.items())).encode())
        disk.write(folder / "journal.json", json.dumps({"kind": kind, "title": p["title"], "steps": p["steps"]}, ensure_ascii=False, indent=1).encode())

    def _copy(self, src, dst):
        """A full copy, compared with the original. Stops at a link inside."""
        todo = [(str(src), str(dst))]; files = []
        while todo:
            a, b = todo.pop(); os.mkdir(disk.long(b))
            with os.scandir(disk.long(a)) as es:
                for e in es:
                    if e.is_symlink() or e.is_junction(): raise Problem(f"{src} has a link inside ({e.name}), so the app won't copy it. Nothing was changed.")
                    (todo if e.is_dir() else files).append((a + "\\" + e.name, b + "\\" + e.name))
        def one(x):
            shutil.copy2(disk.long(x[0]), disk.long(x[1])); same = []
            for p in x:
                with open(disk.long(p), "rb") as f: same.append(disk.hashlib.file_digest(f, "sha256").digest())
            if same[0] != same[1]: raise OSError(f"The copy of {x[0]} is different from the original")
        with ThreadPoolExecutor(8) as ex: list(ex.map(one, files))

    # ---- the steps, with a line in the progress file before and after each
    def _note(self, folder, name, text):
        with open(folder / f"{name}.log", "a", encoding="ascii") as f: f.write(text + "\n"); f.flush(); disk.sync(f.fileno())
    def _progress(self, folder, name):
        """(finished step numbers, number of the step that was running or None)"""
        done, now = set(), None
        for l in (disk.read(folder / f"{name}.log") or b"").decode("ascii", "ignore").splitlines():
            word, _, i = l.partition(" ")
            if not i.isdigit(): continue
            if word == "start": now = int(i)
            if word == "not": now = None
            if word == "done": done.add(int(i)); now = None
        return done, now

    def _do(self, folder, steps, name, skip=()):
        for i, s in enumerate(steps):
            if i in skip: continue
            self._note(folder, name, f"start {i}")
            try: self.hook(name, i); self._one(folder, s)
            except Exception as e:
                e.step = getattr(e, "step", s)
                if isinstance(e, Untouched): self._note(folder, name, f"not {i}")   # so the other program's change here doesn't stop the steps before it from going back
                raise
            self.hook(name + " did", i); self._note(folder, name, f"done {i}")

    def _one(self, folder, s):
        now, op = state(s), s["op"]
        if now == "after" and op != "move" and op != "write": return
        if now != "before": raise Untouched("it was changed by another program")
        if op == "move":
            disk.patient(lambda: os.rename(s["from"], s["to"]))
        elif op == "mkdir": os.mkdir(s["path"])
        elif op == "rmdir": os.rmdir(s["path"])
        elif op == "link": disk.make_junction(s["path"], s["target"])
        elif op == "unlink": disk.remove_junction(s["path"], s["target"])
        elif op == "write":
            was = disk.read(s["path"])
            if disk.digest(was) != s["old_hash"]: raise Untouched("it was changed by another program")
            def still():
                if disk.read(s["path"]) != was: raise Untouched("it was changed by another program")
            if s["new"] is None: disk.patient(lambda: os.unlink(s["path"]), still); return
            data = disk.read(folder / "text" / s["new"])
            if disk.digest(data) != s["new_hash"]: raise OSError("its saved text in the backup is damaged")
            disk.write(s["path"], data, was)
        elif op == "log":
            data = disk.read(s["path"]) or b""
            with open(s["path"], "ab") as f: f.write((b"" if not data or data.endswith(b"\n") else b"\r\n") + s["row"].encode() + b"\r\n"); f.flush(); disk.sync(f.fileno())
        elif op == "unlog":
            data = disk.read(s["path"]); row = ("\n" + s["row"] + "\r\n").encode()
            disk.write(s["path"], data.removesuffix(b"\r" + row) if s.get("eol") and data.endswith(b"\r" + row) else (b"\n" + data).replace(row, b"\n", 1)[1:], data)

    def _merged(self, steps, folder, texts):
        """For texts that were edited elsewhere after we wrote them: change only our own lines. Adds the new texts to `texts`."""
        out = []
        for k, s in enumerate(steps):
            now = disk.read(s["path"]) if s["op"] == "write" else None
            if s["op"] == "write" and disk.digest(now) != s["old_hash"]:
                load = lambda n: None if n is None else disk.read(folder / "text" / n)
                new = None if disk.same(s["path"], self.cfg.topics_file) else indexes.merge(load(s["old"]), load(s["new"]), now)
                if new is None: raise ByHand(f"{s['path']} was changed since then, in the same place or in a way the app can't separate.")
                names = [f"merged-{k:03}-{x}-{os.path.basename(s['path'])}" for x in ("old", "new")]; texts |= dict(zip(names, (now, new)))
                s = {**s, "old": names[0], "new": names[1], "old_hash": disk.digest(now), "new_hash": disk.digest(new)}
            out.append(s)
        return out

    # ---- going back
    def _go_back(self, id_, folder, why):
        """Reverse the finished steps. First checks that nothing newer would be overwritten."""
        steps = json.loads(disk.read(folder / "journal.json"))["steps"]; saved = disk.read(folder / "back.json")
        try:
            self._mark(id_, status="going back")  # first, so a stop from here on can't offer Finish anymore
            if saved is None:
                done, now = self._progress(folder, "step")
                if now is not None:
                    where = state(steps[now])
                    if where == "other": raise ByHand(f"{what(steps[now])} is neither as before nor as planned.")
                    if where == "after": done.add(now)
                texts = {}; back = self._merged(reverse([s for i, s in enumerate(steps) if i in done]), folder, texts)
                if bad := check(back): raise ByHand(bad)
                for n, data in texts.items(): disk.write(folder / "text" / n, data)
                disk.write(folder / "back.json", json.dumps(back, ensure_ascii=False).encode())
            else: back = json.loads(saved)
            done, now = self._progress(folder, "back")
            if now is not None and state(back[now]) == "after": done.add(now); self._note(folder, "back", f"done {now}")
            self._clean(steps + back); self._do(folder, back, "back", done)
            if any(state(s) != "after" for s in back if s["op"] in ("write", "link", "unlink")): raise OSError("the result doesn't match the start")
        except Exception as e:
            self._mark(id_, status="by hand", why=str(e))
            raise ByHand(f"{self._why(why) if why else ''} The app stopped so it wouldn't overwrite newer work: {e} The rest must be done by hand. The backup and the steps are in {folder}.".strip()) from e
        self._mark(id_, status="cancelled")

    def _clean(self, steps):
        for s in steps:
            tmp = s["path"] + ".skill-manager.tmp" if s["op"] in ("write", "unlog") else None
            if tmp and os.path.isfile(tmp): os.unlink(tmp)

    def recover(self, choice):
        """After a stop: "finish" does the remaining steps, "back" reverses the finished ones."""
        with self.alone():
            u = self.unfinished()
            if not u or choice not in u["choices"]: raise Problem("There is nothing to finish or undo here. Reload the window.")
            self._toggle(); folder = self.cfg.backups / u["id"]; j = disk.read(folder / "journal.json")
            if j is None: raise Problem(f"The backup folder isn't there: {folder}. Connect that drive and try again. Nothing was changed.")
            steps = json.loads(j)["steps"]
            for s in steps:
                for k in ("path", "from", "to"):
                    if k in s: self.cfg.guard(s[k])
            if choice == "back": self._go_back(u["id"], folder, None); return {**u, "status": "cancelled"}
            done, now = self._progress(folder, "step")
            if now is not None:
                where = state(steps[now])
                if where == "other": raise Problem(f"{what(steps[now])} is neither as before nor as planned, so the app can't finish. Choose Go back instead.")   # nobody can tell if that step ran
                if where == "after": done.add(now); self._note(folder, "step", f"done {now}")  # so going back after this knows about it
            self._clean(steps); left = [s for i, s in enumerate(steps) if i not in done]
            if bad := check(left): raise Problem(f"{bad} So the app can't finish. Choose Go back instead.")
            try: self._do(folder, steps, "step", done)
            except Exception as e: self._go_back(u["id"], folder, e); raise Problem(f"{self._why(e)} Everything is back as it was.") from e
            return self._finish(u["id"])

    def accept_by_hand(self):
        """The user says the leftover was solved by hand."""
        u = self.unfinished()
        if u and u["status"] == "by hand": self._mark(u["id"], status="solved by hand")

    def touched(self, ids):
        """The skills and files these changes worked on, to tell them from changes made outside the app."""
        out = set()
        for i in ids:
            j = disk.read(self.cfg.backups / i / "journal.json")
            for s in json.loads(j)["steps"] if j else ():
                for k in ("path", "from", "to"):
                    if k in s: out |= {os.path.basename(s[k]), os.path.normcase(s[k]), self.cfg.skill_of(s[k])}
        return out

    # ---- Undo
    def last(self): return next((h for h in reversed(self.history()) if h["status"] == "done" and h["kind"] != "undo"), None)

    def _undo_plan(self, h):
        folder = self.cfg.backups / h["id"]; j = disk.read(folder / "journal.json")
        if j is None: raise Problem(f"The backup of this change isn't there: {folder}. Connect that drive and try again. Nothing was changed.")
        texts = {}
        try: steps = self._merged(reverse(json.loads(j)["steps"]), folder, texts)
        except ByHand as e: raise Problem(f"Undo can't go back: {e} Nothing was changed.") from None
        if bad := check(steps): raise Problem(f"Undo can't go back: {bad} Nothing was changed.")
        for s in steps:
            if s["op"] == "move" and (inside := scan.link_inside(s["from"])): raise Problem(f"Undo can't go back: {os.path.basename(s['from'])} now has a link inside ({inside}) that can lead to other folders. Nothing was changed.")
        blobs = {}
        for s in steps:
            for k in ("old", "new"):
                if s["op"] == "write" and s[k]: blobs[s[k]] = texts.get(s[k]) if s[k] in texts else disk.read(folder / "text" / s[k])
        watch = {"files": [s["path"] for s in steps if s["op"] == "write"], "folders": [s["from"] for s in steps if s["op"] == "move"], "places": [s[k] for s in steps for k in ("path", "to") if k in s and s["op"] != "write"]}
        lines = [f"Moves {os.path.basename(s['from'])} back to {os.path.dirname(s['to'])}" for s in steps if s["op"] == "move"] + [f"Puts the old lines back in {s['path']}" for s in steps if s["op"] == "write"]
        return {"title": h["title"], "of": h["id"], "does": lines, "steps": steps, "blobs": blobs, "backup": watch["folders"], "problems": [], "lines": [], "seen": h["id"] + planner.fingerprint(self.cfg, watch)}

    def undo_preview(self):
        h = self.last(); return h and self._undo_plan(h)

    def undo(self, seen):
        h = self.last()
        if not h: raise Problem("There is nothing to undo.")
        return self.run(lambda stamp: self._undo_plan(h), seen, "undo", h["id"])
