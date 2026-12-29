"""What a person does in the app, in short form."""
from core import plan
from core.apply import Engine
from tests.sandbox import Case, disk

disk.sync = lambda f: None

class Stop(BaseException):
    """Stands for a power cut: nothing in the app catches it."""

class Actions(Case):
    def setUp(self): super().setUp(); self.e = Engine(self.cfg)
    def answers(self, changes, do="accept"):
        """Accept every suggestion, like the button does."""
        out = {}
        if callable(changes[0]): return out
        for i in plan.build(self.cfg, changes, {})["lines"]:
            if i["open"]: out[i["key"]] = {"do": "keep"} if do == "keep" else {"do": "remove"} if i["new"] is None else {"do": "text", "text": i["new"]}
        return out
    def apply(self, *changes, engine=None, answers=None):
        if callable(changes[0]): return changes[0](engine or self.e)
        changes = list(changes); a = self.answers(changes) if answers is None else answers
        return (engine or self.e).apply(changes, a, plan.build(self.cfg, changes, a)["seen"])
    def old_copy(self, name="old-skill", batch="cleanup-2026-12-01-web"):
        d = self.s.archive / batch / name; d.mkdir(parents=True); (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: An old one.\n---\n"); return self.code(name, batch)
    def code(self, name, batch=None):
        from core import scan
        return next(c["code"] for c in scan.archive(self.cfg) if c["skill"] == name and batch in (None, c["batch"]))

def move(n, to): return {"kind": "move", "skill": n, "to": to}
def archive(n): return {"kind": "archive", "skill": n}
def restore(code, to): return {"kind": "restore", "copy": code, "to": to}
def topic(n="music", label="Music", when="Music and sound"): return {"kind": "topic", "name": n, "label": label, "when": when}

def every_action(t):
    """{name: changes} for one sandbox. Each covers different kinds of steps."""
    from core import paths, updates
    code = t.old_copy()
    # these two aren't pending changes but use the same engine
    (t.s.vault / "web/humanizer/a.md").write_bytes(b"~/.agents/skills/humanizer/x\r\n"); (t.s.skills / "cro/b.md").write_bytes(b"~/.agents/skills/humanizer\n")
    (t.s.cfg.data / "old-paths.json").write_text(__import__("json").dumps({"humanizer": {"from": [str(t.s.skills / "humanizer")], "closed": False}}))
    old = t.old_copy("favicon", "updated-2026-12-01-101010-web"); (t.s.archive / "updated-2026-12-01-101010-web/favicon/only-old.md").write_text("x")
    def fix(e): return e.run(lambda s: paths.plan(t.cfg, ["humanizer"], []), paths.plan(t.cfg, ["humanizer"], [])["seen"], "fix")
    def previous(e): u = updates.Updates(t.cfg, e); return u.previous("favicon", old, u.previous_plan("favicon", old)["seen"])
    return {"fix paths": [fix], "previous version": [previous], "daily to topic": [move("cro", "marketing")], "topic to daily": [move("favicon", "daily")], "topic to topic": [move("genjutsu", "3d")], "archive daily": [archive("copywriting")], "archive topic": [archive("threejs-shaders")],
            "restore to topic": [restore(code, "web")], "restore to daily": [restore(code, "daily")], "new topic with a skill": [topic(), move("cro", "music"), move("favicon", "music")],
            "several": [move("gsap-core", "daily"), move("tailwind-patterns", "web"), archive("threejs-shaders"), archive("threejs-postprocessing"), restore(code, "saas"), move("claude-animation-skills", "web")]}
