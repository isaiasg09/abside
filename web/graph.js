// The living graph: each skill is a dot near the hub of its place, and strong lines join skills that name each other. Dragging a dot only moves the dot.
import { $, api, app, change, dot, el, goal, icon, label, many, matches, places, rank, redraw, say, views } from "./kit.js";
import { menu, open } from "./board.js";
import { calm, extra, ink, load, neighbours, nextTo, rows, seed, sums, tally } from "./data.js";

const S = { nodes: new Map(), hubs: new Map(), links: [], heat: 0, x: 0, y: 0, k: 1, over: null, at: null, off: new Set(), size: "links", raf: 0, fitted: false };
let cv, box, pen, W = 0, H = 0, spots = null, key = "", near = new Map();
export const colour = place => { const k = places().findIndex(p => p.id === place); return ink(place === "archive" || k < 0 || k > 7 ? "--cx" : `--c${k}`); };

// ---- what is in it
function build() {
  const ps = places().filter(p => p.id !== "archive"), all = app.board.skills.filter(s => !S.off.has(s.place)), ring = 250 + all.length * .55, use = S.size === "use" ? sums(rows(0)) : null;
  S.hubs = new Map(ps.map((p, i) => { const old = S.hubs.get(p.id), a = i / ps.length * 2 * Math.PI - Math.PI / 2, saved = spots?.["hub " + p.id]; return [p.id, old || { hub: true, name: "hub " + p.id, id: p.id, x: saved?.[0] ?? Math.cos(a) * ring, y: saved?.[1] ?? Math.sin(a) * ring * .72, vx: 0, vy: 0 }]; }));
  for (const [id, h] of S.hubs) { h.label = label(id); h.off = S.off.has(id); h.n = all.filter(s => s.place === id).length; }
  const found = neighbours(all); near = found.near; S.links = found.links;
  let moved = false; const before = S.nodes; S.nodes = new Map();
  for (const s of all) {
    const old = before.get(s.name), h = S.hubs.get(s.place), saved = spots?.[s.name], a = seed(s.name) * 2 * Math.PI, d = 40 + seed(s.name + "d") * 110; if (!h) continue;
    const n = old || { name: s.name, x: saved?.[0] ?? h.x + Math.cos(a) * d, y: saved?.[1] ?? h.y + Math.sin(a) * d, vx: 0, vy: 0 }; if (!old && (before.size || !saved) || old && old.place !== s.place) moved = true;
    const deg = near.get(s.name).size, c = use ? use.get(s.name) || 0 : deg; n.s = s; n.place = s.place; n.v = c; n.r = Math.min(17, 3.6 + Math.sqrt(c) * (use ? 2 : 1.9)); S.nodes.set(s.name, n);
  }
  S.links = S.links.map(([a, b]) => [S.nodes.get(a), S.nodes.get(b)]).filter(([a, b]) => a && b); if (S.over && !S.nodes.has(S.over.name)) S.over = null; if (S.at && !S.nodes.has(S.at)) S.at = null; return moved;
}

