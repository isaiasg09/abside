"""What the reading panel shows. Opens only SKILL.md, SOURCE.md and the README of a pack."""
import json, re
from core import disk, scan
from core.config import Problem

LINK = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+(?:/[\w./-]*)?")
LIMIT = 1_000_000

def find(cfg, name):
    s = scan.skills(cfg).get(name) if isinstance(name, str) else None
    if not s: raise Problem("This skill isn't there anymore. The board will update by itself.")
    if inside := scan.link_inside(s["folder"]): raise Problem(f"{name} has a link inside ({inside}) that can lead to other folders, so the app won't open it.")
    return s

def text(path):
    data = disk.read(path)
    return None if data is None or len(data) > LIMIT else data.decode("utf-8", "replace")

def source(cfg, name, main, notes):
    """Where the skill came from, as a link, or None."""
    load = lambda f: json.loads(disk.read(f) or b"{}")
    try:
        repo = load(cfg.scripts / "sources.json").get(name)
        if isinstance(repo, str) and re.match(r"[\w.-]+/[\w.-]+(:|$)", repo): return f"https://github.com/{repo.partition(':')[0]}"
        entry = load(cfg.skill_lock).get("skills", {}).get(name, {})
        if entry.get("sourceType") == "github" and re.fullmatch(r"[\w.-]+/[\w.-]+", entry.get("source", "")): return f"https://github.com/{entry['source']}"
    except (ValueError, AttributeError): pass
    m = LINK.search(notes or "") or LINK.search((main or "")[:3000])
    return m and m[0]

def skill(cfg, name):
    s = find(cfg, name); at = lambda f: text(f"{s['folder']}\\{f}"); main, notes = at("SKILL.md"), at("SOURCE.md")
    return {**{k: s[k] for k in ("name", "place", "folder", "description", "locked", "inner", "pack")}, "text": main if main is not None else at("README.md") or s["description"], "notes": notes, "source": source(cfg, name, main, notes)}
