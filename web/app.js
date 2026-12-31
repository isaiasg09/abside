// Starts the page, draws the frame around each view, and follows what changes on disk.
import { $, api, app, change, dot, el, goal, icon, keep, label, many, places, presetBy, presets, rank, redraw, sheet, skills, toast, topics, views } from "./kit.js";
import { clearSelection, forgetCopies, goArchive, hideTip, newTopic, zone } from "./board.js";
import { addSkillsToPreset, openPresetEditor, openPresetsSheet, presetStats } from "./presets.js";
import { fixPaths, recovery, undo } from "./review.js";
import "./pages.js";
import "./graph.js";
import "./usage.js";
import "./treemap.js";
import "./galaxy.js";
import { forgetUsage } from "./data.js";
import { reader, tray } from "./panel.js";

const ORDER = ["board", "text", "graph", "usage", "treemap", "galaxy", "updates", "health"];
let searchedIn = null; const tops = {};   // where a search began, and how far each screen was scrolled
const brand = el("div.brand", {}, el("img", { src: "/logo.svg", alt: "" }), "Abside");   // made once, so the image doesn't load again with every redraw
function rail() {
  const item = (v, id) => { const n = v.count?.(), now = app.view === id || id === "board" && app.view === "archive", b = el("button", { onclick: () => { if (!views[id].search || app.view === "text") app.query = $("#search").value = ""; if (id !== "board") clearSelection(); if (id === app.view) tops[id + app.here] = 0; searchedIn = null; app.view = id; keep(); redraw(); }, "aria-current": now ? "page" : null }, icon(v.icon), el("span", {}, v.label)); if (n) b.append(el("span.count" + (v.warn ? ".warn" : ""), { "aria-label": `, ${n} to look at` }, n > 99 ? "99+" : n)); return b; };
  const u = app.board.undo;
  $("#rail").replaceChildren(brand, ...ORDER.map(id => [id, views[id]]).filter(([, v]) => v && !v.hidden).map(([id, v]) => item(v, id)), el("hr"), el("button", { disabled: !u && !app.board.updates.plan.some(p => p.installed), title: u ? `Undo: ${u.title}` : "Nothing to undo", onclick: undo }, icon("undo"), el("span", {}, "Undo")), el("button", { onclick: settings }, icon("settings"), el("span", {}, "Settings")));
}
function presetDrop(e, p) {
  e.classList.add("zone");
  const wants = d => d && (d.batch ? d.batch.some(n => !p.skills.includes(n)) : !p.skills.includes(d.name));
  e.ondragover = v => { if (wants(app.dragging)) { v.preventDefault(); e.classList.add("over"); } };
  e.ondragleave = v => { if (!e.contains(v.relatedTarget)) e.classList.remove("over"); };
  e.ondrop = v => { v.preventDefault(); const s = app.dragging; e.classList.remove("over"); if (s) { addSkillsToPreset(p, s.batch || [s.name]); if (s.batch) { clearSelection(); redraw(); } } };
  return e;
}
function sidePlaces() {
  const count = Map.groupBy(skills(), s => change(s.name) ? goal(change(s.name)) : s.place), root = $("#places"), look = p => p.id === "archive" ? app.view === "archive" : app.view === "board" && !app.query && !app.preset && p.id === app.here;
  const plist = presets();
  root.replaceChildren(
    el("h2", {}, "Places"),
    ...places().map(p => { const b = zone(el("button.place", { "aria-current": look(p) ? "page" : null, onclick: () => { if (p.id === "archive") return goArchive(); app.here = p.id; app.preset = null; app.filter = "all"; clearSelection(); app.view = "board"; app.query = $("#search").value = ""; keep(); redraw(); $("#content").scrollTop = 0; } }, p.id === "archive" ? icon("archive") : dot(p.id), p.label, el("span.num", {}, p.id === "archive" ? "" : count.get(p.id)?.length || 0)), p.id); if (p.id === "archive") b.classList.add("archive"); return b; }),
    el("button.add", { onclick: newTopic }, icon("plus"), "New topic"),
    el("hr.side-rule"),
    el("h2", {}, "Presets"),
    ...(app.board.presets_error ? [el("p.side-note", { role: "status" }, "Presets file couldn't be read.")] : []),
    ...plist.map(p => {
      const st = presetStats(p), cur = app.view === "board" && !app.query && app.preset === p.id;
      return presetDrop(el("button.place.preset-item", {
        "data-preset": p.id,
        "aria-current": cur ? "page" : null,
        onclick: () => { app.preset = p.id; app.filter = "all"; clearSelection(); app.view = "board"; app.query = $("#search").value = ""; keep(); redraw(); $("#content").scrollTop = 0; }
      }, icon("preset"), el("span.preset-label", {}, p.name), el("span.num", {}, `${st.inDaily}/${st.total}`)), p);
    }),
    el("button.add", { disabled: !!app.board.presets_error, onclick: () => openPresetEditor() }, icon("plus"), "New preset"));
}

