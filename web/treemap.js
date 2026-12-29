// The treemap: one block for each place, one tile for each skill, as big as its use or its folder. A click on a place's name zooms in.
import { $, api, app, change, dot, el, goal, label, many, matches, places, redraw, say, tint, views } from "./kit.js";
import { menu, open } from "./board.js";
import { calm, extra, load, nextTo, rows, sums, tally, tell } from "./data.js";

const T = { by: "use", zoom: null, at: null }, tiles = new Map(), heads = new Map(), rects = new Map(); let box, area, W = 0, H = 0;
export const bytes = n => n == null ? "not measured" : n < 1024 ? `${n} bytes` : n < 1024 ** 2 ? `${Math.round(n / 1024)} KB` : n < 1024 ** 3 ? `${(n / 1024 ** 2).toFixed(n < 1e7 ? 1 : 0)} MB` : `${(n / 1024 ** 3).toFixed(1)} GB`;

/** Squarified: rows of tiles that stay as close to squares as they can. items: [{v, ...}], biggest first. */
function pack(items, x, y, w, h, put) {
  let left = items.reduce((a, i) => a + i.v, 0), k = 0;
  while (k < items.length && w > 0 && h > 0) {
    const side = Math.min(w, h), scale = w * h / left; let row = [], sum = 0, worst = Infinity;
    while (k < items.length) { const v = items[k].v, s = (sum + v) * scale, big = Math.max(row[0]?.v ?? v, v) * scale, small = v * scale, next = Math.max(side * side * big / (s * s), s * s / (side * side * small)); if (row.length && next > worst) break; worst = next; sum += v; row.push(items[k++]); }
    const thick = k === items.length ? w * h / side : sum * scale / side; let at = 0;
    for (const i of row) { const long = i.v / sum * side; w >= h ? put(i, x, y + at, thick, long) : put(i, x + at, y, long, thick); at += long; }
    left -= sum; if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
  }
}
function values() {
  const all = app.board.skills, use = sums(rows(0));
  if (T.by === "use") { const total = [...use.values()].reduce((a, b) => a + b, 0), floor = Math.max(.7, total / all.length * .3); return s => ({ v: Math.max(floor, use.get(s.name) || 0), none: !use.get(s.name), text: use.get(s.name) ? many(use.get(s.name), "chat") : extra.usage?.counted ? "no use recorded" : "not counted yet" }); }
  // shortcut: the biggest folder here is 60,000 times the usual one, so the area grows slower than the size. The text on the screen says so.
  return s => { const n = extra.sizes?.[s.name]; return { v: Math.max(n || 0, 1) ** .3, none: n == null, text: bytes(n) }; };
}
function layout(flip) {
  if (!area?.isConnected) return; const r = area.getBoundingClientRect(); W = r.width; H = r.height; if (!W || !H || T.by === "size" && !extra.sizes || T.by === "use" && !extra.usage) return;
  const value = values(), was = new Map(rects), ps = places().filter(p => p.id !== "archive" && !p.pending).map(p => { const g = app.board.skills.filter(s => s.place === p.id).map(s => ({ s, ...value(s) })).sort((a, b) => b.v - a.v || a.s.name.localeCompare(b.s.name)); return { p, g, v: g.reduce((a, i) => a + i.v, 0) }; }).filter(x => x.g.length).sort((a, b) => b.v - a.v);
  if (T.zoom && !ps.some(x => x.p.id === T.zoom)) T.zoom = null; rects.clear(); const seen = new Set(), top = Math.max(1, ...ps.flatMap(x => x.g.map(i => i.v)));
  const block = (x, bx, by, bw, bh) => {
    seen.add(x.p.id); let h = heads.get(x.p.id); if (!h) heads.set(x.p.id, h = el("button.zone", { onclick: () => zoom(T.zoom === x.p.id ? null : x.p.id) }));
    h.replaceChildren(dot(x.p.id), el("span", {}, x.p.label), el("span.num", {}, x.g.length)); h.title = T.zoom ? "Show all places" : `Look closer at ${x.p.label}`; place(h, bx + 3, by + 2, bw - 6, 24); if (!h.isConnected) area.append(h);
    pack(x.g, bx + 3, by + 26, bw - 6, bh - 29, (i, tx, ty, tw, th) => tile(i, tx + 1, ty + 1, Math.max(2, tw - 2), Math.max(2, th - 2), top));
  };
  if (T.zoom) block(ps.find(x => x.p.id === T.zoom), 0, 0, W, H); else pack(ps, 0, 0, W, H, block);
  for (const [id, h] of heads) if (!seen.has(id)) { h.remove(); heads.delete(id); } for (const [n, t] of tiles) if (!rects.has(n)) { t.remove(); tiles.delete(n); }
  if (!tiles.has(T.at)) T.at = [...rects.keys()][0]; for (const [n, t] of tiles) t.tabIndex = n === T.at ? 0 : -1;
  if (flip && !calm()) for (const [n, t] of tiles) { const a = was.get(n), b = rects.get(n); t.animate(a ? [{ transform: `translate(${a.x - b.x}px,${a.y - b.y}px) scale(${a.w / b.w},${a.h / b.h})`, transformOrigin: "0 0" }, { transform: "none", transformOrigin: "0 0" }] : [{ opacity: 0 }, { opacity: 0, offset: .4 }, { opacity: 1 }], { duration: 280, easing: "cubic-bezier(.23,1,.32,1)" }); }
}
/** The name in lines that break after a hyphen, cut with ... where it doesn't fit. The whole name is in the tip. */
const ruler = document.createElement("canvas").getContext("2d"), wide = t => { ruler.font = '12.5px "Segoe UI Variable Text","Segoe UI",sans-serif'; return ruler.measureText(t).width * 1.04; };
function lines(name, w, most) {
  if (w < 36 || most < 1) return []; const cut = t => { if (wide(t) <= w) return t; while (t && wide(t + "\u2026") > w) t = t.slice(0, -1); return t + "\u2026"; }, out = [""];
  for (const p of name.split(/(?<=-)/)) { if (!out.at(-1) || wide(out.at(-1) + p) <= w) out[out.length - 1] += p; else out.push(p); } return out.length > most ? [...out.slice(0, most - 1), out[most - 1].replace(/-?$/, "\u2026")].map(cut) : out.map(cut);
}
const place = (e, x, y, w, h) => { e.style.left = x + "px"; e.style.top = y + "px"; e.style.width = Math.max(0, w) + "px"; e.style.height = h + "px"; };
function tile(i, x, y, w, h, top) {
  const n = i.s.name, c = change(n); let t = tiles.get(n); if (!t) { tiles.set(n, t = el("button.tile", { onclick: () => { T.at = n; open(n); }, onfocus: () => T.at = n, oncontextmenu: e => { e.preventDefault(); const s = app.by.get(n); if (!s.locked) menu(s, t); } })); t.dataset.name = n; area.append(t); }
  tint(t, i.s.place); t.style.setProperty("--m", `${Math.round(20 + 34 * Math.sqrt(i.v / top))}%`); t.classList.toggle("empty", i.none); t.classList.toggle("pending", !!c); t.classList.toggle("open", app.open === n); t.classList.toggle("miss", !matches(i.s));
  const l = lines(n, w - 12, Math.floor((h - 4) / 16)), more = !i.none && l.length && (l.length + 1) * 16 + 4 < h && i.text.length * 6.5 < w - 10; t.replaceChildren(...(l.length ? [el("span", {}, l.join("\n"))] : []), ...(more ? [el("small", {}, i.text)] : [])); t.setAttribute("aria-label", `${n}, ${label(i.s.place)}, ${i.text}${c ? `, will go to ${label(goal(c))}` : ""}`);
  tell(t, () => [[n, ""], [i.text, ""], ...(c ? [["", `Will go to ${label(goal(c))}`]] : [])]); rects.set(n, { x, y, w, h }); place(t, x, y, w, h);
}
function zoom(id) { const back = T.zoom; T.zoom = id; redraw(); requestAnimationFrame(() => { layout(true); heads.get(id || back)?.focus(); say(id ? `Only ${label(id)} now. Escape shows all places.` : "All places."); }); }
function keys(e) {
  if (e.ctrlKey || e.altKey || e.metaKey) return; const t = e.target.closest(".tile"), dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (dir) { e.preventDefault(); const list = [...rects].filter(([n]) => matches(app.by.get(n))).map(([name, r]) => ({ name, x: r.x + r.w / 2, y: r.y + r.h / 2 })), from = t || e.target.closest(".zone"), b = nextTo(list, t && list.find(i => i.name === t.dataset.name), dir, from ? [from.offsetLeft, from.offsetTop] : [0, 0]); if (b) { const n = tiles.get(b.name); for (const x of tiles.values()) x.tabIndex = -1; n.tabIndex = 0; n.focus(); } }
  else if (t && e.key.toLowerCase() === "m") { e.preventDefault(); const s = app.by.get(t.dataset.name); s.locked ? say(`${s.name} is locked. ${s.locked}`) : menu(s, t); }
  else if (e.key === "Escape" && T.zoom && !app.open) { e.preventDefault(); e.stopPropagation(); zoom(null); }
}
views.treemap = {
  label: "Treemap", icon: "treemap", search: true, held: () => box, focus: n => { const t = tiles.get(n); if (t) requestAnimationFrame(() => t.focus()); return !!t; },
  draw() {
    if (!box) { area = el(".tiles", { role: "group", "aria-label": "Skills as tiles. Arrows walk, Enter opens, M moves." }); area.onkeydown = keys; box = el(".treemap", {}, el(".bar"), area, el("p.soft")); new ResizeObserver(() => layout()).observe(area); redraw(); return; }
    if (app.query && T.zoom && !app.board.skills.some(s => s.place === T.zoom && matches(s)) && app.board.skills.some(matches)) T.zoom = null;   // what he looks for is in another place
    load("usage"); if (T.by === "size") load("sizes"); $("#title").replaceChildren(T.zoom ? `${label(T.zoom)} ` : "Treemap ", el("span.num", {}, T.zoom && !app.query ? app.board.skills.filter(s => s.place === T.zoom).length : tally()));
    if (T.zoom) $("#tools").append(el("button.btn", { onclick: () => zoom(null) }, "All places")); const bar = $(".bar", box), on = [...bar.querySelectorAll("button")].indexOf(document.activeElement);
    bar.replaceChildren(el(".choices", { role: "group", "aria-label": "What a big tile means" }, el("span.soft", {}, "Big tile:"), ...[["use", "much used"], ["size", "big folder"]].map(([id, t]) => el("button.btn", { "aria-pressed": String(T.by === id), onclick: () => { T.by = id; redraw(); } }, t)))); if (on >= 0) bar.querySelectorAll("button")[on]?.focus();
    box.lastChild.textContent = T.by === "size" ? extra.sizes ? "The numbers are exact. The areas grow more slowly than the sizes, or one huge folder would hide all the others." : "Measuring the folders..." : extra.usage && !extra.usage.counted ? "The first count is running. It can take a minute." : extra.usage ? "Empty tiles have no use recorded. Click the name of a place to look closer." : "Reading the counts..."; layout();
  },
};
/** For the tests. */
export const shown = () => ({ n: rects.size, zoom: T.zoom, rects: [...rects].map(([name, r]) => ({ name, ...r })) });
