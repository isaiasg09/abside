"""The settings file: where things are, and what is locked. The sandbox is only another settings file."""
import fnmatch, importlib.util, json, os
from pathlib import Path

DAILY, ARCHIVE = "daily", "archive"

def default_settings(folder):
    """Use the untracked local settings when present, so updating the template never breaks a working setup."""
    folder = Path(folder)
    local = folder / "settings.local.json"
    return local if local.is_file() else folder / "settings.json"

class Problem(Exception):
    """Something the user can understand and act on. Nothing was changed, unless the text says so."""

class Config:
    def __init__(self, file):
        self.file = Path(file).resolve()
        s = self.raw = json.loads(self.file.read_text(encoding="utf-8"))
        self.home = Path(s["home"]).expanduser()
        for key in ("skills", "vault", "archive", "scripts", "toggle", "skill_lock", "backups", "projects"): setattr(self, key, self.path(s[key]))
        self.data = self.file.parent / s["data"]
        self.links = [(x["agent"], self.path(x["folder"])) for x in s["links"]]
        self.routers = [{**x, "file": self.path(x["file"])} for x in s["routers"]]
        self.topics_file = self.scripts / "topics.json"
        self.log = self.archive / "ARCHIVE-LOG.csv"
        self._shared = None

    def path(self, text):
        return Path(str(self.home) + text[1:] if text.startswith("~") else text)

    def topics(self):
        """{name: {"label", "index"}}, always fresh, because the scripts and other agents can change it."""
        return json.loads(self.topics_file.read_text(encoding="utf-8"))

    def index_file(self, topic, topics=None): return self.vault / Path((topics or self.topics())[topic]["index"])
    def folder(self, place): return self.skills if place == DAILY else self.vault / place

    def label(self, place, topics=None):
        if place == DAILY: return "Daily list"
        if place == ARCHIVE: return "Archive"
        return (topics or self.topics()).get(place, {}).get("label", place)

    def locked(self, name):
        rule, low = self.raw["locked"], name.lower()
        if low in map(str.lower, rule["names"]) or low.startswith(tuple(rule["starts_with"])): return rule["reason"]
        return None

    def skill_of(self, path):
        """The skill a file belongs to, or None when it isn't inside a skill."""
        p = os.path.abspath(path)
        for root, depth in ((self.skills, 1), (self.vault, 2)):
            if os.path.normcase(p).startswith(os.path.normcase(root) + os.sep) and len(parts := p[len(str(root)) + 1:].split(os.sep)) > depth: return parts[depth - 1]
        return None

    def ignored(self, name): return any(fnmatch.fnmatch(name.lower(), p.lower()) for p in self.raw["ignore"])

    def description(self, text):
        """The scripts' own reader, so the app and file_skill.py write the same summary. Not loaded the usual way, which leaves a __pycache__ in the scripts folder."""
        if not self._shared:
            spec = importlib.util.spec_from_file_location("skill_shared", self.scripts / "shared.py")
            shared = importlib.util.module_from_spec(spec); exec(compile(spec.loader.get_data(spec.origin), spec.origin, "exec"), shared.__dict__); self._shared = shared  # only when complete: several threads ask at once
        return self._shared.description(text)

    def guard(self, path):
        """Refuse a path outside the folders and files this app may change."""
        real = lambda p: os.path.normcase(os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(p))), os.path.basename(p)))
        inside = lambda p, root: real(p).startswith(os.path.normcase(os.path.realpath(root)) + os.sep)
        roots = [self.skills, self.vault, self.archive, self.backups, self.data, *(f for _, f in self.links)]
        files = [self.topics_file, self.skill_lock, *(r["file"] for r in self.routers)]
        if not (any(inside(path, r) for r in roots) or any(real(path) == real(f) for f in files)):
            raise Problem(f"The app may not change this place: {path}. Nothing was changed.")
        return Path(path)
