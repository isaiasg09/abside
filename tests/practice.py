"""A copy of the real skills to try things on. It only reads the real folders, and copies text files without private ones."""
import json, msvcrt, os, tempfile, time
from pathlib import Path
from core import scan
from core.config import Config, Problem, default_settings
from tests.sandbox import APP, Sandbox

HOME = Path(os.environ.get("SKILL_MANAGER_PRACTICE") or ("E:/skill-manager-practice" if Path("E:/").exists() else Path(tempfile.gettempdir()) / "skill-manager-practice"))

def build(new=False, home=HOME):
    settings, mark = home / "settings.json", home / "PRACTICE-COPY.txt"
    if settings.is_file() and not new: return settings
    if home.exists():
        if not mark.is_file() and any(home.iterdir()): raise SystemExit(f"{home} holds something else, so the app won't use it.")
        if (home / "data/app.lock").exists():
            with open(home / "data/app.lock", "a+b") as f:
                f.seek(0)
                try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError: raise SystemExit("The practice copy is open. Close it first.") from None
        for x in sorted(home.iterdir(), key=lambda x: x == mark): Sandbox.remove(x) if x.is_dir() else x.unlink()  # the mark goes last, so a stop halfway can be tried again
        home.rmdir()
    home.mkdir(); mark.write_text("Made by the skill manager to try things on. You can delete this folder.\n")
    real = Config(default_settings(APP)); found = {n: (s["place"], s["folder"]) for n, s in scan.skills(real).items() if not scan.link_inside(s["folder"])}
    s = Sandbox(root=home, real=found); s.add_updates()
    now = time.time()
    for batch, name in (("cleanup-2026-11-02-web", "old-landing-page"), ("cleanup-2026-12-01-daily", "old-landing-page"), ("cleanup-2026-12-01-daily", "retired-helper")):
        d = s.archive / batch / name; d.mkdir(parents=True); (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: An old practice skill from {batch[8:18]}.\n---\n\n# {name}\n")
    data = json.loads(settings.read_text(encoding="utf-8")); data["practice"] = True; data["locked"] = real.raw["locked"]; data["never_restore"] = real.raw["never_restore"]; settings.write_text(json.dumps(data, indent=2), encoding="utf-8")
    from tests import histories; data["histories"] = histories.PLACES; settings.write_text(json.dumps(data, indent=2), encoding="utf-8"); histories.practice(s.cfg.home, s.cfg, now)
    return settings

if __name__ == "__main__":
    t = time.time(); print(build(True), f"{time.time() - t:.1f}s")
