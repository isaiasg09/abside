// The galaxy: each place is a cluster of stars to fly through. three.js loads only when this opens, and nothing is drawn while it is hidden or still.
import { $, app, change, dot, el, goal, label, many, matches, places, rank, redraw, say, tint, views } from "./kit.js";
import { menu, open } from "./board.js";
import { calm, extra, ink, load, neighbours, nextTo, rows, seed, sums, tally } from "./data.js";

let X = null, box, stage, cv, names, fault = "", loading = false, W = 0, H = 0, gl, scene, cam, orbit, stars, glow, web, lines, near = new Map(), links = [], key = "", list = [], by = new Map(), centers = new Map(), flight = null, slide = 0, awake = 0, input = 0, on = false, frames = [], over = null, at = null, tags = [];
const SIGHT = Math.tan(25 * Math.PI / 180), DRIFT = 30000;

const VERT = `attribute float size,lit,ring;attribute vec3 tone;uniform float unit,least;varying vec3 vTone;varying float vLit,vRing;void main(){vec4 p=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*p;gl_PointSize=max(least,size*unit/max(.1,-p.z));vTone=tone;vLit=lit;vRing=ring;}`;
const STAR = `precision mediump float;uniform vec3 wait;varying vec3 vTone;varying float vLit,vRing;void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;float core=smoothstep(.36,.26,d),halo=pow(1.-d,2.6)*.55;vec3 c=mix(vTone,vec3(1.),smoothstep(.26,.0,d)*.55)*max(core,halo)*vLit;if(vRing>.5){float r=smoothstep(.07,.02,abs(d-.62));c+=(vRing>1.5?vec3(1.):wait)*r;}gl_FragColor=vec4(c,1.);}`;
const GLOW = `precision mediump float;varying vec3 vTone;varying float vLit;void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;gl_FragColor=vec4(vTone*pow(1.-d,2.2)*vLit,1.);}`;

async function start() {
  if (gl || loading) return; loading = true; fault = "";
  try {
    X ||= await import("./vendor/three.js"); names.replaceChildren(); tags = []; cv?.remove(); cv = el("canvas", { tabIndex: 0, role: "application", "aria-label": "Galaxy of your skills. Arrows walk from star to star, Enter opens, M moves, plus and minus fly closer and away, 0 shows everything. The Board has the same skills as a list." }); stage.prepend(cv);
    gl = new X.WebGLRenderer({ canvas: cv, antialias: false, powerPreference: "low-power" }); gl.setClearColor(new X.Color(ink("--sky", stage)), 1);
    scene = new X.Scene(); cam = new X.PerspectiveCamera(50, 1, .1, 900); orbit = new X.OrbitControls(cam, cv); Object.assign(orbit, { enableDamping: !calm(), zoomToCursor: true, minDistance: 2, maxDistance: 320, autoRotateSpeed: .35 }); orbit.addEventListener("change", () => wake()); orbit.addEventListener("start", () => { flight = null; });
    cv.addEventListener("webglcontextlost", e => { e.preventDefault(); stop(); broken("The 3D picture stopped. The graphics card may be busy."); }); pointers(); key = "";
  } catch { broken("3D isn't available on this PC right now."); }
  finally { loading = false; redraw(); }
}
function broken(text) { try { gl?.dispose(); } catch {} orbit?.dispose(); gl = null; fault = text; redraw(); }

