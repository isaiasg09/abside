"""Full paths of a moved skill, written inside other skills: found, fixed as a separate Apply, and undone."""
import json, unittest
from core import paths, plan
from core.apply import Changed, Engine
from core.config import Problem
from tests.helpers import *

class Writing(Actions):
    """Which ways of writing a path are changed."""
    def fix(self, text, old="daily", new="web", name="motion"):
        f = lambda p: self.s.folder(p) / name
        return paths.replace(self.cfg, text, name, [f(old)], f(new))
    def test_each_way_of_writing_it(self):
        h = str(self.s.home); d = h.replace("\\", "\\\\"); u = h.replace("\\", "/"); low = h[0].lower() + h[1:].upper()
        for a, b in ((f"{h}\\.agents\\skills\\motion\\x.md", f"{h}\\.agents\\skill-vault\\web\\motion\\x.md"), (f"{u}/.agents/skills/motion", f"{u}/.agents/skill-vault/web/motion"), (f'"{d}\\\\.agents\\\\skills\\\\motion\\\\a"', f'"{d}\\\\.agents\\\\skill-vault\\\\web\\\\motion\\\\a"'),
                     ("~/.agents/skills/motion/SKILL.md", "~/.agents/skill-vault/web/motion/SKILL.md"), ("cd $HOME/.agents/skills/motion.", "cd $HOME/.agents/skill-vault/web/motion."), ("~\\.agents\\skills\\motion", "~\\.agents\\skill-vault\\web\\motion"), (f"{low}\\.agents\\skills\\motion", f"{low}\\.agents\\skill-vault\\web\\motion"),
                     ("~/.agents\\skills\\motion", "~/.agents\\skill-vault\\web\\motion"), ("$HOME\\.agents/skills/motion/x", "$HOME\\.agents/skill-vault/web/motion/x"),
                     ("(~/.agents/skills/motion) and ~/.agents/skills/motion", "(~/.agents/skill-vault/web/motion) and ~/.agents/skill-vault/web/motion")):
            self.assertEqual((b, False), self.fix(a), a)
    def test_names_that_only_start_alike_stay(self):
        for a in ("~/.agents/skills/motion-assets/x", "~/.agents/skills/motion.old", "~/.agents/skills/motion2", "~/.agents/skills/emotion", "~/.agents/skills/", "motion", "x~/.agents/skills/motion2"): self.assertEqual((a, False), self.fix(a), a)
    def test_link_folders_change_only_when_it_left_the_daily_list(self):
        for a, b in (("~/.claude/skills/motion/a", "~/.agents/skill-vault/web/motion/a"), ("~/.gemini/config/skills/motion", "~/.agents/skill-vault/web/motion")):
            self.assertEqual((b, False), self.fix(a)); self.assertEqual((a, False), self.fix(a, "marketing", "daily")); self.assertEqual((a, False), self.fix(a, "marketing", "web"))
    def test_short_paths_are_for_a_person(self):
        for a in (".agents/skills/motion/x.md", "see .agents\\skills\\motion", "/c/Users/x/.agents/skills/motion"): self.assertEqual((a, True), self.fix(a), a)