let queued = false;
function draw() {
  queued = false; if (!app.board) return;
  if (app.dragging) { addEventListener("dropped", redraw, { once: true }); return; }   // never change the board under a drag
  hideTip(); const v = views[app.view] || views[app.view = "board"], root = $("#content"), b = document.body, from = document.activeElement; if (root.dataset.view) tops[root.dataset.view] = root.scrollTop;
  const folds = [root, $("#reader")].map(e => [e, new Map([...e.querySelectorAll("details")].map(d => [d.dataset.fold || d.firstChild.textContent, d.open]))]), who = $("#reader").dataset.name;
  const at = [...root.querySelectorAll("[data-scroll]")].map(e => [e.dataset.scroll, e.scrollTop]), y = root.scrollTop, x = (root.querySelector(".cols") || root.firstElementChild)?.scrollLeft, key = app.view + app.here + (app.preset || ""), same = root.dataset.view === key, card = from?.closest?.("#content .card")?.dataset.name, more = from?.matches?.(".more"), batchBtn = from?.dataset?.batch, words = !card && !batchBtn && root.contains(from) && from.textContent, rest = !card && !root.contains(from) && from?.closest?.("#rail,#places,#tools,#reader,#tray"), nth = rest && [...rest.querySelectorAll("button,a,summary,input")].indexOf(from);
  b.dataset.view = app.view; b.dataset.look = app.board.choices.look; b.toggleAttribute("data-places", !!v.places?.()); b.toggleAttribute("data-side", !!v.side?.()); $("#practice").hidden = !app.board.practice;
  const old = $("#old-setup"); old.hidden = app.board.setup !== "before"; old.textContent = app.board.setup === "before" ? 'Your skills are switched to the old setup. Switch back to "vault" with SKILL-TOGGLE before applying changes or saving text.' : "";
  rail(); v.places?.() ? sidePlaces() : $("#places").replaceChildren(); tray(); const inner = el("div"); $("#tools").replaceChildren();
  if (app.view === "board") {
    const looks = [["list", "List"], ["cards", "Cards"], ["columns", "Columns"], ["map", "Map"]];
    $("#tools").append(el(".looks", { role: "radiogroup", "aria-label": "Board look" },
      looks.map(([id, text]) => el("button", { role: "radio", "aria-checked": String(app.board.choices.look === id), "aria-label": text, title: text, onclick: () => choose("look", id) }, icon(id), el("span.look-label", {}, text)))));
    if (!v.places()) $("#tools").append(el("button.btn", { onclick: openPresetsSheet }, icon("preset"), "Presets"), el("button.btn", { onclick: newTopic }, icon("plus"), "New topic"));
  }
  const held = v.held?.(); if (!held || root.firstElementChild !== held) { root.firstElementChild?.stop?.(); if (held) delete held.dataset.on; root.replaceChildren(held || inner); } v.draw(held || inner); root.dataset.view = key;
  if (same) { root.scrollTop = y; const sc = root.querySelector(".cols") || inner; if (sc && x) sc.scrollLeft = x; for (const [k, t] of at) { const e = root.querySelector(`[data-scroll="${k}"]`); if (e) e.scrollTop = t; } } else root.scrollTop = tops[key] || 0;
  reader(); for (const [e, was] of folds) if (e === root ? same : who === app.open) for (const d of e.querySelectorAll("details")) { const fk = d.dataset.fold || d.firstChild.textContent; if (was.has(fk)) d.open = was.get(fk); }
  if (!document.querySelector("dialog[open]") && !(held && document.activeElement === from)) {
    if (card) root.querySelector(`[data-name="${CSS.escape(card)}"] ${more ? ".more" : ".name"}`)?.focus({ preventScroll: true });
    else if (batchBtn === "clear") ($("#content .name[tabindex='0']") || $("#title"))?.focus({ preventScroll: true });
    else if (batchBtn) root.querySelector(`[data-batch="${CSS.escape(batchBtn)}"]`)?.focus({ preventScroll: true });
    else if (words) [...root.querySelectorAll("button,summary")].find(e => e.textContent === words)?.focus({ preventScroll: true });
    else if (rest) [...rest.querySelectorAll("button,a,summary,input")][nth]?.focus({ preventScroll: true });
  }
  document.title = `${$("#title").textContent} - Abside`; recovery();
}
addEventListener("redraw", () => { if (!queued) { queued = true; queueMicrotask(draw); } });