// ---- it settles, then rests
function step(heat) {
  const all = [...S.nodes.values()], hubs = [...S.hubs.values()].filter(h => !h.off), n = all.length;
  for (let i = 0; i < n; i++) { const a = all[i]; for (let j = i + 1; j < n; j++) { const b = all[j]; let dx = b.x - a.x, dy = b.y - a.y, d = dx * dx + dy * dy; if (d > 26000) continue; if (d < 1) { dx = seed(a.name) - .5; dy = .5; d = 1; } const f = Math.min(6, 620 / d) * heat, r = Math.sqrt(d), gap = a.r + b.r + 7 - r, p = gap > 0 ? f + gap * .1 : f; dx *= p / r; dy *= p / r; a.vx -= dx; a.vy -= dy; b.vx += dx; b.vy += dy; } }
  const pull = (a, b, want, k) => { const dx = b.x - a.x, dy = b.y - a.y, r = Math.hypot(dx, dy) || 1, f = (r - want) / r * k * heat; a.vx += dx * f; a.vy += dy * f; if (!b.hub) { b.vx -= dx * f; b.vy -= dy * f; } };
  for (const a of all) { const h = S.hubs.get(a.place); pull(a, h, 30 + Math.sqrt(h.n) * 9, .09); }
  for (const [a, b] of S.links) pull(a, b, 80, a.place === b.place ? .022 : .005);
  for (let i = 0; i < hubs.length; i++) for (let j = i + 1; j < hubs.length; j++) { const a = hubs[i], b = hubs[j], dx = b.x - a.x, dy = b.y - a.y, r = Math.hypot(dx, dy) || 1, want = 90 + (Math.sqrt(a.n) + Math.sqrt(b.n)) * 25, f = Math.max(0, want - r) / r * .06 * heat; a.vx -= dx * f; a.vy -= dy * f; b.vx += dx * f; b.vy += dy * f; }
  for (const h of hubs) { h.vx -= h.x * .004 * heat; h.vy -= h.y * .007 * heat; }
  for (const a of [...all, ...hubs]) { if (a.held) { a.vx = a.vy = 0; continue; } a.vx *= .72; a.vy *= .72; const v = Math.hypot(a.vx, a.vy); if (v > 24) { a.vx *= 24 / v; a.vy *= 24 / v; } a.x += a.vx; a.y += a.vy; }
}
function warm(heat) { if (calm()) { for (let h = heat; h > .012; h *= .972) step(h); S.heat = 0; save(); paint(); return; } S.heat = Math.max(S.heat, heat); run(); }
let goalView = null, frames = [];
function run() {
  if (S.raf || !cv) return; const tick = t => {
    S.raf = 0; if (!cv?.isConnected || document.hidden) return; const t0 = performance.now(); let more = false;
    if (S.heat > .012) { step(S.heat); S.heat *= .972; more = true; if (S.heat <= .012) save(); if (!S.fitted && S.heat < .5) { S.fitted = true; fit(true); } }
    if (goalView) { const g = goalView, e = .2; S.x += (g.x - S.x) * e; S.y += (g.y - S.y) * e; S.k += (g.k - S.k) * e; if (Math.abs(g.k - S.k) < .002 && Math.hypot(g.x - S.x, g.y - S.y) < .5) { Object.assign(S, g); goalView = null; } more = true; }
    paint(); frames.push(performance.now() - t0); if (frames.length > 600) frames.shift(); if (more || S.held) S.raf = requestAnimationFrame(tick);
  }; S.raf = requestAnimationFrame(tick);
}
export const measured = () => ({ frames, dots: S.nodes.size, links: S.links.length, resting: !S.raf && S.heat <= .012 && !!extra.mentions });
let saving; function save() { clearTimeout(saving); saving = setTimeout(() => { spots = Object.fromEntries([...S.nodes.values(), ...S.hubs.values()].map(n => [n.name, [Math.round(n.x * 10) / 10, Math.round(n.y * 10) / 10]])); api("layout", { spots }).catch(() => 0); }, 400); }
function fit(soft) {
  const all = [...S.nodes.values()]; if (!all.length) return; const b = [Infinity, Infinity, -Infinity, -Infinity]; for (const n of all) { b[0] = Math.min(b[0], n.x); b[1] = Math.min(b[1], n.y); b[2] = Math.max(b[2], n.x); b[3] = Math.max(b[3], n.y); }
  S.auto = true; const w = W, k = Math.min(2, (w - 90) / (b[2] - b[0] + 1), (H - 90) / (b[3] - b[1] + 1)), g = { k, x: w / 2 - (b[0] + b[2]) / 2 * k, y: H / 2 - (b[1] + b[3]) / 2 * k }; if (soft && !calm()) { goalView = g; run(); } else { Object.assign(S, g); paint(); }
}
function zoom(by, cx = W / 2, cy = H / 2) { const k = Math.min(5, Math.max(.2, S.k * by)), r = k / S.k; goalView = null; S.auto = false; S.x = cx - (cx - S.x) * r; S.y = cy - (cy - S.y) * r; S.k = k; paint(); }

