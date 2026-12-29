"""An error, or a power cut, at every step of every action. Afterwards everything is exactly as at the start, or finished."""
import os, threading, unittest
from pathlib import Path
from core import plan
from core.apply import Engine
from core.config import Problem
from tests.helpers import *

def points(t, changes):
    """Every (moment, step number) an Apply passes."""
    seen = []; t.e.hook = lambda *a: a[0].endswith(" did") or seen.append(a); t.apply(*changes); t.e.hook = lambda *a: None; t.e.undo(t.e.undo_preview()["seen"]); return seen

class Quick(Actions):
    def setUp(self):
        """toggle.py really runs once in each group. After that its answer is repeated, because it only reads and nothing here switches it."""
        super().setUp(); self.e._toggle(); real = Engine._toggle; Engine._toggle = lambda e: None; self.addCleanup(setattr, Engine, "_toggle", real)

class Every(Quick):
    action, part, parts = "", 0, 1
    def test_error_and_stop_at_each_point(self):
        actions = every_action(self); start = self.s.state(); count = 0; self.assertEqual(set(ACTIONS), set(actions))
        for name, changes in [(self.action, actions[self.action])]:
            answers = self.answers(changes); self.assertTrue(self.s.state() == start); at = points(self, changes); self.same(start, self.s.state())
            self.apply(*changes, answers=answers); end = {k: v for k, v in self.s.state().items() if "manager-" not in k and "ARCHIVE-LOG" not in k}; self.e.undo(self.e.undo_preview()["seen"])
            for p in at[self.part::self.parts]:
                with self.subTest(action=name, point=p, kind="error"):
                    def fail(*a):
                        if a == p: raise OSError("test error")
                    self.e.hook = fail
                    with self.assertRaises((Problem, OSError)): self.apply(*changes, answers=answers)
                    self.e.hook = lambda *a: None; self.same(start, self.s.state()); self.assertIsNone(self.e.unfinished())
                for choice in ("back", "finish"):
                    with self.subTest(action=name, point=p, kind=choice):
                        def cut(*a):
                            if a == p: raise Stop
                        self.e.hook = cut
                        with self.assertRaises(Stop): self.apply(*changes, answers=answers)
                        self.e = Engine(self.cfg); count += 1
                        if not self.e.unfinished(): self.assertIn(p[0], ("preparing", "backed up", "finished")); 
                        else: self.assertRaises(Problem, self.apply, move("impeccable", "web")); self.e.recover(choice)
                        now = self.s.state()
                        if now != start or choice == "finish" and p[0] == "step":
                            self.same(end, {k: v for k, v in now.items() if "manager-" not in k and "ARCHIVE-LOG" not in k}); self.e.undo(self.e.undo_preview()["seen"])
                        self.same(start, self.s.state())
        self.assertGreater(count, 0)

# One group for each action, and more for the long ones, so they run at the same time. Together they cover every point.
ACTIONS = {"daily to topic": 1, "topic to daily": 1, "topic to topic": 1, "archive daily": 1, "archive topic": 1, "restore to topic": 1, "restore to daily": 1, "fix paths": 1, "previous version": 1, "new topic with a skill": 3, "several": 4}
for a, n in ACTIONS.items():
    for k in range(n): c = f"Every_{a.replace(' ', '_')}_{k + 1}"; globals()[c] = type(c, (Every,), {"action": a, "part": k, "parts": n, "__module__": __name__})
del Every

class Harder(Actions):
    def test_stop_while_going_back(self):
        c = [move("cro", "marketing")]; start = self.s.state(); n = 0
        for k in range(12):
            def cut(what, i):
                if what == "step" and i == 3: raise OSError("test error")
                if what == "back" and i == k: raise Stop
            self.e.hook = cut
            try: self.apply(*c)
            except Stop: n += 1; self.e = Engine(self.cfg); self.assertEqual(["back"], self.e.unfinished()["choices"]); self.e.recover("back")
            except Problem: self.e.hook = lambda *a: None
            self.same(start, self.s.state())
        self.assertGreater(n, 2)
