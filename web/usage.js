// Which skills are used, when and by whom. Counted from the chats on this PC; only skill, day and agent are kept.
import { $, api, app, change, dot, el, keep, label, many, placeOf, places, problem, redraw, tint, toast, views } from "./kit.js";
import { open } from "./board.js";
import { day, extra, lastUse, load, nice, rows, sums, tell } from "./data.js";

const F = { back: 30, agent: "" }, picked = new Set(), AGENTS = ["Claude Code", "Antigravity", "OpenCode"], WHAT = { called: "called by name", opened: "file opened" };
const agent = a => `var(--a${AGENTS.indexOf(a)})`;
const table = (heads, list) => el("details.data", {}, el("summary", {}, "Show as a table"), el("table", {}, el("thead", {}, el("tr", {}, heads.map((h, i) => el("th" + (i ? ".r" : ""), { scope: "col" }, h)))), el("tbody", {}, list.map(r => el("tr", {}, r.map((c, i) => el("td" + (i ? ".r" : ""), {}, c)))))));
const card = (title, note, ...kids) => el("section.chart", {}, el("h2", {}, title), note && el("p.soft", {}, note), ...kids);
const width = (e, share) => { e.style.setProperty("--w", Math.max(0, share).toFixed(4)); return e; };

/** One bar for each day, or for each week when there are many. */
function time(list) {
  const first = F.back ? day(F.back - 1) : list.reduce((a, r) => r[1] < a ? r[1] : a, day()), days = Math.round((new Date(day() + "T12:00") - new Date(first + "T12:00")) / 864e5) + 1, size = days > 45 ? 7 : 1, n = Math.ceil(days / size), slots = Array.from({ length: n }, (_, i) => ({ from: day(days - 1 - i * size), to: day(Math.max(0, days - i * size - size)), by: AGENTS.map(() => 0) }));
  for (const r of list) { const s = slots.findLast(s => s.from <= r[1]); if (s) s.by[AGENTS.indexOf(r[2])] += r[4]; }
  const top = Math.max(1, ...slots.map(s => s.by.reduce((a, b) => a + b))), nice10 = [1, 2, 5].flatMap(k => [k, k * 10, k * 100, k * 1000]).sort((a, b) => a - b).find(t => top / t <= 4) || 1, max = Math.ceil(top / nice10) * nice10, name = s => size === 1 ? nice(s.from) : `${nice(s.from)} to ${nice(s.to)}`;
  const plot = el(".columns", { role: "list", "aria-label": "Use over time" }); plot.style.gridTemplateColumns = `repeat(${n},minmax(0,1fr))`;
  for (const s of slots) { const sum = s.by.reduce((a, b) => a + b), c = el(".slot", { role: "listitem", tabIndex: 0, "aria-label": `${name(s)}: ${many(sum, "use")}` }), pile = el(".pile"); pile.style.height = `${sum / max * 100}%`; s.by.forEach((v, i) => { if (!v) return; const b = el("i"); b.style.flexGrow = v; b.style.background = agent(AGENTS[i]); pile.prepend(b); }); c.append(pile); plot.append(tell(c, () => [[String(sum), name(s)], ...s.by.flatMap((v, i) => v ? [[String(v), AGENTS[i], agent(AGENTS[i])]] : [])])); }
  const grid = el(".gridlines", { "aria-hidden": "true" }, Array.from({ length: max / nice10 + 1 }, (_, i) => { const l = el("span", {}, i * nice10); l.style.bottom = `${i * nice10 / max * 100}%`; return l; })), every = Math.ceil(n / 7), ticks = el(".ticks", { "aria-hidden": "true" }, slots.map((s, i) => i % every ? null : (() => { const t = el("span", {}, nice(s.from)); t.style.left = `${(i + .5) / n * 100}%`; return t; })()));
  return card("Use over time", size === 7 ? "One bar is one week." : "One bar is one day.", !F.agent && el(".legend", {}, AGENTS.map(a => { const k = el("i"); k.style.background = agent(a); return el("span", {}, k, a); })), el(".plot", {}, grid, plot, ticks), table([size === 7 ? "Week" : "Day", ...AGENTS], slots.filter(s => s.by.some(Boolean)).map(s => [name(s), ...s.by])));
}
function most(list, all) {
  const top = [...all].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])), max = top[0]?.[1] || 1, parts = n => { const m = new Map(); for (const r of list) if (r[0] === n) m.set(`${r[2]}, ${WHAT[r[3]]}`, (m.get(`${r[2]}, ${WHAT[r[3]]}`) || 0) + r[4]); return [...m].sort((a, b) => b[1] - a[1]).map(([k, v]) => [String(v), k]); };
  const bar = ([n, v]) => { const s = app.by.get(n), b = el("button.hbar", { disabled: !s, onclick: () => open(n), "aria-label": `${n}: ${many(v, "chat")}` }, s ? dot(s.place) : dot("archive"), el("span.n", {}, n), el("span.track", {}, width(el("i"), v / max), el("span.num", {}, v))); return tell(b, () => parts(n)); };
  return card("Most used", "The number is in how many chats it was used.", el("div", {}, top.slice(0, 15).map(bar)), top.length > 15 && table(["Skill", "Chats"], top));
}
function byPlace(all) {
  const sum = places().filter(p => p.id !== "archive" && !p.pending).map(p => { const g = app.board.skills.filter(s => s.place === p.id); return { p, of: g.length, used: g.filter(s => all.has(s.name)).length, n: g.reduce((a, s) => a + (all.get(s.name) || 0), 0) }; }), max = Math.max(1, ...sum.map(x => x.n));
  return card("By place", "How many times the skills of each place were used.", el("div", {}, sum.map(x => tell(el(".hbar", { tabIndex: 0 }, dot(x.p.id), el("span.n", {}, x.p.label), el("span.track", {}, tint(width(el("i.p"), x.n / max), x.p.id), el("span.num", {}, x.n, el("span.soft", {}, `  ${x.used} of ${x.of} skills`)))), () => [[String(x.n), "times used"], [`${x.used} of ${x.of}`, "skills were used"]]))));
}
function unused() {
  const span = `${F.back ? ` in ${F.back} days` : ""}${F.agent ? ` by ${F.agent}` : ""}`;
  const all = sums(rows(F.back, F.agent)), list = app.board.skills.filter(s => !all.has(s.name)); for (const n of picked) if (!list.some(s => s.name === n)) picked.delete(n);
  const free = list.filter(s => !s.locked && !change(s.name)), count = el("span", {}), go = el("button.btn.main", { onclick: () => { const names = [...picked]; app.changes = [...app.changes.filter(c => !picked.has(c.skill)), ...names.map(skill => ({ kind: "archive", skill }))]; picked.clear(); keep(); redraw(); toast(`${many(names.length, "archive")} added to your changes`, ["Nothing changed on disk yet. Press Review changes to look at them."], { sure: true }); requestAnimationFrame(() => $("#review")?.focus()); } }), sync = () => { go.textContent = picked.size ? `Add ${many(picked.size, "archive")} to the changes` : "Add to the changes"; go.disabled = !picked.size; };
  const far = extra.usage ? sums(rows(0)) : new Map(), seen = s => far.has(s.name) ? el("span.soft", {}, lastUse(s.name).split(",").slice(0, 2).join(",")) : ""; const row = s => el("li", {}, s.locked || change(s.name) ? el("span.at", {}, el("button.link", { onclick: () => open(s.name) }, s.name), el("span.soft", {}, s.locked ? "locked" : placeOf(s) === "archive" ? "will be archived" : `will go to ${label(placeOf(s))}`)) : el("span.at", {}, el("input", { type: "checkbox", id: "u-" + s.name, checked: picked.has(s.name), onchange: e => { e.target.checked ? picked.add(s.name) : picked.delete(s.name); sync(); } }), el("label", { htmlFor: "u-" + s.name }, s.name), seen(s), el("button.bare", { "aria-label": `Read ${s.name}`, onclick: () => open(s.name) }, "Read"))); sync();
  return card(`No use recorded${span}: ${list.length}`, `${F.agent || "No agent"} ${F.agent ? "didn't open" : "opened"} these${F.back ? ` in the last ${F.back} days` : ""}, in the chats that could be counted.${span ? " A date means it was used at another time or by another agent." : ""} Some skills are only for rare work.`, free.length ? el(".section", {}, el("button.btn", { onclick: () => { free.every(s => picked.has(s.name)) ? picked.clear() : free.forEach(s => picked.add(s.name)); redraw(); } }, free.every(s => picked.has(s.name)) ? "Clear the selection" : "Select all of them"), go) : "",
    ...places().map(p => { const g = list.filter(s => s.place === p.id); return g.length ? el("details", { open: g.length < 40 }, el("summary", {}, dot(p.id), `${p.label}, ${g.length}`), el("ul.unused", {}, g.map(row))) : ""; }));
}

