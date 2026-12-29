import json, unittest
from unittest import mock
from tests.sandbox import Case, disk
from core import scan
from core.config import Problem

class Board(Case):
    def test_every_skill_is_in_its_place_and_non_skills_are_hidden(self):
        got = {n: s["place"] for n, s in scan.skills(self.cfg).items()}
        self.assertEqual({n: v["place"] for n, v in self.s.all.items()}, got)

    def test_descriptions_multi_line_quoted_and_missing(self):
        for name, head, want in (("cro", "description: >-\n  One\n  two.", "One two."), ("humanizer", "description: 'It''s: ok'", "It's: ok"), ("favicon", "other: x", "")):
            p = self.s.folder(self.s.all[name]["place"]) / name / "SKILL.md"
            p.write_text(f"---\nname: {name}\n{head}\n---\nText", encoding="utf-8")
            self.assertEqual(want, scan.skills(self.cfg)[name]["description"])

    def test_pack_without_skill_md_shows_its_inner_skills(self):
        s = scan.skills(self.cfg)["remocn-pack"]
        self.assertTrue(s["pack"]); self.assertEqual(["inner-one"], s["inner"]); self.assertIn("inner-one", s["description"])

    def test_locked(self):
        s = scan.skills(self.cfg)
        self.assertEqual({"editar", "ed-cortes"}, {n for n, x in s.items() if x["locked"]})

class Health(Case):
    def kinds(self): return {(h["kind"], h["skill"]) for h in scan.health(self.cfg, scan.skills(self.cfg))}
    def test_each_problem_is_found(self):
        before = self.kinds()
        (self.s.claude / "cro").rmdir()
        (self.s.gemini / "copywriting").rmdir(); (self.s.root / "gone").mkdir(); disk.make_junction(self.s.gemini / "copywriting", self.s.root / "gone")
        (self.s.claude / "ask-sonner").rmdir(); (self.s.claude / "ask-sonner").mkdir()
        (self.s.vault / "web/new-one").mkdir(); (self.s.vault / "web/new-one/SKILL.md").write_text("---\ndescription: x\n---\n")
        (self.s.vault / "3d/favicon").mkdir(); (self.s.vault / "3d/favicon/SKILL.md").write_text("---\ndescription: x\n---\n")
        f = self.s.index("marketing"); f.write_bytes(f.read_bytes() + b"- `ghost-skill`: gone\n")
        disk.make_junction(self.s.vault / "3d/blender-core/inside", self.s.root)
        (self.s.claude / "genjutsu").mkdir(); (self.s.claude / "genjutsu/SKILL.md").write_text("x"); disk.make_junction(self.s.claude / "ghost-link", self.s.skills / "cro"); (self.s.claude / "synced").mkdir(exist_ok=True)
        (self.s.gemini / "genjutsu").mkdir(); disk.make_junction(self.s.gemini / "ghost-link", self.s.skills / "cro")
        self.assertEqual(2 * ["broken link"] + 2 * ["real folder"], sorted(h["kind"] for h in scan.health(self.cfg, None) if h["skill"] in ("genjutsu", "ghost-link")), "each agent has its own line")
        new = self.kinds() - before
        self.assertEqual({("missing link", "cro"), ("broken link", "copywriting"), ("real folder", "ask-sonner"), ("not in index", "new-one"), ("two places", "favicon"), ("not in index", "favicon"), ("index line without skill", "ghost-skill"), ("link inside", "blender-core"), ("real folder", "genjutsu"), ("broken link", "ghost-link")}, new)

class Reading(Case):
    def test_reading_leaves_nothing_behind(self):
        """Not even Python's own __pycache__ beside the scripts."""
        files = lambda: {p for d in (self.s.agents, self.s.claude, self.s.gemini, self.s.backups) for p in d.rglob("*")}; before = files(); self.assertFalse([p for p in before if p.name == "__pycache__"])
        self.assertTrue(self.cfg.description("---\ndescription: x\n---\n")); scan.health(self.cfg, None); self.assertEqual(before, files())

class RealIndexes(Case):
    names = None
    def test_all_skills_give_no_false_problem(self):
        self.assertEqual([], [(h["kind"], h["skill"]) for h in scan.health(self.cfg, scan.skills(self.cfg))])

class Archive(Case):
    def test_copies_dates_and_both_log_orders(self):
        a = self.s.archive
        def skill(rel): (a / rel).mkdir(parents=True); (a / rel / "SKILL.md").write_text("---\ndescription: Old copy.\n---\n")
        skill("updated-2026-12-26-232205-web/motion"); skill("cleanup-2026-12-27-projects/sample-project-.agents-skills/motion"); skill("batch-x/other"); skill("batch-x/editar"); skill("batch-x/notebooklm")
        (a / "batch-x/synced").mkdir(); disk.make_junction(a / "batch-x/linked", self.s.root)
        with open(a / "ARCHIVE-LOG.csv", "ab") as f:
            f.write(f'"updated-web","motion","folder","C:\\x","{a}\\updated-2026-12-26-232205-web\\motion"\r\n"2026-11-02","other","claude","{a}\\batch-x\\other","Replaced"\r\n'.encode())
        got = {(c["skill"], c["batch"]): c for c in scan.archive(self.cfg)}
        self.assertEqual({("motion", "updated-2026-12-26-232205-web"), ("motion", "cleanup-2026-12-27-projects"), ("other", "batch-x")}, set(got))
        self.assertEqual(("2026-12-26 23:22", "updated-web"), (got["motion", "updated-2026-12-26-232205-web"]["date"], got["motion", "updated-2026-12-26-232205-web"]["origin"]))
        self.assertEqual(("2026-11-02", "claude"), (got["other", "batch-x"]["date"], got["other", "batch-x"]["origin"]))
        self.assertEqual("sample-project-.agents-skills", got["motion", "cleanup-2026-12-27-projects"]["origin"])
        self.assertEqual(3, len({c["code"] for c in got.values()}))

class Moving(Case):
    def test_a_folder_that_leaves_while_it_is_read(self):
        real, n = scan.entry, []
        def entry(cfg, name, place, folder):
            if name == "favicon" and len(n) < 2: n.append(1); raise FileNotFoundError(folder)
            return real(cfg, name, place, folder)
        with mock.patch.object(scan, "entry", entry): self.assertIn("favicon", scan.skills(self.cfg))
        with mock.patch.object(scan, "entry", side_effect=FileNotFoundError), self.assertRaises(Problem): scan.skills(self.cfg)

class Outside(Case):
    def test_messages_for_what_changed(self):
        a = scan.snapshot(self.cfg)
        (self.s.skills / "cro").rename(self.s.vault / "web/cro"); (self.s.vault / "web/favicon").rename(self.s.root / "favicon")
        (self.s.vault / "marketing/hook-writer").mkdir(); (self.s.vault / "marketing/hook-writer/SKILL.md").write_text("---\ndescription: x\n---\n")
        f = self.s.index("web"); f.write_bytes(f.read_bytes() + b"\nMore\n"); g = self.s.skills / "impeccable/SKILL.md"; g.write_bytes(g.read_bytes() + b"more")
        self.assertEqual({"cro moved from Daily list to Web.", "favicon is gone from Web.", "hook-writer was added to Marketing.", "The Web index was edited.", "impeccable was edited or updated."}, set(scan.changes(self.cfg, a, scan.snapshot(self.cfg))))
        self.assertEqual([], scan.changes(self.cfg, a, a))

if __name__ == "__main__": unittest.main()