class AfterStep(Quick):
    action = "archive daily"
    def test_stop_right_after_a_step_before_it_is_noted(self):
        """The step is done, but the progress file doesn't say so yet."""
        def at(*points):
            left = list(points)
            def hook(*a):
                if left and a == left[0][:2]: raise left.pop(0)[2]
            return hook
        actions = every_action(self); start = self.s.state(); n = 0
        for name in (self.action,):
            c = actions[name]; size = len([p for p in points(self, c) if p[0] == "step"]); self.same(start, self.s.state())
            for i in range(size):
                with self.subTest(action=name, step=i, then="finish fails"):
                    self.e.hook = at(("step did", i, Stop)); self.assertRaises(Stop, self.apply, *c); self.e = Engine(self.cfg)
                    if i + 1 < size: self.e.hook = at(("step", i + 1, OSError("test error"))); self.assertRaises(Problem, self.e.recover, "finish"); n += 1
                    else: self.e.recover("finish"); self.e.undo(self.e.undo_preview()["seen"])
                    self.e.hook = lambda *a: None; self.same(start, self.s.state()); self.assertIsNone(self.e.unfinished())
                with self.subTest(action=name, step=i, then="two stops while going back"):
                    self.e.hook = at(("step did", i, Stop)); self.assertRaises(Stop, self.apply, *c)
                    for k in range(2):
                        self.e = Engine(self.cfg); self.e.hook = at(("back did", k, Stop))
                        try: self.e.recover("back"); break
                        except Stop: n += 1
                    self.e = Engine(self.cfg)
                    if self.e.unfinished(): self.e.recover("back")
                    self.same(start, self.s.state())
        self.assertGreater(n, 5)
class AfterStep2(AfterStep): action = "previous version"
class AfterStep3(AfterStep): action = "daily to topic"

