"""The only door between the window and core/. Checks every request, then calls core. Listens on this PC only."""
import hmac, json, math, re, secrets, socket, threading, time, traceback, unicodedata
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from core import disk, mentions, paths, plan, read, scan
from core.apply import ByHand, Changed, Engine
from core.config import ARCHIVE, DAILY, Problem
from core.edit import Editor
from core.updates import Updates
from core.usage import Usage
from core.watch import Watcher

WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".ico": "image/x-icon"}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
CHOICES = {"look": ("list", "cards", "columns", "map"), "theme": ("system", "light", "dark")}
PRESET_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
LIMIT = 1_000_000

def _clean_str(s): return isinstance(s, str) and not any(0xD800 <= ord(c) <= 0xDFFF for c in s)
def _safe_name(s): return _clean_str(s) and 1 <= len(s) <= 240 and s not in (".", "..") and not any(c in "/\\\x00" or ord(c) < 32 for c in s)
def _slug(name, taken):
    base = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in unicodedata.normalize("NFD", name) if unicodedata.category(c) != "Mn").lower()).strip("-")[:54] or "preset"
    pid, n = base, 2
    while pid in taken: pid = f"{base}-{n}"; n += 1
    return pid

class Bad(Exception):
    """A request the page never sends."""

def want(body, key, kind, empty=None):
    v = body.get(key, empty)
    if not isinstance(v, kind): raise Bad(key)
    return v