// ---- the board, and what changed outside the app
let loading = null, welcomeOpened = false; const chosen = {};   // his choices in this window: a board that was asked before them must not bring the old ones back
async function load() {
  if (loading) return loading.again = true; loading = {};
  try { do { loading.again = false; const pw = app.presetWrites; const b = await api("board"); if (app.presetWrites !== pw) { loading.again = true; continue; } Object.assign(b.choices, chosen); app.board = b; app.by = new Map(b.skills.map(s => [s.name, s])); app.lost = false; } while (loading.again); }
  catch (e) { lost(e); return; } finally { loading = null; }
  document.documentElement.dataset.theme = app.board.choices.theme; forgetCopies(); clean(); redraw(); oldPaths();
  if (!welcomeOpened && !app.board.choices.welcome) { welcomeOpened = true; welcomeGuide(); }
}
/** Changes that no longer make sense leave the list, and he is told. */
function clean() {
  const ids = new Set(app.board.places.map(p => p.id)), gone = [];
  app.changes = app.changes.filter(c => {
    const s = app.by.get(c.skill), fresh = topics().some(t => t.name === c.to);
    const why = c.kind === "topic" ? ids.has(c.name) && "that topic exists now" : c.kind === "restore" ? s ? `it is in ${label(s.place)} now` : !ids.has(c.to) && !fresh && "that topic is gone" : !s ? "the skill isn't there anymore" : s.place === goal(c) ? "it is already there" : s.locked ? "it is locked now" : c.kind === "move" && !ids.has(c.to) && !fresh && "that topic is gone";
    if (why) gone.push(`${c.skill || c.label}: ${why}.`); return !why;
  });
  if (gone.length) toast(`${many(gone.length, "pending change")} left the list`, gone, { bad: true }); if (!places().some(p => p.id === app.here)) app.here = "daily"; if (app.preset && !presetBy(app.preset)) app.preset = null; for (const n of [...app.selected]) if (!app.by.has(n)) app.selected.delete(n); keep();
}
/** After an Apply: offer Fix paths as soon as the count is ready. */
function oldPaths() {
  if (!app.fix || app.jobs.paths?.running !== false) return; const can = app.fix.filter(n => app.board.paths[n]?.can_fix); app.fix = null;
  if (can.length) toast("Some files still have the old folder", can.map(n => `${n}: ${many(app.board.paths[n].files, "file")}`), { acts: [["Fix paths", () => fixPaths(can)]] });
}
function lost(e) { if (app.lost) return; app.lost = true; if (app.board) toast("The app stopped answering", [e.message], { bad: true }); else $("#content").replaceChildren(el("p.empty", { role: "alert" }, e.message)); }
let ticking = false;
async function tick(now) {
  if (ticking || !app.board) return; ticking = true;
  try {
    const t = await api(`tick?since=${app.news}${now ? "&now=1" : ""}`), was = JSON.stringify(app.jobs); app.jobs = t.jobs; app.lost = false;
    for (const n of t.news) { app.news = n.id; toast(n.kind === "start" ? `${many(n.lines.length, "change")} since you last opened the app` : "Changed outside the app", n.lines, { news: true }); } if (t.news.length) keep();
    if (t.version !== app.board.version) { forgetUsage(); await load(); } else if (JSON.stringify(t.jobs) !== was) { if (JSON.parse(was).usage?.running && !t.jobs.usage?.running) forgetUsage(); redraw(); oldPaths(); }
  } catch (e) { lost(e); } finally { ticking = false; }
}
addEventListener("reload", () => load().then?.(() => tick(true)));
setInterval(() => { if (!document.hidden) tick(); }, 5000); addEventListener("focus", () => tick(true));