class Fixing(Actions):
    def put(self, name, file, data):
        p = self.s.folder(self.s.all[name]["place"]) / name / file; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return p
    def setUp(self):
        super().setUp(); self.old = str(self.s.skills / "cro").encode()
        self.a = self.put("humanizer", "notes.md", b"\xef\xbb\xbfone\r\nsee " + self.old + b"\\x.md\r\nlast ~/.agents/skills/cro")
        self.b = self.put("favicon", "data.json", b'{"p": "' + self.old.replace(b"\\", b"\\\\") + b'"}\n')
        self.own = self.put("cro", "self.md", b"~/.agents/skills/cro/self.md\n")
        self.bin = self.put("favicon", "x.dat", b"\0" + self.old); self.key = self.put("favicon", ".env", self.old); self.lock = self.put("editar", "e.md", self.old); self.big = self.put("favicon", "big.txt", self.old + b"x" * 1_000_001)
        self.mcp = self.put("favicon", "mcp-config.json", self.old); self.secret = self.put("favicon", "client_secret.json", self.old)
    def fix(self, skip=(), names=("cro",)): names = list(names); p = paths.plan(self.cfg, names, skip); return self.e.run(lambda s: paths.plan(self.cfg, names, skip), p["seen"], "fix")
    def test_review_lists_the_files_before_the_move(self):
        found = paths.for_moves(self.cfg, plan.build(self.cfg, [move("cro", "web")], {})["moves"])
        self.assertEqual({("humanizer", "notes.md"), ("favicon", "data.json"), ("cro", "self.md"), ("editar", "e.md")}, {(f["skill"], f["file"]) for f in found})
        self.assertEqual({"editar"}, {f["skill"] for f in found if f["hand"]})
        self.assertTrue(paths.for_moves(self.cfg, {"cro": ("daily", "archive")}))
    def test_fix_then_undo_only_the_fix_then_the_move(self):
        start = self.s.state(); self.apply(move("cro", "marketing")); moved = self.s.state(); new = str(self.s.vault / "marketing/cro").encode()
        self.assertEqual({"cro": 4}, {n: m["files"] for n, m in paths.refresh(self.cfg).items()})
        self.fix()
        self.assertEqual(b"\xef\xbb\xbfone\r\nsee " + new + b"\\x.md\r\nlast ~/.agents/skill-vault/marketing/cro", self.a.read_bytes()); self.assertEqual(json.loads(self.b.read_bytes())["p"], new.decode())
        self.assertEqual(b"~/.agents/skill-vault/marketing/cro/self.md\n", (self.s.vault / "marketing/cro/self.md").read_bytes())
        for p in (self.key, self.lock, self.mcp, self.secret): self.assertEqual(self.old, p.read_bytes())
        self.assertIn(self.old, self.bin.read_bytes()); self.assertIn(self.old, self.big.read_bytes()); self.assertEqual({"cro": 1}, {n: m["files"] for n, m in paths.refresh(self.cfg).items()})
        self.e.undo(self.e.undo_preview()["seen"]); self.same(moved, self.s.state()); self.assertEqual(4, paths.refresh(self.cfg)["cro"]["files"])
        self.e.undo(self.e.undo_preview()["seen"]); self.same(start, self.s.state()); self.assertEqual({}, paths.refresh(self.cfg))
    def test_leaving_a_file_out_and_closing_the_warning(self):
        self.apply(move("cro", "marketing")); before = self.a.read_bytes(); self.fix(["humanizer/notes.md"]); self.assertEqual(before, self.a.read_bytes()); self.assertNotIn(self.old.replace(b"\\", b"\\\\"), self.b.read_bytes())
        self.assertTrue(paths.refresh(self.cfg)["cro"]["show"]); paths.close(self.cfg, "cro"); self.assertFalse(paths.marks(self.cfg)["cro"]["show"])
    def test_two_moves_fix_both_old_places(self):
        self.apply(move("cro", "marketing")); self.put("humanizer", "second.md", b"~/.agents/skill-vault/marketing/cro\n"); self.apply(move("cro", "web")); self.fix()
        self.assertEqual(b"~/.agents/skill-vault/web/cro\n", (self.s.vault / "web/humanizer/second.md").read_bytes()); self.assertIn(b"skill-vault\\web\\cro\\x.md", self.a.read_bytes())
    def test_archived_has_a_warning_and_no_fix(self):
        self.apply(archive("cro")); self.assertEqual((3, False), (paths.refresh(self.cfg)["cro"]["files"], paths.marks(self.cfg)["cro"]["can_fix"])); self.assertTrue(paths.plan(self.cfg, ["cro"], [])["problems"])
    def test_a_file_changed_after_looking_is_not_overwritten(self):
        self.apply(move("cro", "marketing")); p = paths.plan(self.cfg, ["cro"], []); self.a.write_bytes(self.a.read_bytes() + b"mine")
        with self.assertRaises(Changed): self.e.run(lambda s: paths.plan(self.cfg, ["cro"], []), p["seen"], "fix")
        self.assertTrue(self.a.read_bytes().endswith(b"mine"))
    def test_undo_refuses_when_a_fixed_line_was_edited(self):
        self.apply(move("cro", "marketing")); self.fix(); self.a.write_bytes(self.a.read_bytes().replace(b"see ", b"look ")); now = self.s.state()
        with self.assertRaisesRegex(Problem, "notes.md"): self.e.undo_preview()
        self.same(now, self.s.state())
    def test_error_at_each_file(self):
        self.apply(move("cro", "marketing")); start = self.s.state()
        for k in range(3):
            def fail(what, i):
                if what == "step" and i == k: raise OSError("test error")
            self.e.hook = fail; self.assertRaises(Problem, self.fix); self.same(start, self.s.state())
    def test_private_files_and_notebooklm_are_never_touched(self):
        (self.s.vault / "web/notebooklm").mkdir(); files = [self.put("favicon", n, self.old) for n in ("prod.env", "local.env", "claude_desktop_config.json", "cline_mcp_settings.json", "x/.env.local", "api-keys.txt", "settings.local.json", "token.json", "storage_state.json")]
        nb = self.s.vault / "web/notebooklm/SKILL.md"; nb.write_bytes(self.old); self.apply(move("cro", "marketing")); p = paths.plan(self.cfg, ["cro"], [])
        self.assertEqual({"humanizer/notes.md", "favicon/data.json", "cro/self.md", "editar/e.md"}, {f["id"] for f in p["files"]})
        for f in (*files, nb): self.assertEqual(self.old, f.read_bytes())
    def test_the_engine_itself_refuses_a_text_of_a_locked_skill(self):
        def build(stamp): b = plan.Builder(self.cfg); b.set_text(self.lock, b"x"); return {"title": "x", "steps": b.steps(), "blobs": b.blobs, "backup": [], "problems": [], "lines": [], "seen": "x"}
        with self.assertRaisesRegex(Problem, "locked"): self.e.run(build, "x", "fix")
        self.assertEqual(self.old, self.lock.read_bytes())

if __name__ == "__main__": unittest.main()