// ---- drawing
/** The skill whose links are shown: under the mouse, or open or chosen, unless he is searching for something else. */
function watched() { const n = S.nodes.get(S.at) || S.nodes.get(app.open); return S.over || (n && app.query && !matches(n.s) ? null : n); }
function paint() {
  if (!cv || !W) return; const dpr = devicePixelRatio || 1, look = watched(), around = look && near.get(look.name), q = !look && app.query, lit = n => look ? n === look || around.has(n.name) : !q || matches(n.s);
  pen.setTransform(dpr, 0, 0, dpr, 0, 0); pen.clearRect(0, 0, W, H); pen.translate(S.x, S.y); pen.scale(S.k, S.k); const line = ink("--soft"), ground = ink("--ground"), fg = ink("--ink"), accent = ink("--accent");
  const faint = look || q; pen.lineWidth = .7 / S.k;
  for (const [id, h] of S.hubs) { if (h.off) continue; pen.strokeStyle = colour(id); pen.globalAlpha = faint ? .06 : .2; pen.beginPath(); for (const n of S.nodes.values()) if (n.place === id) { pen.moveTo(h.x, h.y); pen.lineTo(n.x, n.y); } pen.stroke(); }
  pen.strokeStyle = line; pen.globalAlpha = faint ? .08 : .3; pen.lineWidth = 1.1 / Math.sqrt(S.k); pen.beginPath(); for (const [a, b] of S.links) if (!look || a !== look && b !== look) { pen.moveTo(a.x, a.y); pen.lineTo(b.x, b.y); } pen.stroke();
  if (look) { pen.strokeStyle = colour(look.place); pen.globalAlpha = .95; pen.lineWidth = 1.8 / Math.sqrt(S.k); pen.beginPath(); for (const [a, b] of S.links) if (a === look || b === look) { pen.moveTo(a.x, a.y); pen.lineTo(b.x, b.y); } pen.stroke(); }
  for (const n of S.nodes.values()) {
    pen.globalAlpha = lit(n) ? 1 : .16; pen.fillStyle = colour(n.place); pen.beginPath(); pen.arc(n.x, n.y, n.r, 0, 7); pen.fill(); pen.lineWidth = 1.5 / S.k; pen.strokeStyle = ground; pen.stroke();
    if (change(n.name)) { pen.globalAlpha = 1; pen.strokeStyle = accent; pen.lineWidth = 2 / S.k; pen.setLineDash([4 / S.k, 3 / S.k]); pen.beginPath(); pen.arc(n.x, n.y, n.r + 4 / S.k, 0, 7); pen.stroke(); pen.setLineDash([]); }
    if (n === look) { pen.strokeStyle = fg; pen.lineWidth = 2 / S.k; pen.beginPath(); pen.arc(n.x, n.y, n.r + 2.5 / S.k, 0, 7); pen.stroke(); }
  }
  // Names: the hubs first, then what matters most now, and only where there is room.
  pen.setTransform(dpr, 0, 0, dpr, 0, 0); const taken = [], font = (s, w) => pen.font = `${w} ${s}px "Segoe UI Variable Text","Segoe UI",sans-serif`; pen.textAlign = "center"; pen.lineJoin = "round";
  const put = (text, x, y, size, weight, alpha, must) => { font(size, weight); const w = pen.measureText(text).width / 2 + 4, r = [x - w, y - size, x + w, y + 5]; if (r[2] < 0 || r[0] > W || r[3] < 0 || r[1] > H) return; if (!must && taken.some(t => r[0] < t[2] && r[2] > t[0] && r[1] < t[3] && r[3] > t[1])) return; taken.push(r); pen.globalAlpha = alpha; pen.lineWidth = 4; pen.strokeStyle = ground; pen.strokeText(text, x, y); pen.fillStyle = fg; pen.fillText(text, x, y); return true; };
  const sx = n => n.x * S.k + S.x, sy = n => n.y * S.k + S.y;
  if (look) put(look.name, sx(look), sy(look) - look.r * S.k - 8, 14, 650, 1, true);
  for (const h of S.hubs.values()) if (!h.off && h.n) put(`${h.label} ${h.n}`, sx(h), sy(h) + 5, 15, 650, faint ? .45 : 1, !faint);
  const some = [...S.nodes.values()].filter(n => n !== look && lit(n)), bound = faint ? 0 : S.k < .75 ? 9 : S.k < 1.2 ? 7 : S.k < 1.9 ? 4.5 : 0; if (q) some.sort((a, b) => rank(a.name) - rank(b.name) || b.r - a.r); else some.sort((a, b) => b.r - a.r);
  for (const n of some) if (n.r >= bound) { const x = sx(n), y = sy(n), r = n.r * S.k, w = look ? n.name.length * 3.4 + 8 : 0; put(n.name, x, y + r + 13, 12, 400, .92) || look && (put(n.name, x, y - r - 5, 12, 400, .92) || put(n.name, x + r + w, y + 4, 12, 400, .92) || put(n.name, x - r - w, y + 4, 12, 400, .92)); }
  pen.globalAlpha = 1;
}

