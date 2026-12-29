// Small helpers every screen uses. Text always goes in as text, never as HTML.
export const $ = (s, r = document) => r.querySelector(s);
export function el(tag, props, ...kids) {
  const [name, ...cls] = tag.split("."), e = document.createElement(name || "div"); if (cls.length) e.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) if (v != null) k in e && k !== "list" ? e[k] = v : e.setAttribute(k, v);
  if (name === "button" && !props?.type) e.type = "button";
  e.append(...kids.flat(2).filter(k => k != null && k !== false)); return e;
}
const PATHS = {
  board: "M2.5 3h11v10h-11ZM6 3v10M6 6.5h7.5M6 9.8h7.5", updates: "M8 13V3M4 7l4-4 4 4", health: "M2 8.5h3l1.8-4.5 2.6 8L11 8.5h3", undo: "M6 4 2.5 7.5 6 11M3 7.5h6.5a4 4 0 0 1 0 8H8", settings: "M2 5h6M12 5h2M2 11h2M8 11h6M10 3v4M6 9v4",
  lock: "M4 7.5h8V13H4ZM5.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5", more: "M3.5 8h.01M8 8h.01M12.5 8h.01", close: "M4 4l8 8M12 4l-8 8", archive: "M2 3h12v3H2ZM3 6v7h10V6M6.5 9h3", search: "M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10ZM11 11l3 3", plus: "M8 3v10M3 8h10", check: "M3 8.5l3.2 3.2L13 5",
  update: "M8 13V3M4 7l4-4 4 4", old: "M8 4v4l3 2M14 8A6 6 0 1 1 2 8a6 6 0 0 1 12 0Z", model: "M8 5.5v3.5M8 11.4v.1M8 2 1.8 13.5h12.4Z", nolink: "M6 10l4-4M7 4.5 8.5 3a3 3 0 0 1 4.2 4.2L11.5 8.5M9 11.5 7.5 13a3 3 0 0 1-4.2-4.2L4.5 7.5", failed: "M6 6.2C6 3.6 10 3.7 10 6c0 1.7-2 1.6-2 3.3M8 11.9v.1", paths: "M3 13V9.5h4V6h4V2.5h2",
  pack: "M8 2l5.5 3v6L8 14l-5.5-3V5ZM2.5 5 8 8l5.5-3M8 8v6", graph: "M8 8 3.5 4M8 8l5-3M8 8l-3 5M8 8h.01M3.5 4h.01M13 5h.01M5 13h.01", usage: "M3 13V8M8 13V3M13 13V6", treemap: "M2.5 2.5h11v11h-11ZM8.5 2.5v11M8.5 7.5h5M2.5 9h6", galaxy: "M8 8h.01M8 5.5c3-1 6 .3 6 2.5s-4 4.500-7.500 3.800S2 9 3 7.200 6 4.500 9.500 2.500", edit: "M3 13l.7-3L11 2.700l2.300 2.300L6 12.300Z", back: "M10 3 5 8l5 5",
  list: "M3 4.5h10M3 8h10M3 11.5h10", cards: "M2.5 3h4.5v4.5h-4.5ZM9 3h4.5v4.5h-4.5ZM2.5 9h4.5v4.5h-4.5ZM9 9h4.5v4.5h-4.5Z", columns: "M2.5 3h3v10h-3ZM6.5 3h3v10h-3ZM10.5 3h3v10h-3Z", map: "M2.5 3h5v6h-5ZM9 3h4.5v4h-4.5ZM9 8.5h4.5v4.5h-4.5ZM2.5 10.5h5v2.5h-5Z",
  preset: "M8 2.5 13.5 5.5 8 8.5 2.5 5.5ZM2.5 8.5 8 11.5l5.5-3M2.5 11.5 8 14.5l5.5-3", trash: "M3.5 4.5h9M6 4.5V3h4v1.5M5 4.5v8.5h6V4.5",
};
export function icon(name, label) {
  const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
  s.setAttribute("viewBox", "0 0 16 16"); s.classList.add("icon"); p.setAttribute("d", PATHS[name]); s.append(p);
  if (label) { s.setAttribute("role", "img"); s.setAttribute("aria-label", label); const t = document.createElementNS(ns, "title"); t.textContent = label; s.prepend(t); } else s.setAttribute("aria-hidden", "true");
  return s;
}
export const say = t => { $("#live").textContent = ""; requestAnimationFrame(() => $("#live").textContent = t); };
export const many = (n, one, more = one + "s") => `${n.toLocaleString("en")} ${n === 1 ? one : more}`;

// ---- talking to the app
let token = sessionStorage.token;
if (location.hash.length > 20) { token = sessionStorage.token = location.hash.slice(1); history.replaceState(null, "", "/"); }
export async function api(path, body) {
  let r, out;
  try {
    r = await fetch("/api/" + path, { method: body ? "POST" : "GET", headers: { "X-Token": token || "", ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) }); out = await r.json();
  } catch { throw Object.assign(new Error("The app isn't answering. Close this window and open Abside again. Nothing you applied is lost."), { kind: "gone" }); }
  if (!r.ok) throw Object.assign(new Error(r.status === 403 ? "This window is from an earlier start of the app. Close it and open Abside again." : out.error), { kind: r.status === 403 ? "gone" : out.kind });
  return out;
}

