"""Finds skill names in the agent files of your projects. Reads only those files and never edits them."""
import os
from core import disk, indexes

FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md"); FOLDERS = (".agents\\agents", ".claude\\agents")
_seen = {}

def files(cfg):
    out = []
    def look(d):
        for f in FILES:
            if os.path.isfile(p := os.path.join(d, f)): out.append(p)
        for f in FOLDERS:
            p = os.path.join(d, f)
            if os.path.isdir(p): out.extend(e.path for e in os.scandir(p) if e.is_file() and e.name.endswith(".md"))
    def subs(d):
        try: return [e.path for e in os.scandir(d) if e.is_dir() and not disk.is_link(e.path) and e.name not in ("node_modules", ".git", ".venv")]
        except OSError: return []
    if cfg.projects.is_dir():
        look(cfg.projects)
        for d in subs(cfg.projects):
            look(d)
            for x in subs(d): look(x)
    return out

def find(cfg, names):
    """{skill: [{"file", "line", "text"}]}"""
    out = {}
    if not names: return out
    for p in files(cfg):
        try: s = os.stat(p)
        except OSError: continue
        if _seen.get(p, (0,))[0] != s.st_mtime_ns: _seen[p] = (s.st_mtime_ns, (disk.read(p) or b"").decode("utf-8", "replace").splitlines())
        for n in names:
            w = indexes.word(n)
            for i, line in enumerate(_seen[p][1]):
                if n in line and w.search(line): out.setdefault(n, []).append({"file": os.path.relpath(p, cfg.projects), "line": i + 1, "text": line.strip()[:200]})
    return out
