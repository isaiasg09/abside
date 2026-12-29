"""Made-up chat histories in the form each agent uses. No real chat is copied here."""
import json, sqlite3
from datetime import datetime, timezone
from pathlib import Path

PLACES = {"Claude Code": ["~\\.claude\\projects"], "Antigravity": ["~\\.gemini\\antigravity*\\conversations"], "OpenCode": ["~\\.local\\share\\opencode\\opencode.db"]}
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")

def step(id_, tool, when, **args): return {"type": "assistant", "timestamp": iso(when), "uuid": "u" + id_, "message": {"role": "assistant", "content": [{"type": "tool_use", "id": id_, "name": tool, "input": args}]}}
def said(id_, text, when): return {"type": "user", "timestamp": iso(when), "uuid": id_, "message": {"role": "user", "content": text}}
def claude(home, chat, lines):
    p = Path(home) / f".claude/projects/made-up/{chat}.jsonl"; p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f: f.writelines((l if isinstance(l, str) else json.dumps(l)) + "\n" for l in lines)
    return p

def _n(x):
    out = b""
    while x > 127: out += bytes([x & 127 | 128]); x >>= 7
    return out + bytes([x])
def field(n, v): return _n(n << 3) + _n(v) if isinstance(v, int) else _n(n << 3 | 2) + _n(len(v)) + v
def antigravity(home, chat, steps, kind=132):
    """steps: [(tool, args, time)], or bytes for a step that is something else."""
    p = Path(home) / f".gemini/antigravity/conversations/{chat}.db"; p.parent.mkdir(parents=True, exist_ok=True); c = sqlite3.connect(p); c.execute("create table if not exists steps (idx integer primary key, step_type integer, step_payload blob)"); c.execute("pragma synchronous=off"); at = c.execute("select coalesce(max(idx), -1) + 1 from steps").fetchone()[0]
    for i, s in enumerate(steps, at):
        b = s if isinstance(s, bytes) else field(1, 132) + field(5, field(1, field(1, int(s[2]))) + field(3, 1) + field(4, field(1, f"c{i}".encode()) + field(2, s[0].encode()) + field(3, json.dumps(s[1]).encode())))
        c.execute("insert into steps values (?, ?, ?)", (i, kind, b))
    c.commit(); c.close(); return p
def opencode(home, tools, users=(), chat='s'):
    """tools: [(id, tool, input, time)]   users: [(id, [skill], time)]"""
    p = Path(home) / ".local/share/opencode/opencode.db"; p.parent.mkdir(parents=True, exist_ok=True); c = sqlite3.connect(p)
    c.executescript("pragma synchronous=off; create table if not exists session_part (message_id text, session_id text, ordinal integer, type text, call_id text, time_created integer, time_updated integer, data text); create table if not exists session_message (id text, session_id text, type text, seq integer, time_created integer, time_updated integer, data text); create table if not exists credential (value text);")
    for id_, tool, args, t in tools: c.execute("insert into session_part values ('m', ?, 0, 'tool', ?, ?, ?, ?)", (chat, id_, int(t * 1000), int(t * 1000), json.dumps({"type": "tool", "name": tool, "state": {"status": "completed", "input": args}, "time": {"created": int(t * 1000)}})))
    for id_, skills, t in users: c.execute("insert into session_message values (?, ?, 'user', 0, ?, ?, ?)", (id_, chat, int(t * 1000), int(t * 1000), json.dumps({"text": "hello", "skills": [{"id": s, "name": s, "text": "x"} for s in skills]})))
    c.commit(); c.close(); return p

def practice(home, cfg, now):
    """Something to look at in the practice copy: about two months of made-up use."""
    import random; from core import scan
    here = scan.skills(cfg); r, names = random.Random(7), sorted(here)
    if not names: return
    r.shuffle(names); used = names[:max(1, len(names) * 2 // 3)]; weight = [1 / (i + 2) for i in range(len(used))]
    for d in range(62):
        t = now - d * 86400 - 3600; pick = lambda k: r.choices(used, weight, k=k); path = lambda n: str(Path(here[n]["folder"]) / "SKILL.md")
        busy = 0 if (d + 2) % 7 < 2 and r.random() < .7 else 1
        if busy: claude(home, f"day-{d}", [step(f"p{d}-{i}", "Skill", t + i, skill=n) if i % 2 else step(f"p{d}-{i}", "Read", t + i, file_path=path(n)) for i, n in enumerate(pick(r.randint(2, 9)))])
        if busy and d % 2: antigravity(home, f"day-{d}", [("read_file", {"Path": path(n)}, t + i) for i, n in enumerate(pick(r.randint(1, 7)))])
        if d % 9 == 4: opencode(home, [(f"o{d}-{i}", "skill", {"id": n}, t + i) for i, n in enumerate(pick(2))], chat=f"day-{d}")