// ---- where the stars are: the same place for the same name, in two arms around the middle
const rnd = (n, k) => seed(n + k) * 2 - 1;
function build() {
  const ps = places().filter(p => p.id !== "archive" && !p.pending), use = sums(rows(0)), n = p => app.board.skills.filter(s => s.place === p.id).length, big = Math.max(...ps.map(p => 3 + 1.5 * Math.sqrt(n(p)))), ring = Math.max(30, big * 1.12 / Math.sin(Math.PI / Math.max(3, ps.length))), was = by, first = !list.length;
  centers = new Map(ps.map((p, i) => { const a = i / ps.length * 2 * Math.PI, r = 3 + 1.5 * Math.sqrt(n(p)); return [p.id, { p, r, n: n(p), at: new X.Vector3(Math.cos(a) * ring, rnd(p.id, "y") * ring * .22, Math.sin(a) * ring), turn: new X.Euler(rnd(p.id, "a") * .55, seed(p.id) * 6, rnd(p.id, "b") * .55), tone: new X.Color().setStyle(ink(place(p.id), stage), "") }]; }));
  ({ near, links } = neighbours(app.board.skills)); by = new Map(); list = app.board.skills.filter(s => centers.has(s.place)).map(s => { const c = centers.get(s.place), o = was.get(s.name), v = use.get(s.name) || 0, star = { name: s.name, s, v, to: spin(c, s.name), size: Math.min(4.6, 1.75 + .42 * Math.sqrt(v)) }; star.p = o && !calm() ? o.p : star.to.clone(); star.from = star.p.clone(); by.set(s.name, star); return star; });
  over = by.get(over?.name) || null;   // the star under the mouse may be gone
  if (!first && list.some(s => s.p.distanceToSquared(s.to) > .01)) slide = performance.now();
  for (const o of [stars, glow, web, lines]) if (o) { scene.remove(o); o.geometry.dispose(); o.material.dispose(); }
  const shader = (frag, more) => new X.ShaderMaterial({ vertexShader: VERT, fragmentShader: frag, uniforms: { unit: { value: 1 }, least: { value: 3 }, wait: { value: new X.Color().setStyle(ink("--accent", stage), "") }, ...more }, transparent: true, depthWrite: false, depthTest: false, blending: X.AdditiveBlending });
  const cloud = (m, all) => { const g = new X.BufferGeometry(), put = (k, w, f) => g.setAttribute(k, new X.BufferAttribute(new Float32Array(all.flatMap(f)), w)); put("position", 3, s => s.p.toArray()); put("tone", 3, s => s.tone.toArray()); put("size", 1, s => s.size); put("lit", 1, s => s.lit ?? 1); put("ring", 1, () => 0); const o = new X.Points(g, m); o.frustumCulled = false; return o; };
  for (const s of list) s.tone = centers.get(s.s.place).tone;
  const dust = [...centers.values()].flatMap(c => [{ p: c.at, tone: c.tone, size: c.r * 3.4, lit: .17 }, { p: c.at, tone: c.tone, size: c.r * 1.2, lit: .2 }, ...Array.from({ length: 70 }, (_, i) => ({ p: spin(c, `dust ${i}`, 1.25), tone: c.tone, size: .22, lit: .38 }))]);
  glow = cloud(shader(GLOW), dust); stars = cloud(shader(STAR), list); web = wires(links.length, .16); lines = wires(Math.max(1, ...[...near.values()].map(s => s.size)), .9); scene.add(glow, web, lines, stars); wire(); shine();
}
const place = id => { const k = places().findIndex(p => p.id === id); return k < 0 || k > 7 ? "--cx" : `--c${k}`; };
function spin(c, name, wide = 1) { const d = c.r * wide * (.12 + .88 * Math.sqrt(seed(name + "r"))), a = (seed(name + "arm") < .5 ? 0 : Math.PI) + d / c.r * 2.6 + rnd(name, "a") * .42; return new X.Vector3(Math.cos(a) * d, rnd(name, "y") * rnd(name, "z") * c.r * .32, Math.sin(a) * d).applyEuler(c.turn).add(c.at); }
function wires(n, opacity) { const g = new X.BufferGeometry(); g.setAttribute("position", new X.BufferAttribute(new Float32Array(Math.max(1, n) * 6), 3)); const o = new X.LineSegments(g, new X.LineBasicMaterial({ color: new X.Color().setStyle(ink("--soft", stage)), transparent: true, opacity, depthWrite: false, depthTest: false, blending: X.AdditiveBlending })); o.frustumCulled = false; return o; }
function wire() { const a = web.geometry.attributes.position; links.forEach(([m, n], i) => { const p = by.get(m), q = by.get(n); if (p && q) { a.setXYZ(i * 2, ...p.p.toArray()); a.setXYZ(i * 2 + 1, ...q.p.toArray()); } }); a.needsUpdate = true; }
const look = () => { const s = by.get(at) || by.get(app.open); return over || (s && app.query && !matches(s.s) ? null : s); };
/** Which stars are bright, which carry a ring, and the lines of the one he looks at. */
function shine() {
  if (!stars) return; const l = look(), around = l && near.get(l.name), g = stars.geometry.attributes, a = lines.geometry.attributes.position; let k = 0;
  list.forEach((s, i) => { s.lit = l ? s === l || around.has(s.name) : !app.query || matches(s.s); g.lit.setX(i, s.lit ? 1 : .13); g.ring.setX(i, change(s.name) ? 1 : s === l ? 2 : 0); }); g.lit.needsUpdate = g.ring.needsUpdate = true;
  if (l) for (const n of around) { const q = by.get(n); if (q) { a.setXYZ(k++, ...l.p.toArray()); a.setXYZ(k++, ...q.p.toArray()); } } lines.geometry.setDrawRange(0, k); a.needsUpdate = true; if (l) lines.material.color.copy(l.tone); web.material.opacity = l || app.query ? .05 : .16;
}

