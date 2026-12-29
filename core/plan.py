"""Turns pending changes into exact steps and into a Review in plain words. Changes nothing."""
import csv, hashlib, io, json, os, re
from datetime import datetime
from core import disk, indexes, projects, scan
from core.config import ARCHIVE, DAILY, Problem

RESERVED = {"con", "prn", "aux", "nul", "synced", "skills", "agents", "claude", "gemini", "gemini-config", DAILY, ARCHIVE, *(f"{a}{i}" for a in ("com", "lpt") for i in range(1, 10))}
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")

def decode(data, what):
    try: return data.decode("utf-8")
    except UnicodeDecodeError: raise Problem(f"{what} isn't saved as UTF-8 text, so the app can't edit it safely. Nothing was changed.")

def fingerprint(cfg, watch):
    """One code for everything Review looked at. It changes when any of it changes."""
    h = hashlib.sha256()
    for f in watch["files"]: h.update(f"{f}={disk.digest(disk.read(f))}\n".encode())
    for f in watch["folders"]:
        try: h.update(f"{f}={disk.signature(f) if os.path.isdir(f) else None}\n".encode())
        except disk.LinkInside: h.update(f"{f}=link\n".encode())
    for p in watch["places"]: h.update(f"{p}={disk.there(p)},{disk.target(p)}\n".encode())
    return h.hexdigest()

class Builder:
    """Collects steps. The order is always: new folders, moves, links, texts."""
    def __init__(self, cfg):
        self.cfg, self.made, self.moves, self.links, self.texts, self.rows = cfg, [], [], [], {}, []
        self.blobs, self.backup, self.watch = {}, [], {"files": [], "folders": [], "places": []}

    def mkdir(self, p):
        if not any(disk.same(p, m["path"]) for m in self.made): self.made.append({"op": "mkdir", "path": str(p)}); self.watch["places"].append(str(p))
    def move(self, a, b):
        self.moves.append({"op": "move", "from": str(a), "to": str(b)}); self.watch["folders"].append(str(a)); self.watch["places"].append(str(b))
    def link(self, op, p, folder): self.links.append({"op": op, "path": str(p), "target": str(folder)}); self.watch["places"].append(str(p))
    def text(self, f):
        """The current text of a file, with the edits planned so far."""
        k = str(f)
        if k not in self.texts: old = disk.read(f); self.texts[k] = [old, old]; self.watch["files"].append(k)
        return self.texts[k][1]
    def set_text(self, f, data): self.text(f); self.texts[str(f)][1] = data
    def row(self, *cells):
        out = io.StringIO(); csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="").writerow(cells)
        self.rows.append({"op": "log", "path": str(self.cfg.log), "row": out.getvalue()})

    def steps(self):
        writes = []
        if self.rows and (log := disk.read(self.cfg.log)) and not log.endswith(b"\n"): self.rows[0]["eol"] = True  # we add the missing line break, so Undo takes it away
        for f, (old, new) in self.texts.items():
            if old == new: continue
            names = []
            for kind, data in (("old", old), ("new", new)):
                n = None if data is None else f"{len(writes):03}-{kind}-{os.path.basename(f)}"
                if n: self.blobs[n] = data
                names.append(n)
            writes.append({"op": "write", "path": f, "old": names[0], "new": names[1], "old_hash": disk.digest(old), "new_hash": disk.digest(new)})
        return self.made + self.moves + self.links + writes + self.rows

def _topic(cfg, c, topics, problems):
    name, label, when = (c.get(k) if isinstance(c.get(k), str) else "" for k in ("name", "label", "when"))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name) or name in RESERVED: raise Problem(f"\"{name}\" can't be a topic name. Use small letters, numbers and -, and not a name the scripts already use.")
    label, when = indexes.one_line(label, "The topic's title"), indexes.one_line(when, "When to use it")
    if "`" in label + when: raise Problem("Leave out the ` sign in the title and in the \"when to use it\" line.")
    if name in topics or disk.there(cfg.vault / name) or disk.there(cfg.vault / f"{name}-index.md"): problems.append(f"There is already a topic or folder called {name}.")
    return name, label, when