class App:
    """What the page can ask. Everything in reads only reads; everything in writes needs a POST."""
    def __init__(self, cfg):
        self.cfg, self.token, self.jobs, self.jobs_lock = cfg, secrets.token_urlsafe(32), {}, threading.Lock(); self.turn, self.asked = threading.Lock(), time.monotonic()
        self.engine = Engine(cfg); self.updates = Updates(cfg, self.engine); self.texts = Editor(cfg, self.engine); self.usage, self.counted = Usage(cfg), time.monotonic(); self.watch = Watcher(cfg)
        self.reads = {"board": self.board, "tick": self.tick, "undo": self.undo_preview, "archive": self.archive, "mentions": lambda q: {"names": mentions.find(cfg)}, "sizes": lambda q: {"sizes": scan.sizes(cfg)}, "usage": lambda q: self.usage.read(), "layout": self.layout}
        self.writes = {"review": self.review, "review-paths": self.review_paths, "apply": self.apply, "undo": self.undo, "recover": self.recover, "by-hand": self.by_hand, "skill": lambda b: read.skill(cfg, b.get("skill")),
                       "fix-preview": self.fix_preview, "fix": self.fix, "fix-close": self.fix_close, "check": self.check, "diff": lambda b: self.updates.diff(want(b, "skill", str)), "install": self.install,
                       "copies": self.copies, "previous-preview": self.previous_preview, "previous": self.previous, "choices": self.choose,
                       "text-files": lambda b: {"files": self.texts.files(b.get("target"))}, "text-open": lambda b: self.texts.open(b.get("target"), b.get("file")), "text-check": lambda b: {"warnings": self.texts.check(b.get("target"), b.get("file"), b.get("text"))},
                       "text-unlock": self.unlock, "text-versions": lambda b: {"versions": self.texts.versions(b.get("target"), b.get("file"))}, "text-version": lambda b: self.texts.version(b.get("target"), b.get("file"), want(b, "id", int)),
                       "text-save": self.save_text, "text-back": self.back_text, "count": self.count, "layout": self.keep_layout,
                       "preset-save": self.preset_save, "preset-delete": self.preset_delete}
        self.count_paths(); self.count({})

    # ---- reading
    def choices(self):
        try: saved = json.loads(disk.read(self.cfg.data / "choices.json") or b"{}")
        except ValueError: saved = {}
        return {**{k: saved.get(k) if saved.get(k) in ok else ok[0] for k, ok in CHOICES.items()}, "welcome": saved.get("welcome") is True}

    def _read_presets(self):
        pfile = self.cfg.data / "presets.json"
        try: raw_bytes = disk.read(pfile)
        except OSError: return [], "Your presets file (data\\presets.json) couldn't be read. Close any program using it before changing presets."
        if raw_bytes is None: return [], None
        try: doc = json.loads(raw_bytes)
        except (ValueError, RecursionError): return [], "Your presets file (data\\presets.json) is damaged. Fix or move it before changing presets."
        if not isinstance(doc, dict) or not isinstance(doc.get("presets"), list): return [], "Your presets file (data\\presets.json) has an unexpected format. Fix or move it before changing presets."
        out, seen_ids = [], set()
        for p in doc["presets"]:
            if not isinstance(p, dict): return [], "Your presets file (data\\presets.json) is damaged. Fix or move it before changing presets."
            pid, name, note, raw_skills, raw_homes, rev = p.get("id"), p.get("name"), p.get("note", ""), p.get("skills"), p.get("homes", {}), p.get("rev", 1)
            if not (isinstance(pid, str) and PRESET_ID.fullmatch(pid) and pid not in seen_ids and _clean_str(name) and 1 <= len(name.strip()) <= 60 and _clean_str(note) and len(note.strip()) <= 240):
                return [], "Your presets file (data\\presets.json) is damaged. Fix or move it before changing presets."
            if not (isinstance(raw_skills, list) and len(raw_skills) <= 500 and all(_safe_name(s) for s in raw_skills)):
                return [], "Your presets file (data\\presets.json) is damaged. Fix or move it before changing presets."
            if not (isinstance(raw_homes, dict) and all(_safe_name(k) and _safe_name(v) and v not in (DAILY, ARCHIVE) for k, v in raw_homes.items())):
                return [], "Your presets file (data\\presets.json) is damaged. Fix or move it before changing presets."
            if type(rev) is not int or rev < 1: return [], "Your presets file (data\\presets.json) is damaged. Fix or move it before changing presets."
            seen_ids.add(pid); skills = list(dict.fromkeys(raw_skills)); keep = set(skills)
            out.append({"id": pid, "name": name.strip(), "note": note.strip(), "skills": skills, "homes": {k: v for k, v in raw_homes.items() if k in keep}, "rev": rev})
        return out, None

    def board(self, q):
        version = self.watch.version  # first: what ends while this reads must make the window ask again
        cfg = self.cfg; topics, every, undo, names = cfg.topics(), scan.everything(cfg), self.engine.last(), set()
        skills = [{k: s[k] for k in ("name", "place", "description", "locked", "pack", "inner")} for s in every if not (s["name"] in names or names.add(s["name"]))]
        setup = "before" if disk.there(cfg.toggle.parent / "store/state.json") else "vault"
        presets, presets_error = self._read_presets()
        return {"places": [{"id": p, "label": cfg.label(p, topics)} for p in (DAILY, *topics, ARCHIVE)], "skills": skills, "health": scan.health(cfg, None), "paths": paths.marks(cfg), "updates": self.updates.status(),
                "undo": undo and {"title": undo["title"], "time": undo["time"]}, "unfinished": self.engine.unfinished(), "choices": self.choices(), "presets": presets, "presets_error": presets_error, "setup": setup, "practice": bool(cfg.raw.get("practice")), "agents": [a for a, _ in cfg.links], "version": version}

    def tick(self, q):
        """Asked every 5 seconds by an open window."""
        self.asked = time.monotonic()
        if self.turn.acquire(blocking=False):  # not while a change of ours runs: half of it would look like news
            try: self.watch.look(q.get("now") == "1")
            finally: self.turn.release()
        if time.monotonic() - self.counted > 1800: self.count({})
        since = int(q["since"]) if q.get("since", "").isdigit() else 0
        with self.jobs_lock: jobs = {n: dict(j) for n, j in self.jobs.items()}  # before the version: a job that ended has raised it already
        return {"version": self.watch.version, "news": [n for n in self.watch.news if n["id"] > since], "busy": self.turn.locked(), "jobs": jobs}

    def undo_preview(self, q):
        p = self.engine.undo_preview(); return {k: p[k] for k in ("title", "does", "seen")} if p else {"title": None}

    def archive(self, q): return {"copies": [{k: c[k] for k in ("code", "skill", "batch", "origin", "date")} for c in scan.archive(self.cfg)]}

    # ---- pending changes
    def _pending(self, b):
        changes, answers = want(b, "changes", list), want(b, "answers", dict)
        if not all(isinstance(a, dict) and all(isinstance(x, str) for x in a.values()) for a in answers.values()): raise Bad("answers")
        return changes, answers
    def review(self, b):
        p = plan.build(self.cfg, *self._pending(b)); return {k: p[k] for k in ("title", "cards", "lines", "problems", "seen")}
    def review_paths(self, b):
        """Slow the first time (it reads every text file in the skills), so the page asks for it separately."""
        p = plan.build(self.cfg, *self._pending(b)); return {"files": self._files(paths.for_moves(self.cfg, p["moves"]))}
    def _files(self, found): return [{k: f[k] for k in ("id", "skill", "file", "names", "lines", "short", "hand")} for f in found]

    # ---- doing
    def _do(self, act, *own):
        """Run one change. It waits for the app's own look at the disk, which can take seconds on a busy PC. What others changed before or during it is news, and the app's own change isn't."""
        busy = Problem("The app is still doing another change. Wait until it finishes, then try again.")
        if self.engine.busy(): raise busy
        if not self.turn.acquire(timeout=15): raise busy
        try:
            own = own[0]() if own and callable(own[0]) else own   # where the text is now, not where it was before the wait
            ids = lambda: {h["id"] for h in self.engine.history()}; before, open_ = ids(), self.engine.unfinished(); self.watch.look(True); res = None
            try: res = act(); return res
            finally:
                self.watch.absorb({*own, *self.engine.touched([*(ids() - before), *([open_["id"]] if open_ else [])])})
                if not (isinstance(res, dict) and res.get("conflict")): self.count_paths()
        finally: self.turn.release()
    def apply(self, b): changes, answers, seen = *self._pending(b), want(b, "seen", str); return self._do(lambda: self.engine.apply(changes, answers, seen))
    def undo(self, b): seen = want(b, "seen", str); return self._do(lambda: self.engine.undo(seen))
    def recover(self, b): choice = want(b, "choice", str); return self._do(lambda: self.engine.recover(choice))
    def by_hand(self, b): self.engine.accept_by_hand(); return {}

    def fix_preview(self, b): p = paths.plan(self.cfg, want(b, "skills", list), want(b, "skip", list, [])); return {**{k: p[k] for k in ("title", "others", "problems", "seen")}, "files": self._files(p["files"])}
    def fix(self, b): names, skip, seen = want(b, "skills", list), want(b, "skip", list, []), want(b, "seen", str); return self._do(lambda: self.engine.run(lambda stamp: paths.plan(self.cfg, names, skip), seen, "fix"))
    def fix_close(self, b): paths.close(self.cfg, want(b, "skill", str)); self.watch.bump(); return {}
    def count_paths(self): self._job("paths", lambda: paths.refresh(self.cfg))

    def layout(self, q):
        """Where the dots of the graph were left."""
        try: d = json.loads(disk.read(self.cfg.data / "graph.json") or b"{}"); return {"spots": d if isinstance(d, dict) else {}}
        except ValueError: return {"spots": {}}
    def keep_layout(self, b):
        spots = want(b, "spots", dict)
        if len(spots) > 3000 or not all(len(n) < 200 and isinstance(p, list) and len(p) == 2 and all(type(x) in (int, float) and math.isfinite(x) and abs(x) < 1e5 for x in p) for n, p in spots.items()): raise Bad("spots")
        disk.write(self.cfg.data / "graph.json", json.dumps(spots).encode()); return {}

    def count(self, b): self.counted = time.monotonic(); self._job("usage", lambda: self.usage.count(.002)); return {}

    def check(self, b): self._job("check", self.updates.check); return {}
    def install(self, b): name, seen = want(b, "skill", str), want(b, "seen", str); return self._do(lambda: self.updates.install(name, seen), name)
    def copies(self, b): return {"copies": [{k: c[k] for k in ("code", "date", "origin")} for c in self.updates.copies(want(b, "skill", str))]}
    def previous_preview(self, b): p = self.updates.previous_plan(want(b, "skill", str), want(b, "copy", str)); return {k: p[k] for k in ("title", "does", "warnings", "problems", "seen")}
    def previous(self, b): name, copy, seen = (want(b, k, str) for k in ("skill", "copy", "seen")); return self._do(lambda: self.updates.previous(name, copy, seen))

    def unlock(self, b): self.texts.unlock(want(b, "skill", str)); return {}
    def save_text(self, b): t, f = b.get("target"), b.get("file"); return self._do(lambda: self.texts.save(t, f, b.get("text"), b.get("base")), lambda: self.texts.own(t, f))
    def back_text(self, b): t, f, n, base = b.get("target"), b.get("file"), want(b, "id", int), want(b, "base", str); return self._do(lambda: self.texts.back(t, f, n, base), lambda: self.texts.own(t, f))

    def choose(self, b):
        if not b or any(type(v) is not bool if k == "welcome" else k not in CHOICES or v not in CHOICES[k] for k, v in b.items()): raise Bad("choices")
        with self.jobs_lock: disk.write(self.cfg.data / "choices.json", json.dumps(self.choices() | b).encode())  # two choices at once: both stay
        return {}

    def preset_save(self, b):
        pid = b.get("id")
        if pid is not None and (not isinstance(pid, str) or (pid and not PRESET_ID.fullmatch(pid))): raise Bad("id")
        base = b.get("base")
        if pid and (type(base) is not int or base < 1): raise Bad("base")
        raw_name = want(b, "name", str)
        if not _clean_str(raw_name): raise Bad("name")
        name = raw_name.strip()
        if not name: raise Problem("Write a name for this preset.")
        if len(name) > 60: raise Bad("name")
        raw_note = want(b, "note", str, "")
        if not _clean_str(raw_note): raise Bad("note")
        note = raw_note.strip()
        if len(note) > 240: raise Bad("note")
        raw_skills = want(b, "skills", list)
        if len(raw_skills) > 500 or not all(_safe_name(s) for s in raw_skills): raise Bad("skills")
        skills = list(dict.fromkeys(raw_skills))
        raw_homes = want(b, "homes", dict, {})
        if not all(_safe_name(k) and _safe_name(v) and v not in (DAILY, ARCHIVE) for k, v in raw_homes.items()): raise Bad("homes")
        live = scan.skills(self.cfg)
        with self.jobs_lock:
            items, err = self._read_presets()
            if err: raise Problem(err + " Nothing was changed.")
            old = next((p for p in items if p["id"] == pid), None) if pid else None
            if pid and not old: raise Problem("This preset isn't there anymore.")
            if old and base != old["rev"]: raise Problem("This preset changed in another window. Reload and try again.")
            if not old and len(items) >= 100: raise Problem("You already have 100 presets. Delete an old one before adding more.")
            if any(p["id"] != (old["id"] if old else None) and p["name"].lower() == name.lower() for p in items): raise Problem("There is already a preset with this name.")
            keep = set(skills); homes = {k: v for k, v in (old["homes"] if old else {}).items() if k in keep}
            homes.update({k: v for k, v in raw_homes.items() if k in keep})
            for s in skills:
                if s in live and live[s]["place"] not in (DAILY, ARCHIVE): homes[s] = live[s]["place"]
            entry = {"id": old["id"] if old else _slug(name, {p["id"] for p in items}), "name": name, "note": note, "skills": skills, "homes": homes, "rev": (old["rev"] + 1) if old else 1}
            if old: items[items.index(old)] = entry
            else: items.append(entry)
            disk.write(self.cfg.data / "presets.json", json.dumps({"presets": items}, ensure_ascii=False, indent=1).encode())
            self.watch.bump()
        return {"preset": entry, "presets": items}

    def preset_delete(self, b):
        pid = want(b, "id", str)
        if not pid or not PRESET_ID.fullmatch(pid): raise Bad("id")
        base = b.get("base")
        if base is not None and (type(base) is not int or base < 1): raise Bad("base")
        with self.jobs_lock:
            items, err = self._read_presets()
            if err: raise Problem(err + " Nothing was changed.")
            old = next((p for p in items if p["id"] == pid), None)
            if not old: raise Problem("This preset isn't there anymore.")
            if base is not None and base != old["rev"]: raise Problem("This preset changed in another window. Reload and try again.")
            rest = [p for p in items if p["id"] != pid]
            disk.write(self.cfg.data / "presets.json", json.dumps({"presets": rest}, ensure_ascii=False, indent=1).encode())
            self.watch.bump()
        return {"presets": rest}

    def _job(self, name, work):
        """Something slow, in the background. The page follows it through tick. Asked again while it runs, it runs once more."""
        with self.jobs_lock:
            if self.jobs.get(name, {}).get("running"): self.jobs[name]["again"] = name == "paths"; return
            job = self.jobs[name] = {"running": True, "again": False, "error": None}
        def run():
            while True:
                try: work()
                except Problem as e: job["error"] = str(e)
                except Exception: self.log(name); job["error"] = "This didn't work. The reason is in data\\log.txt."
                with self.jobs_lock:
                    if not job["again"]: self.watch.bump(); job["running"] = False; break
                    job["again"] = False
        threading.Thread(target=run, daemon=True).start()

    def working(self): return self.turn.locked() or self.engine.busy() or self.updates.checking.locked()
    def log(self, what):
        with open(self.cfg.data / "log.txt", "a", encoding="utf-8") as f: f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {what}\n{traceback.format_exc()}\n")

