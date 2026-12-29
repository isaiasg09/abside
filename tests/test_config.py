"""Settings selection, home path expansion, and practice edge cases."""
import importlib.machinery, importlib.util, json, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from core import config
from tests import histories, practice
from tests.sandbox import APP, ROOT, Sandbox

def load_app():
    loader = importlib.machinery.SourceFileLoader("app_entry", str(APP / "app.pyw"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod

class Settings(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(exist_ok=True)
        self.dir = Path(tempfile.mkdtemp(prefix="t-cfg-", dir=ROOT))
        self.addCleanup(lambda: Sandbox.remove(self.dir))

    def test_default_settings_prefers_local_over_template(self):
        base = self.dir / "settings.json"; base.write_text("{}", encoding="utf-8")
        self.assertEqual(base, config.default_settings(self.dir))
        local = self.dir / "settings.local.json"; local.write_text("{}", encoding="utf-8")
        self.assertEqual(local, config.default_settings(self.dir))

    def test_app_settings_file_honors_flag_then_local_then_default(self):
        app = load_app()
        base = self.dir / "settings.json"; base.write_text("{}", encoding="utf-8")
        self.assertEqual(base, app.settings_file([], self.dir))
        local = self.dir / "settings.local.json"; local.write_text("{}", encoding="utf-8")
        self.assertEqual(local, app.settings_file([], self.dir))
        explicit = self.dir / "custom.json"
        self.assertEqual(explicit, Path(app.settings_file(["--settings", str(explicit)], self.dir)))

    def test_home_tilde_expands_to_user_home(self):
        raw = json.loads((APP / "settings.json").read_text(encoding="utf-8"))
        raw["home"] = "~"
        f = self.dir / "settings.json"; f.write_text(json.dumps(raw), encoding="utf-8")
        cfg = config.Config(f)
        self.assertEqual(Path.home(), cfg.home)
        self.assertEqual(Path.home() / ".agents/skills", cfg.skills)

class PracticeEdgeCases(unittest.TestCase):
    def test_add_updates_skips_when_no_demo_skills_exist(self):
        s = Sandbox(names=["copywriting", "impeccable"]); self.addCleanup(s.close)
        s.add_updates()

    def test_practice_histories_handles_zero_and_one_skill(self):
        s = Sandbox(names=["copywriting"]); self.addCleanup(s.close)
        histories.practice(s.cfg.home, s.cfg, time.time())
        Sandbox.remove(s.skills / "copywriting")
        histories.practice(s.cfg.home, s.cfg, time.time())

    def test_practice_copies_locks_and_works_without_demo_skills(self):
        src = Sandbox(names=["copywriting"]); self.addCleanup(src.close)
        raw = json.loads(src.settings.read_text(encoding="utf-8"))
        raw["locked"] = {"names": ["copywriting", "custom-locked"], "starts_with": ["priv-"], "reason": "Locked for test."}
        raw["never_restore"] = ["secret-skill"]
        src.settings.write_text(json.dumps(raw), encoding="utf-8")
        out = Path(tempfile.mkdtemp(prefix="t-prac-", dir=ROOT)) / "p"; self.addCleanup(lambda: Sandbox.remove(out.parent))
        with mock.patch.object(practice, "default_settings", return_value=src.settings):
            built = practice.build(True, home=out)
        got = json.loads(built.read_text(encoding="utf-8"))
        self.assertEqual(raw["locked"], got["locked"])
        self.assertEqual(raw["never_restore"], got["never_restore"])

if __name__ == "__main__": unittest.main()