// ---- settings
async function choose(k, v) { app.board.choices[k] = chosen[k] = v; if (k === "look" && v !== "list" && v !== "cards") clearSelection(); document.documentElement.dataset.theme = app.board.choices.theme; redraw(); try { await api("choices", { [k]: v }); } catch (e) { toast("Your choice wasn't saved", [e.message], { bad: true }); } }
function welcomeGuide() {
  const steps = [
    { title: "Welcome to Abside", content: () => [
      el("p", {}, "Abside helps you see, organize, and update your AI agent skills from one place."),
      el("p", {}, "This short guide introduces Daily, topic vaults, and Archive, then shows how to create a topic without changing files unexpectedly.")
    ] },
    { title: "Give each skill one home", content: () => [
      el("p", {}, "Keep the skills you reach for often in Daily. Put specialized skills in topic vaults so agents can find them when the work calls for them. Archive skills you have retired; archive keeps them instead of deleting them."),
      el("p", {}, "This is one way to organize a library. Shape the topics around the work you and your agents actually do.")
    ] },
    { title: "Add a topic when you need one", content: () => [
      el("p", {}, "Choose New topic to name a group of skills and say when agents should use it."),
      el("p", {}, "A new topic waits in your pending changes. Review the proposed changes first; nothing is applied until you choose Apply.")
    ] },
    { title: "Make the vault your own", content: () => [
      el("p", {}, "Start with a few useful topics, then adjust them as your work changes. Keep one active home for each skill; avoid parallel copies that are hard to maintain."),
      el("p", {}, "For a deeper reorganization, the optional skill-vault-organizer workflow helps review what you use, spot overlaps, get another opinion, and plan a backup before moving skills.")
    ] }
  ];
  let current = 0, status;
  const d = sheet("Welcome guide", dialog => {
    dialog.classList.add("welcome-guide");
    const finish = async createTopic => {
      if (dialog.busy) return;
      dialog.busy = true; status.textContent = "Saving your choice...";
      const buttons = [...dialog.foot.querySelectorAll("button")]; buttons.forEach(b => b.disabled = true);
      try {
        await api("choices", { welcome: true }); app.board.choices.welcome = chosen.welcome = true; dialog.close();
        if (createTopic) newTopic();
      } catch (e) {
        status.setAttribute("role", "alert"); status.textContent = `The welcome guide wasn't saved. ${e.message} Try again.`;
      } finally { dialog.busy = false; buttons.forEach(b => b.disabled = false); }
    };
    const render = () => {
      const step = steps[current]; status = el("p.guide-status", { role: "status", "aria-live": "polite" });
      dialog.body.replaceChildren(el("p.guide-progress", { role: "status", "aria-live": "polite" }, `Step ${current + 1} of ${steps.length}`), el("h3.guide-title", {}, step.title), ...step.content(), status);
      const back = el("button.btn", { disabled: current === 0, onclick: () => { current--; render(); } }, "Back");
      const skip = el("button.btn", { onclick: () => finish(false) }, "Skip");
      const actions = [back, skip];
      if (current < steps.length - 1) actions.push(el("button.btn.main", { "data-first": "", onclick: () => { current++; render(); } }, "Next"));
      else actions.push(el("button.btn", { onclick: () => finish(true) }, "Create a topic"), el("button.btn.main", { "data-first": "", onclick: () => finish(false) }, "Finish"));
      dialog.foot.replaceChildren(...actions); dialog.querySelector("[data-first]")?.focus();
    };
    render();
  }, { stay: true });
  return d;
}
function settings() {
  sheet("Settings", d => {
    const group = (k, title, options) => el("fieldset", {}, el("legend", {}, el("h3", {}, title)), el(".choices", { role: "radiogroup", "aria-label": title }, options.map(([v, text]) => el("button.btn", { role: "radio", "aria-checked": String(app.board.choices[k] === v), onclick: e => { choose(k, v); for (const b of e.currentTarget.parentNode.children) b.setAttribute("aria-checked", String(b === e.currentTarget)); } }, text))));
    d.body.append(group("look", "How the board looks", [["list", "List and places"], ["cards", "Cards"], ["columns", "Columns"], ["map", "Map"]]), group("theme", "Colors", [["system", "Like Windows"], ["light", "Light"], ["dark", "Dark"]]),
      el("div", {}, el("h3", {}, "Getting started"), el("p.soft", {}, "Review the Daily, topic vault, and Archive model."), el("button.btn", { onclick: () => { d.close(); welcomeGuide(); } }, "Show welcome guide")),
      el("div", {}, el("h3", {}, "Keyboard"), el("dl.keys", {}, [["/", "Search"], ["Arrows", "Walk through the skills"], ["Enter", "Open the skill"], ["M", "Move it to another place"], ["X", "Select or unselect a skill (List and Cards)"], ["Esc", "Close"], ["Ctrl+S", "Save the text you are editing"], ["Ctrl+Enter", "Open the skill or link under the cursor"], ["Esc, Tab", "Leave the text"]].flatMap(([k, t]) => [el("dt", {}, k), el("dd", {}, t)]))),
      el("p.soft", {}, `Folder of this app's data: ${app.board.practice ? "practice copy" : "skill-manager\\data"}. Backups: before every change.`));
    d.foot.append(el("button.btn.main", { onclick: () => d.close() }, "Done"));
  });
}

