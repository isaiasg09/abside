import csv, io, json, unittest
from core import plan, scan
from core.config import Problem
from tests.helpers import *

class EachAction(Actions):
    def test_apply_does_it_and_undo_returns_to_the_exact_start(self):
        for name, changes in every_action(self).items():
            with self.subTest(name):
                start = self.s.state(); self.apply(*changes); after = self.s.state(); self.assertNotEqual(start, after)
                self.assertEqual([], [h for h in scan.health(self.cfg, scan.skills(self.cfg)) if h["kind"] != "index line without skill"])
                self.e.undo(self.e.undo_preview()["seen"]); self.same(start, self.s.state())

class Details(Actions):
    def test_leaving_the_daily_list(self):
        self.apply(move("cro", "marketing"))
        self.assertTrue((self.s.vault / "marketing/cro/SKILL.md").is_file())
        for d in (self.s.skills, self.s.claude, self.s.gemini): self.assertFalse(disk.there(d / "cro"))
        self.assertIn(b"- `cro` (m): ", self.s.index("web").read_bytes()); self.assertIn(b"\n- `cro`: ", self.s.index("marketing").read_bytes()); self.assertNotIn(b"\r", self.s.index("web").read_bytes())
    def test_entering_the_daily_list(self):
        self.apply(move("favicon", "daily"))
        for d in (self.s.claude, self.s.gemini): self.assertTrue(disk.points_to(d / "favicon", self.s.skills / "favicon"))
    def test_the_list_of_steps_can_be_followed_by_hand(self):
        self.apply(topic(), move("cro", "music")); f = max(self.s.backups.glob("skill-manager-*")); text = (f / "WHAT-CHANGED.txt").read_text("utf-8")
        self.assertNotIn("None", text); self.assertIn(f"Create text: {self.s.vault / 'music-index.md'}", text)
        for l in text.splitlines():
            if "(old text: " in l: self.assertTrue((f / l.split("(old text: ")[1][:-1]).is_file(), l)
    def test_an_empty_log_goes_back_too(self):
        log = self.s.archive / "ARCHIVE-LOG.csv"; log.write_bytes(b""); self.apply(archive("favicon")); self.assertIn(b"favicon", log.read_bytes()); self.e.undo(self.e.undo_preview()["seen"]); self.assertEqual(b"", log.read_bytes())
    def test_archive_row_and_restore_choice(self):
        before = (self.s.archive / "ARCHIVE-LOG.csv").read_bytes()
        self.apply(archive("favicon")); raw = (self.s.archive / "ARCHIVE-LOG.csv").read_bytes()
        self.assertTrue(raw.startswith(before) and raw.endswith(b'"\r\n'))
        row = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))[-1]
        self.assertEqual(["manager-web", "favicon", "folder", str(self.s.vault / "web/favicon")], row[:4]); self.assertTrue((disk.Path(row[4]) / "SKILL.md").is_file())
        self.apply(restore(self.code("favicon"), "daily")); self.assertTrue((self.s.claude / "favicon/SKILL.md").is_file())
    def test_new_topic_reaches_all_four_files_and_the_scripts(self):
        self.apply(topic("music", "Music", "Music and sound"))
        want = f"- Music and sound: `{self.s.vault}\\music-index.md`".encode()
        for k, f in self.s.routers.items(): self.assertEqual(1, f.read_bytes().count(want), k)
        self.assertEqual({"label": "Music", "index": "music-index.md"}, self.cfg.topics()["music"])
        plan_text = self.s.routers["plan"].read_text(); self.assertLess(plan_text.index("## The rule"), plan_text.index("music-index"))

class Undo(Actions):
    def test_undo_twice_goes_back_two_steps(self):
        a = self.s.state(); self.apply(move("cro", "web")); b = self.s.state(); self.apply(move("cro", "marketing"))
        self.e.undo(self.e.undo_preview()["seen"]); self.same(b, self.s.state()); self.e.undo(self.e.undo_preview()["seen"]); self.same(a, self.s.state())
        self.assertIsNone(self.e.undo_preview())
    def test_undo_works_after_closing_the_app(self):
        a = self.s.state(); self.apply(move("cro", "web")); self.e = type(self.e)(self.cfg); self.e.undo(self.e.undo_preview()["seen"]); self.same(a, self.s.state())
    def test_undo_keeps_what_was_edited_elsewhere(self):
        self.apply(archive("favicon")); f = self.s.index("web"); f.write_bytes(f.read_bytes().replace(b"# Web skills", b"# My web skills"))
        with open(self.s.archive / "ARCHIVE-LOG.csv", "ab") as h: h.write(b'"other","x","folder","a","b"\r\n')
        self.e.undo(self.e.undo_preview()["seen"]); t = f.read_bytes()
        self.assertIn(b"# My web skills", t); self.assertIn(b"- `favicon`: ", t)
        log = (self.s.archive / "ARCHIVE-LOG.csv").read_bytes(); self.assertIn(b'"other","x"', log); self.assertNotIn(b"favicon", log)
    def test_undo_refuses_when_its_own_line_changed(self):
        self.apply(move("cro", "marketing")); f = self.s.index("marketing"); f.write_bytes(f.read_bytes().replace(b"\n- `cro`: ", b"\n- `cro`: mine, ")); now = self.s.state()
        with self.assertRaisesRegex(Problem, "marketing-index.md"): self.e.undo_preview()
        self.same(now, self.s.state())

