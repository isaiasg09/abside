"""Counts how often each skill is used, from the chat histories of the agents. It reads them only on this PC and only keeps skill, day and agent, plus codes that stop double counting.
Chat text, project names and file names never leave a function here: not in the saved file, not in an error, not in the log."""
import glob, hashlib, json, os, re, sqlite3, time
from datetime import datetime
from pathlib import Path
from core import disk, scan

REVIEW = 20  # a chat that opens more skills than this in one day is looking through them, not using them
READ = {"read", "read_file", "view_file"}
WRITE = {"write", "edit", "multiedit", "notebookedit", "write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content", "apply_patch"}
SHELL = {"bash", "powershell", "shell", "run_command", "execute", "run", "run_batch"}
SHOWS = re.compile(r"(?:^|[\s;|&(\"'])(?:cat|type|get-content|gc|head|tail|sed -n|slice|less|bat)\s", re.I)
QUIET = re.compile(r"\d?>&\d|(?:&|\*|\d)?>{1,2}\s*(?:/dev/null|\$null|nul)\b", re.I)  # hiding messages changes no file
CHANGES = re.compile(r">|set-content|out-file|sed -i|(?<![\w/\\-])(?:cp|mv|rm|copy|move|copy-item|move-item|remove-item|diff|wc|grep|rg)(?![\w-])", re.I)

def code(*parts): return hashlib.sha256("\0".join(map(str, parts)).encode("utf-8", "replace")).hexdigest()[:16]
def day(seconds): return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d")

class Names:
    """Only names of skills that exist, or that are in the archive, can come out of a history."""
    def __init__(self, cfg):
        self.low = {c["skill"].lower(): c["skill"] for c in scan.archive(cfg)} | {n.lower(): n for n in scan.skills(cfg)}
        home = str(cfg.home).replace("\\", "/"); unix = f"/{home[0].lower()}{home[2:]}" if home[1:2] == ":" else home
        start = "|".join(re.escape(x) for x in (home, unix, "~", "$HOME", "${HOME}", "$env:USERPROFILE", "%USERPROFILE%"))
        roots = r"\.agents/skills|\.agents/skill-vault/[\w-]+|\.claude/skills|\.gemini/(?:config|antigravity)/skills|\.config/opencode/skills?"
        self.path = re.compile(rf"(?:file:/+)?(?:{start})/(?:{roots})/([\w.-]+)/([^\s\"'`;|&<>]*)", re.I)
    def one(self, name): return self.low.get(name.strip().lstrip("/").lower()) if isinstance(name, str) else None
    def paths(self, text):
        """[(skill, the file inside it)]"""
        return [(n, m[2].strip()) for m in self.path.finditer(re.sub(r"[\\/]+", "/", text)) if (n := self.one(m[1]))]

def meaning(names, tool, args):
    """[("called" | "opened" | "edited", skill)] for one step of an agent."""
    tool = str(tool).lower().rsplit("__", 1)[-1]; args = args if isinstance(args, dict) else {}
    if tool == "skill": n = names.one(args.get("skill") or args.get("id") or args.get("name")); return [("called", n)] if n else []
    if tool == "call_mcp_tool": tool, args = str(args.get("ToolName", "")).lower(), args.get("Arguments"); args = as_dict(args)
    where = next((args[k] for k in ("file_path", "path", "Path", "AbsolutePath", "TargetFile", "notebook_path") if isinstance(args.get(k), str)), "")
    if tool in READ: return [("opened", n) for n, f in names.paths(where) if f.lower().endswith("skill.md")][:1]
    if tool in WRITE: return [("edited", n) for n, _ in names.paths(where)]
    if tool not in SHELL: return []
    lines = [args[k] for k in ("command", "cmd", "CommandLine", "code") if isinstance(args.get(k), str)] + [c if isinstance(c, str) else c.get("cmd", "") if isinstance(c, dict) else "" for k in ("cmds", "jobs") if isinstance(args.get(k), list) for c in args[k]]
    out = {n for l in lines if isinstance(l, str) and SHOWS.search(l) and not CHANGES.search(QUIET.sub("", l)) for n, f in names.paths(l) if re.search(r"skill\.md\b", f, re.I)}
    return [("opened", n) for n in sorted(out)] if len(out) <= 3 else []

def as_dict(x):
    if isinstance(x, str):
        try: x = json.loads(x)
        except ValueError: return {}
    return x if isinstance(x, dict) else {}

