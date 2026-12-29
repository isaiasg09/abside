"""Finds and edits the lines about a skill in the hand-written indexes and router files. Text in, text out: nothing here touches the disk."""
import hashlib, json, re
from core.config import ARCHIVE, DAILY

CODE = re.compile(r"`([^`]+)`")
NEW = "Newly filed"
JOIN = r"(?:, plus |, with |, then |, and |, or | and | or |, )"

def word(name): return re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
def span(name): return rf"`{re.escape(name)}`(?: \((?:[\w-]+|in the [^()]+)\))*"
def clean(text): return " ".join(text.replace("`", "").split())

def tags(text):
    """What the marks at the top of an index mean: ({"n": "daily"}, {"seo": "claude-seo"})."""
    places, packs = {}, {}
    for m in re.finditer(r"^- \*\*\(([\w-]+)\)\*\* = [^\n]*?`([^`\n]+)`", text, re.M):
        path = m[2].replace("/", "\\")
        if pack := re.search(r"\\skill-vault\\[\w-]+\\([\w.-]+)\\skills\\<skill>", path): packs[m[1]] = pack[1]
        elif topic := re.search(r"\\skill-vault\\([\w-]+)\\<skill>", path): places[m[1]] = topic[1]
        elif "\\.agents\\skills\\<skill>" in path: places[m[1]] = DAILY
    return places, packs

def own_line(name, line): return re.match(rf"- `{re.escape(name)}`((?: \([\w-]+\))*): (?=\S)", line)

def mentions(text, name, known):
    """[(line number from 0, "own" | "ask" | "word")] for the lines that name this skill."""
    out = []
    if name not in text: return out
    here = word(name)
    for i, line in enumerate(text.split("\n")):
        if name not in line: continue
        spans = CODE.findall(line)
        others = [s for s in spans if (h := s.split("\\")[0]) in known and h != name]
        mine = sum(bool(here.search(s)) for s in spans)
        if own_line(name, line) and mine == 1 and not others: out.append((i, "own"))
        elif mine or "-" in name and here.search(line): out.append((i, "ask"))
        elif here.search(line): out.append((i, "word"))
    return out

def listed(text, name): return any(word(name).search(s) for s in CODE.findall(text))

def slots(text):
    """Names that stand where a skill belongs: the start of a list line, or the skill column of a table. [(line number from 0, name)]"""
    out, column, packs = [], None, tags(text)[1]
    for i, line in enumerate(text.split("\n")):
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
        if cells is None: column = None; where = line[2:] if line.startswith("- `") else ""
        elif column is None: column = next((k for k, c in enumerate(cells) if c.lower() == "skill"), -1); where = ""
        else: where = cells[column] if 0 <= column < len(cells) else ""
        m = re.match(r"`([a-z0-9][\w.-]*)`((?: \([\w-]+\))*)", where)
        if m and not any(t in packs for t in re.findall(r"\(([\w-]+)\)", m[2])): out.append((i, m[1]))
    return out

def retag(line, name, dst, topic, label, places, was=None):
    """The same line, with the mark that says where the skill lives now. Marks like (paid) stay."""
    mark = "" if dst == topic else next((f" ({t})" for t, p in places.items() if p == dst), None)
    if mark is None: mark = " (in the daily list)" if dst == DAILY else f" (in the {label} folder)"
    if was:  # "`lgpd` in the SaaS index" says the place itself, so that is what changes
        there = "" if dst == topic else " in the daily list" if dst == DAILY else f" in the {label} index"
        line, n = re.subn(rf"({span(name)}) in the {re.escape(was)} (?:index|folder|list)", lambda m: f"`{name}`{there}", line)
        if n: return line
    def fix(m):
        rest = [t for t in re.findall(r"\(([^()]+)\)", m[0]) if t not in places and not t.startswith("in the ")]
        return f"`{name}`{mark}" + "".join(f" ({t})" for t in rest)
    return re.sub(span(name), fix, line)

def drop(line, name, known):
    """A suggestion for the line without this skill. None means: remove the line."""
    if line.startswith("- **("): return line
    text = line
    for p in (rf"{JOIN}{span(name)}(?: for [^,;.|`]+)?", rf"{span(name)}(?: for [^,;.|`]+)?{JOIN}"):
        text, n = re.subn(p, "", text, count=1)
        if n: break
    left = [s for s in CODE.findall(text) if s.split("\\")[0] in known and s.split("\\")[0] != name]
    return text if left else None