// ---- search and keys
addEventListener("DOMContentLoaded", start); if (document.readyState !== "loading") start();
function start() {
  if (start.done) return; start.done = true; const q = $("#search"); q.parentNode.prepend(icon("search")); let t;
  q.oninput = () => { clearTimeout(t); t = setTimeout(() => { const next = q.value.trim().toLowerCase(); if (next !== app.query) clearSelection(); app.query = next; if (app.query && !views[app.view].search && app.view !== "archive") { searchedIn = app.view; app.view = "board"; } else if (!app.query && searchedIn) { if (app.view === "board") app.view = searchedIn; searchedIn = null; } redraw(); }, 60); };
  q.onkeydown = e => { if (e.key === "ArrowDown" || e.key === "Enter") { e.preventDefault(); (app.query && [...document.querySelectorAll("#content .card:not(.miss) .name")].sort((a, b) => rank(a.textContent) - rank(b.textContent))[0] || $("#content .name,#content summary"))?.focus(); } if (e.key === "Escape" && q.value) { e.stopPropagation(); q.value = ""; q.oninput(); } };
  addEventListener("keydown", e => {
    if (e.defaultPrevented) return; const typing = e.composedPath()[0].matches?.("input,textarea,select,.cm-content");
    if ((e.key === "/" && !typing || e.key.toLowerCase() === "k" && e.ctrlKey) && !document.querySelector("dialog[open]")) { e.preventDefault(); q.focus(); q.select(); }
    if (e.key === "Escape" && app.open && !document.querySelector("dialog[open],#menu:popover-open")) { e.preventDefault(); $("#reader .head .bare")?.click(); }
  });
  $(".skip").onclick = e => { e.preventDefault(); ($("#content .name[tabindex='0']") || $("#content")).focus(); };
  load().then(() => tick(true));
}
