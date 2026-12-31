"""What the browser may ask, and what is refused before it reaches the engine."""
import http.client, json, os, subprocess, sys, threading, time, unittest, urllib.request
from pathlib import Path
from core import scan
from server import App, start
from tests.helpers import *

class Asking(Actions):
    def setUp(self):
        super().setUp(); self.app = App(self.cfg); self.http = start(self.app); self.port = self.http.server_address[1]
        self.addCleanup(self.http.server_close); self.addCleanup(self.http.shutdown)
    def ask(self, method, path, body=None, raw=None, **headers):
        """A normal request of the page. headers change or remove (None) one of its headers."""
        h = {"Host": f"127.0.0.1:{self.port}", "X-Token": self.app.token}
        if method == "POST": h |= {"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        h |= {k.replace("_", "-"): v for k, v in headers.items()}; data = raw if raw is not None else json.dumps(body if body is not None else {}).encode() if method == "POST" else None
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30); c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        if data is not None and "Content-Length" not in h: h["Content-Length"] = str(len(data))
        for k, v in h.items():
            if v is not None: c.putheader(k, v)
        c.endheaders()
        try: data and c.send(data)
        except OSError: pass  # refused before the body was read
        r = c.getresponse(); text = r.read(); self.headers = r.headers; c.close()
        try: return r.status, json.loads(text)
        except ValueError: return r.status, text
    def ok(self, *a, **k): code, out = self.ask(*a, **k); self.assertEqual(200, code, out); return out

class Doors(Asking):
    def test_token_host_and_origin(self):
        start, body = self.s.state(), {"changes": [move("cro", "web")], "answers": {}}
        for method, path in [("GET", f"/api/{n}") for n in self.app.reads] + [("POST", f"/api/{n}") for n in self.app.writes]:
            for bad in ({"X_Token": None}, {"X_Token": "x"}, {"X_Token": ""}, {"Host": "evil.com"}, {"Host": f"localhost:{self.port}"}, {"Host": None}): self.assertIn(self.ask(method, path, body, **bad)[0], (400, 403), (path, bad))
            if method == "POST":
                for bad in ({"Origin": None}, {"Origin": "null"}, {"Origin": "http://evil.com"}, {"Origin": f"http://127.0.0.1:{self.port}.evil.com"}, {"Content_Type": "text/plain"}, {"Content_Type": None}): self.assertEqual(403, self.ask(method, path, body, **bad)[0], (path, bad))
                if path[5:] not in self.app.reads: self.assertEqual(404, self.ask("GET", path)[0])
        self.same(start, self.s.state())
    def test_only_the_own_files_and_known_names(self):
        self.assertEqual(200, self.ask("GET", "/", X_Token=None)[0]); csp = self.headers["Content-Security-Policy"]
        for part in ("default-src 'none'", "script-src 'self'", "style-src 'self'", "connect-src 'self'", "frame-ancestors 'none'", "base-uri 'none'", "form-action 'none'"): self.assertIn(part, csp)
        self.assertNotIn("unsafe", csp); self.assertEqual(("nosniff", "no-referrer", "no-store", None), tuple(self.headers[h] for h in ("X-Content-Type-Options", "Referrer-Policy", "Cache-Control", "Access-Control-Allow-Origin")))
        for p in ("/../settings.json", "/%2e%2e/settings.json", "/..%5csettings.json", "/data/running.json", "/api/nothing", "/server.py", "//evil.com/", "/app.js/../../settings.json", "/C:/Windows/win.ini"): self.assertEqual(404, self.ask("GET", p)[0], p)
        for m in ("PUT", "DELETE", "OPTIONS", "HEAD", "PATCH"): self.assertIn(self.ask(m, "/api/board")[0], (404, 405, 501), m)
    def test_broken_bodies(self):
        for raw in (b"", b"{", b"[]", b'"x"', b"\xff\xfe", b"null", b"[" * 100_000): self.assertEqual(400, self.ask("POST", "/api/review", raw=raw)[0], raw[:9])
        self.assertEqual(413, self.ask("POST", "/api/review", raw=b"{}", Content_Length="99999999")[0])
        for size in ("-5", "x"): self.assertIn(self.ask("POST", "/api/review", raw=b"{}", Content_Length=size)[0], (400, 411))
        for body in ({}, {"changes": "x", "answers": {}}, {"changes": [1], "answers": {}}, {"changes": [], "answers": 5}, {"changes": [move("cro", "web")], "answers": {"k": 5}}): self.assertIn(self.ask("POST", "/api/review", body)[0], (400, 409), body)
    def test_a_path_in_place_of_a_name(self):
        start = self.s.state()
        for n in ("..\\..\\x", "C:\\Windows", "../cro", "cro\\..\\cro", "", None, 5, ["cro"]):
            self.assertIn(self.ask("POST", "/api/skill", {"skill": n})[0], (400, 409), n); self.assertIn(self.ask("POST", "/api/apply", {"changes": [move(n, "web")], "answers": {}, "seen": "x"})[0], (400, 409), n)
        self.same(start, self.s.state())
    def test_locked_straight_to_the_server(self):
        start = self.s.state(); c = [move("editar", "web")]; r = self.ok("POST", "/api/review", {"changes": c, "answers": {}}); self.assertTrue(r["problems"])
        code, out = self.ask("POST", "/api/apply", {"changes": c, "answers": {}, "seen": r["seen"]}); self.assertEqual(409, code); self.assertIn("video work", out["error"]); self.same(start, self.s.state())
    def test_errors_show_no_details(self):
        self.app.writes["review"] = lambda b: 1 / 0; code, out = self.ask("POST", "/api/review", {}); self.assertEqual(500, code); self.assertNotIn("division", out["error"]); self.assertIn("ZeroDivisionError", (self.cfg.data / "log.txt").read_text())

