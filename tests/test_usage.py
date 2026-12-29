import json, os, time, unittest
from pathlib import Path
from tests.sandbox import Case
from tests import histories as h
from core import scan
from core.usage import Usage

NOW = time.mktime((2026, 12, 20, 15, 0, 0, 0, 0, -1)); DAY = "2026-12-20"
SECRET = "client-Maria-CPF-123.456.789-00"

class Counting(Case):
    def setUp(self): super().setUp(); self.home = self.cfg.home; self.cfg.raw["histories"] = h.PLACES; self.u = Usage(self.cfg)
    def rows(self): self.u.count(); return self.u.read()["rows"]
    def md(self, name, place=None): s = scan.skills(self.cfg)[name]; return os.path.join(s["folder"], "SKILL.md")

    def test_claude_called_typed_and_opened(self):
        p = h.claude(self.home, "a", [h.said("1", "<command-message>cro</command-message>\n<command-name>/cro</command-name>", NOW), h.step("2", "Skill", NOW, skill="impeccable", args=SECRET), h.step("3", "Read", NOW, file_path=self.md("favicon")), h.step("4", "PowerShell", NOW, command=f"# x\nGet-Content '{self.md('genjutsu')}'"), h.step("5", "mcp__fastsh__run_batch", NOW, cmds=[f"cat {self.md('gsap-core')}"])])
        self.assertEqual([[n, DAY, "Claude Code", w, 1] for n, w in (("cro", "called"), ("favicon", "opened"), ("genjutsu", "opened"), ("gsap-core", "opened"), ("impeccable", "called"))], self.rows())
        h.claude(self.home, "a", [h.step("6", "Skill", NOW + 86400, skill="cro")]); self.assertIn(["cro", "2026-12-21", "Claude Code", "called", 1], self.rows(), "only the new lines are read, and the old ones stay")
        os.unlink(p); self.assertEqual(6, len(self.rows()), "a deleted chat stays counted")

    def test_what_is_not_use(self):
        many = [h.step(f"r{i}", "Read", NOW, file_path=self.md(n)) for i, n in enumerate(sorted(scan.skills(self.cfg))[:21])]; self.assertEqual(21, len(many))
        h.claude(self.home, "review", many)
        h.claude(self.home, "edit", [h.step("e1", "Read", NOW, file_path=self.md("cro")), h.step("e2", "Edit", NOW, file_path=self.md("cro"), old_string="a", new_string="b")])
        h.claude(self.home, "talk", [h.said("t1", "please look at <command-name>/cro</command-name> in this text", NOW), h.said("t2", f"read {self.md('cro')}", NOW), {"type": "attachment", "timestamp": h.iso(NOW), "skills": ["cro", "impeccable"], "text": "name: Skill skill: cro SKILL.md"},
            h.step("t3", "Bash", NOW, command=f"rg cro {self.md('cro')}"), h.step("t4", "Bash", NOW, command="cat " + " ".join(self.md(n) for n in ("cro", "gsap-core", "favicon", "genjutsu"))), h.step("t5", "Write", NOW, file_path="C:/x/a.md", content=f"cat {self.md('cro')}"), h.step("t6", "Read", NOW, file_path="E:/other/home/.agents/skills/cro/SKILL.md"), h.step("t7", "Skill", NOW, skill="not-a-skill-here"), h.step("t8", "Read", NOW, file_path=self.md("cro").replace("SKILL.md", "notes.md"))])
        self.assertEqual([], self.rows())

    def test_names_and_forms_that_look_like_something_else(self):
        n = "copy-editing"; d = Path(scan.skills(self.cfg)[n]["folder"]); (d / "SKILL.md").write_text("---\nname: copy-editing\ndescription: x\n---\n"); f = str(d / "SKILL.md").replace("\\", "/")
        h.claude(self.home, "a", [h.step("1", "Bash", NOW, command=f"cat {f}"), h.step("2", "Bash", NOW, command=f"cat {self.md('cro')}".replace("SKILL.md", "skill.md"))])
        h.claude(self.home, "b", [h.step("3", "Bash", NOW, command=f"cat {f} && cp a b"), h.step("4", "Bash", NOW, command=f"cat {self.md('cro')} | grep x")])
        self.assertEqual([[n, DAY, "Claude Code", "opened", 1], ["cro", DAY, "Claude Code", "opened", 1]], sorted(self.rows()))
    def test_typed_without_a_code_and_a_capital_letter(self):
        for i in (1, 2): x = h.said("", "<command-name>/cro</command-name>", NOW + i); x.pop("uuid"); h.claude(self.home, f"c{i}", [x])
        h.opencode(self.home, [("o1", "Skill", {"id": "favicon"}, NOW - 60)], [("m1", ["cro"], NOW)], chat="t")
        self.assertEqual([["cro", DAY, "Claude Code", "called", 2], ["cro", DAY, "OpenCode", "called", 1], ["favicon", DAY, "OpenCode", "called", 1]], sorted(self.rows()))
        self.assertEqual(int(NOW * 1000), max(n.get("at", 0) for n in json.loads(self.u.file.read_text())["files"].values() if n.get("at", 0) > 1e9))
    def test_chats_that_only_carry_the_skill_list_are_no_new_form(self):
        a = h.antigravity(self.home, "old", [("read_file", {"Path": self.md("cro")}, NOW)]); os.utime(a, (NOW, NOW))
        for k in (14, 15, 23, 101): h.antigravity(self.home, f"talk{k}", [h.field(9, f"skills {self.md('cro')} {i}".encode()) for i in range(60)], kind=k)
        self.assertEqual(1, len(self.rows())); self.assertEqual("ok", self.u.read()["agents"]["Antigravity"]["state"])
    def test_one_chat_that_grows_is_not_counted_again_and_again(self):
        list_ = [h.field(9, f"skills {self.md('cro')} {i}".encode()) for i in range(6)]; h.antigravity(self.home, "a", [("read_file", {"Path": self.md("cro")}, NOW)]); h.antigravity(self.home, "b", list_)
        for i in range(12): h.antigravity(self.home, "b", [b"\x08\x01"]); self.u.count()
        self.assertEqual("ok", self.u.read()["agents"]["Antigravity"]["state"]); self.assertEqual([1, 6], sorted(n["steps"] for n in json.loads(self.u.file.read_text())["files"].values() if "steps" in n))
    def test_old_chats_that_were_not_read_do_not_count_against_new_ones(self):
        odd = lambda n: [h.field(9, f"skills {self.md('cro')} {i}".encode()) for i in range(n)]; read = ("read_file", {"Path": self.md("cro")}, NOW); state = lambda: (self.u.count(), self.u.read()["agents"]["Antigravity"]["state"])[1]
        def chat(name, steps, age): os.utime(h.antigravity(self.home, name, steps), (NOW - age, NOW - age))
        chat("old", odd(60), 9000); chat("new", [read], 10); self.assertEqual("ok", state())
        for i in range(51): chat(f"end{i}", [read, *odd(1)], 5000 + i)
        self.assertEqual("ok", state()); chat("mixed", [*odd(60), read], 5); self.assertEqual("ok", state(), "a call that was read ends the row")
        chat("broken", odd(51), 1); self.assertIn("form the app doesn't know", state())
    def test_an_old_chat_does_not_hide_a_new_form(self):
        h.antigravity(self.home, "old", [("read_file", {"Path": self.md("cro")}, NOW)]); self.u.count(); odd = [h.field(9, f"skills {self.md('cro')} {i}".encode()) for i in range(60)]
        h.antigravity(self.home, "new", odd); h.antigravity(self.home, "old", odd[:10]); self.u.count(); self.assertIn("form the app doesn't know", self.u.read()["agents"]["Antigravity"]["state"])
    def test_an_update_that_changes_the_form_is_noticed(self):
        a = h.antigravity(self.home, "old", [("read_file", {"Path": self.md("cro")}, NOW)] * 3); self.u.count(); self.assertEqual("ok", self.u.read()["agents"]["Antigravity"]["state"]); os.utime(a, (NOW, NOW))
        h.antigravity(self.home, "new", [h.field(9, f"skills {self.md('cro')} {i}".encode()) for i in range(60)])
        for _ in range(2): self.u.count(); self.assertIn("form the app doesn't know", self.u.read()["agents"]["Antigravity"]["state"])
        self.assertEqual(1, len(self.u.read()["rows"]), "what was counted stays")
    def test_repeated_and_copied_chats_count_once(self):
        a = [h.step("1", "Skill", NOW, skill="cro"), h.step("2", "Skill", NOW, skill="cro"), h.step("3", "Read", NOW, file_path=self.md("cro"))]
        h.claude(self.home, "a", a); h.claude(self.home, "copy", a); self.assertEqual([["cro", DAY, "Claude Code", "called", 1]], self.rows())
        h.claude(self.home, "copy", a); self.assertEqual(1, len(self.rows())); h.claude(self.home, "b", [h.step("9", "Skill", NOW, skill="cro")]); self.assertEqual([["cro", DAY, "Claude Code", "called", 2]], self.rows())

    def test_half_a_line_waits(self):
        p = h.claude(self.home, "a", []); line = json.dumps(h.step("1", "Skill", NOW, skill="cro")); p.write_text(line[:60]); self.assertEqual([], self.rows()); p.write_text(line + "\n"); self.assertEqual(1, len(self.rows()))

    def test_antigravity_only_counts_a_real_opening(self):
        skill_list = h.field(1, 15) + h.field(20, h.field(3, f"skills: {self.md('cro')} {self.md('gsap-core')} use them. {SECRET}".encode()))   # sent with every chat
        h.antigravity(self.home, "a", [skill_list, ("read_file", {"Path": self.md("cro")}, NOW), ("view_file", {"AbsolutePath": "file:///" + self.md("favicon").replace("\\", "/")}, NOW), ("update_focus", {"focus": f"open {self.md('gsap-core')}"}, NOW), ("call_mcp_tool", {"ServerName": "fastsh", "ToolName": "run", "Arguments": {"cmd": f"cat {self.md('genjutsu')}"}}, NOW), b"\xff\xffskills broken"])
        want = [[n, DAY, "Antigravity", "opened", 1] for n in ("cro", "favicon", "genjutsu")]; self.assertEqual(want, self.rows()); h.antigravity(self.home, "a", [("read_file", {"Path": self.md("gsap-core")}, NOW)]); self.assertEqual(4, len(self.rows()))

    def test_opencode(self):
        h.opencode(self.home, [("1", "skill", {"id": "cro"}, NOW), ("2", "read", {"path": self.md("gsap-core")}, NOW), ("3", "shell", {"command": f"type {self.md('favicon')}"}, NOW), ("4", "glob", {"pattern": "SKILL.md", "path": str(self.s.skills / "impeccable")}, NOW)], [("u", ["genjutsu"], NOW)])
        self.assertEqual([[n, DAY, "OpenCode", w, 1] for n, w in (("cro", "called"), ("favicon", "opened"), ("genjutsu", "called"), ("gsap-core", "opened"))], self.rows())

    def test_each_opencode_session_is_its_own_chat(self):
        h.opencode(self.home, [("1", "skill", {"id": "cro"}, NOW), ("2", "edit", {"path": self.md("favicon")}, NOW)], chat="a"); h.opencode(self.home, [("3", "skill", {"id": "cro"}, NOW), ("4", "read", {"path": self.md("favicon")}, NOW + 40 * 86400)], chat="b")
        self.assertEqual([["cro", DAY, "OpenCode", "called", 2], ["favicon", "2027-01-29", "OpenCode", "opened", 1]], self.rows())
        for i, n in enumerate(sorted(scan.skills(self.cfg))[:21]): h.opencode(self.home, [(f"r{i}", "read", {"path": self.md(n)}, NOW + 41 * 86400)], chat=f"c{i}")
        self.assertEqual(21, sum(r[1] == "2027-01-30" for r in self.rows()))
    def test_helpers_belong_to_the_chat_that_started_them(self):
        h.claude(self.home, "a", [h.step("1", "Skill", NOW, skill="cro")])
        for i in (1, 2): h.claude(self.home, f"a/subagents/agent-{i}", [h.step(f"s{i}", "Read", NOW, file_path=self.md("cro")), h.step(f"f{i}", "Read", NOW, file_path=self.md("favicon"))])
        self.assertEqual([["cro", DAY, "Claude Code", "called", 1], ["favicon", DAY, "Claude Code", "opened", 1]], self.rows())
        h.claude(self.home, "a", [h.step("9", "Edit", NOW, file_path=self.md("favicon"))]); self.assertEqual(1, len(self.rows()), "an edit in the chat counts for its helpers too")
    def test_hidden_messages_are_no_change(self):
        cro = self.md("cro"); chat = lambda i, c: h.claude(self.home, f"c{i}", [h.step(f"c{i}", "Bash", NOW, command=c)])
        for i, c in enumerate((f"cat '{cro}' 2>/dev/null", f"head -5 {cro} 2>&1", f"Get-Content '{cro}' 2>$null", f"type {cro} 2> nul")): chat(i, c)
        self.assertEqual([["cro", DAY, "Claude Code", "opened", 4]], self.rows())
        for i, c in enumerate((f"cat x.md > {cro}", f"cat {cro} > copy.md", f"cat x >> {cro} 2>&1", f"cat x | sed -i s/a/b/ {cro}"), 9): chat(i, c)
        self.assertEqual(4, self.rows()[0][4])
    def test_a_form_nobody_knows_is_not_zero_use(self):
        h.antigravity(self.home, "a", [h.field(9, f"skills {self.md('cro')} {i}".encode()) for i in range(30)]); self.assertEqual([], self.rows()); self.assertIn("form the app doesn't know", self.u.read()["agents"]["Antigravity"]["state"])
    def test_a_failing_reader_says_nothing_of_the_chat(self):
        import contextlib, io; from unittest import mock; from core import usage
        def bad(*_): raise ValueError(SECRET); yield
        h.claude(self.home, "a", [h.step("1", "Skill", NOW, skill="cro")]); out = io.StringIO()
        with mock.patch.dict(usage.READERS, {"Claude Code": (bad, "**/*.jsonl")}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out): self.u.count()
        self.assertNotIn(SECRET, out.getvalue() + json.dumps(self.u.read()) + "".join(p.read_text("utf-8", "replace") for p in self.cfg.data.rglob("*") if p.is_file())); self.assertIn("couldn't be read", self.u.read()["agents"]["Claude Code"]["state"])

    def test_nothing_private_is_saved(self):
        h.claude(self.home, "Maria-project", [h.step("1", "Skill", NOW, skill="cro", args=SECRET), h.said("2", f"<command-name>/{SECRET}</command-name>", NOW), h.step("3", "Skill", NOW, skill=SECRET), "{broken " + SECRET + ' "Skill"']); h.antigravity(self.home, SECRET, [("read_file", {"Path": self.md("cro"), "why": SECRET}, NOW)]); h.opencode(self.home, [("x", "skill", {"id": "cro", "note": SECRET}, NOW)])
        self.rows(); saved = b"".join(p.read_bytes() for p in self.cfg.data.rglob("*") if p.is_file()).decode("utf-8", "replace"); self.assertIn("cro", saved)
        for word in (SECRET, "Maria", "123.456", "made-up", "projects", "hello"): self.assertNotIn(word, saved)

    def test_an_agent_that_cannot_be_read(self):
        p = h.antigravity(self.home, "a", [("read_file", {"Path": self.md("cro")}, NOW)]); p.write_bytes(b"not a database " * 99); h.claude(self.home, "a", [h.step("1", "Skill", NOW, skill="cro")]); self.assertEqual(1, len(self.rows()))
        a = self.u.read()["agents"]; self.assertEqual("ok", a["Claude Code"]["state"]); self.assertIn("couldn't be read", a["Antigravity"]["state"]); self.assertIn("No chats", a["OpenCode"]["state"])
    def test_a_broken_count_file_starts_again(self): h.claude(self.home, "a", [h.step("1", "Skill", NOW, skill="cro")]); self.u.file.write_text("{oops"); self.assertEqual(1, len(self.rows()))
    def test_histories_are_only_read(self):
        p = h.opencode(self.home, [("1", "skill", {"id": "cro"}, NOW)]); q = h.claude(self.home, "a", [h.step("1", "Skill", NOW, skill="cro")]); was = p.read_bytes(), q.read_bytes(), sorted(x.name for x in p.parent.iterdir()); self.rows(); self.assertEqual(was, (p.read_bytes(), q.read_bytes(), sorted(x.name for x in p.parent.iterdir())))

if __name__ == "__main__": unittest.main()
