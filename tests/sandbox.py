"""A small copy of the setup, with real Windows junctions, in an isolated test folder. Nothing outside it is changed."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest
from datetime import date, timedelta
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
FIX = APP / "tests/fixtures"
REAL = Path.home() / ".agents"
ROOT = Path(os.environ.get("SKILL_MANAGER_TESTS") or ("E:/skill-manager-tests" if Path("E:/").exists() else Path(tempfile.gettempdir()) / "skill-manager-tests"))
sys.path.insert(0, str(APP))
from core import disk, private
from core.config import Config

SMALL = """copywriting cro ask-sonner editar ed-cortes impeccable tailwind-patterns genjutsu favicon humanizer gsap-core gsap-react image-generator threejs-shaders
threejs-postprocessing blender-core claude-seo copy-editing seo-audit lgpd stripe-best-practices rea-video remocn-pack claude-animation-skills""".split()
START, END = "<!-- skill-folders:start -->", "<!-- skill-folders:end -->"

class Sandbox:
    def __init__(self, names=SMALL, root=None, real=None):
        """root: a folder that stays. real: {skill: (place, folder)}, to copy the text files of real skills instead of the small ones."""
        ROOT.mkdir(exist_ok=True)
        self.root = root or Path(tempfile.mkdtemp(prefix="t-", dir=ROOT)); r = self.home = self.root / "home"
        self.agents, self.skills, self.vault, self.archive = r / ".agents", r / ".agents/skills", r / ".agents/skill-vault", r / ".agents/skill-archive"
        self.claude, self.gemini, self.scripts = r / ".claude/skills", r / ".gemini/config/skills", r / ".agents/skill-updates"
        self.backups, self.projects = self.root / "backups", self.root / "projects"
        old = self.backups / "skills-backup-2026-12-23"
        for d in (self.skills, self.vault, self.archive, self.claude, self.gemini, self.scripts, r / ".claude/rules", r / ".config/opencode", self.agents / "skill-toggle", self.projects / "sample-project",
                  *(old / x for x in ("agents", "claude", "gemini-config", "gemini"))): d.mkdir(parents=True)
        (old / "links.csv").write_text("root,name,target\n")
        for f in ("check.py", "update.py", "file_skill.py", "shared.py", "topics.json"): shutil.copyfile(REAL / "skill-updates" / f, self.scripts / f)
        shutil.copyfile(REAL / "skill-toggle/toggle.py", self.agents / "skill-toggle/toggle.py")
        self.swap(self.scripts / "update.py", r'BACKUPS = Path\(r"[^"]+"\)', f'BACKUPS = Path(r"{self.backups}")')
        self.swap(self.agents / "skill-toggle/toggle.py", r'BACKUP = Path\(r"[^"]+"\)', f'BACKUP = Path(r"{old}")')
        (self.scripts / "sources.json").write_text("{}")
        self.topics = json.loads((self.scripts / "topics.json").read_text())
        every = json.loads((FIX / "skills.json").read_text(encoding="utf-8"))
        self.all = {n: every[n] for n in (names or every)} if not real else {n: {"place": p, "head": ""} for n, (p, _) in real.items()}
        for t in self.topics:
            (self.vault / t).mkdir()
            raw_index = (REAL / "skill-vault" / self.topics[t]["index"] if real else FIX / "indexes" / f"{t}.md").read_bytes()
            home_bytes = str(Path.home()).encode()
            text = raw_index.replace(home_bytes, str(r).encode()).replace(rb"C:\Users\example", str(r).encode())
            (self.vault / self.topics[t]["index"]).write_bytes(text)
        for n, v in self.all.items():
            d = self.folder(v["place"]) / n; d.mkdir()
            if real: self.copy_texts(Path(real[n][1]), d)
            elif v["head"] is None: (d / "skills/inner-one").mkdir(parents=True); (d / "skills/inner-one/SKILL.md").write_text("---\nname: inner-one\ndescription: Inside.\n---\n"); (d / "README.md").write_text(f"# {n}\n\nA pack.\n")
            else: (d / "SKILL.md").write_bytes((v["head"] + f"\n# {n}\n\nText.\n").encode())
            if v["place"] == "daily": self.link(n)
        lines = "\n".join(f"- {t['label']}: `{self.vault / Path(t['index'])}`" for t in self.topics.values())
        body = f"# Skill routing\n\nThese indexes say what exists:\n\n{lines}\n\nBefore any task:\n\n1. Look.\n"
        self.routers = {"claude": r / ".claude/rules/skill-folders.md", "gemini": r / ".gemini/GEMINI.md", "opencode": r / ".config/opencode/AGENTS.md", "plan": self.projects / "sample-project/ROUTING-PLAN.md"}
        for k, text in {"claude": body, "gemini": f"# Mine\n\nKeep.\n\n{START}\n{body}{END}\n\nAfter.\n", "opencode": f"{START}\n{body}{END}\n", "plan": f"# Plan\n\n| `skill-vault\\web-index.md` | old table |\n\n## The rule\n\n```markdown\n{body}```\n\nEnd.\n"}.items():
            self.routers[k].write_bytes(text.encode())
        (self.archive / "ARCHIVE-LOG.csv").write_bytes(b'\xef\xbb\xbf"origin","skill","type","from","to"\r\n')
        for f in ("synced", ".trash"): (self.skills / f).mkdir()
        (self.skills / ".antigravity-install-manifest.json").write_text("{}")
        s = json.loads((APP / "settings.json").read_text(encoding="utf-8"))
        s |= {"home": str(r), "backups": str(self.backups), "projects": str(self.projects), "data": "data"}
        s["routers"] = [*s["routers"][:3], {"agent": "Routing plan", "file": str(self.routers["plan"]), "start": "```markdown", "end": "```"}]
        s["locked"] = {"names": ["editar"], "starts_with": ["ed-"], "reason": "This is your video work. You can read it here, but the app won't move, archive or update it."}
        s["never_restore"] = ["notebooklm"]
        self.settings = self.root / "settings.json"; self.settings.write_text(json.dumps(s), encoding="utf-8")
        self.cfg = Config(self.settings); self.cfg.data.mkdir()
        self.check_inside()

    def check_inside(self):
        c = self.cfg
        for p in (c.skills, c.vault, c.archive, c.scripts, c.toggle, c.skill_lock, c.backups, c.projects, c.data, *(f for _, f in c.links), *(x["file"] for x in c.routers)):
            if not os.path.normcase(os.path.realpath(p)).startswith(os.path.normcase(os.path.realpath(self.root)) + os.sep): raise SystemExit(f"NOT IN THE SANDBOX: {p}")

    def copy_texts(self, a, b):
        real_home = str(Path.home())
        for rel, e in disk.files(a, private.SKIP):
            if rel.lower().endswith((".md", ".txt", ".json", ".py", ".js")) and e.stat().st_size < 200_000 and not private.hidden(f"{a.name}\\{rel}"):
                (b / rel).parent.mkdir(parents=True, exist_ok=True); data = (disk.read(a / rel) or b"")
                for sep in ("\\\\", "\\", "/"): data = re.sub(re.escape(real_home.replace("\\", sep) + f"{sep}.").encode(), lambda _: (str(self.home).replace("\\", sep) + f"{sep}.").encode(), data, flags=re.I)  # so its paths lead inside the copy
                Path(disk.long(b / rel)).write_bytes(data)

    def git(self, *a): return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *a], cwd=self.src, capture_output=True, text=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
    def add_updates(self, kinds={"favicon": "SAFE", "cro": "LOOK", "humanizer": "BLOCKED", "editar": "SAFE"}):
        """New versions of a few skills in a Git folder here, which stands for GitHub. Nothing goes to the internet."""
        kinds = {n: k for n, k in kinds.items() if n in self.all}
        if not kinds: return
        self.src = self.root / "remote/o/r"; self.src.mkdir(parents=True); self.git("init", "-q"); self.git("config", "uploadpack.allowFilter", "true"); self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        url = (self.root / "remote").as_uri()
        for f, a, b in (("update.py", '"https://github.com/{}.git"', f'"{url}/{{}}"'), ("check.py", 'f"https://github.com/{repo}.git"', f'f"{url}/{{repo}}"'), ("check.py", 'DOCS = "https://ai.google.dev/gemini-api/docs/"', f'DOCS = "{url}/docs/"'), ("check.py", "def notify(text):", "def notify(text): return\ndef _notify(text):")): self.swap(self.scripts / f, re.escape(a), b)
        text = {n: (self.folder(self.all[n]["place"]) / n / "SKILL.md").read_text(encoding="utf-8").rstrip() + "\n\none\ntwo\nthree\n" for n in kinds}
        def commit(change):
            for n in kinds: d = self.src / "skills" / n; d.mkdir(parents=True, exist_ok=True); (d / "SKILL.md").write_bytes(change(n, text[n]).encode())
            self.git("add", "-A"); self.git("commit", "-qm", "x")
        end = lambda t, new: t.removesuffix("three\n") + new + "\n"
        commit(lambda n, t: t); commit(lambda n, t: end(t, "three, run `npx x`" if kinds[n] == "LOOK" else "THREE"))
        for n, k in kinds.items(): (self.folder(self.all[n]["place"]) / n / "SKILL.md").write_bytes(end(text[n], "our three" if k == "BLOCKED" else "three").encode())
        head = self.git("rev-parse", "HEAD"); trees = {f"skills/{n}": self.git("rev-parse", f"HEAD:skills/{n}") for n in kinds}
        (self.scripts / "sources.json").write_text(json.dumps({n: f"o/r:skills/{n}" for n in kinds} | {n: "own" for n in self.all if n not in kinds}))
        (self.scripts / "state.json").write_text(json.dumps({"heads": {"o/r": head}, "trees": {"o/r": trees}, "dates": {t: f"{date.today() + timedelta(2)}T00:00:00Z" for t in trees.values()}, "alerts": []}))  # two days: "tomorrow" in UTC has already begun here after 21:00
        self.cfg.skill_lock.write_text(json.dumps({"version": 3, "skills": {"favicon": {"source": "o/r", "sourceType": "github", "skillPath": "skills/favicon/SKILL.md", "skillFolderHash": "old"}}}, indent=2) + "\n")

    def swap(self, f, pattern, new):
        t = f.read_text(encoding="utf-8"); t2, n = re.subn(pattern, lambda _: new, t, count=2)
        if n != 1: raise SystemExit(f"Could not point {f.name} at the sandbox")
        f.write_text(t2, encoding="utf-8")

    def folder(self, place): return self.skills if place == "daily" else self.vault / place
    def index(self, topic): return self.vault / self.topics[topic]["index"]
    def link(self, n):
        for d in (self.claude, self.gemini): disk.make_junction(d / n, self.skills / n)

    def state(self):
        """Everything that matters, byte by byte: folders, files, junction targets. Backups and the app's own data are left out."""
        out, todo = {}, [self.home, self.projects]
        while todo:
            for e in os.scandir(todo.pop()):
                r = os.path.relpath(e.path, self.root)
                if e.name == "__pycache__": continue
                if e.is_junction(): out[r] = "-> " + disk.target(e.path)
                elif e.is_dir(): out[r] = "dir"; todo.append(e.path)
                else: out[r] = Path(e.path).read_bytes()
        return out

    @staticmethod
    def remove(folder):
        """Removes a test folder. Git makes read-only files. Links are removed, never what they point to."""
        def again(f, path, e): os.chmod(path, 0o700); f(path)
        shutil.rmtree(folder, onexc=again)
    def close(self):
        assert self.root.parent == ROOT and self.root.name.startswith("t-")
        try: self.remove(self.root)
        except OSError: pass

class Case(unittest.TestCase):
    names, maxDiff = SMALL, 3000
    def setUp(self): self.s = Sandbox(self.names); self.cfg = self.s.cfg; self.addCleanup(self.s.close)
    def same(self, before, after):
        keys = [k for k in sorted(before.keys() | after.keys()) if before.get(k) != after.get(k)]
        self.assertEqual([], [(k, before.get(k, "nothing"), after.get(k, "nothing")) for k in keys][:4])