class Harder2(Actions):
    def test_stop_before_going_back_is_noted(self):
        start = self.s.state(); real = self.e._mark
        def mark(id_, **new):
            if new.get("status") == "going back": raise Stop
            real(id_, **new)
        def fail(at): return lambda what, i: (_ for _ in ()).throw(OSError("test error")) if (what, i) == ("step", at) else None
        self.e.hook = fail(1); self.e._mark = mark; self.assertRaises(Stop, self.apply, move("cro", "marketing")); self.e = Engine(self.cfg); self.e.hook = fail(3)
        try: self.e.recover("finish")
        except Problem: pass
        self.e.hook = lambda *a: None; self.same(start, self.s.state()); self.assertIsNone(self.e.unfinished())
    def test_stop_while_noting_an_undo(self):
        self.apply(move("cro", "3d")); one = self.s.state(); self.apply(move("cro", "web")); real = self.e._save; count = [0]
        def save(all_): real(all_); count[0] += any(h["kind"] == "undo" and h["status"] == "done" for h in all_); count[0] == 1 and self.fail_now()
        self.fail_now = lambda: (_ for _ in ()).throw(Stop()); self.e._save = save
        self.assertRaises(Stop, self.e.undo, self.e.undo_preview()["seen"]); self.e = Engine(self.cfg); self.same(one, self.s.state())
        self.assertTrue(self.e.undo_preview()["does"]); self.e.undo(self.e.undo_preview()["seen"]); self.assertTrue((self.s.skills / "cro").is_dir())
    def test_a_file_held_for_a_moment_is_no_failure(self):
        """The app's own path search and virus checks open files for a moment."""
        f = open(self.s.skills / "cro/SKILL.md", "rb"); self.e.hook = lambda what, i: (what, i) == ("step", 0) and threading.Timer(.8, f.close).start(); self.apply(move("cro", "marketing")); self.assertTrue((self.s.vault / "marketing/cro").is_dir())
    def test_a_text_or_the_history_held_for_a_moment_is_no_failure(self):
        """As when the board reads the history, or a virus check an index, right when the app writes it."""
        held = []
        def hold(p): f = open(p, "rb"); held.append(p); threading.Timer(.8, f.close).start()
        self.apply(move("favicon", "3d")); real = self.e._save
        def save(all_): self.e._save = real; hold(self.e.file); real(all_)
        self.e._save = save; self.e.hook = lambda what, i: (what, i) == ("step", 3) and hold(self.s.index("web")); self.apply(move("cro", "marketing")); self.assertEqual(2, len(held)); self.assertTrue((self.s.vault / "marketing/cro").is_dir()); self.assertIsNone(self.e.unfinished())
    def test_work_written_while_the_app_waits_is_kept(self):
        f, start = self.s.index("web"), self.s.state(); old = f.read_bytes()
        def agent(what, i):
            if (what, i) != ("step", 3): return
            h = open(f, "r+b"); threading.Timer(.6, lambda: (h.seek(0), h.write(b"# Mine" + old), h.close())).start()
        self.e.hook = agent
        with self.assertRaisesRegex(Problem, "another program"): self.apply(move("cro", "marketing"))
        self.assertEqual(b"# Mine" + old, f.read_bytes()); self.assertIsNone(self.e.unfinished()); f.write_bytes(old); self.same(start, self.s.state())
    def test_open_file_changes_nothing(self):
        start = self.s.state()
        with open(self.s.skills / "cro/SKILL.md", "rb"):
            with self.assertRaisesRegex(Problem, "open"): self.apply(move("cro", "web"))
        self.same(start, self.s.state())
    def test_newer_work_is_never_overwritten(self):
        f = self.s.index("marketing")
        def other(what, i):
            if what == "finished": f.write_bytes(b"new work by an agent\n"); raise OSError("test error")
        self.e.hook = other
        with self.assertRaisesRegex(Problem, "by hand"): self.apply(move("cro", "marketing"))
        self.assertEqual(b"new work by an agent\n", f.read_bytes()); self.assertEqual([], self.e.unfinished()["choices"])
        with self.assertRaises(Problem): self.apply(move("impeccable", "web"))
        self.e.accept_by_hand(); self.assertIsNone(self.e.unfinished())
    def test_another_program_changes_the_next_step_first(self):
        """The step that finds it touched nothing yet, so everything before it goes back and the other program's work stays."""
        web, marketing = self.s.index("web"), self.s.index("marketing"); mine = lambda f: lambda: f.write_bytes(f.read_bytes().replace(b"skills", b"skills (mine)", 1))
        def folder(d): return lambda: (d.mkdir(), (d / "own.md").write_text("mine"))
        start = self.s.state(); log = self.s.archive / "ARCHIVE-LOG.csv"
        for c, at, touch, undo in ((move("cro", "marketing"), 3, mine(web), None), (move("cro", "marketing"), 4, mine(marketing), None), (move("favicon", "daily"), 0, folder(self.s.skills / "favicon"), self.s.skills / "favicon"), (move("favicon", "daily"), 1, folder(self.s.claude / "favicon"), self.s.claude / "favicon"), (move("favicon", "daily"), 2, folder(self.s.gemini / "favicon"), self.s.gemini / "favicon")):
            with self.subTest(change=c, step=at):
                old = {f: f.read_bytes() for f in (web, marketing)}; self.e.hook = lambda what, i: touch() if (what, i) == ("step", at) else None
                with self.assertRaisesRegex(Problem, "another program"): self.apply(c)
                self.e.hook = lambda *a: None; self.assertIsNone(self.e.unfinished())
                if undo: self.assertEqual("mine", (undo / "own.md").read_text()); (undo / "own.md").unlink(); undo.rmdir()
                else: self.assertEqual(1, sum(b"(mine)" in f.read_bytes() for f in old)); [f.write_bytes(b) for f, b in old.items()]
                self.same(start, self.s.state())
    def test_another_program_changes_the_next_step_while_the_pc_was_off(self):
        start = self.s.state(); f = self.s.index("marketing"); old = f.read_bytes(); new = old.replace(b"skills", b"skills (mine)", 1)
        def cut(what, i):
            if (what, i) == ("step", 4): raise Stop
        self.e.hook = cut; self.assertRaises(Stop, self.apply, move("cro", "marketing")); f.write_bytes(new); self.e = Engine(self.cfg)
        self.assertRaises(Problem, self.e.recover, "back"); self.assertEqual(new, f.read_bytes()); self.assertTrue((self.s.vault / "marketing/cro").is_dir())   # nobody can tell if the step ran, so it stays by hand
    def test_a_file_or_a_link_is_not_taken_for_an_empty_folder(self):
        from core.apply import check
        d = self.s.vault / "gone"; s = [{"op": "rmdir", "path": str(d)}]; d.mkdir(); self.assertIsNone(check(s)); d.rmdir(); d.write_text("x"); self.assertIn("something else", check(s)); d.unlink(); disk.make_junction(d, self.s.root / "backups"); self.assertIn("something else", check(s))
    def test_finish_stops_when_the_cut_step_cannot_be_judged(self):
        for spoil in ("file", "link"):
            with self.subTest(spoil=spoil):
                f = self.s.vault / "web/favicon"
                def cut(what, i):
                    if (what, i) == ("step did", 1): raise Stop
                self.e.hook = cut; self.assertRaises(Stop, self.apply, archive("favicon")); batch = max(self.s.archive.glob("manager-*")); away = self.s.root / f"away-{spoil}"; (batch / "favicon").rename(away)
                f.write_text("x") if spoil == "file" else disk.make_junction(f, self.s.root / "backups"); self.e = Engine(self.cfg)
                with self.assertRaisesRegex(Problem, "Go back"): self.e.recover("finish")
                self.assertTrue(self.e.unfinished(), "it doesn't say everything is back"); self.assertRaises(Problem, self.e.recover, "back"); self.assertEqual("by hand", self.e.unfinished()["status"])
                f.unlink() if spoil == "file" else f.rmdir(); away.rename(f); batch.rmdir(); self.e.accept_by_hand()
    def test_edits_elsewhere_survive_going_back(self):
        f = self.s.index("web"); start = f.read_bytes()
        def other(what, i):
            if what == "step" and i == 4: f.write_bytes(f.read_bytes().replace(b"# Web skills", b"# Mine")); raise OSError("test error")
        self.e.hook = other
        with self.assertRaises(Problem): self.apply(move("cro", "marketing"))
        self.assertEqual(start.replace(b"# Web skills", b"# Mine"), f.read_bytes()); self.assertTrue((self.s.claude / "cro/SKILL.md").is_file())
    def test_a_file_made_by_another_program_meanwhile_stays(self):
        """Theirs appears after our temporary file is ready. Held open for a moment, and not held."""
        index = self.s.vault / "music-index.md"; self.addCleanup(setattr, disk, "sync", disk.sync)
        for held in (True, False):
            with self.subTest(held=held):
                hit = []; f = []; timer = threading.Timer(.8, lambda: f[0].close())
                def late(fd):
                    if not hit and (self.s.vault / "music-index.md.skill-manager.tmp").exists():
                        hit.append(1); index.write_bytes(b"THEIRS"); held and (f.append(open(index, "rb")), timer.start())
                disk.sync = late
                with self.assertRaises(Problem): self.apply(topic(), move("cro", "music"))
                self.assertTrue(hit); self.assertEqual(b"THEIRS", index.read_bytes()); self.assertTrue((self.s.skills / "cro/SKILL.md").is_file()); self.assertIsNone(self.e.unfinished()); held and timer.join(); index.unlink()
    def test_a_file_that_changes_while_a_removal_waits_stays(self):
        self.apply(topic(), move("cro", "music")); index = self.s.vault / "music-index.md"; real, hit = os.unlink, []
        def no(p, *a, **k):
            if Path(p).name == index.name and not hit: hit.append(1); index.write_bytes(b"THEIRS"); raise PermissionError(13, "held")
            return real(p, *a, **k)
        self.addCleanup(setattr, os, "unlink", real); os.unlink = no
        with self.assertRaises(Problem) as why: self.e.undo(self.e.undo_preview()["seen"])
        self.assertTrue(hit, why.exception); self.assertEqual(b"THEIRS", index.read_bytes())
    def test_a_read_that_is_refused_for_a_moment(self):
        import builtins; f = self.s.root / "note.json"; f.write_bytes(b"x"); real, left = open, [2]
        def no(p, *a, **k):
            if str(p).endswith("note.json") and left[0]: left[0] -= 1; raise PermissionError(13, "held")
            return real(p, *a, **k)
        self.addCleanup(setattr, builtins, "open", real); builtins.open = no; self.assertEqual(b"x", disk.read(f)); self.assertEqual(0, left[0])
    def test_two_writes_of_one_file_at_once(self):
        f = self.s.root / "note.json"; texts = [bytes([65 + i]) * 200_000 for i in range(8)]; bad = []
        def go(d):
            try:
                for _ in range(12): disk.write(f, d)
            except OSError as e: bad.append(repr(e))
        all_ = [threading.Thread(target=go, args=(d,)) for d in texts]; [t.start() for t in all_]; [t.join() for t in all_]
        self.assertEqual([], bad); self.assertIn(f.read_bytes(), texts); self.assertEqual([], list(self.s.root.glob("*.tmp")))
    def test_claude_code_starts_between_any_two_steps(self):
        def hook(*a):
            for d in self.s.skills.iterdir():
                if d.is_dir() and d.name not in ("synced", ".trash") and not (self.s.claude / d.name).exists(): disk.there(self.s.claude / d.name) or disk.make_junction(self.s.claude / d.name, d)
        start = self.s.state(); self.e.hook = hook
        for c in ([move("cro", "marketing")], [move("favicon", "daily")]):
            self.apply(*c); hook(); n = c[0]["skill"]; self.assertEqual(c[0]["to"] == "daily", disk.there(self.s.claude / n)); self.e.undo(self.e.undo_preview()["seen"]); hook(); self.same(start, self.s.state())

if __name__ == "__main__": unittest.main()
