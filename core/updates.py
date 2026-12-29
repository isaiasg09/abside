"""The daily check and updates. Uses the user's own check.py and update.py; there is no second updater here."""
import json, os, re, subprocess, threading
from datetime import datetime
from core import disk, plan as planner, scan
from core.apply import run_script
from core.config import Problem

HEADS = {"Google image models": "model", "Newer version available": "update", "No update for 6 months or more": "old", "No link, so never checked": "nolink", "Could not be checked": "failed"}
WAIT = "The list of updates is being written again right now, or it is older than the last check. Wait a minute, or press Check now."

def why_not(text):
    return "the website didn't answer, and the next check tries again" if re.search(r"URLError|RemoteDisconnected|Timeout|ConnectionError|SSLError", text, re.I) else "the page isn't there anymore (404)" if "404" in text else text

class Updates:
    def __init__(self, cfg, engine): self.cfg, self.engine, self.checking, self.opened = cfg, engine, threading.Lock(), {}

    def _text(self, *rel): return (disk.read(self.cfg.scripts.joinpath(*rel)) or b"").decode("utf-8", "replace")

    # ---- reading
    def _plan(self):
        try: items = json.loads(self._text("plan.json") or "[]"); assert isinstance(items, list) and all(isinstance(i, dict) and isinstance(i.get("name"), str) for i in items)
        except (ValueError, AssertionError): raise Problem(WAIT) from None
        return items
    def _seen(self, item): return disk.digest((json.dumps(item, sort_keys=True) + self._text("review", f"{item['name']}.diff")).encode())

    def _installed(self, name):
        """update.py keeps the old copy, so a copy newer than the plan means it was installed after the plan was made."""
        try: made = os.stat(self.cfg.scripts / "plan.json").st_mtime
        except OSError: return False
        for b in self.cfg.archive.glob("updated-*"):
            m = re.match(r"updated-(\d{4}-\d\d-\d\d-\d{6})", b.name)
            if m and datetime.strptime(m[1], "%Y-%m-%d-%H%M%S").timestamp() + 1 >= made and (b / name).is_dir(): return True
        return False

    def status(self):
        """What the daily check found: a badge list for each skill, and the plan for the new versions."""
        here, text = scan.skills(self.cfg), self._text("UPDATES.md"); badges, now, news = {}, None, None
        for line in text.splitlines():
            if line.startswith("## "): now = next((k for h, k in HEADS.items() if line[3:].startswith(h)), None); continue
            if line.startswith("New models that"): news = line.replace("`", "")
            cells = [c.strip() for c in line.strip("|").split("|")] if line.startswith("| ") else []
            if now == "nolink" and line.startswith("`"): rows = [(n, "It has no source link, so it is never checked.") for n in re.findall(r"`([^`]+)`", line)]
            elif not cells or cells[0] == "Skill" or not now or now == "nolink": continue
            elif now == "model": rows = [(cells[0], f"It names {cells[1]}, which stops working on {cells[2]}. Use {cells[3]} instead.")] if len(cells) > 3 else []
            elif now == "update": rows = [(cells[0], f"There is a new version from {cells[2]} ({cells[1]}).")] if len(cells) > 2 else []
            elif now == "old": rows = [(cells[0], f"The author hasn't changed it since {cells[2]}.")] if len(cells) > 2 else []
            else: rows = [(cells[0], f"It could not be checked: {why_not(cells[2])}.")] if len(cells) > 2 else []
            for n, why in rows:
                if n in here: badges.setdefault(n, []).append({"kind": now, "text": why})
        listed = {n for n, b in badges.items() if any(x["kind"] == "update" for x in b)}
        try: items, problem = self._plan(), None
        except Problem as e: items, problem = [], str(e)
        out = []
        for i in items:
            n = i["name"]
            if n not in here or n not in listed: continue
            done = self._installed(n)
            if done: badges[n] = [b for b in badges[n] if b["kind"] != "update"]
            out.append({"name": n, "status": str(i.get("status")), "date": str(i.get("date", "")), "repo": str(i.get("repo", "")), "why": list(map(str, i.get("why", []))), "notes": list(map(str, i.get("notes", []))), "bad": list(map(str, i.get("bad", []))), "locked": self.cfg.locked(n), "installed": done, "seen": self._seen(i), "opened": self.opened.get(n) == self._seen(i)})
        m = re.search(r"^Checked (\d{4}-\d\d-\d\d \d\d:\d\d)", text, re.M)
        return {"checked": m and m[1], "badges": {n: b for n, b in badges.items() if b}, "plan": [p for p in out if not p["locked"]], "news": news, "problem": problem, "checking": self.checking.locked()}

    def _item(self, name):
        item = next((i for i in self._plan() if i["name"] == name), None)
        if not item or name not in scan.skills(self.cfg): raise Problem("This skill isn't in the list of updates. Reload the window.")
        return item

    def diff(self, name):
        """The readable changes. Opening them is what allows installing a LOOK update."""
        item = self._item(name); seen = self.opened[name] = self._seen(item)
        return {"name": name, "diff": self._text("review", f"{name}.diff"), "seen": seen}

    # ---- doing
    def _busy(self): return Problem("The app is checking for updates. Wait until it finishes, then try again.")
    def check(self):
        """Only looks: --no-auto and --no-prompt stop check.py from installing or asking, and update.py without words is a dry run."""
        if not self.checking.acquire(blocking=False): raise self._busy()
        try:
            for f, args in (("check.py", ("--no-auto", "--no-prompt")), ("update.py", ())):
                try: r = run_script(self.cfg, self.cfg.scripts / f, *args, timeout=1800)
                except subprocess.TimeoutExpired: raise Problem(f"{f} took more than 30 minutes, so it was stopped. No skill was changed.") from None
                if r.returncode: raise Problem(f"{f} stopped with an error, so the list may be old. No skill was changed. Check the internet connection and try again.")
        finally: self.checking.release()

    def install(self, name, seen):
        if isinstance(name, str) and self.cfg.locked(name): raise Problem(f"{name} is locked. {self.cfg.locked(name)}")
        with self.engine.alone():
            if self.engine.unfinished(): raise Problem("An earlier change stopped halfway. Finish it or go back first.")
            if not self.checking.acquire(blocking=False): raise self._busy()
            try:
                item = self._item(name); when = lambda f: os.stat(self.cfg.scripts / f).st_mtime
                try: ready = when("UPDATES.md") <= when("plan.json")
                except OSError: ready = False
                if not ready: raise Problem(WAIT)
                if item["status"] not in ("SAFE", "LOOK", "SAME"): raise Problem(f"{name} can't be installed: {'; '.join(map(str, item.get('bad', []))) or 'it is blocked'}. An agent has to do it by hand.")
                now = self._seen(item)
                if now != seen: raise Problem("The update changed since you looked at it. Look at it again, then install.")
                if item["status"] == "LOOK" and self.opened.get(name) != now: raise Problem(f"Open and read the changes first. {name} is marked LOOK.")
                if self._installed(name): raise Problem(f"This version of {name} is already installed.")
                if not planner.NAME.fullmatch(name): raise Problem(f"{name} has special characters in its name, so the app won't update it.")
                r = run_script(self.cfg, self.cfg.scripts / "update.py", "apply", name, timeout=1800)
                if r.returncode or not any(l.startswith(f"updated {name}:") for l in r.stdout.splitlines()):
                    why = next((l for l in (r.stdout + "\n" + r.stderr).splitlines() if "NOT updated" in l or "Nothing was changed" in l), "update.py didn't confirm it")
                    if self._installed(name): raise Problem(f"Only a part of the update of {name} was installed, because the skill has several copies. Look at it before you use it. The old copies are in {self.cfg.archive}. {why.strip()[:300]}")
                    raise Problem(f"The update was not installed. {why.strip()[:300]}")
                self.opened.pop(name, None); return {"name": name}
            except subprocess.TimeoutExpired: raise Problem(f"The install of {name} took more than 30 minutes, so it was stopped. Look at the skill before you use it: the old copy is in {self.cfg.backups}.") from None
            finally: self.checking.release()

    # ---- going back to the version before an update
    def copies(self, name): return [c for c in scan.archive(self.cfg) if c["skill"] == name and c["batch"].startswith("updated-")]

    def previous_plan(self, name, code, stamp=None):
        cfg = self.cfg; stamp = stamp or f"{datetime.now():%Y-%m-%d-%H%M%S}"; s = scan.skills(cfg).get(name)
        if not s: raise Problem("This skill isn't there anymore. Reload the window.")
        if reason := cfg.locked(name): raise Problem(f"{name} is locked. {reason}")
        c = next((c for c in self.copies(name) if c["code"] == code), None)
        if not c: raise Problem("This old copy isn't in the archive anymore. Reload the window.")
        b, batch, problems = planner.Builder(cfg), cfg.archive / f"manager-{stamp}-{s['place']}", []; label = cfg.label(s["place"])
        warnings = ["If the new version is marked SAFE, the next daily check installs it again by itself."]
        for f, what in ((s["folder"], name), (c["folder"], "The old copy")):
            if inside := scan.link_inside(f): problems.append(f"{what} has a link inside ({inside}) that can lead to other folders, so the app won't move it.")
        if sum(x["name"].lower() == name.lower() for x in scan.everything(cfg)) > 1: problems.append(f"{name} is in two places, so the app can't know which one you mean. Ask an agent to fix that first.")
        b.mkdir(batch); b.move(s["folder"], batch / name); b.move(c["folder"], s["folder"]); b.backup += [s["folder"], c["folder"]]
        b.row(f"manager-{s['place']}", name, "folder", s["folder"], batch / name); b.row("restored", name, "folder", c["folder"], s["folder"])
        does = [f"Moves the version you have now from {label} to a new dated folder in the archive.", f"Moves the copy from {c['date']} back into {label}.", "Adds two rows to the archive log."]
        raw = b.text(cfg.skill_lock); lock = json.loads(raw) if raw else {}; now = lock.get("skills", {}).get(name)
        if now:
            stamp_then = re.match(r"updated-(\d{4}-\d\d-\d\d-\d{6}(?:-\d+)?)-", c["batch"]); kept = stamp_then and disk.read(cfg.backups / f"skill-updates-{stamp_then[1]}" / "skill-lock.json")
            old = json.loads(kept).get("skills", {}).get(name) if kept else None
            if old:
                lock["skills"][name] = old; new = (json.dumps(lock, indent=2, ensure_ascii=False) + "\n" * raw.endswith(b"\n")).encode()
                b.set_text(cfg.skill_lock, new.replace(b"\n", b"\r\n") if b"\r\n" in raw else new); does.append("Puts back its old version note in .skill-lock.json.")
            else: warnings.append("There is no backup of its old version note in .skill-lock.json, so the daily check may not notice that this copy is old.")
        steps = b.steps(); watch = {**b.watch, "folders": [s["folder"], c["folder"]], "places": [p for p in b.watch["places"] if stamp not in p]}
        return {"title": f"{name}: back to the version from {c['date']}", "does": does, "warnings": warnings, "lines": [], "problems": problems, "steps": steps, "blobs": b.blobs, "backup": b.backup, "seen": disk.digest((code + planner.fingerprint(cfg, watch)).encode())}

    def previous(self, name, code, seen): return self.engine.run(lambda stamp: self.previous_plan(name, code, stamp), seen, "previous")