# ---- one reader for each agent. Each gives (chat, day, code of the step, what, skill)
TYPED = re.compile(r"\s*(?:<command-message>[^<]*</command-message>\s*)?<command-name>/?([\w.-]+)</command-name>")
def claude_line(names, line):
    if b"skill.md" not in line.lower() and b'"Skill"' not in line and b"<command-name>" not in line and b'"file_path"' not in line: return
    d = as_dict(line.decode("utf-8", "replace")); m = d.get("message"); body = m.get("content") if isinstance(m, dict) else None
    try: when = day(datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp())
    except (KeyError, ValueError, AttributeError): return
    if d.get("type") == "user":
        text = body if isinstance(body, str) else next((c.get("text") for c in body if isinstance(c, dict) and c.get("type") == "text"), "") if isinstance(body, list) else ""
        if (t := TYPED.match(text or "")) and (n := names.one(t[1])): yield when, code("typed", d.get("uuid") or d["timestamp"]), "called", n
    elif d.get("type") == "assistant" and isinstance(body, list):
        for c in body:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                for what, n in meaning(names, c.get("name"), c.get("input")): yield when, code(c.get("id"), n), what, n

def claude(names, file, note):
    chat = code(os.path.normcase(re.sub(r"[\\/]subagents[\\/].*$", ".jsonl", file)))  # what its helpers did belongs to the same chat
    size = os.path.getsize(file); at = note.get("at", 0)
    if size == at: return
    if size < at: at = 0  # written again from the start: the codes stop double counting
    with open(file, "rb") as f:
        f.seek(at)
        for line in f:
            if not line.endswith(b"\n"): break  # still being written
            at += len(line); yield from ((chat, *x) for x in claude_line(names, line))
    note["at"] = at

def number(b, i):
    r = s = 0
    while True:
        x = b[i]; i += 1; r |= (x & 127) << s; s += 7
        if x < 128: return r, i
        if s > 63: raise ValueError
def fields(b):
    """The top fields of a protobuf message: [(number, value)]."""
    i, out = 0, []
    while i < len(b):
        k, i = number(b, i); w = k & 7
        if w == 0: v, i = number(b, i)
        elif w in (1, 5): n = 8 if w == 1 else 4; v = b[i:i + n]; i += n
        elif w == 2: n, i = number(b, i); v = b[i:i + n]; i += n
        else: raise ValueError
        if i > len(b): raise ValueError
        out.append((k >> 3, v))
    return out
def look(file):
    c = sqlite3.connect(Path(file).as_uri() + ("?mode=ro" if os.path.exists(str(file) + "-wal") else "?mode=ro&immutable=1"), uri=True, timeout=5); c.execute("pragma query_only=1"); return c
def mark(file): return [[s.st_size, s.st_mtime_ns] for f in (file, str(file) + "-wal") if os.path.exists(f) and (s := os.stat(f))]

TALK = {14, 15, 23, 101}  # kinds of step that never hold a call (words, skill lists): none of 2,054 real ones did
def antigravity(names, file, note):
    """Each finished step holds the call itself: field 5 has the time (1) and the call (4: id, name, arguments). The skill list that is sent with every chat sits elsewhere and is never looked at."""
    now = mark(file)
    if note.get("mark") == now: return
    before = top = note.get("at", -1); chat = code(os.path.normcase(file)); note.setdefault("steps", 0); note.setdefault("known", 0); note.setdefault("strange", 0); fresh = False; db = look(file)
    try:
        for idx, kind, b in db.execute("select idx, step_type, step_payload from steps where idx > ? and (instr(step_payload, 'skills') or instr(step_payload, 'skill-vault')) order by idx", (top - 20,)):  # the last steps can still change
            top = max(top, idx); new = idx > before; call_step = kind not in TALK; note["steps"] += new and call_step
            try:
                inside = fields(next(v for n, v in fields(b) if n == 5)); call = dict(fields(next(v for n, v in inside if n == 4))); when = dict(fields(next(v for n, v in inside if n == 1)))[1]
                tool, args, id_ = call[2].decode(), as_dict(call.get(3, b"{}").decode("utf-8", "replace")), call.get(1, b"")
            except (StopIteration, ValueError, IndexError, KeyError, AttributeError, TypeError):
                note["strange"] += (new or fresh) and call_step   # how many in a row, up to the last step, the app could not read
                continue
            note["known"] += new; note["strange"], fresh = 0, True
            for what, n in meaning(names, tool, args): yield chat, day(when), code(id_, when, n), what, n
    finally: db.close()
    note["at"], note["mark"] = top, now

