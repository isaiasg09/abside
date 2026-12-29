import os, shutil, unittest
from core import plan
from core.apply import Changed, Engine
from core.config import Problem
from tests.helpers import *

class Refusals(Actions):
    def refused(self, pattern, *changes, **k):
        now = self.s.state()
        with self.assertRaisesRegex(Problem, pattern): self.apply(*changes, **k)
        self.same(now, self.s.state())
    def test_locked(self):
        for n in ("editar", "ed-cortes"): self.refused("video work", move(n, "web")); self.refused("video work", archive(n))
    def test_toggle_on_before(self):
        d = self.s.agents / "skill-toggle/store"; d.mkdir(); (d / "state.json").write_text("[]"); self.refused("old setup", move("cro", "web"))
    def test_backup_drive_missing(self): self.cfg.backups = self.s.root / "nowhere/backups"; self.refused("backup", move("cro", "web"))
    def test_no_space(self):
        real = shutil.disk_usage; shutil.disk_usage = lambda p: type("U", (), {"free": 100})(); self.addCleanup(setattr, shutil, "disk_usage", real); self.refused("space", move("cro", "web"))
    def test_open_question(self): self.refused("Decide", move("genjutsu", "3d"), answers={})
    def test_path_unknown_skill_and_unknown_place(self):
        for c in (move("..\\..\\x", "web"), move("nothing", "web"), move("cro", "..\\skills"), move("cro", "nowhere"), restore("..\\x", "web"), move("cro", "archive"), {"kind": "delete", "skill": "cro"}, move(["cro"], "web")): self.refused(".", c, answers={})
    def test_name_in_use(self):
        code = self.old_copy("CRO"); self.refused("already", restore(code, "web")); (self.s.vault / "web/cro").mkdir(); self.refused("two places", move("cro", "marketing"))
    def test_real_folder_or_wrong_link_in_an_agent(self):
        (self.s.claude / "favicon").mkdir(); self.refused("Claude Code", move("favicon", "daily"))
        (self.s.gemini / "cro").rmdir(); (self.s.gemini / "cro").mkdir(); self.refused("Antigravity", move("cro", "web"))
        (self.s.gemini / "copywriting").rmdir(); disk.make_junction(self.s.gemini / "copywriting", self.s.root); self.refused("Antigravity", move("copywriting", "web"))
    def test_missing_link_is_skipped(self):
        (self.s.gemini / "cro").rmdir(); a = self.s.state(); self.apply(move("cro", "web")); self.e.undo(self.e.undo_preview()["seen"]); self.same(a, self.s.state())
    def test_link_inside_a_skill(self): disk.make_junction(self.s.skills / "cro/inside", self.s.root / "backups"); self.refused("link inside", move("cro", "web"), answers={})
    def test_topic_names(self):
        for n in ("web", "Web", "daily", "archive", "skills", "claude", "gemini-config", "con", "nul", "a b", "..", "x\\y", "", "synced", "-x", "x" * 60): self.refused(".", topic(n), answers={})
        self.refused("one line", topic("ok", when="a\nb"), answers={}); self.refused("one line", topic("ok", label=""), answers={}); self.refused("`", topic("ok", when="a `b`"), answers={})
    def test_changed_after_review(self):
        c = [move("cro", "marketing")]; seen = plan.build(self.cfg, c, {})["seen"]
        for change in (lambda: self.s.index("web").write_bytes(self.s.index("web").read_bytes() + b"x\n"), lambda: (self.s.skills / "cro/new.txt").write_text("x"), lambda: (self.s.gemini / "cro").rmdir()):
            change(); now = self.s.state()
            with self.assertRaises(Changed): self.e.apply(c, {}, seen)
            self.same(now, self.s.state()); seen = plan.build(self.cfg, c, {})["seen"]
        self.s.index("saas").write_bytes(b"other"); self.e.apply(c, {}, seen)
    def test_changed_during_the_backup(self):
        c = [move("cro", "marketing")]; seen = plan.build(self.cfg, c, {})["seen"]
        self.e.hook = lambda what, i: what == "backed up" and (self.s.skills / "cro/late.txt").write_text("x")
        with self.assertRaises(Changed): self.e.apply(c, {}, seen)
        self.assertTrue((self.s.skills / "cro/late.txt").is_file()); self.assertIsNone(self.e.unfinished())
    def test_only_one_at_a_time(self):
        def again(what, i):
            if what == "backed up":
                with self.assertRaisesRegex(Problem, "another"): self.e.apply([], {}, "")
                self.seen_busy = True
        self.e.hook = again; self.apply(move("cro", "web")); self.assertTrue(self.seen_busy)
    def test_the_engine_checks_places_and_locks_itself(self):
        """Also when a plan is wrong. plan.py isn't the only one that checks."""
        for a, b, why in ((self.s.skills / "editar", self.s.vault / "web/editar", "locked"), (self.s.skills / "cro", self.s.root / "cro", "may not change"), (self.s.projects / "sample-project", self.s.vault / "web/x", "may not change")):
            def build(stamp): p = plan.Builder(self.cfg); p.move(a, b); return {"title": "x", "steps": p.steps(), "blobs": {}, "backup": [], "problems": [], "lines": [], "seen": "x"}
            now = self.s.state()
            with self.assertRaisesRegex(Problem, why): self.e.run(build, "x", "apply")
            self.same(now, self.s.state())
    def test_restore_when_an_agent_has_a_real_folder_with_that_name(self):
        code = self.old_copy(); (self.s.claude / "old-skill").mkdir(); self.refused("Claude Code", restore(code, "web"))
    def test_undo_with_a_new_link_inside(self):
        self.apply(move("cro", "web")); disk.make_junction(self.s.vault / "web/cro/inside", self.s.backups); now = self.s.state()
        with self.assertRaisesRegex(Problem, "link inside"): self.e.undo_preview()
        self.same(now, self.s.state())
    def test_guard_refuses_outside(self):
        for p in ("C:/Windows/x", self.s.root / "x", self.s.home / ".agents/x", str(self.s.skills) + "\\..\\..\\x", self.s.skills): self.assertRaises(Problem, self.cfg.guard, p)
    def test_core_never_deletes_folders_with_content(self):
        for f in (disk.Path(plan.__file__).parent).glob("*.py"):
            for bad in ("rmtree", "shutil.move", "removedirs", "rd /s", "Remove-Item", "mklink", "shell=True"): self.assertNotIn(bad, f.read_text(encoding="utf-8"), f.name)

if __name__ == "__main__": unittest.main()