// ---- drawing, only while something moves
function wake(ms = 120) { awake = Math.max(awake, performance.now() + ms); if (!on && gl && !document.hidden && app.view === "galaxy" && stage?.isConnected) { on = true; gl.setAnimationLoop(tick); } }
function stop() { on = false; gl?.setAnimationLoop(null); }
function tick(now) {
  if (!gl || !stage.isConnected || document.hidden) return stop(); const t0 = performance.now();
  if (flight) { const k = Math.min(1, (now - flight.t) / 900), e = 1 - (1 - k) ** 3; cam.position.lerpVectors(flight.a, flight.b, e); orbit.target.lerpVectors(flight.c, flight.d, e); if (k === 1) flight = null; wake(); }
  if (slide) { const k = Math.min(1, (now - slide) / 900), e = 1 - (1 - k) ** 3, a = stars.geometry.attributes.position; list.forEach((s, i) => { s.p.lerpVectors(s.from, s.to, e); a.setXYZ(i, s.p.x, s.p.y, s.p.z); }); a.needsUpdate = true; if (k === 1) slide = 0; wire(); shine(); wake(); }
  orbit.autoRotate = !calm() && !flight && !look() && !app.query && now - input < DRIFT; orbit.update(); gl.render(scene, cam); label3d(); frames.push(performance.now() - t0); if (frames.length > 600) frames.shift();
  if (!orbit.autoRotate && now > awake) stop();
}
let v3; const spot = p => { v3 ||= new X.Vector3(); v3.copy(p).project(cam); return [(v3.x + 1) / 2 * W, (1 - v3.y) / 2 * H, v3.z < 1 && v3.z > -1]; };
function tag(i) { return tags[i] ||= names.appendChild(el("span")); }
/** Names: the places, the star he looks at and its neighbours, what he searched, or the stars close by. */
function label3d() {
  const taken = [], l = look(), around = l && near.get(l.name); let k = 0;
  const put = (text, x, y, cls, must) => { const w = text.length * (cls === "zone" ? 4.7 : 3.6) + 5, r = [x - w, y - 9, x + w, y + 9]; if (x < 4 || y < 8 || x > W - 4 || y > H - 8 || !must && taken.some(t => r[0] < t[2] && r[2] > t[0] && r[1] < t[3] && r[3] > t[1])) return; taken.push(r); const e = tag(k++); if (e.textContent !== text) e.textContent = text; if (e.className !== cls) e.className = cls; e.hidden = false; e.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`; };
  if (l) { const [x, y, ok] = spot(l.p); if (ok) put(l.name, x, y - 20, "look", true); }
  for (const c of centers.values()) { const [x, y, ok] = spot(c.at), d = cam.position.distanceTo(c.at); if (ok && d > c.r * 1.6) put(`${c.p.label} ${c.n}`, x, y, l || app.query ? "zone dim" : "zone"); }
  const some = l ? [...around].map(n => by.get(n)).filter(Boolean) : app.query ? list.filter(s => s.lit).sort((a, b) => rank(a.name) - rank(b.name)) : list.map(s => [cam.position.distanceTo(s.p), s]).filter(([d]) => d < 34).sort((a, b) => a[0] - b[0]).map(([, s]) => s);
  for (const s of some.slice(0, 40)) { if (s === l || k > 24) continue; const [x, y, ok] = spot(s.p); if (ok) put(s.name, x, y + 15, "near"); } for (; k < tags.length; k++) tags[k].hidden = true;
}
function size() {
  if (!gl || !stage.isConnected) return; const r = stage.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2); if (!r.width || !r.height) return; const first = !W; if (W !== r.width || H !== r.height || gl.getPixelRatio() !== dpr) { W = r.width; H = r.height; gl.setPixelRatio(dpr); gl.setSize(W, H, false); cam.aspect = W / H; cam.updateProjectionMatrix(); }
  for (const o of [stars, glow]) if (o) { o.material.uniforms.unit.value = H * dpr / (2 * SIGHT); o.material.uniforms.least.value = o === stars ? 9 * dpr : 1.6 * dpr; } if (first && list.length) fly(null, true); wake();
}
/** Flies to a place, or back to where everything is in view. */
function fly(id, now) {
  input = performance.now(); const c = centers.get(id), out = c ? c.at.clone().setY(0).normalize() : new X.Vector3(.25, 0, 1).normalize(), far = c ? c.r * 2.5 : Math.max(...[...centers.values()].map(c => c.at.length() + c.r)) * 1.8 * Math.max(1, 1.35 / (W / H || 1)), b = (c ? c.at.clone() : new X.Vector3()).addScaledVector(out, far * .84).add(new X.Vector3(0, far * .5, 0)), d = c ? c.at.clone() : out.clone().multiplyScalar(far * .08).setY(-far * .07);
  if (now || calm()) { cam.position.copy(b); orbit.target.copy(d); flight = null; orbit.update(); wake(); if (now && !calm()) { flight = { t: performance.now(), a: b.clone().multiplyScalar(1.5), b, c: d, d }; } } else { flight = { t: performance.now(), a: cam.position.clone(), b, c: orbit.target.clone(), d }; wake(); } if (id) say(`Now at ${label(id)}.`);
}
function closer(by) { input = performance.now(); const b = orbit.target.clone().add(cam.position.clone().sub(orbit.target).multiplyScalar(by)); flight = calm() ? null : { t: performance.now(), a: cam.position.clone(), b, c: orbit.target.clone(), d: orbit.target.clone() }; if (calm()) cam.position.copy(b); wake(); }

// ---- pointing and keys
const pick = (x, y) => { let best = null, far = 18; for (const s of list) { if (app.query && !matches(s.s) && !s.lit) continue; const [sx, sy, ok] = spot(s.p), d = ok ? Math.hypot(sx - x, sy - y) : Infinity; if (d < far) { far = d; best = s; } } return best; };
const mouse = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
function see(s) { if (s === over) return; over = s; cv.classList.toggle("hit", !!s); shine(); wake(); }
function pointers() {
  let down = null; cv.addEventListener("pointerdown", e => { down = [...mouse(e), e.button]; }); cv.addEventListener("pointermove", e => { input = performance.now(); if (!e.buttons) see(pick(...mouse(e))); wake(); }); cv.addEventListener("pointerleave", () => see(null));
  cv.addEventListener("pointerup", e => { const [x, y] = mouse(e), d = down; down = null; if (!d || Math.hypot(x - d[0], y - d[1]) > 5) return; const s = pick(x, y); if (d[2] === 2) { if (s && !s.s.locked) menu(s.s, anchor(s)); return; } if (s) { at = s.name; open(s.name); } else if (app.open) { app.open = at = null; redraw(); } });
  cv.oncontextmenu = e => e.preventDefault(); cv.onblur = () => { if (!app.open) { at = null; shine(); wake(); } };
  cv.onkeydown = e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return; const now = by.get(at), dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; let used = true; input = performance.now();
    if (dir) { const pts = list.filter(s => !app.query || matches(s.s)).map(s => { const [x, y, ok] = spot(s.p); return { s, x, y, ok: ok && x > 0 && y > 0 && x < W && y < H }; }), seen = pts.filter(p => p.ok), b = nextTo(seen.length ? seen : pts, now && pts.find(p => p.s === now), dir, [W / 2, H / 2]); if (b) stand(b.s); }
    else if (e.key === "Enter" && now) open(now.name); else if (e.key.toLowerCase() === "m" && now) now.s.locked ? say(`${now.name} is locked. ${now.s.locked}`) : menu(now.s, anchor(now)); else if (e.key === "+" || e.key === "=") closer(.72); else if (e.key === "-") closer(1.38); else if (e.key === "0") fly(null); else used = false;
    if (used) e.preventDefault();
  };
}
function anchor(s) { const a = $(".spot", stage), [x, y] = spot(s.p); a.style.left = x + "px"; a.style.top = y + "px"; return a; }
function stand(s) { at = s.name; shine(); wake(); say(`${s.name}, ${label(s.s.place)}${change(s.name) ? `, will go to ${label(goal(change(s.name)))}` : ""}, ${many(near.get(s.name).size, "link")}.`); }

views.galaxy = {
  label: "Galaxy", icon: "galaxy", search: true, held: () => box, focus: () => { cv?.focus(); return !!gl; },
  draw() {
    if (!box) {
      names = el(".names", { "aria-hidden": "true" }); const b = (i, name, fn) => el("button.btn", { "aria-label": name, title: name, onclick: fn }, i);
      stage = el(".stage.sky", {}, names, el("span.spot"), el(".zoom", {}, b("+", "Closer", () => closer(.72)), b("−", "Further away", () => closer(1.38)), b("All", "Show everything", () => fly(null)))); box = el(".graph", {}, el(".bar"), stage); box.stop = stop; new ResizeObserver(size).observe(stage); redraw(); return;
    }
    load("mentions"); load("usage"); $("#title").replaceChildren("Galaxy ", el("span.num", {}, tally())); const bar = $(".bar", box), was = [...bar.querySelectorAll("button")].indexOf(document.activeElement);
    bar.replaceChildren(el(".choices", { role: "group", "aria-label": "Fly to a place" }, el("span.soft", {}, "Fly to:"), places().filter(p => p.id !== "archive" && !p.pending).map(p => el("button.btn", { disabled: !gl, onclick: () => fly(p.id) }, dot(p.id), p.label))), el("p.soft", {}, "Bigger stars are used more. Drag to turn, scroll to fly.")); if (was >= 0) bar.querySelectorAll("button")[was]?.focus();
    box.classList.toggle("off", !!fault); $(".fault", stage)?.remove();
    if (fault) { stage.append(el(".fault", { role: "alert" }, el("h2", {}, fault), el("p", {}, "The graph shows the same skills and links without 3D."), el(".choices", {}, el("button.btn.main", { onclick: () => { app.view = "graph"; redraw(); } }, "Open the graph"), el("button.btn", { onclick: () => { fault = ""; start(); redraw(); } }, "Try again")))); return; }
    if (!gl) { start(); return; }
    const now = JSON.stringify([app.board.version, extra.mentions && 1, extra.usage?.counted, app.board.choices.theme]); if (app.open && by.has(app.open)) at = app.open; if (now !== key) { key = now; build(); } if (!awake) input = performance.now(); requestAnimationFrame(() => { size(); shine(); wake(); });
  },
};
document.addEventListener("visibilitychange", () => { if (!document.hidden && gl && app.view === "galaxy") wake(); });
/** For the tests. */
export const measured = () => ({ frames, stars: list.length, links: links.length, drawing: on, calls: gl?.info.render.calls, ready: !!gl && !!extra.mentions && !flight && !slide });
export const where = n => by.has(n) && spot(by.get(n).p);
export const rest = () => { input = -DRIFT; };