// ---- pointing, dragging, keys
const spot = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
function hit(x, y) { let best = null, far = 14; for (const n of S.nodes.values()) { const d = Math.hypot(n.x * S.k + S.x - x, n.y * S.k + S.y - y) - n.r * S.k; if (d < far) { far = d; best = n; } } return best; }
function over(n) { if (n === S.over) return; S.over = n; cv.classList.toggle("hit", !!n); paint(); }
function pointers() {
  let down = null; cv.onpointerdown = e => { if (e.button > 1) return; const [x, y] = spot(e), n = hit(x, y); down = { x, y, ox: S.x, oy: S.y, n, far: 0 }; goalView = null; cv.setPointerCapture(e.pointerId); };
  cv.onpointermove = e => {
    const [x, y] = spot(e); if (!down) return over(hit(x, y)); down.far = Math.max(down.far, Math.hypot(x - down.x, y - down.y)); if (down.far < 4) return;
    if (down.n) { down.n.held = S.held = true; down.n.x = (x - S.x) / S.k; down.n.y = (y - S.y) / S.k; if (calm()) paint(); else { S.heat = Math.max(S.heat, .22); run(); } } else { S.x = down.ox + x - down.x; S.y = down.oy + y - down.y; S.auto = false; cv.classList.add("pan"); paint(); }
  };
  const up = () => { if (!down) return; const d = down; down = null; cv.classList.remove("pan"); if (d.n) { d.n.held = S.held = false; if (d.far < 4) { S.at = d.n.name; open(d.n.name); } else save(); } else if (d.far < 4 && app.open) { app.open = null; S.at = null; redraw(); } }; cv.onpointerup = up; cv.onpointercancel = up;
  cv.onpointerleave = () => !down && over(null); cv.oncontextmenu = e => { const n = hit(...spot(e)); e.preventDefault(); if (n && !n.s.locked) menu(n.s, anchor(n)); };
  cv.addEventListener("wheel", e => { e.preventDefault(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0016)), ...spot(e)); }, { passive: false });
  cv.onkeydown = e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return; const now = S.nodes.get(S.at), dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; let used = true;
    if (dir) { const best = nextTo([...S.nodes.values()].filter(n => !app.query || matches(n.s)), now, dir, [(W / 2 - S.x) / S.k, (H / 2 - S.y) / S.k]); if (best) stand(best); }
    else if (e.key === "Enter" && now) open(now.name); else if (e.key.toLowerCase() === "m" && now) now.s.locked ? say(`${now.name} is locked. ${now.s.locked}`) : menu(now.s, anchor(now)); else if (e.key === "+" || e.key === "=") zoom(1.25); else if (e.key === "-") zoom(.8); else if (e.key === "0") fit(true); else used = false;
    if (used) e.preventDefault();
  };
  cv.onblur = () => { if (!app.open) { S.at = null; paint(); } };
}
/** The menu opens next to the dot. */
function anchor(n) { const a = $(".graph .spot"); a.style.left = n.x * S.k + S.x + "px"; a.style.top = n.y * S.k + S.y + "px"; return a; }
function stand(n) {
  S.at = n.name; const x = n.x * S.k + S.x, y = n.y * S.k + S.y; if (x < 40 || y < 40 || x > W - 40 || y > H - 40) { S.x += W / 2 - x; S.y += H / 2 - y; S.auto = false; } paint();
  const k = near.get(n.name).size; say(`${n.name}, ${label(n.place)}${change(n.name) ? `, will go to ${label(goal(change(n.name)))}` : ""}, ${many(k, "link")}.`);
}