def opencode(names, file, note):
    """Looks at two tables only, the ones with the messages. Never at the accounts or saved keys in the same file."""
    now = mark(file)
    if note.get("mark") == now: return
    since = note.get("at", 0) - 86_400_000; top = note.get("at", 0); db = look(file)
    try:
        for chat, made, id_, data in db.execute("select session_id, time_updated, coalesce(call_id, message_id || ordinal), data from session_part where type = 'tool' and time_updated > ? and instr(lower(data), 'skill')", (since,)):
            d = as_dict(data); state = as_dict(d.get("state")); top = max(top, made); when = as_dict(d.get("time")).get("created") or made
            for what, n in meaning(names, d.get("name"), state.get("input")): yield code(file, chat), day(when / 1000), code(id_, n), what, n
        for chat, made, id_, data in db.execute("select session_id, time_created, id, data from session_message where type = 'user' and time_created > ? and instr(data, '\"skills\"')", (since,)):
            top = max(top, made)
            for s in as_dict(data).get("skills") or []:
                if isinstance(s, dict) and (n := names.one(s.get("name"))): yield code(file, chat), day(made / 1000), code(id_, n), "called", n
    finally: db.close()
    note["at"], note["mark"] = top, now

READERS = {"Claude Code": (claude, "**/*.jsonl"), "Antigravity": (antigravity, "*.db"), "OpenCode": (opencode, None)}

class Usage:
    def __init__(self, cfg): self.cfg, self.file = cfg, cfg.data / "usage.json"
    def _load(self):
        try: d = json.loads(disk.read(self.file) or b"{}"); assert isinstance(d.get("chats", {}), dict) and isinstance(d.get("files", {}), dict)
        except (ValueError, AssertionError, AttributeError): d = {}
        return {"counted": d.get("counted"), "agents": d.get("agents", {}), "files": d.get("files", {}), "chats": d.get("chats", {})}

    def _files(self, agent):
        pattern = READERS[agent][1]
        for p in self.cfg.raw.get("histories", {}).get(agent, []):
            for root in glob.glob(str(self.cfg.path(p))): yield from (glob.glob(f"{glob.escape(root)}/{pattern}", recursive=True) if pattern else [root])

    def count(self, pause=0):
        """Reads what is new. A chat that is deleted later stays counted."""
        names, d = Names(self.cfg), self._load(); chats = d["chats"]; ids = {v[1] for c in chats.values() for skills in c["days"].values() for v in skills.values()}
        for agent, (read, _) in READERS.items():
            files, failed, n = list(self._files(agent)), 0, 0; made, steps, known, lately = [], 0, 0, []
            for f in files:
                key = code(os.path.normcase(f)); note = dict(d["files"].get(key) or {})
                try: made.append(day(min(os.path.getmtime(f), os.path.getctime(f)))); found = list(read(names, f, note))
                except Exception: failed += 1; continue   # on purpose without the reason: it could hold words of a chat
                n += 1; d["files"][key] = note; steps += note.get("steps", 0); known += note.get("known", 0); lately.append((os.path.getmtime(f), note.get("strange", 0), note.get("known", 0)))
                for chat, when, id_, what, skill in found:
                    made.append(when); c = chats.setdefault(chat, {"agent": agent, "days": {}, "edited": []})
                    if what == "edited": c["edited"] = sorted({*c["edited"], skill}); continue
                    have = c["days"].setdefault(when, {}); old = have.get(skill)
                    if old is None: have[skill] = ["copy" if id_ in ids else what, id_]; ids.add(id_)  # a copied or resumed chat brings the same steps again
                    elif old[0] == "opened" and what == "called": have[skill] = ["called", old[1]]
                if pause: time.sleep(pause)
            strange = 0   # only the newest chats say if the form changed: go back in time until one that was read to its end
            for _, s, k in sorted(lately, reverse=True):
                strange += s
                if strange > 50 or k and not s: break
            state = "The chats have a form the app doesn't know." if steps > 20 and not known or strange > 50 else "ok" if n else "The chats of this agent couldn't be read." if files else "No chats found on this PC."
            old = d["agents"].get(agent, {}); since = min(filter(None, [old.get("since"), *made]), default=None); d["agents"][agent] = {"state": state, "since": since, "failed": failed}
        d["counted"] = f"{datetime.now():%Y-%m-%d %H:%M}"; disk.write(self.file, json.dumps(d, separators=(",", ":")).encode())

    def read(self):
        """{"counted", "agents": {agent: {state, since, failed}}, "rows": [[skill, day, agent, "called" | "opened", chats]]}. A chat counts once a day for each skill."""
        d, sums = self._load(), {}
        for c in d["chats"].values():
            for when, skills in c["days"].items():
                many = sum(v[0] == "opened" for v in skills.values()) > REVIEW
                for s, (what, _) in skills.items():
                    if what == "copy" or what == "opened" and (many or s in c["edited"]): continue
                    k = (s, when, c["agent"], what); sums[k] = sums.get(k, 0) + 1
        return {"counted": d["counted"], "agents": d["agents"], "rows": [[*k, n] for k, n in sorted(sums.items())]}