class Using(Asking):
    def test_review_apply_undo(self):
        b = self.ok("GET", "/api/board"); self.assertEqual({n: v["place"] for n, v in self.s.all.items()}, {s["name"]: s["place"] for s in b["skills"]}); self.assertEqual(["daily", *self.s.topics, "archive"], [p["id"] for p in b["places"]])
        start = self.s.state(); body = {"changes": [move("cro", "marketing")], "answers": {}}; r = self.ok("POST", "/api/review", body); self.assertNotIn("steps", r); self.assertNotIn("blobs", r)
        self.ok("POST", "/api/apply", {**body, "seen": r["seen"]}); b = self.ok("GET", "/api/board"); self.assertEqual("marketing", next(s for s in b["skills"] if s["name"] == "cro")["place"]); self.assertTrue(b["undo"])
        self.assertEqual([], self.ok("GET", "/api/tick?since=0")["news"], "the app's own change is no news")
        u = self.ok("GET", "/api/undo"); self.assertTrue(u["does"]); self.ok("POST", "/api/undo", {"seen": u["seen"]}); self.same(start, self.s.state()); self.assertIsNone(self.ok("GET", "/api/undo")["title"])
    def test_changed_since_review_says_so(self):
        body = {"changes": [move("cro", "marketing")], "answers": {}}; r = self.ok("POST", "/api/review", body); (self.s.skills / "cro/new.txt").write_text("x")
        code, out = self.ask("POST", "/api/apply", {**body, "seen": r["seen"]}); self.assertEqual((409, "changed"), (code, out["kind"]))
    def test_a_new_line_that_needs_an_answer_is_a_change_too(self):
        body = {"changes": [move("cro", "marketing")], "answers": {}}; r = self.ok("POST", "/api/review", body); f = self.s.index("web"); f.write_bytes(f.read_bytes() + b"\nAnother agent wrote about `cro` and more.\n")
        code, out = self.ask("POST", "/api/apply", {**body, "seen": r["seen"]}); self.assertEqual((409, "changed"), (code, out["kind"]))
    def test_a_save_waits_for_the_look_at_the_disk(self):
        t = {"skill": "cro"}; o = self.ok("POST", "/api/text-open", {"target": t, "file": "SKILL.md"}); real = self.app.watch.look; inside = threading.Event()
        def slow(now=False, kind="change"):
            if not now: inside.set(); time.sleep(3)
            real(now, kind)
        self.app.watch.look = slow; tick = threading.Thread(target=self.ask, args=("GET", "/api/tick?since=0")); tick.start(); self.assertTrue(inside.wait(5))
        self.assertIn("hash", self.ok("POST", "/api/text-save", {"target": t, "file": "SKILL.md", "text": o["text"] + "mine", "base": o["hash"]})); tick.join()
    def test_a_save_is_refused_at_once_during_an_apply(self):
        t = {"skill": "cro"}; o = self.ok("POST", "/api/text-open", {"target": t, "file": "SKILL.md"}); b = {"changes": [move("cro", "marketing")]}; b["answers"] = self.answers(b["changes"]); b["seen"] = self.ok("POST", "/api/review", b)["seen"]; inside, go = threading.Event(), threading.Event()
        self.app.engine.hook = lambda what, i: (what, i) == ("step", 1) and (inside.set(), go.wait(20)); a = threading.Thread(target=self.ask, args=("POST", "/api/apply", b)); a.start(); self.assertTrue(inside.wait(20)); start = time.monotonic()
        code, out = self.ask("POST", "/api/text-save", {"target": t, "file": "SKILL.md", "text": "mine", "base": o["hash"]}); took = time.monotonic() - start; go.set(); a.join(); self.assertNotEqual(200, code); self.assertLess(took, 2); self.assertNotIn(b"mine", (self.s.vault / "marketing/cro/SKILL.md").read_bytes())
    def test_a_count_that_ends_while_the_board_is_read(self):
        """The window must see a newer version than its board, or it keeps the old numbers."""
        a = self.app; go, real = threading.Event(), a.updates.status
        def idle():
            while a.jobs["paths"]["running"]: time.sleep(.01)
        while any(j["running"] for j in list(a.jobs.values())): time.sleep(.01)
        a._job("paths", lambda: go.wait(20)); self.addCleanup(setattr, a.updates, "status", real)
        def status(): go.set(); idle(); return real()
        a.updates.status = status; b = a.board({}); self.assertGreater(a.tick({})["version"], b["version"])
    def test_a_job_raises_the_version_before_it_says_it_ended(self):
        a = self.app; seen, real = [], a.watch.bump
        while any(j["running"] for j in list(a.jobs.values())): time.sleep(.01)
        def bump(): seen.append(a.jobs["paths"]["running"]); real()
        self.addCleanup(setattr, a.watch, "bump", real); a.watch.bump = bump; a._job("paths", lambda: None)
        while not seen or a.jobs["paths"]["running"]: time.sleep(.01)
        self.assertEqual([True], seen)
    def test_two_windows_apply_at_once(self):
        bodies = [{"changes": [move("cro", "marketing")], "answers": {}}, {"changes": [move("favicon", "3d")], "answers": {}}]
        for b in bodies: b["answers"] = self.answers(b["changes"]); b["seen"] = self.ok("POST", "/api/review", b)["seen"]
        out = []; ts = [threading.Thread(target=lambda b=b: out.append(self.ask("POST", "/api/apply", b)[0])) for b in bodies]; [t.start() for t in ts]; [t.join() for t in ts]
        self.assertIn(200, out); self.assertTrue(set(out) <= {200, 409}); self.assertEqual([], [h for h in scan.health(self.cfg, None) if h["kind"] != "index line without skill"]); self.assertIsNone(self.app.engine.unfinished())
    def shove(self, a, b):
        """The app's own search can hold a file open for a moment, as any program can."""
        for left in range(20, -1, -1):
            try: return os.rename(a, b)
            except PermissionError:
                if not left: raise
                time.sleep(.1)
    def test_news_from_outside(self):
        n = self.ok("GET", "/api/tick?since=0"); self.shove(self.s.vault / "web/favicon", self.s.vault / "3d/favicon"); f = self.s.index("web"); f.write_bytes(f.read_bytes() + b"\nx\n")
        t = self.ok("GET", "/api/tick?since=0&now=1"); self.assertGreater(t["version"], n["version"]); self.assertEqual([{"favicon moved from Web to 3D and games.", "The Web index was edited."}], [set(x["lines"]) for x in t["news"]]); self.assertEqual([], self.ok("GET", f"/api/tick?since={t['news'][-1]['id']}&now=1")["news"])
    def test_news_from_while_it_was_closed(self):
        (self.s.vault / "web/favicon").rename(self.s.vault / "3d/favicon"); again = App(self.cfg); self.assertEqual([("start", ["favicon moved from Web to 3D and games."])], [(n["kind"], n["lines"]) for n in again.watch.news]); self.assertEqual([], App(self.cfg).watch.news)
    def test_reading_a_skill(self):
        d = self.s.skills / "cro"; (d / "SOURCE.md").write_text("From https://github.com/a/b\n"); (d / ".env").write_text("K=secret-value"); (d / "refs").mkdir(); (d / "refs/x.md").write_text("x")
        r = self.ok("POST", "/api/skill", {"skill": "cro"}); self.assertIn("# cro", r["text"]); self.assertEqual("https://github.com/a/b", r["source"]); self.assertIn("From", r["notes"]); self.assertNotIn("secret-value", json.dumps(r)); self.assertTrue(r["folder"].endswith("skills\\cro"))
        self.assertIn("A pack", self.ok("POST", "/api/skill", {"skill": "remocn-pack"})["text"]); disk.make_junction(d / "inside", self.s.backups); self.assertEqual(409, self.ask("POST", "/api/skill", {"skill": "cro"})[0])
    def test_archive_list_and_choices(self):
        code = self.old_copy(); self.assertEqual([code], [c["code"] for c in self.ok("GET", "/api/archive")["copies"] if c["skill"] == "old-skill"]); self.assertNotIn(json.dumps(str(self.s.archive))[1:-1], json.dumps(self.ok("GET", "/api/archive")))
        self.ok("POST", "/api/choices", {"look": "cards", "theme": "dark"}); self.assertEqual({"look": "cards", "theme": "dark", "welcome": False}, self.ok("GET", "/api/board")["choices"])
        self.ok("POST", "/api/choices", {"look": "columns", "theme": "dark"}); self.assertEqual({"look": "columns", "theme": "dark", "welcome": False}, self.ok("GET", "/api/board")["choices"])
        for bad in ({"look": "x"}, {"theme": 5}, {"other": "x"}, {"theme": ["dark"]}): self.assertIn(self.ask("POST", "/api/choices", bad)[0], (400, 409))

    def test_welcome_guide_status_defaults_persists_and_rejects_non_booleans(self):
        self.assertIs(self.ok("GET", "/api/board")["choices"]["welcome"], False)
        self.ok("POST", "/api/choices", {"look": "cards", "welcome": True})
        self.assertEqual({"look": "cards", "theme": "system", "welcome": True}, App(self.cfg).choices())
        for bad in ({"welcome": 1}, {"welcome": "true"}, {"welcome": None}):
            self.assertIn(self.ask("POST", "/api/choices", bad)[0], (400, 409))
    def test_setup_status_and_presets(self):
        b = self.ok("GET", "/api/board"); self.assertEqual("vault", b["setup"]); self.assertEqual([], b["presets"]); self.assertIsNone(b["presets_error"]); v0 = b["version"]
        d = self.s.agents / "skill-toggle/store"; d.mkdir(); (d / "state.json").write_text("[]")
        self.assertEqual("before", self.ok("GET", "/api/board")["setup"]); (d / "state.json").unlink()
        # create a preset mixing a vault skill (favicon in web) and a daily skill (cro)
        r = self.ok("POST", "/api/preset-save", {"name": "Frontend Sprint", "note": "Web UI work", "skills": ["favicon", "cro", "favicon"]})
        p = r["preset"]; self.assertEqual("frontend-sprint", p["id"]); self.assertEqual(1, p["rev"]); self.assertEqual(["favicon", "cro"], p["skills"]); self.assertEqual({"favicon": "web"}, p["homes"])
        self.assertGreater(self.ok("GET", "/api/board")["version"], v0)
        # duplicate name refused
        code, out = self.ask("POST", "/api/preset-save", {"name": "frontend sprint", "skills": ["cro"]}); self.assertEqual(409, code); self.assertIn("already", out["error"])
        # stale base revision refused; matching base succeeds and increments rev
        self.assertEqual(409, self.ask("POST", "/api/preset-save", {"id": p["id"], "base": 99, "name": "Stale", "skills": ["cro"]})[0])
        self.assertEqual(400, self.ask("POST", "/api/preset-save", {"id": p["id"], "name": "No Base", "skills": ["cro"]})[0])
        # moving favicon from web to marketing updates its remembered home on save
        self.apply(move("favicon", "marketing"))
        r2 = self.ok("POST", "/api/preset-save", {"id": p["id"], "base": 1, "name": "Frontend Core", "note": "Updated", "skills": ["favicon", "humanizer"]})
        self.assertEqual("Frontend Core", r2["preset"]["name"]); self.assertEqual(2, r2["preset"]["rev"]); self.assertEqual({"favicon": "marketing", "humanizer": "web"}, r2["preset"]["homes"])
        # moving favicon to daily keeps the remembered marketing home, and watch.version bumps on update
        self.apply(move("favicon", "daily")); v2 = self.ok("GET", "/api/board")["version"]
        r3 = self.ok("POST", "/api/preset-save", {"id": p["id"], "base": 2, "name": "Frontend Core", "note": "Updated", "skills": ["favicon", "humanizer"]})
        self.assertEqual(3, r3["preset"]["rev"]); self.assertEqual("marketing", r3["preset"]["homes"]["favicon"])
        self.assertGreater(self.ok("GET", "/api/board")["version"], v2)
        # unknown id on update or delete -> 409; stale base on delete -> 409 without deleting
        self.assertEqual(409, self.ask("POST", "/api/preset-save", {"id": "missing", "base": 1, "name": "Other", "skills": ["cro"]})[0])
        self.assertEqual(409, self.ask("POST", "/api/preset-delete", {"id": "missing"})[0])
        self.assertEqual(409, self.ask("POST", "/api/preset-delete", {"id": p["id"], "base": 1})[0])
        self.assertEqual(1, len(self.ok("GET", "/api/board")["presets"]))
        # bad shapes, unsafe names, and lone surrogates -> 400 (never 500); long valid skill names (<=240) and non-slug vault topics in homes allowed
        for bad in ({}, {"name": 5, "skills": []}, {"name": "", "skills": []}, {"name": "x" * 70, "skills": []}, {"name": "Ok", "note": "x" * 300, "skills": []},
                    {"name": "Ok", "skills": "cro"}, {"name": "Ok", "skills": ["../evil"]}, {"name": "Ok", "skills": ["a\\b"]}, {"name": "Ok", "skills": ["x" * 245]},
                    {"name": "Ok", "skills": ["\ud800"]}, {"name": "Bad\ud800", "skills": []}, {"name": "Ok", "note": "Bad\ud800", "skills": []},
                    {"name": "Ok", "skills": ["cro"], "homes": {"cro": "../web"}}, {"name": "Ok", "skills": ["cro"], "homes": {"cro": "daily"}}, {"name": "Ok", "skills": ["cro"], "homes": "bad"}):
            self.assertIn(self.ask("POST", "/api/preset-save", bad)[0], (400, 409), bad)
        long_skill = "a" * 160
        lp = self.ok("POST", "/api/preset-save", {"name": "Long Skill Name", "skills": [long_skill], "homes": {long_skill: "Data_Science"}})["preset"]
        self.assertEqual([long_skill], lp["skills"]); self.assertEqual({"a" * 160: "Data_Science"}, lp["homes"])
        self.assertIsNone(self.ok("GET", "/api/board")["presets_error"])
        self.ok("POST", "/api/preset-delete", {"id": lp["id"], "base": lp["rev"]})
        for bad in ({}, {"id": 5}, {"id": ""}): self.assertEqual(400, self.ask("POST", "/api/preset-delete", bad)[0], bad)
        # delete with matching base works, bumps watch.version, and persists
        v3 = self.ok("GET", "/api/board")["version"]
        self.assertEqual([], self.ok("POST", "/api/preset-delete", {"id": p["id"], "base": 3})["presets"])
        b_del = self.ok("GET", "/api/board"); self.assertEqual([], b_del["presets"]); self.assertGreater(b_del["version"], v3)
        # concurrent preset saves all persist (save lock)
        codes = []; ts = [threading.Thread(target=lambda i=i: codes.append(self.ask("POST", "/api/preset-save", {"name": f"Parallel {i}", "skills": ["cro"]})[0])) for i in range(12)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual([200] * 12, codes); self.assertEqual(12, len(self.ok("GET", "/api/board")["presets"]))
        # 100-preset limit enforced
        seed = [{"id": f"p-{i}", "name": f"Preset {i}", "note": "", "skills": [], "homes": {}, "rev": 1} for i in range(100)]
        (self.cfg.data / "presets.json").write_text(json.dumps({"presets": seed}), encoding="utf-8")
        self.assertEqual(409, self.ask("POST", "/api/preset-save", {"name": "One Too Many", "skills": []})[0])
        # damaged presets.json: board still loads with presets_error, and saves/deletes refuse without erasing the file
        damaged = '{"presets": [{"id": "ok", "name": "Keep", "skills": [],}],}'
        (self.cfg.data / "presets.json").write_text(damaged, encoding="utf-8")
        b_bad = self.ok("GET", "/api/board"); self.assertEqual([], b_bad["presets"]); self.assertTrue(b_bad["presets_error"])
        self.assertEqual(409, self.ask("POST", "/api/preset-save", {"name": "New", "skills": ["cro"]})[0])
        self.assertEqual(409, self.ask("POST", "/api/preset-delete", {"id": "ok"})[0])
        self.assertEqual(damaged, (self.cfg.data / "presets.json").read_text(encoding="utf-8"))
        # partially invalid entry in presets.json is also refused rather than silently dropped
        partial = json.dumps({"presets": [{"id": "ok", "name": "Keep", "skills": []}, {"id": "BAD ID!", "name": "Broken", "skills": []}]})
        (self.cfg.data / "presets.json").write_text(partial, encoding="utf-8")
        self.assertTrue(self.ok("GET", "/api/board")["presets_error"])
        self.assertEqual(409, self.ask("POST", "/api/preset-save", {"name": "Another", "skills": []})[0])
        self.assertEqual(partial, (self.cfg.data / "presets.json").read_text(encoding="utf-8"))
    def test_texts(self):
        t = {"target": {"skill": "cro"}, "file": "SKILL.md"}; o = self.ok("POST", "/api/text-open", t); self.assertIn("SKILL.md", self.ok("POST", "/api/text-files", t)["files"]); r = self.ok("POST", "/api/text-save", {**t, "text": o["text"] + "mine", "base": o["hash"]}); self.assertEqual([], self.ok("GET", "/api/tick?since=0&now=1")["news"], "our own save is no news")
        self.assertEqual(2, len(self.ok("POST", "/api/text-versions", t)["versions"])); self.ok("POST", "/api/text-back", {**t, "id": 1, "base": r["hash"]}); self.assertEqual(o["hash"], self.ok("POST", "/api/text-open", t)["hash"]); self.assertTrue(self.ok("POST", "/api/text-check", {**t, "text": "x"})["warnings"]); self.assertIn("cro", self.ok("GET", "/api/mentions")["names"])
        for path in ("text-open", "text-files", "text-save", "text-back", "text-versions", "text-version"):
            for bad in ({}, {"target": 5}, {"target": {"skill": "../x"}, "file": "SKILL.md", "id": 1, "base": "x", "text": "x"}, {"target": {"skill": "cro"}, "file": "..\\..\\x.md", "id": 1, "base": "x", "text": "x"}):
                if path != "text-files" or "file" not in bad or "../x" in str(bad): self.assertIn(self.ask("POST", f"/api/{path}", bad)[0], (400, 409), (path, bad))
        self.assertEqual(409, self.ask("POST", "/api/text-save", {"target": {"skill": "editar"}, "file": "SKILL.md", "text": "x", "base": self.ok("POST", "/api/text-open", {"target": {"skill": "editar"}, "file": "SKILL.md"})["hash"]})[0])
    def test_layout_and_usage(self):
        self.ok("POST", "/api/layout", {"spots": {"cro": [1.5, -2]}}); self.assertEqual({"cro": [1.5, -2]}, self.ok("GET", "/api/layout")["spots"])
        for bad in ({}, {"spots": []}, {"spots": {"cro": [1]}}, {"spots": {"cro": ["1", 2]}}, {"spots": {"cro": [1e9, 2]}}, {"spots": {"cro": [True, 2]}}, {"spots": {"x" * 300: [1, 2]}}): self.assertEqual(400, self.ask("POST", "/api/layout", bad)[0], bad)
        self.assertEqual({"counted", "agents", "rows"}, set(self.ok("GET", "/api/usage"))); self.ok("POST", "/api/count", {})
    def test_recovery(self):
        def cut(what, i):
            if (what, i) == ("step", 1): raise Stop
        self.e.hook = cut; start = self.s.state()
        with self.assertRaises(Stop): self.apply(move("cro", "marketing"))
        self.app = App(self.cfg); self.http.app = self.app; u = self.ok("GET", "/api/board")["unfinished"]; self.assertEqual(["finish", "back"], u["choices"])
        code, out = self.ask("POST", "/api/apply", {"changes": [move("cro", "web")], "answers": {}, "seen": "x"}); self.assertEqual(409, code); self.ok("POST", "/api/recover", {"choice": "back"}); self.same(start, self.s.state()); self.assertIsNone(self.ok("GET", "/api/board")["unfinished"])

    def paused(self, body, during):
        """Runs during() in the middle of an Apply, and gives the news after it."""
        body["seen"] = self.ok("POST", "/api/review", body)["seen"]; there, go = threading.Event(), threading.Event()
        def hold(what, i):
            if (what, i) == ("step", 1): there.set(); go.wait(20)
        self.app.engine.hook = hold; t = threading.Thread(target=lambda: self.ok("POST", "/api/apply", body)); t.start(); self.assertTrue(there.wait(20)); self.assertTrue(self.app.working())
        try: during()
        finally: go.set(); t.join(); self.app.engine.hook = lambda *a: None
        return [l for n in self.ok("GET", "/api/tick?since=0&now=1")["news"] for l in n["lines"]]
    def test_a_second_window_does_not_make_news_of_our_own_change(self):
        def during():
            self.ok("GET", "/api/tick?since=0&now=1"); code, out = self.ask("POST", "/api/apply", {"changes": [move("favicon", "3d")], "answers": {}, "seen": "x"}); self.assertEqual(409, code); self.assertIn("another change", out["error"])
        self.assertEqual([], self.paused({"changes": [move("cro", "marketing")], "answers": {}}, during))
    def test_changes_from_outside_during_an_apply_are_news(self):
        self.assertEqual(["humanizer moved from Web to 3D and games."], self.paused({"changes": [move("cro", "marketing")], "answers": {}}, lambda: os.rename(self.s.vault / "web/humanizer", self.s.vault / "3d/humanizer")))

class Practice(unittest.TestCase):
    def test_a_fresh_practice_copy_over_an_old_one(self):
        from tests import practice, sandbox
        import tempfile; home = Path(tempfile.mkdtemp(prefix="t-", dir=sandbox.ROOT)) / "p"; self.addCleanup(lambda: sandbox.Sandbox.remove(home.parent))
        self.assertTrue(practice.build(home=home).is_file()); (home / "data/running.json").write_text("{}"); self.assertTrue(practice.build(True, home).is_file()); self.assertFalse((home / "data/running.json").exists())
        private = [str(f) for f in home.rglob("*") if f.is_file() and f.name in ("token.json", "storage_state.json", ".env")]; self.assertEqual([], private)

class Window(Actions):
    def setUp(self):
        """app.pyw with a stand-in for the browser: a process that waits until a file appears."""
        super().setUp(); self.stop, self.opened = self.s.root / "stop", self.s.root / "opened"; fake = self.s.root / "browser.py"
        fake.write_text(f"import sys, time, pathlib\nwith open(r'{self.opened}', 'a') as f: f.write(sys.argv[1] + '\\n')\nwhile not pathlib.Path(r'{self.stop}').exists(): time.sleep(.1)\n")
        self.env = {**os.environ, "SKILL_MANAGER_BROWSER": f"{sys.executable}|{fake}"}
    def run_app(self):
        p = subprocess.Popen([sys.executable, str(Path(__file__).resolve().parents[1] / "app.pyw"), "--settings", str(self.s.settings)], env=self.env); self.addCleanup(p.wait); self.addCleanup(p.kill); return p
    def urls(self, n):
        for _ in range(150):
            if self.opened.exists() and len(self.opened.read_text().split()) >= n: return self.opened.read_text().split()
            time.sleep(.1)
        self.fail("no window")
    def call(self, url, path, body=None):
        base, token = url.split("/#"); r = urllib.request.Request(base + path, json.dumps(body).encode() if body is not None else None, {"X-Token": token, "Origin": base, "Content-Type": "application/json"}); return json.loads(urllib.request.urlopen(r, timeout=20).read())
    def test_one_server_for_two_starts_and_it_ends_with_the_window(self):
        a = self.run_app(); first = self.urls(1)[0]; b = self.run_app(); second = self.urls(2)[1]; self.assertEqual(first, second); self.assertRegex(first, r"^http://127\.0\.0\.1:\d+/#[\w-]{40,}$"); self.assertIsNone(a.poll())
        self.stop.write_text(""); a.wait(20); b.wait(20); self.assertFalse((self.cfg.data / "running.json").exists())
    def test_it_never_ends_during_a_check_or_with_a_window_open(self):
        go = self.s.root / "go"; (self.s.scripts / "check.py").write_text(f"import time, pathlib\nend = time.time() + 90\nwhile time.time() < end and not pathlib.Path(r'{go}').exists(): time.sleep(.1)\n")
        a = self.run_app(); url = self.urls(1)[0]; self.call(url, "/api/check", {}); self.stop.write_text(""); time.sleep(7); self.assertIsNone(a.poll(), "the check still runs")
        busy = self.cfg.data / "browser/lockfile"; busy.parent.mkdir(exist_ok=True); busy.write_text(""); go.write_text(""); time.sleep(8); self.assertIsNone(a.poll(), "a second window is open"); self.assertIn("version", self.call(url, "/api/tick"))
        busy.unlink(); a.wait(20)

if __name__ == "__main__": unittest.main()
