"""The editor: other lines stay byte for byte, nothing is lost, and only allowed files open."""
import json, os, random, threading, time, unittest
from collections import Counter
from core import disk, edit, mentions
from core.apply import Engine
from core.config import Problem
from tests.helpers import *

class Joining(unittest.TestCase):
    def same(self, old, change):
        """change gets and gives the text the browser has. Returns the new bytes."""
        return edit.join(old, change(edit.plain(old.decode("utf-8").removeprefix("\ufeff"))))
    def test_nothing_changed_is_the_same_bytes(self):
        for old in (b"", b"a", b"a\n", b"a\r\nb\r\n", b"\xef\xbb\xbfa\r\nb", b"a\r\nb\nc\rd\r\n\r\n\n", "ação \u2028 x\x0by\u0085\n".encode(), b"\n\n\n", b"\r\n"): self.assertEqual(old, self.same(old, lambda t: t), old)
    def test_only_the_edited_line_changes(self):
        old = b"\xef\xbb\xbfone\r\ntwo\nthree\r\nfour\r\nlast"
        self.assertEqual(b"\xef\xbb\xbfone\r\nTWO\nthree\r\nfour\r\nlast", self.same(old, lambda t: t.replace("two", "TWO"))); self.assertEqual(b"\xef\xbb\xbfone\r\ntwo\nnew\r\nthree\r\nfour\r\nlast", self.same(old, lambda t: t.replace("three", "new\nthree")))
        self.assertEqual(b"\xef\xbb\xbftwo\nthree\r\nfour\r\nlast", self.same(old, lambda t: t.replace("one\n", ""))); self.assertEqual(old + b"\r\n", self.same(old, lambda t: t + "\n")); self.assertEqual(old + b"\r\nmore", self.same(old, lambda t: t + "\nmore"))
    def test_line_breaks_survive_blank_lines_and_new_lines(self):
        self.assertEqual(b"new\nline1\r\n\n", edit.join(b"\nline1\r\n", "new\nline1\n\n")); r = random.Random(3)
        for _ in range(600):   # any mix of edits: each line that is there once, not blank and in the same order keeps its own break
            rows = [("" if r.random() < .4 else f"line {i}", r.choice(["\r\n", "\n"])) for i in range(r.randint(1, 14))]; old = "".join(a + b for a, b in rows); new = []
            for l, _ in rows: new += [] if r.random() < .15 else ["", l] if r.random() < .15 else [f"new {r.random()}", l] if r.random() < .15 else [l]
            text = "\n".join([*new, ""]); out = edit.split(edit.join(old.encode(), text).decode()); self.assertEqual(text, "\n".join(l for l, _ in out)); ends = dict(out)
            for l, e in rows: l and l in ends and self.assertEqual(e, ends[l], (old, text))
    def test_random_edits_keep_every_untouched_line(self):
        r = random.Random(7)
        for _ in range(400):
            lines = [f"line {i} {r.randint(0, 5)}" for i in range(r.randint(1, 30))]; ends = [r.choice(["\r\n", "\n", "\r"]) for _ in lines]; old = "".join(a + b for a, b in zip(lines, ends)).encode(); i = r.randrange(len(lines))
            new = self.same(old, lambda t: "\n".join([*t.split("\n")[:i], "EDITED", *t.split("\n")[i + 1:]])); want = list(lines); want[i] = "EDITED"; self.assertEqual("".join(a + b for a, b in zip(want, ends)).encode(), new)

