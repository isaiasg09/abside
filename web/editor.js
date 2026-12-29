// The text editor's screen: files and outline on the left, the page, and what belongs to it on the right. Nothing is saved without Save.
import { $, api, app, dot, el, icon, keep, label, many, placeOf, problem, redraw, say, sheet, tint, toast, views } from "./kit.js";
import { headings, jump, lock, page, properties, replace } from "./live.js";

let doc = null, links = null, linksAt = null;   // doc: {target, file, view, frame, base, saved, readonly, locked, first, dirty, ...}
const KINDS = { start: "Before your first change", saved: "Saved here", outside: "Changed outside the app", back: "Went back" };
const nameOf = t => t.skill || (t.topic ? `${label(t.topic)} index` : t.name), sameText = (a, b) => JSON.stringify([a.skill, a.topic, a.copy]) === JSON.stringify([b.skill, b.topic, b.copy]);
const by = () => app.names ||= new Map(app.board.skills.filter(s => s.name !== doc?.target.skill).map(s => [s.name.toLowerCase(), s.name])), words = () => doc.view.state.doc.toString(), ask = (path, more) => api(path, { target: only(doc.target), file: doc.file, ...more });
const only = t => t.skill ? { skill: t.skill } : t.topic ? { topic: t.topic } : { copy: t.copy };
const remember = () => { if (doc) sessionStorage.text = JSON.stringify({ target: doc.target, file: doc.file, base: doc.base, mine: doc.dirty ? words() : null }); else sessionStorage.removeItem("text"); };
export const unsaved = () => doc?.dirty ? { name: nameOf(doc.target), skill: doc.target.skill, topic: doc.target.topic } : null;
addEventListener("beforeunload", e => { if (doc?.dirty) { remember(); e.preventDefault(); } });

