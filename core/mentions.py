"""Which skills name each other. For the editor's side panel and the graph."""
import os, re
from core import disk, scan

_seen = {}  # {path: (size, date, text)}

def _text(folder, name):
    p = os.path.join(folder, name)
    try: s = os.lstat(p)
    except OSError: return ""
    if disk.is_link(p) or s.st_size > 1_000_000: return ""
    if (old := _seen.get(p)) and old[:2] == (s.st_size, s.st_mtime_ns): return old[2]
    text = (disk.read(p) or b"").decode("utf-8", "replace"); _seen[p] = (s.st_size, s.st_mtime_ns, text); return text

WORD = re.compile(r"[A-Za-z0-9_][\w-]*")
GAP, HEAD = re.compile(r"\n[ \t\r]*\n"), re.compile(r"^#+ .*$", re.M)
def about_skills(text, at, name, low):
    """Its paragraph, table or heading says skill, or its line names another skill too. Not when the skill has its own file with this name."""
    if re.search(rf"[\\/]{re.escape(name)}\.md\b", text, re.I): return False
    a, b = text.rfind("\n", 0, at) + 1, text.find("\n", at); line = text[a:b if b > 0 else len(text)]
    if any("-" in w and w.lower() in low for w in WORD.findall(line)): return True
    start = max((m.end() for m in GAP.finditer(text, 0, at)), default=0); end = GAP.search(text, at); head = [m for m in HEAD.finditer(text, 0, at)][-1:]
    return bool(re.search(r"\bskills?\b", text[start:end.start() if end else len(text)] + " ".join(m[0] for m in head), re.I))
def names_in(text, low, places):
    """A name with a hyphen or a number counts anywhere. A name that is one normal word counts only in a skill path, as /name, or in backticks where the text around it talks about skills: many tools have a command called optimize. low: {lower name: name}"""
    out = set()
    for m in WORD.finditer(text):
        n = low.get(m[0].lower())
        if not n or n in out: continue
        if "-" not in n and not any(c.isdigit() for c in n):
            a, b = m.span(); before, after = text[max(0, a - 40):a], text[b:b + 1]; path = re.search(r"(?:^|[\\/])([\w-]+)[\\/]+$|(?<![\w-])(skills)[\\/]+$", before)
            command = before.endswith("/") and (len(before) == 1 or before[-2] in " \t\n(`\"'")
            if not (before.endswith("`") and after == "`" and about_skills(text, a, m[0], low) or command and after not in ("/", "\\") or path and (path[1] or path[2]).lower() in places): continue
        out.add(n)
    return out

_done = {}  # {skill: (what was read, names)}

def find(cfg):
    """{skill: [skills its main text names]}. Reads SKILL.md, or the README of a pack."""
    here = scan.skills(cfg); low = {n.lower(): n for n in here}; places = {"skills", *map(str.lower, cfg.topics())}; all_ = hash(frozenset([*here, *places])); out = {}
    for n, s in here.items():
        text = _text(s["folder"], "SKILL.md") or _text(s["folder"], "README.md"); key = (all_, hash(text))
        if n not in _done or _done[n][0] != key: _done[n] = (key, sorted(names_in(text, low, places) - {n}))
        out[n] = _done[n][1]
    return out