class Backup(Actions):
    def test_writes_wait_for_the_drive(self):
        import os; seen = []; disk.sync = lambda f: (seen.append(f), os.fsync(f)); self.addCleanup(setattr, disk, "sync", lambda f: None)
        a = self.s.state(); self.apply(move("cro", "marketing")); self.assertGreater(len(seen), 10); self.e.undo(self.e.undo_preview()["seen"]); self.same(a, self.s.state())
    def test_backup_holds_the_skill_and_the_texts(self):
        text = self.s.index("web").read_bytes(); done = self.apply(move("cro", "marketing")); b = self.cfg.backups / done["id"]
        self.assertTrue((b / "skills/cro/SKILL.md").is_file()); self.assertIn(text, [p.read_bytes() for p in (b / "text").iterdir()]); self.assertIn("cro", (b / "WHAT-CHANGED.txt").read_text(encoding="utf-8"))
    def test_backup_holds_the_archive_log(self):
        log = self.cfg.log.read_bytes(); done = self.apply(archive("favicon")); self.assertIn(log, [p.read_bytes() for p in (self.cfg.backups / done["id"] / "text").iterdir()])
    def test_a_log_without_a_last_line_break_comes_back_exactly(self):
        self.cfg.log.write_bytes(self.cfg.log.read_bytes().rstrip(b"\r\n")); a = self.s.state(); self.apply(archive("favicon"), archive("cro")); self.e.undo(self.e.undo_preview()["seen"]); self.same(a, self.s.state())
    def test_indexes_with_windows_line_ends_keep_them(self):
        for t in self.s.topics: f = self.s.index(t); f.write_bytes(b"\xef\xbb\xbf" * (t == "web") + f.read_bytes().replace(b"\n", b"\r\n"))
        a = self.s.state(); self.apply(move("genjutsu", "3d"), move("favicon", "video"), move("cro", "saas"), move("copywriting", "marketing"))
        for t in self.s.topics: b = self.s.index(t).read_bytes(); self.assertEqual(b.count(b"\n"), b.count(b"\r\n"), t); self.assertNotIn(b"\r\r", b)
        self.e.undo(self.e.undo_preview()["seen"]); self.same(a, self.s.state())
    def test_backup_keeps_two_folders_with_the_same_name_apart(self):
        old = self.old_copy("favicon", "updated-2026-12-01-101010-web") and self.s.archive / "updated-2026-12-01-101010-web/favicon"; now = self.s.vault / "web/favicon"; aside = self.s.archive / "manager-x-web"
        new_text, old_text = ((d / "SKILL.md").read_bytes() for d in (now, old)); start = self.s.state()
        def build(stamp):
            b = plan.Builder(self.cfg); b.mkdir(aside); b.move(now, aside / "favicon"); b.move(old, now); b.backup += [str(now), str(old)]
            return {"title": "swap", "steps": b.steps(), "blobs": {}, "backup": b.backup, "problems": [], "lines": [], "seen": "x"}
        done = self.e.run(build, "x", "swap"); folder = self.cfg.backups / done["id"]
        self.assertEqual(old_text, (now / "SKILL.md").read_bytes()); self.assertEqual({new_text, old_text}, {p.read_bytes() for p in folder.glob("skills/*/SKILL.md")})
        note = (folder / "WHAT-CHANGED.txt").read_text(encoding="utf-8"); self.assertIn(f"skills\\favicon-2  is the copy of  {old}", note)
        self.e.undo(self.e.undo_preview()["seen"]); self.same(start, self.s.state())
    def test_review_says_name_stops_working_and_shows_project_warnings(self):
        p = self.s.projects / "shop"; (p / ".claude/agents").mkdir(parents=True); (p / "AGENTS.md").write_text("Use `cro` here\n"); (p / ".claude/agents/w.md").write_text("skills:\n  - cro\n"); (p / "clients.md").write_text("cro secret\n")
        c = plan.build(self.cfg, [move("cro", "web")], {})["cards"][0]
        self.assertTrue(any("/cro" in d for d in c["does"])); self.assertEqual({("shop\\AGENTS.md", 1), ("shop\\.claude\\agents\\w.md", 2)}, {(w["file"], w["line"]) for w in c["projects"]})

if __name__ == "__main__": unittest.main()
