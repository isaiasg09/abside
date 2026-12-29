"""The daily check and updates, with the real scripts and a Git folder in the sandbox in place of GitHub."""
import json, os, unittest
from core import scan
from core.config import Problem
from core.updates import Updates
from tests.helpers import *

class Updating(Actions):
    def setUp(self): super().setUp(); self.s.add_updates(); self.u = Updates(self.cfg, self.e)

    def skills(self): return {k: v for k, v in self.s.state().items() if "skill-updates" not in k}
class WholeWay(Updating):
    def test_the_whole_way(self):
        start = self.skills(); self.u.check(); self.assertEqual(start, self.skills())
        got = self.u.status(); st = {p["name"]: p["status"] for p in got["plan"]}
        self.assertEqual({"favicon": "SAFE", "cro": "LOOK", "humanizer": "BLOCKED"}, st); self.assertIn("update", [b["kind"] for b in got["badges"]["favicon"]]); self.assertRegex(got["checked"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")
        seen = {p["name"]: p["seen"] for p in got["plan"]}
        for n, why in (("humanizer", "can't be installed"), ("cro", "changes first"), ("editar", "locked"), ("..\\x", "isn't"), ("--x", "isn't"), ("", "isn't")):
            with self.assertRaisesRegex(Problem, why): self.u.install(n, seen.get(n, ""))
        with self.assertRaisesRegex(Problem, "changed"): self.u.install("favicon", "other")
        self.assertEqual(start, self.skills())
        # one skill, and only that one
        self.cfg.skill_lock.write_bytes(self.cfg.skill_lock.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))  # as the real one
        old = (self.s.vault / "web/favicon/SKILL.md").read_bytes(); lock = self.cfg.skill_lock.read_bytes(); self.u.install("favicon", seen["favicon"])
        self.assertIn(b"THREE", (self.s.vault / "web/favicon/SKILL.md").read_bytes()); self.assertNotEqual(lock, self.cfg.skill_lock.read_bytes())
        self.assertNotIn(b"npx", (self.s.skills / "cro/SKILL.md").read_bytes())
        self.assertEqual({"favicon": True, "cro": False, "humanizer": False}, {p["name"]: p["installed"] for p in self.u.status()["plan"]}); self.assertNotIn("update", [b["kind"] for b in self.u.status()["badges"].get("favicon", [])])
        with self.assertRaisesRegex(Problem, "already"): self.u.install("favicon", {p["name"]: p["seen"] for p in self.u.status()["plan"]}["favicon"])
        # LOOK: only after its diff was opened
        self.assertIn("npx x", self.u.diff("cro")["diff"]); self.u.install("cro", seen["cro"]); self.assertIn(b"npx", (self.s.skills / "cro/SKILL.md").read_bytes()); self.assertTrue((self.s.claude / "cro/SKILL.md").is_file())
        # going back, also after a move, with its line in the lock file
        self.apply(move("favicon", "3d")); after = self.s.state(); c = self.u.copies("favicon"); self.assertEqual(1, len(c)); p = self.u.previous_plan("favicon", c[0]["code"]); self.assertEqual([], p["problems"]); self.assertTrue(any("daily check" in w for w in p["warnings"]))
        self.u.previous("favicon", c[0]["code"], p["seen"]); self.assertEqual(old, (self.s.vault / "3d/favicon/SKILL.md").read_bytes())
        raw = self.cfg.skill_lock.read_bytes(); self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n")); self.assertGreater(raw.count(b"\r\n"), 5)
        self.assertEqual("old", json.loads(self.cfg.skill_lock.read_text())["skills"]["favicon"]["skillFolderHash"]); self.assertEqual("o/r", json.loads(self.cfg.skill_lock.read_text())["skills"]["favicon"]["source"])
        self.assertTrue(any(b"THREE" in f.read_bytes() for f in self.s.archive.glob("manager-*-3d/favicon/SKILL.md")))
        self.e.undo(self.e.undo_preview()["seen"]); self.same(after, self.s.state())
class ChangedPlan(Updating):
    def test_a_changed_plan_and_a_plan_being_written(self):
        self.u.check(); s = {p["name"]: p["seen"] for p in self.u.status()["plan"]}; self.u.diff("cro"); f = self.s.scripts / "review/cro.diff"; f.write_text(f.read_text() + "+more\n"); start = self.skills()
        with self.assertRaisesRegex(Problem, "changed"): self.u.install("cro", s["cro"])
        with self.assertRaisesRegex(Problem, "changes first"): self.u.install("cro", {p["name"]: p["seen"] for p in self.u.status()["plan"]}["cro"])
        plan_file = self.s.scripts / "plan.json"; good = plan_file.read_bytes(); plan_file.write_bytes(good[:40])
        with self.assertRaisesRegex(Problem, "minute"): self.u.install("favicon", s["favicon"])
        plan_file.write_bytes(good); os.utime(self.s.scripts / "UPDATES.md", (4e9, 4e9))
        with self.assertRaisesRegex(Problem, "minute"): self.u.install("favicon", s["favicon"])
        (self.s.scripts / "UPDATES.md").unlink()
        with self.assertRaisesRegex(Problem, "minute"): self.u.install("favicon", s["favicon"])
        self.assertEqual(start, self.skills())
class Refused(Updating):
    def test_nothing_else_runs_during_an_install_and_no_lock_backup_gives_a_warning(self):
        with self.e.alone():
            with self.assertRaisesRegex(Problem, "another"): self.u.install("favicon", "x")
            with self.assertRaisesRegex(Problem, "another"): self.apply(move("cro", "web"))
        d = self.s.archive / "updated-2026-12-01-101010-web/favicon"; d.mkdir(parents=True); (d / "SKILL.md").write_text("old"); c = self.u.copies("favicon")[0]["code"]
        self.assertTrue(any("version note" in w for w in self.u.previous_plan("favicon", c)["warnings"]))
        with self.assertRaises(Problem): self.u.previous_plan("favicon", "..")
        with self.assertRaises(Problem): self.u.previous_plan("editar", c)
        for where in (d, self.s.vault / "web/favicon"):
            disk.make_junction(where / "inside", self.s.backups); self.assertIn("link inside", self.u.previous_plan("favicon", c)["problems"][0]); (where / "inside").rmdir()
    def test_only_the_two_safe_commands_run(self):
        for f in ("check.py", "update.py"): (self.s.scripts / f).write_text(f"import sys, pathlib\nwith open(pathlib.Path(__file__).with_name('ran.txt'), 'a') as h: h.write('{f} ' + ' '.join(sys.argv[1:]) + '\\n')\n")
        self.u.check(); self.assertEqual("check.py --no-auto --no-prompt\nupdate.py \n", (self.s.scripts / "ran.txt").read_text())

if __name__ == "__main__": unittest.main()