views.usage = {
  label: "Usage", icon: "usage",
  draw(root) {
    root.className = "usage"; $("#title").textContent = "Usage"; const u = load("usage"), running = app.jobs.usage?.running; if (!u) { root.append(el("p.empty", {}, "Reading the counts...")); return; }
    $("#tools").append(el("button.btn", { disabled: running, onclick: async () => { app.jobs.usage = { running: true }; redraw(); try { await api("count", {}); } catch (e) { toast("The count didn't start", [e.message], { bad: true }); } } }, running ? "Counting..." : "Count now"));
    if (app.jobs.usage?.error) root.append(problem("The chats could not be counted this time. The numbers below are from the last count."));
    const group = (name, list, k) => el(".choices", { role: "group", "aria-label": name }, list.map(([v, t]) => el("button.btn", { "aria-pressed": String(F[k] === v), onclick: () => { F[k] = v; redraw(); } }, t)));
    root.append(el(".filters", {}, group("Period", [[7, "7 days"], [30, "30 days"], [90, "90 days"], [0, "Everything"]], "back"), group("Agent", [["", "All agents"], ...AGENTS.map(a => [a, a])], "agent")));
    const list = rows(F.back, F.agent), all = sums(list), sum = list.reduce((a, r) => a + r[4], 0), here = app.board.skills.filter(s => all.has(s.name)).length;
    root.append(el("p.lead", {}, !u.counted ? "The first count is running. It can take a minute." : sum ? `${here} of your ${app.board.skills.length} skills were used, ${many(sum, "time")} in all.` : "No use was recorded with these filters."));
    root.append(el("p.soft", {}, AGENTS.filter(a => !F.agent || a === F.agent).map(a => { const x = u.agents[a]; return !x ? `${a}: not counted yet.` : x.state !== "ok" ? `${a}: not available. ${x.state}` : `${a}: counted since ${nice(x.since, true)}${x.failed ? `, ${many(x.failed, "chat file")} couldn't be read` : ""}.`; }).join(" ") + " Older chats were already gone. A chat counts once a day for each skill, and chats that edit or review a skill don't count."));
    if (sum) root.append(el(".pair", {}, time(list), byPlace(all)), most(list, all)); if (u.counted) root.append(unused());
  },
};