// ---- what the screens share
const saved = JSON.parse(sessionStorage.state || "{}");
export const app = { board: null, by: new Map(), view: saved.view || "board", here: saved.here || "daily", preset: saved.preset || null, filter: "all", selected: new Set(), lastSelected: null, presetWrites: 0, query: "", open: null, changes: saved.changes || [], answers: saved.answers || {}, news: saved.news || 0, jobs: {}, dragging: null };
export const views = {};   // {id: {label, icon, draw(root), side?, places?}}
export function keep() { const { view, here, preset, changes, answers, news } = app; sessionStorage.state = JSON.stringify({ view, here, preset, changes, answers, news }); }
export const redraw = () => dispatchEvent(new Event("redraw"));

export const presets = () => app.board?.presets || [];
export const presetBy = id => presets().find(p => p.id === id);
export const presetsOf = name => presets().filter(p => p.skills.includes(name));

export const topics = () => app.changes.filter(c => c.kind === "topic");
export const places = () => { const p = app.board.places; return [...p.slice(0, -1), ...topics().map(t => ({ id: t.name, label: t.label, pending: true })), p.at(-1)]; };
export const label = id => places().find(p => p.id === id)?.label || id;
export const change = name => app.changes.find(c => c.skill === name && c.kind !== "topic");
export const goal = c => c.kind === "archive" ? "archive" : c.to;
export const placeOf = s => { const c = change(s.name); return c ? goal(c) : s.place; };
export const matches = s => !app.query || (s.name + " " + s.description).toLowerCase().includes(app.query);
/** How well a name fits the search: the name itself, its start, inside it, or only in the description. */
export const rank = name => { const n = name.toLowerCase(), q = app.query; return n === q ? 0 : n.startsWith(q) ? 1 : n.includes(q) ? 2 : 3; };
/** Every skill, and the old copies that are waiting to be restored. */
export const skills = () => [...app.board.skills, ...app.changes.filter(c => c.kind === "restore").map(c => ({ name: c.skill, place: "archive", description: `Old copy from ${c.date}.`, locked: null, pack: false, inner: [], copy: c.copy }))];
export function tint(e, place) { const k = places().findIndex(p => p.id === place); e.style.setProperty("--p", place === "archive" || k < 0 || k > 7 ? "var(--cx)" : `var(--c${k})`); return e; }
export const dot = place => tint(el("span.dot", { "aria-hidden": "true" }), place);

// ---- dialogs
/** Opens a dialog. fill(d) puts things in d.body and d.foot, and can run again. */
export function sheet(title, fill, { wide, stay } = {}) {
  const d = el("dialog", { "aria-label": title }), x = el("button.bare", { "aria-label": "Close", onclick: () => d.close() }, icon("close"));
  d.head = el("h2", {}, title); d.body = el(".body"); d.foot = el(".foot"); d.classList.toggle("wide", !!wide); d.classList.toggle("still", !!stay);
  d.append(el(".head", {}, d.head, !stay && x), d.body, d.foot); d.busy = false; d.stay = stay; if (stay) d.setAttribute("closedby", "none");   // Edge closes a dialog after a second Escape, whatever oncancel says
  d.oncancel = e => { e.preventDefault(); if (!d.busy && !d.stay) d.close(); }; const shut = d.close.bind(d); let over = false; d.close = () => { shut(); d.onclose(); };   // at once: the close event comes later, and a key pressed until then would be lost
  d.onclose = () => { if (over) return; over = true; d.remove(); d.done?.(); };
  document.body.append(d); fill(d); d.showModal(); d.querySelector("[data-first]")?.focus(); return d;
}
/** While something runs: no closing, no second click. */
export async function busy(d, text, work) {
  const buttons = [...d.querySelectorAll("button:enabled")]; d.busy = true; d.setAttribute("closedby", "none"); buttons.forEach(b => b.disabled = true);
  const note = el("p.say", { role: "status" }, text); $(".say", d.foot)?.remove(); d.foot.prepend(note);
  try { return await work(); } finally { d.busy = false; if (!d.stay) d.removeAttribute("closedby"); buttons.forEach(b => b.disabled = false); note.remove(); }
}
export const problem = text => el(".note.warn", { role: "alert" }, el("p", {}, text));
export function toast(title, lines = [], { acts = [], bad, sure, news } = {}) {
  const kind = news ? "news" : bad ? "bad" : "result", old = $(`#toasts [data-kind=${kind}]`);
  if (old && news && old.dataset.title === title) { const had = old.lines; old.remove(); lines = [...had, ...lines].slice(-30); } else if (old && !bad) old.remove();   // one message of each kind, so they don't pile up over the list
  const t = el(".toast", { role: bad ? "alert" : "status" }); t.classList.toggle("bad", !!bad); t.dataset.kind = kind; t.dataset.title = title; t.lines = lines;
  t.append(el("strong", {}, title), el("button.bare", { "aria-label": "Close this message", onclick: () => t.remove() }, icon("close")));
  lines = [...new Set(lines)]; if (lines.length) t.append(lines.length > 1 ? el("ul", {}, lines.map(l => el("li", {}, l))) : el("p", {}, lines[0]));
  if (acts.length) t.append(el(".acts", {}, acts.map(([text, fn]) => el("button.btn", { onclick: () => { t.remove(); fn(); } }, text))));
  $("#toasts").append(t);
  if (sure || app.view === "text" && !bad) setTimeout(() => t.matches(":hover,:focus-within") || t.remove(), 9000); return t;
}