class Files(Actions):
    def setUp(self): super().setUp(); self.ed = edit.Editor(self.cfg, self.e); self.t = {"skill": "cro"}; self.f = self.s.skills / "cro/SKILL.md"
    def open(self, t=None, f="SKILL.md"): return self.ed.open(t or self.t, f)
    def save(self, text, t=None, f="SKILL.md", base=None): o = self.open(t, f); return self.ed.save(t or self.t, f, text, base or o["hash"])
    def test_save_versions_and_back(self):
        first = self.f.read_bytes(); o = self.open(); self.assertTrue(o["first"]); r = self.save(o["text"] + "\nMine.\n"); self.assertNotIn("conflict", r); self.assertEqual(first + b"\nMine.\n", self.f.read_bytes()); self.assertFalse(self.open()["first"])
        self.save(o["text"] + "\nMine two.\n"); v = self.ed.versions(self.t, "SKILL.md"); self.assertEqual(["saved", "saved", "start"], [x["kind"] for x in v]); self.assertEqual((1, 1), (v[0]["more"], v[0]["less"])); self.assertIn("+Mine two.", self.ed.version(self.t, "SKILL.md", 3)["diff"])
        self.ed.back(self.t, "SKILL.md", 1, self.open()["hash"]); self.assertEqual(first, self.f.read_bytes()); self.assertEqual(["back", "saved", "saved", "start"], [x["kind"] for x in self.ed.versions(self.t, "SKILL.md")]); self.ed.back(self.t, "SKILL.md", 3, self.open()["hash"]); self.assertIn(b"Mine two", self.f.read_bytes())
    def test_versions_follow_the_skill(self):
        self.save("---\nname: cro\ndescription: x\n---\nnew\n"); self.apply(move("cro", "marketing")); self.assertEqual(2, len(self.ed.versions(self.t, "SKILL.md"))); self.ed.back(self.t, "SKILL.md", 1, self.open()["hash"]); self.assertIn(b"# cro", (self.s.vault / "marketing/cro/SKILL.md").read_bytes())
    def test_changed_on_disk(self):
        o = self.open(); self.f.write_bytes(b"theirs\r\n"); r = self.ed.save(self.t, "SKILL.md", "mine", o["hash"]); self.assertTrue(r["conflict"]); self.assertEqual("theirs\n", r["text"]); self.assertEqual(b"theirs\r\n", self.f.read_bytes())
        self.assertNotIn("conflict", self.ed.save(self.t, "SKILL.md", "mine\n", r["hash"])); self.assertEqual("theirs\n", self.ed.version(self.t, "SKILL.md", 1)["text"], "their text is kept as a version")
    def test_changed_between_saves_is_kept_too(self):
        self.save("one\n"); self.f.write_bytes(b"from an agent\n"); self.save("two\n"); self.assertEqual(["saved", "outside", "saved", "start"], [x["kind"] for x in self.ed.versions(self.t, "SKILL.md")]); self.assertEqual("from an agent\n", self.ed.version(self.t, "SKILL.md", 3)["text"])
    def test_changed_in_the_last_moment(self):
        self.ed.hook = lambda what: what == "kept" and self.f.write_bytes(b"late\n"); r = self.save("mine\n"); self.assertTrue(r["conflict"]); self.assertEqual(b"late\n", self.f.read_bytes())
    def test_written_while_the_app_waits(self):
        text = self.f.read_bytes()
        def agent(what):
            if what == "kept": h = open(self.f, "r+b"); threading.Timer(.6, lambda: (h.seek(0), h.write(b"theirs\n" + text), h.close())).start(); time.sleep(.05)
        self.ed.hook = agent; r = self.save("mine\n"); self.assertTrue(r.get("conflict"), r); self.assertEqual(b"theirs\n" + text, self.f.read_bytes())
        self.ed.hook = lambda what: None; f = open(self.f, "rb"); threading.Timer(.8, f.close).start(); self.assertNotIn("conflict", self.save("mine\n")); self.assertEqual(b"mine\n", self.f.read_bytes())
    def test_gone_or_broken_in_the_last_moment(self):
        text = self.f.read_bytes()
        for spoil in (lambda: self.f.write_bytes(b"\xff\xfe\x00x"), self.f.unlink):
            self.f.write_bytes(text); self.ed.hook = lambda what: what == "kept" and spoil()
            with self.assertRaisesRegex(Problem, "nothing was saved"): self.save("mine\n")
    def test_not_while_the_old_setup_is_on(self):
        o = self.open(); d = self.s.agents / "skill-toggle/store"; d.mkdir(); (d / "state.json").write_text("[]"); old = self.f.read_bytes()
        with self.assertRaisesRegex(Problem, "old setup"): self.ed.save(self.t, "SKILL.md", "mine", o["hash"])
        self.assertEqual(old, self.f.read_bytes())
    def test_a_stop_at_any_moment(self):
        start = self.f.read_bytes()
        for when, left in (("kept", start), ("written", b"mine\n")):
            def cut(what):
                if what == when: raise Stop
            self.ed.hook = cut
            with self.assertRaises(Stop): self.save("mine\n")
            self.assertEqual(left, self.f.read_bytes()); again = edit.Editor(self.cfg, Engine(self.cfg)); again.save(self.t, "SKILL.md", "after\n", disk.digest(left)); texts = [again.version(self.t, "SKILL.md", v["id"])["text"] for v in again.versions(self.t, "SKILL.md")]; self.assertIn(left.decode().replace("\r\n", "\n"), texts); again.back(self.t, "SKILL.md", 1, disk.digest(b"after\n"))
    def test_locked_needs_unlock_and_only_for_text(self):
        t = {"skill": "editar"}; self.assertIn("video work", self.open(t)["locked"])
        with self.assertRaisesRegex(Problem, "locked"): self.save("x\n", t)
        self.ed.unlock("editar"); self.assertIsNone(self.open(t)["locked"]); self.save("---\nname: editar\ndescription: x\n---\n", t)
        with self.assertRaisesRegex(Problem, "locked"): self.apply(move("editar", "web"))
        self.assertIn("video work", edit.Editor(self.cfg, self.e).open(t, "SKILL.md")["locked"], "locked again after a restart")
        with self.assertRaises(Problem): self.ed.unlock("cro")
    def test_only_md_files_inside_the_skill(self):
        d = self.f.parent; (d / "data.json").write_text("{}"); (d / "refs").mkdir(); (d / "refs/a.md").write_text("a"); (d / "api-keys.md").write_text("K"); (d / "node_modules").mkdir(); (d / "node_modules/r.md").write_text("x"); (self.s.skills / "other.md").write_text("x"); files = self.ed.files(self.t); self.assertEqual("SKILL.md", files[0]); self.assertIn("refs/a.md", files); self.assertNotIn("node_modules/r.md", files); self.assertNotIn("api-keys.md", files)
        secret = self.s.skills / "notebooklm/data"; secret.mkdir(parents=True); (secret.parent / "SKILL.md").write_text("---\nname: notebooklm\ndescription: x\n---\n"); (secret / "login.md").write_text("K"); self.assertEqual(["SKILL.md"], self.ed.files({"skill": "notebooklm"}))
        with self.assertRaises(Problem): self.ed.open({"skill": "notebooklm"}, "data/login.md")
        for bad in ("../other.md", "..\\other.md", "data.json", "node_modules/r.md", str(self.f), "refs\\a.md", "SKILL.md:x", "api-keys.md", "", None, 5, "refs/../SKILL.md"):
            with self.assertRaises(Problem, msg=bad): self.open(f=bad)
        for t in ({"skill": "../cro"}, {"skill": None}, {}, {"topic": "../web"}, {"topic": "gemini"}, {"skill": "cro", "copy": "x"}, "cro", None, {"router": "x"}):
            with self.assertRaises(Problem, msg=t): self.ed.open(t, "SKILL.md")
        disk.make_junction(d / "inside", self.s.backups)
        with self.assertRaisesRegex(Problem, "link inside"): self.open()
    def test_topic_index_and_old_copy(self):
        t = {"topic": "web"}; before = self.s.index("web").read_bytes(); o = self.open(t, None); self.ed.save(t, None, o["text"] + "\nx\n", o["hash"]); self.assertEqual(before.decode() + "\nx\n", self.s.index("web").read_bytes().decode()); self.assertEqual(2, len(self.ed.versions(t, None)))
        c = {"copy": self.old_copy()}; self.assertTrue(self.open(c)["readonly"])
        with self.assertRaisesRegex(Problem, "only be read"): self.save("x", c)
    def test_not_during_an_apply_or_without_the_drive(self):
        o = self.open()
        with self.e.alone(), self.assertRaisesRegex(Problem, "another change"): self.ed.save(self.t, "SKILL.md", "x", o["hash"])
        self.s.backups.rename(self.s.root / "gone")
        with self.assertRaisesRegex(Problem, "drive"): self.ed.save(self.t, "SKILL.md", "x", o["hash"])
        (self.s.root / "gone").rename(self.s.backups); self.f.write_bytes(b"\xff\xfe"); self.assertIn("UTF-8", self.open()["readonly"])
        with self.assertRaises(Problem): self.save("x")
    def test_not_after_a_change_that_stopped_halfway(self):
        def cut(what, i):
            if what == "step" and i == 1: raise Stop
        o = self.open(); start = self.f.read_bytes(); cut_engine = Engine(self.cfg, hook=cut)
        with self.assertRaises(Stop): self.apply(move("copywriting", "marketing"), engine=cut_engine)
        self.assertIsNotNone(self.e.unfinished())
        with self.assertRaisesRegex(Problem, "stopped halfway"): self.ed.save(self.t, "SKILL.md", "x", o["hash"])
        self.assertEqual(start, self.f.read_bytes())
    def test_a_file_that_cannot_be_written_leaves_nothing_behind(self):
        o = self.open(); os.chmod(self.f, 0o444)
        try:
            with self.assertRaisesRegex(Problem, "could not be saved"): self.ed.save(self.t, "SKILL.md", "x", o["hash"])
        finally: os.chmod(self.f, 0o666)
        self.assertEqual(["SKILL.md"], sorted(p.name for p in self.f.parent.glob("*SKILL.md*")))
    def test_opening_while_another_program_moves_folders(self):
        a, b, end = self.f.parent, self.s.root / "away", time.monotonic() + 4; out = Counter()
        def shove():
            while time.monotonic() < end:
                for x, y in ((a, b), (b, a)):
                    try: x.rename(y)
                    except OSError: pass
                time.sleep(.004)
        t = threading.Thread(target=shove); t.start()
        while time.monotonic() < end:
            try: self.open(); out["ok"] += 1
            except Problem: out["said"] += 1
        t.join(); self.assertGreater(out["ok"], 0, out)
    def test_a_text_that_is_too_big(self):
        with self.assertRaisesRegex(Problem, "too big"): self.save("x" * (edit.LIMIT + 1))
        self.assertIn(b"# cro", self.f.read_bytes()); self.f.write_bytes(b"x" * (edit.LIMIT + 1)); self.assertIn("very big", self.open()["readonly"])
        with self.assertRaisesRegex(Problem, "too big"): self.save("x")
    def test_header_warnings(self):
        w = lambda text: " ".join(edit.header(self.cfg, "cro", text)); self.assertIn("top is missing", w("# x\n")); self.assertIn("name is missing", w("---\ndescription: x\n---\n")); self.assertIn("folder is called cro", w("---\nname: crop\ndescription: x\n---\n")); self.assertIn("description is missing", w("---\nname: cro\ndescription: >\n---\n")); self.assertEqual("", w("---\nname: cro\ndescription: >\n  Two\n  lines\n---\n"))
    def test_a_damaged_version_is_not_put_back(self):
        self.save("one\n"); next((self.s.backups / "skill-manager-history/cro").glob("*/*.md")).write_bytes(b"other"); bad = 0
        for i in (1, 2):
            try: self.ed.version(self.t, "SKILL.md", i)
            except Problem: bad += 1
        self.assertGreaterEqual(bad, 1)

class Mentions(unittest.TestCase):
    def test_words_and_names(self):
        low = {n: n for n in ("motion", "social", "motion-assets", "threejs-aaa", "cro", "3d-kit")}; f = lambda t: sorted(mentions.names_in(t, low, {"skills", "web"}))
        for text, want in (("social motion here", []), ("`motion` and motion", []), ("Use the `motion` skill", ["motion"]), ("## Related skills\n\n| Moving | `motion` |", ["motion"]), ("run `motion` after motion-assets", ["motion", "motion-assets"]), ("## Skills\n\n`motion` is in reference/motion.md", []), ("marketing/social only", []), ("use /social now", ["social"]), ("http://a.b/social/x", []), (r"C:\x\skills\motion\SKILL.md", ["motion"]), ("~/.agents/skill-vault/web/cro/", ["cro"]), ("see motion-assets.", ["motion-assets"]), ("my-motion-assets", []), ("the 3d-kit", ["3d-kit"]), ("src/motion/x", [])): self.assertEqual(want, f(text), text)

if __name__ == "__main__": unittest.main()