views.graph = {
  label: "Graph", icon: "graph", search: true, held: () => box, focus: () => { cv?.focus(); return !!cv; },
  draw(root) {
    load("mentions"); if (S.size === "use") load("usage"); $("#title").replaceChildren("Graph ", el("span.num", {}, tally()));
    if (!box) make(); const bar = $(".bar", box), on = [...bar.querySelectorAll("button")].indexOf(document.activeElement);
    bar.replaceChildren(el(".choices.show", { role: "group", "aria-label": "Places to show" }, places().filter(p => p.id !== "archive" && !p.pending).map(p => el("button.btn", { "aria-pressed": String(!S.off.has(p.id)), title: S.off.has(p.id) ? "Show it" : "Hide it", onclick: () => { S.off.has(p.id) ? S.off.delete(p.id) : S.off.add(p.id); redraw(); } }, dot(p.id), p.label))),
      el(".choices", { role: "group", "aria-label": "What a big dot means" }, el("span.soft", {}, "Big dot:"), ...[["links", "many links"], ["use", "much used"]].map(([id, t]) => el("button.btn", { "aria-pressed": String(S.size === id), onclick: () => { S.size = id; if (id === "use") load("usage"); redraw(); } }, t)))); if (on >= 0) bar.querySelectorAll("button")[on]?.focus();
    const now = JSON.stringify([app.board.version, [...S.off], S.size, extra.mentions && 1, S.size === "use" && extra.usage?.counted]); if (now !== key && spots) { const first = !key, kept = Object.keys(spots).length, sized = S.size !== S.was, news = extra.mentions && !S.linked; S.was = S.size; S.linked = !!extra.mentions; const grew = build(); key = now; if (first && !grew && kept) { S.fitted = true; requestAnimationFrame(() => { size(); fit(); }); } else if (first || grew || sized || news && !kept) warm(first ? 1 : sized && !grew ? .18 : .55); }
    if (app.open && S.nodes.has(app.open)) S.at = app.open; requestAnimationFrame(() => { size(); paint(); if (S.heat > .012) run(); });
  },
};
function size() { if (!cv?.isConnected) return; const r = cv.parentNode.getBoundingClientRect(), dpr = devicePixelRatio || 1; if (W === r.width && H === r.height && cv.width === Math.round(W * dpr)) return; const first = !W; W = r.width; H = r.height; cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); if (first) { S.x = W / 2; S.y = H / 2; S.k = .8; if (S.fitted) fit(); } else if (S.fitted && S.auto) fit(true); else { const n = S.nodes.get(app.open), x = n && n.x * S.k + S.x; if (n && x > W - 40) S.x += W / 2 - x; } paint(); }
function make() {
  cv = el("canvas", { tabIndex: 0, role: "application", "aria-label": "Graph of your skills. Arrows walk from dot to dot, Enter opens, M moves, plus and minus zoom, 0 shows everything. The Board has the same skills as a list." }); pen = cv.getContext("2d");
  const b = (i, name, fn) => el("button.btn", { "aria-label": name, title: name, onclick: fn }, i);
  box = el(".graph", {}, el(".bar"), el(".stage", {}, cv, el("span.spot"), el(".zoom", {}, b("+", "Closer", () => zoom(1.3)), b("−", "Further away", () => zoom(.77)), b("All", "Show everything", () => fit(true))))); pointers(); new ResizeObserver(size).observe($(".stage", box));
  api("layout").then(r => spots = r.spots, () => spots = {}).then(() => { if (!extra.mentions) { const w = setInterval(() => { if (extra.mentions) { clearInterval(w); redraw(); } }, 50); setTimeout(() => clearInterval(w), 8000); } redraw(); });
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && app.view === "graph") run(); });
/** Where a dot is on the canvas, and in the layout. For the tests. */
export const where = name => { const n = S.nodes.get(name); return n && [n.x * S.k + S.x, n.y * S.k + S.y]; };
export const spotOf = name => { const n = S.nodes.get(name); return n && [n.x, n.y]; };