def parts(text):
    """[(title, first line, line after the last)] for each part of an index. The text before the first title has the title ''."""
    lines = text.split("\n"); heads = [(i, l[3:].strip()) for i, l in enumerate(lines) if l.startswith("## ")]
    starts = [(0, "")] + heads
    return [(title, i, starts[k + 1][0] if k + 1 < len(starts) else len(lines)) for k, (i, title) in enumerate(starts)]

def places_for_new(text):
    """Parts where a new skill line fits: they already have a skill list or a skill table, or are the empty list of a new topic."""
    lines, rows = text.split("\n"), dict(slots(text))
    return [(t, a, b) for t, a, b in parts(text) if (any(i in rows for i in range(a, b)) or t == "Skills" and not "".join(lines[a + 1:b]).strip()) and t != NEW]

SURE = 3  # below this almost nothing matches. It stays a guess: on the real indexes, with each line taken out first, about 6 of 10 are right
def best_part(text, about):
    words = lambda t: {w for w in re.findall(r"[a-z0-9]{4,}", t.lower())}
    lines, want, options = text.split("\n"), words(about), places_for_new(text)
    if not options: return NEW
    have = [(t, words(" ".join(lines[a:b]))) for t, a, b in options]
    score = lambda w: sum(1 / sum(x in o for _, o in have) for x in want & w)
    best = max(have, key=lambda h: score(h[1]))
    return best[0] if len(options) == 1 or score(best[1]) >= SURE else NEW

def add_line(text, part, name, summary):
    """(new text, line number from 0, the line). Goes after the last skill of that part."""
    lines, rows = text.split("\n"), dict(slots(text)); found = next(((a, b) for t, a, b in parts(text) if t == part), None)
    cr = "\r" if 2 * text.count("\r\n") > text.count("\n") else ""  # new lines end like the rest of the file
    if found is None:
        if part != NEW: raise ValueError(f"The index has no part called {part}")
        while lines and not lines[-1].strip(): lines.pop()
        if lines: lines[-1] = lines[-1].removesuffix("\r") + cr
        line = f"- `{name}`: {summary}"; lines += [cr, f"## {NEW}{cr}", cr, line + cr, ""]
        return "\n".join(lines), len(lines) - 2, line
    a, b = found; at = max((i for i in rows if a <= i < b), default=None)
    if at is None:
        at = b - 1
        while at > a and not lines[at].strip(): at -= 1
        line = f"- `{name}`: {summary}"; new = [line] if lines[at].startswith("- ") else ["", line]
    elif lines[at].startswith("|"): new = [f"| {summary.replace('|', '/')} | `{name}` |"]
    else: new = [f"- `{name}`: {summary}"]
    last = at == len(lines) - 1  # the file has no final line break
    if last: lines[at] += cr
    lines[at + 1:at + 1] = [l + cr for l in new[:-1]] + [new[-1] + ("" if last else cr)]
    return "\n".join(lines), at + len(new), new[-1]

def summary(description):
    text = clean(description) or "Specialized skill"
    first = re.split(r"(?<=[.!?])\s", text)[0].rstrip(".")
    return first if len(first) <= 120 else first[:117].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."

def one_line(text, what):
    from core.config import Problem
    text = text.strip()
    if not text or "\n" in text or "\r" in text or len(text) > 2000: raise Problem(f"{what} must be one line of text. Nothing was changed.")
    return text