/** The file of this skill that a link like ../x.md leads to. */
function inside(url) { if (/^[a-z][a-z\d+.-]*:|^[#/\\]/i.test(url)) return null; let p; try { p = decodeURIComponent(new URL(url, `http://x/${doc.file}`).pathname.slice(1)); } catch { return null; } return doc.files.includes(p) && p !== doc.file ? p : null; }
/** Asks something and gives back the id of the button, or null when he closes it. */
const question = (title, body, buttons) => new Promise(done => { let out = null; const safe = (buttons.find(([id]) => id === "stay" || id === "no") || buttons[0])[0];   // a second Enter never throws anything away
  sheet(title, d => { d.body.append(...body); d.foot.append(...buttons.map(([id, text], i) => el("button.btn" + (i === buttons.length - 1 ? ".main" : ""), { "data-first": id === safe ? "" : null, onclick: () => { out = id; d.close(); } }, text))); d.done = () => done(out); }); });
/** True when nothing is waiting anymore: saved, or thrown away on purpose. */
export async function settle(why) {
  if (!doc?.dirty) return true;
  if (doc.readonly) { const a = await question(`Close the text of ${nameOf(doc.target)}?`, [el("p", {}, "Your changes can't be saved to this file now. If you close it, they are lost. To keep them, copy the text first.")], [["throw", "Throw my changes away"], ["stay", "Keep it open"]]); if (a !== "throw") return false; doc.dirty = false; remember(); return true; }
  const a = await question(`Save your changes to ${nameOf(doc.target)}?`, [el("p", {}, why || "You changed this text and didn't save it yet.")], [["throw", "Throw my changes away"], ["stay", "Keep editing"], ["save", "Save"]]);
  if (a === "save") return await save(); if (a !== "throw") return false; replace(doc.view, doc.saved); doc.dirty = false; remember(); state(); return true;
}

export async function openText(target, file, back) {
  if (doc && sameText(doc.target, target) && (!file || file === doc.file)) return show();
  if (!await settle()) return; const go = ++openText.turn; let files, d;
  try { files = target.topic ? ["The index"] : (await api("text-files", { target: only(target) })).files; if (!files.length) throw new Error("This skill has no text files the app can open."); if (back?.mine != null && !files.includes(back.file)) throw new Error("This file isn't in the skill anymore.");   // never put his words in another file
     file = files.includes(file) ? file : files[0]; d = await api("text-open", { target: only(target), file }); }
  catch (e) { if (go === openText.turn) { if (back?.mine != null) return rescue(target, file || back.file, back, e.message); if (back) { close(); redraw(); } toast("This text can't be opened", [e.message], { bad: true }); } return; }
  if (go !== openText.turn) return; build(target, file, files, d, back); if (app.view !== "text") doc.from = app.view; remember(); show(); history(); mentions();
}
/** The file can't be read anymore, but the text he typed is still here. */
function rescue(target, file, back, why) { build(target, file, [file], { text: back.mine, hash: back.base, readonly: why, locked: null, first: false, path: "" }, back); doc.versions = []; doc.rescued = true; doc.gone = `${why} Your text is still here: copy what you need.`; remember(); show(); sides(); }
openText.turn = 0;
function show() { app.view = "text"; app.open = null; app.query = $("#search").value = ""; keep(); redraw(); requestAnimationFrame(() => doc?.view.focus()); }
function close() { doc?.view.destroy(); doc = null; remember(); if (app.view === "text") app.view = "board"; keep(); }

function build(target, file, files, d, back) {
  const from = doc?.from; doc?.view.destroy(); const host = el(".sheet"), root = host.attachShadow({ mode: "open" }), at = el(".write");
  root.append(el("link", { rel: "stylesheet", href: "/style.css" }), el("link", { rel: "stylesheet", href: "/editor.css" }), at);
  app.names = null; doc = { target, file, files, from, base: back?.mine != null ? back.base : d.hash, saved: d.text, readonly: d.readonly, locked: d.locked, first: d.first, path: d.path, dirty: false, warned: new Set(), versions: null, version: app.board.version };
  doc.view = page({ root, parent: at, text: d.text, locked: d.readonly || d.locked, by, file: inside, save, change: changed, open: u => u.skill ? openText({ skill: u.skill }) : u.file ? openText(doc.target, u.file) : window.open(u.url, "_blank", "noopener,noreferrer") });
  doc.left = el("nav.left", { "aria-label": "Files and parts" }); doc.right = el(".right", { role: "complementary", "aria-label": "About this text" }); doc.bar = el("div"); doc.middle = el(".middle", {}, doc.bar, host); doc.frame = el(".text", {}, doc.left, doc.middle, doc.right);
  doc.frame.stop = () => { if (doc) doc.y = doc.view.scrollDOM.scrollTop; };
  if (back?.mine != null) { replace(doc.view, back.mine); doc.dirty = true; } sides();
}

// ---- what is around the page
let timer; function changed() { if (!doc.view) return; clearTimeout(timer); timer = setTimeout(() => { sides(); remember(); }, 250); const d = words() !== doc.saved; if (d !== doc.dirty) { doc.dirty = d; state(); } }
function state() {
  if (app.view !== "text" || !doc) return; const t = $("#tools"), s = doc.readonly ? "Read only" : doc.locked ? "Locked" : doc.saving ? "Saving..." : doc.dirty ? "Not saved yet" : "Saved";
  if (!t.querySelector(".status")) t.replaceChildren(el("button.btn", { onclick: leave }, icon("back"), "Back"), el("button.btn.main", { id: "save", title: "Ctrl+S", onclick: save }, "Save"), el("span.status.soft", { role: "status" }));
  const b = $("#save"); b.hidden = !!(doc.readonly || doc.locked); b.disabled = !doc.dirty || doc.saving; const e = t.querySelector(".status"); if (e.textContent !== s) e.textContent = s; e.classList.toggle("care", doc.dirty);
}
async function leave() { if (!await settle()) return; const back = doc.from && doc.from !== "text" ? doc.from : "board", name = doc.target.skill; close(); app.view = back; if (name && app.by.has(name) && back === "board") { app.open = name; if (views.board.places()) app.here = placeOf(app.by.get(name)); } keep(); redraw(); }
const fold = (title, ...kids) => el("section", {}, el("h2", {}, title), ...kids);
function sides() {
  if (!doc) return; const now = doc.view.state, y = [doc.left.scrollTop, doc.right.scrollTop], focus = [doc.left, doc.right].map(p => [...p.querySelectorAll("button")].indexOf(document.activeElement)), heads = headings(now), props = properties(words()), skill = doc.target.skill;
  doc.left.replaceChildren(doc.files.length > 1 ? fold("Files", el("ul", {}, doc.files.map(f => el("li", {}, el("button", { "aria-current": f === doc.file ? "page" : null, title: f, onclick: () => openText(doc.target, f) }, f))))) : "",
    fold("On this page", heads.length ? el("ul.outline", {}, heads.map(h => { const b = el("button", { onclick: () => jump(doc.view, h.from) }, h.text); b.dataset.level = Math.min(4, h.level); return el("li", {}, b); })) : el("p.soft", {}, "No headings yet.")));
  const out = skill && links?.[skill] || [], into = skill && links ? Object.keys(links).filter(n => links[n].includes(skill)) : [], go = n => el("li", {}, el("button.at", { onclick: () => openText({ skill: n }) }, dot(app.by.get(n)?.place), n));
  doc.right.replaceChildren(props ? fold("Properties", el("dl", {}, props.flatMap(p => [el("dt", {}, p.key), el("dd", {}, p.value || "Empty")])), !(doc.readonly || doc.locked) && el("button.link", { onclick: () => { doc.view.dispatch({ selection: { anchor: 4 }, scrollIntoView: true }); doc.view.focus(); } }, "Edit them")) : "",
    skill ? fold("Around it", links ? out.length + into.length ? around(skill, out, into) : el("p.soft", {}, "No other skill names this one, and it names none.") : el("p.soft", {}, "Looking for names..."), out.length ? [el("h3", {}, "It mentions"), el("ul", {}, out.map(go))] : "", into.length ? [el("h3", {}, "Mentioned by"), el("ul", {}, into.map(go))] : "") : "",
    doc.target.copy ? "" : fold("Earlier versions", !doc.versions ? el("p.soft", {}, "Reading...") : doc.versions.length ? el("ul.versions", {}, doc.versions.map((v, i) => el("li", {}, el("button", { onclick: () => old(v, i) }, el("span", {}, KINDS[v.kind] || "Saved"), el("span.soft.num", {}, v.time.slice(0, 16)), v.kind !== "start" && el("span.soft.num", {}, `${v.more} added, ${v.less} gone`))))) : el("p.soft", {}, "None yet. The first save keeps the text as it is now."), el("p.soft.where", {}, doc.path)));
  doc.left.scrollTop = y[0]; doc.right.scrollTop = y[1]; focus.forEach((n, i) => n >= 0 && [doc.left, doc.right][i].querySelectorAll("button")[n]?.focus({ preventScroll: true }));
  const why = doc.readonly || doc.locked; doc.bar.replaceChildren(why && !(doc.readonly && doc.gone) ? el(".note", {}, el("p", {}, el("strong", {}, doc.readonly ? "Only to read. " : "Locked. "), why), doc.locked && !doc.readonly && el("button.btn", { onclick: unlock }, "Unlock the text")) : "", doc.gone ? el(".note.warn", { role: "alert" }, el("p", {}, doc.gone)) : "");
}
/** The neighbours as a small picture. The lists under it say the same, so a screen reader skips it. */
function around(skill, out, into) {
  const all = [...new Set([...out, ...into])].slice(0, 16), ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), add = (tag, o, cls) => { const e = document.createElementNS(ns, tag); for (const k in o) e.setAttribute(k, o[k]); if (cls) e.setAttribute("class", cls); s.append(e); return e; };
  s.setAttribute("viewBox", "-22 0 264 170"); s.setAttribute("class", "around"); s.setAttribute("aria-hidden", "true"); const pos = all.map((n, i) => { const a = i / all.length * 2 * Math.PI - Math.PI / 2, far = all.length > 9 && i % 2 ? .68 : 1; return [n, 110 + Math.cos(a) * 86 * far, 85 + Math.sin(a) * 62 * far]; });
  for (const [, x, y] of pos) add("line", { x1: 110, y1: 85, x2: x, y2: y });
  for (const [n, x, y] of pos) { const c = tint(add("circle", { cx: x, cy: y, r: 6 }), app.by.get(n)?.place), t = document.createElementNS(ns, "title"); t.textContent = n; c.append(t); c.onclick = () => openText({ skill: n }); if (all.length < 8) add("text", { x, y: y + 17, "text-anchor": "middle" }).textContent = n.length > 16 ? n.slice(0, 15) + "…" : n; }
  tint(add("circle", { cx: 110, cy: 85, r: 9 }, "me"), app.by.get(skill)?.place); return s;
}
function mentions() { if (linksAt === app.board.version) return; const v = linksAt = app.board.version; api("mentions").then(r => { links = r.names; if (doc && v === linksAt) sides(); }, () => linksAt = null); }
function history() { if (doc.target.copy) return; const d = doc; ask("text-versions").then(r => { d.versions = r.versions; if (doc === d) sides(); }, () => { d.versions = []; if (doc === d) sides(); }); }

// ---- saving
let saveSeq = 0;
async function save() {
  const d = doc; if (!d || d.saving || d.readonly || d.locked) return false; if (!d.dirty) { say("Nothing to save."); return true; }
  const run = ++saveSeq; d.saving = run; state(); let ok = false;
  try {
    const text = words(), { warnings } = await ask("text-check", { text }), fresh = warnings.filter(w => !d.warned.has(w)), first = d.first;
    if (fresh.length || first) {
      const a = await new Promise(done => { let out = null; sheet(fresh.length ? "Save it like this?" : `Your first change to ${d.target.skill}`, dlg => {
        dlg.body.append(...[...fresh.map(problem), first && el("p", {}, "From now on, updates of this skill are marked Look first. The app sees that you changed the text, and an update could replace your words. Every older text is kept, and you can go back to any of them.")].filter(Boolean));
        dlg.foot.append(...[["no", "Keep editing"], ["yes", fresh.length ? "Save anyway" : "Save"]].map(([id, t], i) => el("button.btn" + (i ? ".main" : ""), { "data-first": id === "no" ? "" : null, onclick: () => { out = id; dlg.close(); } }, t)));
        dlg.done = () => { if (out !== "yes" && d.saving === run) { d.saving = 0; state(); } done(out); };
      }); });
      if (a !== "yes" || doc !== d) return false; fresh.forEach(w => d.warned.add(w));
    }
    const mine = words(), r = await ask("text-save", { text: mine, base: d.base }); if (r.conflict) return ok = await conflict(r, mine, d, run);
    done(r, mine); toast(`${nameOf(d.target)} was saved`, [], { sure: true }); return ok = true;
  } catch (e) { toast("Not saved", [e.message], { bad: true }); return false; }
  finally { if (d.saving === run) d.saving = 0; if (doc === d) { state(); if (ok) history(); } }
}
function done(r, text) { doc.base = r.hash; doc.saved = text; doc.first = false; doc.gone = null; doc.dirty = words() !== text; remember(); state(); dispatchEvent(new Event("reload")); }
/** Two texts next to each other, only around the places where they differ. */
export function beside(diff, left, right) {
  const box = el(".beside", {}, el("strong", {}, left), el("strong", {}, right)); let a = [], b = []; const flush = () => { while (a.length || b.length) { const x = a.shift(), y = b.shift(); box.append(el("div" + (x == null ? ".empty" : ".m"), {}, x ?? ""), el("div" + (y == null ? ".empty" : ".p"), {}, y ?? "")); } };
  for (const l of diff.split("\n").slice(2)) { const t = l.slice(1); if (l[0] === "-") a.push(t); else if (l[0] === "+") b.push(t); else { flush(); if (l[0] === "@") box.append(el(".h", {}, `Line ${/\+(\d+)/.exec(l)?.[1] || ""}`)); else box.append(el("div", {}, t), el("div", {}, t)); } } flush(); return box;
}
async function conflict(r, mine, d, run) {
  const a = await new Promise(ok => { let out = null; sheet("This file changed on disk", dlg => { dlg.body.append(el("p", {}, "Something else changed it while you were editing, so nothing was saved yet. Here are the places where the two texts are different."), beside(r.diff, "On disk now", "Your text")); dlg.foot.append(...[["edit", "Keep editing"], ["disk", "Use the one on disk"], ["mine", "Save mine"]].map(([id, t]) => el("button.btn" + (id === "mine" ? ".main" : ""), { "data-first": id === "edit" ? "" : null, onclick: () => { out = id; dlg.close(); } }, t))); dlg.done = () => { if (out !== "mine" && d && d.saving === run) { d.saving = 0; state(); } ok(out); }; }, { wide: true }); });
  if (a === "disk") { doc.base = r.hash; doc.saved = r.text; replace(doc.view, r.text); doc.dirty = false; doc.gone = null; remember(); state(); sides(); toast("This is the text from the disk now", ["Ctrl+Z brings yours back."], { sure: true }); return false; }   // he stays on the page, or there is no way back
  if (a !== "mine") return false; const again = await ask("text-save", { text: mine, base: r.hash }); if (again.conflict) return conflict(again, mine, d, run);
  done(again, mine); toast(`${nameOf(doc.target)} was saved`, ["The text that was on disk is in Earlier versions."], { sure: true }); return true;
}
async function unlock() {
  const n = doc.target.skill, a = await question(`Unlock the text of ${n}?`, [el("p", {}, doc.locked), el("p", {}, "If you change it, the tools that depend on it may stop working. You can always go back to the text it has now."), el("p", {}, "Only the text opens, and only until you close the app. Moving, archiving and updating stay locked.")], [["no", "Leave it locked"], ["yes", "Unlock the text"]]);
  if (a !== "yes") return; try { await api("text-unlock", { skill: n }); } catch (e) { return toast("Still locked", [e.message], { bad: true }); }
  doc.locked = null; lock(doc.view, !!doc.readonly); state(); sides(); doc.view.focus(); say("The text is open for editing.");
}
async function old(v) {
  if (!doc) return; let r; try { r = await ask("text-version", { id: v.id }); } catch (e) { return toast("This version can't be opened", [e.message], { bad: true }); }
  const now = v.hash === doc.base, a = await new Promise(ok => { let out = null; sheet(`${KINDS[v.kind] || "Saved"}, ${v.time}`, d => {
    d.body.append(...(r.diff ? [el("h3", {}, "What changed in it"), beside(r.diff, "Before", "In this version")] : []), el("details", { open: !r.diff }, el("summary", {}, "The whole text"), el("pre.whole", {}, r.text)));
    d.foot.append(...(now && !doc.dirty ? [el("p.say", {}, "This is the text you have now.")] : []), el("button.btn", { onclick: () => d.close() }, "Close"), ...(doc.readonly || doc.locked || now ? [] : [el("button.btn.main", { onclick: () => { out = "back"; d.close(); } }, "Go back to this text")])); d.done = () => ok(out); }, { wide: true }); });
  if (a !== "back" || !await settle("Going back replaces the text on the page. Save it first if you want to keep it as a version.")) return;
  try { const b = await ask("text-back", { id: v.id, base: doc.base }); if (b.conflict) { await fresh(); return toast("The file changed on disk", ["Nothing was replaced. Look at the text and try again."], { bad: true }); } replace(doc.view, r.text); done(b, r.text); history(); toast(`Back to the text from ${v.time}`, ["The text you had is in Earlier versions too."], { sure: true }); }
  catch (e) { toast("Nothing was changed", [e.message], { bad: true }); }
}

// ---- when something else changes the file, or the skill leaves
async function fresh() {
  const d = doc; if (!d || d.saving) return; let r; try { r = await ask("text-open"); } catch (e) { if (doc !== d || e.kind === "gone") return; if (d.dirty) { d.gone = `${e.message} Your text is still here: copy what you need.`; sides(); } else { close(); redraw(); toast(`${nameOf(d.target)} was closed`, [e.message], { bad: true }); } return; }
  if (doc !== d || d.saving) return; d.path = r.path; if (r.hash === d.base || d.rescued) d.saved = r.text; d.rescued = false; const was = d.gone; d.gone = null; if (!!r.locked !== !!d.locked || r.readonly !== d.readonly) { d.locked = r.locked; d.readonly = r.readonly; lock(d.view, !!(r.locked || r.readonly)); state(); }
  if (r.hash !== d.base) { if (d.dirty) d.gone = "This file changed on disk since you opened it. When you save, you will see both texts and choose."; else { d.base = r.hash; d.saved = r.text; replace(d.view, r.text); d.dirty = false; remember(); state(); history(); toast("The text on the page is new", ["Another program changed this file."], { news: true }); } }
  sides(); if (d.gone && d.gone !== was) say(d.gone);
}
addEventListener("keydown", e => { if (e.ctrlKey && e.key.toLowerCase() === "s" && doc && app.view === "text" && !e.defaultPrevented) { e.preventDefault(); if (!$("dialog[open]")) save(); } });
addEventListener("focus", () => app.view === "text" && doc && fresh());

views.text = {
  icon: "edit", label: "Text", get hidden() { return !doc; }, count: () => doc?.dirty ? 1 : 0, held: () => doc?.frame,
  draw(root) {
    if (!doc) { let last; try { last = JSON.parse(sessionStorage.text || "null"); } catch {} root.append(el("p.empty", {}, last ? "Opening the text..." : "No text is open. Open a skill on the board and press Edit the text.")); if (last && !views.text.busy) { views.text.busy = true; openText(last.target, last.file, last).finally(() => views.text.busy = false); } return; }
    app.names = null; const t = $("#title"); t.replaceChildren(nameOf(doc.target), " ", el("span", {}, doc.target.topic ? "" : doc.file)); state(); if (doc.y != null && !root.dataset.on) requestAnimationFrame(() => { if (doc) doc.view.scrollDOM.scrollTop = doc.y; }); root.dataset.on = "1";
    if (doc.version !== app.board.version) { doc.version = app.board.version; fresh(); mentions(); }
  },
};