class Handler(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "SkillManager", "", 60
    def log_message(self, *a): pass

    def send(self, code, data, kind="application/json"):
        if not isinstance(data, bytes): data = json.dumps(data, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(code)
        for k, v in {"Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(data)), "Cache-Control": "no-store", "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                     "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin"}.items(): self.send_header(k, v)
        if code >= 400 and code != 409: self.send_header("Connection", "close"); self.close_connection = True
        self.end_headers(); self.wfile.write(data)
    def refuse(self, code, text="This request isn't allowed."):
        self.send(code, {"error": text, "kind": "refused"})
        if self.command == "POST":  # take in what is still coming for a moment, or Windows drops the answer too
            try:
                self.connection.shutdown(socket.SHUT_WR); self.connection.settimeout(.3); left = LIMIT
                while left > 0 and (got := self.connection.recv(65536)): left -= len(got)
            except OSError: pass

    def do_GET(self):
        app, url = self.server.app, urlsplit(self.path)
        if self.headers.get("Host") != self.server.host: return self.refuse(403)
        if url.path.startswith("/api/"):
            work = app.reads.get(url.path[5:])
            if not self.has_token(): return self.refuse(403)
            return self.answer(lambda: work({k: v[0] for k, v in parse_qs(url.query).items()})) if work else self.refuse(404)
        file = self.server.files.get("/index.html" if url.path == "/" else url.path) if not url.netloc else None
        self.send(200, file.read_bytes(), TYPES[file.suffix]) if file else self.refuse(404)

    def do_POST(self):
        app = self.server.app; work = app.writes.get(self.path.removeprefix("/api/")) if self.path.startswith("/api/") else None
        if self.headers.get("Host") != self.server.host or self.headers.get("Origin") != "http://" + self.server.host or not self.has_token() or self.headers.get("Content-Type") != "application/json": return self.refuse(403)
        if not work: return self.refuse(404)
        size = self.headers.get("Content-Length", "")
        if not size.isdigit(): return self.refuse(411)
        if int(size) > LIMIT: return self.refuse(413, "This is too big for the app.")
        try: body = json.loads(self.rfile.read(int(size)))
        except (ValueError, RecursionError): return self.refuse(400)
        if not isinstance(body, dict): return self.refuse(400)
        self.answer(lambda: work(body))

    def has_token(self): return hmac.compare_digest(self.headers.get("X-Token", "").encode("utf-8", "replace"), self.server.app.token.encode())

    def answer(self, work):
        try: out = work()
        except Bad: return self.refuse(400, "The app didn't understand this request. Reload the window.")
        except Problem as e: return self.send(409, {"error": str(e), "kind": "changed" if isinstance(e, Changed) else "by hand" if isinstance(e, ByHand) else "problem"})
        except Exception: self.server.app.log(self.path.split("?")[0]); return self.send(500, {"error": "Something in the app failed. The details are in data\\log.txt. Reload the window and look at the board before you try again.", "kind": "failed"})
        self.send(200, out)

class Server(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, False
    def server_bind(self): self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1); super().server_bind()
    def handle_error(self, request, client): pass  # the window closed in the middle of an answer

def start(app):
    """Starts answering on a free port of this PC and returns the server."""
    s = Server(("127.0.0.1", 0), Handler); s.app, s.host = app, f"127.0.0.1:{s.server_address[1]}"
    s.files = {"/" + p.relative_to(WEB).as_posix(): p for p in WEB.rglob("*") if p.is_file() and p.suffix in TYPES}
    threading.Thread(target=s.serve_forever, daemon=True).start(); return s