def edit(texts, topics, moves, known, folder, answers, about):
    """Plan every index line for these moves.

    texts: {topic: text}   moves: {skill: (from, to)}   known: {skill: place}   folder(skill, place): its full path
    answers: {key: {"do": "keep" | "remove" | "text", "text": ..., "part": ...}}   about: {skill: description}
    Returns (new texts, items). An item without an answer that needs one has "open": True.
    """
    out, items = {}, []
    for topic, text in texts.items():
        places, packs = tags(text); lines = text.split("\n"); touched = {}
        for name in moves:
            for i, kind in mentions(text, name, known): touched.setdefault(i, {})[name] = kind
            if moves[name][1] == ARCHIVE:
                for i, line in enumerate(lines):
                    if any(p == name and re.search(rf"` (?:\([\w-]+\) )*\({t}\)", line) for t, p in packs.items()): touched.setdefault(i, {}).setdefault(name, "pack")
        seen, result = {}, list(lines)
        for i in sorted(touched):
            line, who = lines[i].removesuffix("\r"), touched[i]; end = lines[i][len(line):]; names = [n for n in who if who[n] != "word"]
            if not names: items.append({"key": f"note-{topic}-{i}", "topic": topic, "line": i + 1, "old": line, "new": line, "kind": "note", "skills": sorted(who), "open": False}); continue
            new, auto = line, all(who[n] == "own" for n in names)
            for n in names:
                src, dst = moves[n]
                if new is None: break
                if who[n] == "pack": new = None; continue
                if dst == ARCHIVE: new = None if who[n] == "own" else drop(new, n, known); continue
                marked = dst == topic or dst in places.values()
                if who[n] == "own" and not marked and src == topic: new = None; continue
                if who[n] == "own" and not marked: auto = False
                if src != ARCHIVE: new = new.replace(folder(n, src), folder(n, dst))
                new = retag(new, n, dst, topic, topics[dst]["label"] if dst in topics else "", places, topics[src]["label"] if src in topics else "daily" if src == DAILY else None)
            if new == line and auto: continue
            seen[line] = seen.get(line, 0) + 1
            key = hashlib.sha256(json.dumps([topic, line, seen[line], [(n, *moves[n]) for n in sorted(names)]]).encode()).hexdigest()[:16]
            item = {"key": key, "topic": topic, "line": i + 1, "old": line, "new": new, "kind": "auto" if auto else "ask", "skills": sorted(names), "open": False}
            a = answers.get(key)
            if a is None: item["open"] = not auto; final = new if auto else line
            elif a.get("do") == "keep": final = line
            elif a.get("do") == "remove": final = None
            else: final = one_line(a.get("text", ""), "An index line")
            item |= {"final": final, "answer": a and a.get("do")}; items.append(item); result[i] = None if final is None else final + end
        text = "\n".join(l for l in result if l is not None)
        for name, (src, dst) in moves.items():
            if dst != topic or any(re.search(span(name), l) for l in lines): continue
            key = f"add-{topic}-{name}"; a = answers.get(key) or {}
            options = [t for t, _, _ in places_for_new(text)] + [NEW]
            part = a.get("part") if a.get("part") in options else best_part(text, name + " " + about.get(name, ""))
            brief = clean(one_line(a["text"], "The summary")) if a.get("text") is not None else summary(about.get(name, ""))
            whole, at, line = add_line(text, part, name, brief); off = a.get("do") == "remove"; text = text if off else whole
            items.append({"key": key, "topic": topic, "line": at + 1, "old": None, "new": line, "final": None if off else line, "kind": "add", "skills": [name], "open": False, "part": part, "parts": options, "text": brief})
        out[topic] = text
    return out, items

def new_index(label, when, folder, daily):
    return f"# {label} skills\n\n{when}\n\n- Path: `{folder}\\<skill>\\SKILL.md`\n- **(n)** = in the normal skill list instead: `{daily}\\<skill>\\SKILL.md`\n\n## Skills\n"

def add_topic_line(text, line, start=None, end=None):
    """Adds the router line after the last topic line, only inside the marked part. None when the place isn't clear."""
    a = b = 0
    if start:
        if text.count(start) != 1: return None
        a = text.index(start) + len(start); b = text.find("\n" + end, a)
        if b < 0: return None
    else: b = len(text)
    part = text[a:b]; rows = list(re.finditer(r"^- [^\n]*: `[^`\n]*\\skill-vault\\[^`\n]*\.md`(?=\r?$|\r?\n)", part, re.M))
    if not rows or any(y.start() - x.end() > 2 for x, y in zip(rows, rows[1:])): return None
    at = a + rows[-1].end(); eol = "\r\n" if text[at:at + 2] == "\r\n" else "\n"
    return text[:at] + eol + line + text[at:]

def topics_text(topics):
    return "{\n" + ",\n".join(f'  {json.dumps(n)}: {{ "label": {json.dumps(t["label"], ensure_ascii=False)}, "index": {json.dumps(t["index"])} }}' for n, t in topics.items()) + "\n}\n"

def merge(base, new, now):
    """Put the difference between base and new onto now, a file that was edited elsewhere. None when a place isn't found exactly once."""
    import difflib
    if now == base: return new
    if None in (base, new, now): return None
    a, b, c = (x.split(b"\n") for x in (base, new, now))
    for group in reversed(list(difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(3))):
        i1, i2, j1, j2 = group[0][1], group[-1][2], group[0][3], group[-1][4]
        old, size = a[i1:i2], i2 - i1
        at = [k for k in range(len(c) - size + 1) if c[k:k + size] == old]
        if len(at) != 1: return None
        c[at[0]:at[0] + size] = b[j1:j2]
    return b"\n".join(c)
