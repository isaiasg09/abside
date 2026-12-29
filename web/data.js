// What the graph, the charts, the treemap and the galaxy share: who names whom, how often each skill is used, and colours for a canvas.
import { $, api, app, el, many, matches, redraw } from "./kit.js";

export const extra = { mentions: null, usage: null, sizes: null };
let count = 0; const asked = {}, FROM = { mentions: ["mentions", r => r.names], usage: ["usage", r => r], sizes: ["sizes", r => r.sizes] };
/** Asks once for each state of the board. Draws again when it arrives. */
export function load(kind) {
  const now = kind === "usage" ? count : app.board.version; if (asked[kind] === now) return extra[kind]; asked[kind] = now;
  api(FROM[kind][0]).then(r => { if (asked[kind] === now) { extra[kind] = FROM[kind][1](r); days = null; redraw(); } }, () => { if (asked[kind] === now) setTimeout(() => delete asked[kind], 5000); }); return extra[kind];
}
export const forgetUsage = () => { count++; delete asked.usage; if (extra.usage) load("usage"); };

export const day = (back = 0) => { const d = new Date(); d.setHours(12); d.setDate(d.getDate() - back); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
export const nice = (d, year) => new Date(d + "T12:00").toLocaleDateString("en", { month: "short", day: "numeric", ...(year && { year: "numeric" }) });
/** Rows of the chosen days and agent: [skill, day, agent, what, chats] */
export const rows = (back, agent) => { const from = back ? day(back - 1) : ""; return (extra.usage?.rows || []).filter(r => r[1] >= from && (!agent || r[2] === agent)); };
export const sums = list => { const m = new Map(); for (const r of list) m.set(r[0], (m.get(r[0]) || 0) + r[4]); return m; };
let days = null;
function dayMap() {
  if (!days) { days = new Map(); for (const r of extra.usage.rows) if (!(days.get(r[0]) > r[1])) days.set(r[0], r[1]); }
  return days;
}
export function lastUse(name) {
  if (!extra.usage.counted) return "Not counted yet";
  const d = dayMap().get(name); if (!d) return "No use recorded"; const n = sums(rows(30)).get(name) || 0; return `${nice(d, true)}, ${n ? many(n, "chat") + " in 30 days" : "not in the last 30 days"}`;
}
export function lastUseShort(name) {
  if (!extra.usage?.counted) return "";
  const d = dayMap().get(name); if (!d) return "Unused"; return d === day(0) ? "Today" : nice(d);
}
export function isUnused(name) { return Boolean(extra.usage?.counted && !dayMap().has(name)); }

/** A colour of the page as a canvas can use it. */
const probe = document.createElement("i"); probe.hidden = true; let paint = {}, theme;
const pen = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
export function ink(name, host = document.body) {
  const now = document.documentElement.dataset.theme + matchMedia("(prefers-color-scheme:dark)").matches; if (now !== theme) { theme = now; paint = {}; }
  const k = name + (host === document.body ? "" : host.className); if (!paint[k]) { host.append(probe); probe.style.color = `var(${name})`; pen.clearRect(0, 0, 1, 1); pen.fillStyle = getComputedStyle(probe).color; pen.fillRect(0, 0, 1, 1); const [r, g, b] = pen.getImageData(0, 0, 1, 1).data; paint[k] = `rgb(${r}, ${g}, ${b})`; probe.remove(); }
  return paint[k];
}
export const calm = () => matchMedia("(prefers-reduced-motion:reduce)").matches;
matchMedia("(prefers-color-scheme:dark)").addEventListener("change", () => redraw());

/** The same number between 0 and 1 for the same name, so the pictures look alike every day. */
export const seed = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(), 16777619); h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13; return (h >>> 0) / 4294967296; };
/** Who names whom among these skills: {near: name -> Set, links: [[a, b]]} */
export function neighbours(all) {
  const names = extra.mentions || {}, near = new Map(all.map(s => [s.name, new Set()])), links = [];
  for (const s of all) for (const t of names[s.name] || []) if (near.has(t) && !near.get(s.name).has(t)) { near.get(s.name).add(t); near.get(t).add(s.name); links.push([s.name, t]); } return { near, links };
}
/** The next one for an arrow key, from now or else the nearest to the point at. */
export function nextTo(list, now, dir, [ax, ay]) {
  let best = null, far = Infinity; for (const n of list) { if (n === now) continue; const dx = n.x - (now ? now.x : ax), dy = n.y - (now ? now.y : ay), along = dx * dir[0] + dy * dir[1], side = Math.abs(dx * dir[1]) + Math.abs(dy * dir[0]); if (now && along < 1) continue; const d = now ? along + side * 2 : Math.hypot(dx, dy); if (d < far) { far = d; best = n; } } return best;
}
/** How many skills there are, or how many the search found. */
export const tally = () => { const all = app.board.skills.length; return app.query ? `${app.board.skills.filter(matches).length} of ${all} found` : all; };
/** A small box with numbers next to a mark, for the mouse and the keyboard. */
export const tell = (e, lines) => { const show = () => { const t = $("#tip"), r = e.getBoundingClientRect(); t.replaceChildren(...lines().map(([v, k, c]) => { const l = el("p.row", {}, el("i"), el("strong", {}, v), " ", k); if (c) l.firstChild.style.background = c; return l; })); t.hidden = false; t.style.left = Math.max(8, Math.min(r.left + r.width / 2 - t.offsetWidth / 2, innerWidth - t.offsetWidth - 8)) + "px"; t.style.top = (r.top - t.offsetHeight - 8 < 8 ? r.bottom + 8 : r.top - t.offsetHeight - 8) + "px"; }, hide = () => $("#tip").hidden = true; e.onmouseenter = e.onfocus = show; e.onmouseleave = e.onblur = hide; return e; };