def build(cfg, changes, answers, stamp=None):
    """The whole plan for these changes. "problems" and open lines must be empty before Apply."""
    stamp = stamp or f"{datetime.now():%Y-%m-%d-%H%M%S}"
    b, topics, every = Builder(cfg), dict(cfg.topics()), scan.everything(cfg)
    found, count, problems, cards, moves, about, new_topics = {}, {}, [], [], {}, {}, []
    for s in every: found.setdefault(s["name"], s); count[s["name"].lower()] = count.get(s["name"].lower(), 0) + 1
    known = {n: s["place"] for n, s in found.items()}; b.text(cfg.topics_file)
    if not isinstance(changes, list) or not all(isinstance(c, dict) for c in changes) or len(changes) > 500: raise Problem("The list of changes isn't valid.")
    if any(not isinstance(v, str) for c in changes for v in c.values()): raise Problem("The list of changes isn't valid.")

    for c in (c for c in changes if c.get("kind") == "topic"):
        name, label, when = _topic(cfg, c, topics, problems)
        file = f"{name}-index.md"; topics[name] = {"label": label, "index": file}; new_topics.append(name)
        b.mkdir(cfg.vault / name); b.set_text(cfg.vault / file, indexes.new_index(label, when, cfg.vault / name, cfg.skills).encode())
        b.set_text(cfg.topics_file, indexes.topics_text(topics).encode())
        does = [f"Creates the topic folder {name} and its index.", "Adds one line to the list of topics that all your agents read."]
        for r in cfg.routers:
            now = b.text(r["file"])
            new = now and indexes.add_topic_line(decode(now, r["file"].name), f"- {when}: `{cfg.vault / file}`", r.get("start"), r.get("end"))
            if new: b.set_text(r["file"], new.encode())
            else: problems.append(f"The app couldn't find the list of topics in {r['file']} ({r['agent']}). Check that file, then try again.")
        cards.append({"id": f"topic:{name}", "title": f"New topic: {label}", "does": does, "projects": []})

    copies, used = None, set()
    for c in (c for c in changes if c.get("kind") != "topic"):
        kind = c.get("kind")
        if kind not in ("move", "archive", "restore"): raise Problem("The app doesn't know this kind of change.")
        if kind == "restore":
            copies = copies if copies is not None else {x["code"]: x for x in scan.archive(cfg)}; x = copies.get(c.get("copy"))
            if not x: raise Problem("This old copy isn't in the archive anymore. Remove the change and choose again.")
            name, src, folder, cid = x["skill"], ARCHIVE, x["folder"], f"restore:{x['code']}"; about[name] = scan.entry(cfg, name, src, folder)["description"]
        else:
            name = c.get("skill"); s = found.get(name)
            if not s: raise Problem(f"The skill {str(name)[:60]} isn't there anymore. Remove the change and try again.")
            src, folder, cid = s["place"], s["folder"], f"skill:{name}"; about[name] = s["description"]
        dst = ARCHIVE if kind == "archive" else c.get("to")
        if dst != DAILY and dst not in topics and kind != "archive": raise Problem("The app doesn't know this place. Reload the window and try again.")
        if not NAME.fullmatch(name): problems.append(f"{name} has special characters in its name, so the app won't move it."); continue
        if reason := cfg.locked(name): problems.append(f"{name} is locked. {reason}"); continue
        if name.lower() in used: problems.append(f"{name} is in the list twice. Remove one of the changes."); continue
        used.add(name.lower())
        if src == dst: problems.append(f"{name} is already in {cfg.label(dst, topics)}. Remove this change."); continue
        if kind != "restore" and count[name.lower()] > 1: problems.append(f"{name} is in two places, so the app can't know which one you mean. Ask an agent to fix that first."); continue
        if kind == "restore" and name.lower() in count: problems.append(f"There is already a skill called {name}. Archive it first, or leave this old copy where it is."); continue
        if kind == "restore" and dst != DAILY and (own := next((a for a, root in cfg.links if disk.there(root / name)), None)): problems.append(f"{own} already has something called {name}, and it would hide this one. Ask an agent to look at it first."); continue
        inside = scan.link_inside(folder)
        if inside: problems.append(f"{name} has a link inside ({inside}) that can lead to other folders, so the app won't move it."); continue
        does, L = [], lambda p: cfg.label(p, topics)
        if dst == ARCHIVE:
            batch = cfg.archive / f"manager-{stamp}-{src}"; b.mkdir(batch); to = batch / name; does.append(f"Moves the folder from {L(src)} to a new dated folder in the archive. Nothing is deleted.")
        else: to = cfg.folder(dst) / name; does.append(f"Moves the folder from {L(src)} to {L(dst)}.")
        b.move(folder, to); b.backup.append(str(folder))
        if src == DAILY:
            for agent, p, state in scan.link_state(cfg, name, folder):
                if state == "good": b.link("unlink", p, folder)
                elif state == "missing": b.watch["places"].append(str(p))
                elif state == "folder": problems.append(f"{agent} has its own copy of {name} in {p}. It would stay active after the move. Ask an agent to archive that copy first.")
                else: problems.append(f"The link of {name} in {agent} points to another place ({p}). Ask an agent to fix it first.")
            does += [f"Removes its links in {' and '.join(a for a, _ in cfg.links)}.", f"/{name} will stop working. " + ("Agents won't find this skill anymore." if dst == ARCHIVE else f"Agents will find it through the {L(dst)} index instead.")]
        if dst == DAILY:
            for agent, root in cfg.links:
                p = root / name
                if disk.there(p) and not disk.points_to(p, to): problems.append(f"{agent} already has something called {name} in {p}. Ask an agent to look at it first.")
                b.link("link", p, to)
            does.append(f"Adds links in {' and '.join(a for a, _ in cfg.links)}, so /{name} works everywhere.")
        if dst == ARCHIVE: b.row(f"manager-{src}", name, "folder", folder, to); does.append("Adds one row to the archive log.")
        if src == ARCHIVE: b.row("restored", name, "folder", folder, to); does.append("Adds one row to the archive log.")
        moves[name] = (src, dst); cards.append({"id": cid, "title": f"{name}: {L(src)} to {L(dst)}", "skill": name, "does": does, "projects": []})

    texts = {t: decode(b.text(cfg.index_file(t, topics)) or b"", f"The {topics[t]['label']} index") for t in topics}
    new, lines = indexes.edit(texts, topics, moves, {**known, **{n: d for n, (_, d) in moves.items()}}, lambda n, p: str(cfg.folder(p) / n), answers, about)
    for t, text in new.items():
        if text != texts[t]: b.set_text(cfg.index_file(t, topics), text.encode())
    for i in lines: i["index"] = topics[i["topic"]]["label"]
    seen = projects.find(cfg, moves)
    for c in cards: c["projects"] = seen.get(c.get("skill"), [])
    if not changes: problems.append("There are no changes to apply.")
    title = "; ".join(c["title"] for c in cards[:3]) + (f" and {len(cards) - 3} more" if len(cards) > 3 else "")
    steps = b.steps()
    # only files that will change or that name these skills: an edit in another index doesn't need a new Review
    b.watch["files"] = sorted({s["path"] for s in steps if s["op"] == "write"} | {str(cfg.index_file(i["topic"], topics)) for i in lines if i["kind"] != "note"})
    asked = [(i["key"], i["old"]) for i in lines]
    return {"title": title, "cards": cards, "lines": lines, "problems": problems, "steps": steps, "blobs": b.blobs, "backup": b.backup, "watch": b.watch, "moves": moves,
            "seen": hashlib.sha256((json.dumps([changes, asked], sort_keys=True) + fingerprint(cfg, {**b.watch, "places": [p for p in b.watch["places"] if stamp not in p]})).encode()).hexdigest()}
