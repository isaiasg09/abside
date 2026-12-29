// The board: one set of skills in four looks (list, cards, columns, map), plus filters, batch actions, and presets.
import { $, api, app, change, dot, el, goal, icon, keep, label, many, matches, placeOf, places, presetBy, presetsOf, rank, redraw, say, sheet, skills, tint, toast, topics, views } from "./kit.js";
import { extra, isUnused, lastUseShort, load } from "./data.js";
import { openText } from "./editor.js";
import { older } from "./pages.js";
import { activatePreset, deactivatePreset, deletePreset, openPresetEditor, pickPresetForSkills, presetStats } from "./presets.js";

export const MARKS = { update: "New version", old: "No news from the author for a long time", model: "Uses an old image model", failed: "Could not be checked", nolink: "Never checked: no source link", paths: "Old folder path in some files" };
export const marksOf = name => [...(app.board.updates.badges[name] || []).filter(b => b.kind !== "nolink"), ...(app.board.paths[name]?.show ? [{ kind: "paths", text: "" }] : [])];

const FILTERS = [
  ["all", "All", () => true],
  ["update", "Has update", s => (app.board.updates.badges[s.name] || []).some(b => b.kind === "update")],
  ["paths", "Old paths", s => Boolean(app.board.paths[s.name]?.show)],
  ["pack", "Packs", s => Boolean(s.pack)],
  ["locked", "Locked", s => Boolean(s.locked)],
  ["pending", "Pending", s => Boolean(change(s.name))],
  ["unused", "Unused", s => !s.copy && isUnused(s.name)],
];
const fitsFilter = s => (FILTERS.find(([id]) => id === app.filter) || FILTERS[0])[2](s);
const visible = s => matches(s) && fitsFilter(s);

// ---- changing the pending list
export function put(c) {
  if (c.kind !== "topic") app.changes = app.changes.filter(x => x.skill !== c.skill || x.kind === "topic");
  const s = app.by.get(c.skill); if (!(s && c.kind !== "restore" && goal(c) === s.place)) app.changes.push(c);
  keep(); redraw();
}
export function move(name, to) {
  const s = app.by.get(name), old = change(name); if (!s && !old || s?.locked) return;
  if (!s) { if (to === "archive") return drop(old); put({ ...old, to }); return say(`${name} will be restored to ${label(to)}.`); }
  put(to === "archive" ? { kind: "archive", skill: name } : { kind: "move", skill: name, to });
  say(to === s.place ? `${name} stays in ${label(to)}.` : `${name} will move to ${label(to)}. Nothing changed on disk yet.`);
  landed(name);
}
export function drop(c) {
  app.changes = app.changes.filter(x => x !== c);
  if (c.kind === "topic") app.changes = app.changes.filter(x => goal(x) !== c.name || x.kind === "topic");
  if (c.kind === "topic" && app.here === c.name) app.here = "daily";
  if (!app.changes.length) app.answers = {};
  keep(); redraw(); say(`The change for ${c.skill || c.label} was taken off the list.`);
}
const landed = name => { const c = card$(name); if (c) { c.classList.add("landed"); setTimeout(() => c.classList.remove("landed"), 600); } };
export const card$ = name => $(`#content [data-name="${CSS.escape(name)}"]`);

// ---- multi-select batch helpers
let visibleOrder = [];
export function clearSelection() { app.selected.clear(); app.lastSelected = null; }
function toggleSelect(name, shift = false) {
  const adding = !app.selected.has(name);
  if (shift && app.lastSelected && visibleOrder.includes(app.lastSelected) && visibleOrder.includes(name)) {
    const a = visibleOrder.indexOf(app.lastSelected), b = visibleOrder.indexOf(name);
    for (const n of visibleOrder.slice(Math.min(a, b), Math.max(a, b) + 1)) adding ? app.selected.add(n) : app.selected.delete(n);
  } else {
    adding ? app.selected.add(name) : app.selected.delete(name);
  }
  app.lastSelected = name;
  redraw();
  say(app.selected.size ? `${many(app.selected.size, "skill")} selected.` : "Selection cleared.");
}
function batchMove(to, list = null) {
  const names = list || [...app.selected];
  let moved = 0, locked = 0, same = 0;
  for (const name of names) {
    const s = app.by.get(name);
    if (!s) continue;
    if (s.locked) { locked++; continue; }
    if (placeOf(s) === to) { same++; continue; }
    put(to === "archive" ? { kind: "archive", skill: name } : { kind: "move", skill: name, to });
    moved++;
  }
  clearSelection(); redraw();
  const dest = label(to);
  const lines = [];
  if (moved) lines.push("Nothing changed on disk yet. Open Review changes to apply.");
  if (same && !moved) lines.push(`Already in ${dest}.`);
  if (locked) lines.push(`${many(locked, "locked skill")} ${locked === 1 ? "was" : "were"} skipped.`);
  const title = moved ? `${many(moved, "skill")} will move to ${dest}` : `No skills moved to ${dest}`;
  toast(title, lines, { sure: true }); say(title);
}

// ---- a card
export function open(name) { app.open = name; redraw(); }
function card(s, mode = "compact") {
  const waiting = change(s.name), isCards = mode === "cards", full = mode === "list", picked = app.selected.has(s.name);
  const c = el("div.card", { draggable: !s.locked }); c.dataset.name = s.name;
  c.classList.toggle("pending", !!waiting); c.classList.toggle("locked", !!s.locked); c.classList.toggle("open", app.open === s.name); c.classList.toggle("miss", !visible(s)); c.classList.toggle("selected", picked);
  const name = el("button.name", { tabIndex: -1, onclick: e => { e.stopPropagation(); open(s.name); }, "aria-keyshortcuts": (full || isCards) ? (s.locked ? "X" : "M X") : (s.locked ? null : "M") }, s.name);
  if (app.open === s.name) name.setAttribute("aria-current", "true");
  const marks = el("span.marks"); if (s.pack) marks.append(icon("pack", `A pack with ${many(s.inner.length, "skill")} inside`));
  for (const b of marksOf(s.name)) { const i = icon(b.kind, MARKS[b.kind]); i.classList.add("k-" + b.kind); marks.append(i); }
  if (s.locked) marks.append(icon("lock", "Locked"));
  const moreBtn = !s.locked && el("button.more", { tabIndex: -1, "aria-label": `Move ${s.name}`, onclick: e => { e.stopPropagation(); menu(s, e.currentTarget); } }, icon("more"));
  const pickBox = (full || isCards) && !s.copy && el("input.pick", { type: "checkbox", tabIndex: -1, checked: picked, "aria-label": `Select ${s.name}`, onclick: e => { e.stopPropagation(); toggleSelect(s.name, e.shiftKey); } });

  if (isCards) {
    const ptags = presetsOf(s.name), use = !s.copy && lastUseShort(s.name);
    const foot = el(".card-foot", {},
      el("span.meta-place", {}, dot(placeOf(s)), label(placeOf(s))),
      waiting && el("span.from", {}, `from ${label(s.place)}`),
      ...ptags.slice(0, 2).map(p => el("span.meta-pill", {}, p.name)),
      ptags.length > 2 && el("span.meta-pill.num", {}, `+${ptags.length - 2}`),
      use && el("span.meta-use", {}, use));
    c.append(el(".card-top", {}, pickBox, name, marks, moreBtn), el("p.says", {}, s.description), foot);
    c.onclick = e => { if (!e.target.closest("button,input")) open(s.name); };
  } else {
    c.append(pickBox || "", name, full ? el("span.says", {}, s.description) : "", waiting && el("span.from", {}, `from ${label(s.place)}`) || "", marks, moreBtn || "");
  }

  if (!s.locked) {
    c.oncontextmenu = e => { e.preventDefault(); menu(s, c); };
    c.ondragstart = e => {
      const grouped = (full || isCards) && app.selected.has(s.name) && app.selected.size > 1;
      const batch = grouped ? [...app.selected] : null;
      app.dragging = batch ? { ...s, batch } : s;
      e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", batch ? batch.join(", ") : s.name); hideTip();
      $("#drag")?.remove(); const ghost = el("div", {}, batch ? many(batch.length, "skill") : s.name); ghost.id = "drag"; document.body.append(ghost); e.dataTransfer.setDragImage(ghost, 14, 16);
      requestAnimationFrame(() => { c.classList.add("lifted"); document.body.classList.add("dragging"); if (!batch) document.querySelectorAll(`[data-zone="${CSS.escape(placeOf(s))}"]`).forEach(z => z.classList.add("home")); });
    };
    c.ondragend = endDrag;
  }
  if (!full && !isCards) { c.onmouseenter = () => tip(s, c); c.onmouseleave = hideTip; name.onfocus = () => name.matches(":focus-visible") && tip(s, c); name.onblur = hideTip; }
  return c;
}
function endDrag() {
  if (!app.dragging) return; app.dragging = null; $("#drag")?.remove(); document.body.classList.remove("dragging");
  document.querySelectorAll(".over,.home,.lifted").forEach(x => x.classList.remove("over", "home", "lifted")); dispatchEvent(new Event("dropped"));
}
export function zone(e, place) {
  e.dataset.zone = place; e.classList.add("zone");
  const canDrop = d => d && (d.batch ? d.batch.some(n => { const x = app.by.get(n); return x && !x.locked && placeOf(x) !== place; }) : placeOf(d) !== place);
  e.ondragover = v => { if (canDrop(app.dragging)) { v.preventDefault(); e.classList.add("over"); } };
  e.ondragleave = v => { if (!e.contains(v.relatedTarget)) e.classList.remove("over"); };
  e.ondrop = v => { v.preventDefault(); const s = app.dragging; endDrag(); if (s?.batch) batchMove(place, s.batch); else if (s) move(s.name, place); };
  return e;
}

// ---- the short description, and the Move to menu
let timer;
function tip(s, at) {
  clearTimeout(timer); if (app.dragging) return;
  timer = setTimeout(() => {
    if (!at.isConnected) return; const t = $("#tip"), r = at.getBoundingClientRect(); t.textContent = s.description.slice(0, 420); t.hidden = false; const w = t.offsetWidth, h = t.offsetHeight;
    t.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px"; t.style.top = (r.bottom + h + 12 > innerHeight ? r.top - h - 6 : r.bottom + 6) + "px";
  }, 380);
}
export function hideTip() { clearTimeout(timer); $("#tip").hidden = true; }
/** choose(place) runs when he picks one. */
export function pickPlace(at, title, now, choose, archive = true) {
  const m = $("#menu"), focus = document.activeElement; m.replaceChildren(el("p", {}, title)); let picked = false;
  for (const p of places()) { if (p.id === "archive") { if (!archive) continue; m.append(el("hr")); } m.append(el("button", { role: "menuitem", disabled: p.id === now, onclick: () => { picked = true; m.hidePopover(); choose(p.id); } }, p.id === "archive" ? icon("archive") : dot(p.id), p.label, p.id === now && " (now)")); }
  hideTip(); m.showPopover(); const r = at.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.right - 20, innerWidth - m.offsetWidth - 8)) + "px"; m.style.top = Math.max(8, Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8)) + "px"; $("button:enabled", m).focus();
  m.ontoggle = e => { if (e.newState === "closed" && !picked && focus?.isConnected) focus.focus(); };
}
export const menu = (s, at) => pickPlace(at, `Move ${s.name} to`, placeOf(s), to => { move(s.name, to); (card$(s.name) && $(".name", card$(s.name)) || $("#title")).focus(); });
addEventListener("DOMContentLoaded", () => $("#menu").onkeydown = e => {
  const b = [...$("#menu").querySelectorAll("button:enabled")], i = b.indexOf(document.activeElement), to = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: b.length - 1 }[e.key];
  if (to != null) { e.preventDefault(); b[(to + b.length) % b.length].focus(); }
});

// ---- keyboard: one Tab stop for all cards, arrows to walk, M to move, X to select
function keys(root) {
  const all = [...root.querySelectorAll(".card:not(.miss) .name")]; if (!all.length) return;
  (all.find(n => n.closest(".card").dataset.name === app.at) || all[0]).tabIndex = 0;
  root.onfocusin = e => { const c = e.target.closest?.(".card"); if (!c || !e.target.matches(".name")) return; root.querySelectorAll('.name[tabindex="0"]').forEach(n => n.tabIndex = -1); e.target.tabIndex = 0; app.at = c.dataset.name; };
  root.onkeydown = e => {
    if (!e.target.matches(".name") || e.ctrlKey || e.altKey || e.metaKey) return;
    const now = e.target, box = now.closest(".card"), r = box.getBoundingClientRect(), side = { ArrowLeft: -1, ArrowRight: 1 }[e.key], up = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (e.key === "m" || e.key === "M") { const s = skills().find(s => s.name === box.dataset.name); e.preventDefault(); if (s.locked) say(`${s.name} is locked. ${s.locked}`); else menu(s, box); return; }
    if (e.key === "x" || e.key === "X") { const look = app.board.choices.look; if (look === "list" || look === "cards") { const s = skills().find(s => s.name === box.dataset.name); if (s && !s.copy) { e.preventDefault(); toggleSelect(s.name, e.shiftKey); } } return; }
    if (e.key === "Home" || e.key === "End") { e.preventDefault(); all.at(e.key === "Home" ? 0 : -1).focus(); return; }
    if (!side && !up) return; e.preventDefault(); let best, far = Infinity;
    for (const n of all) {
      if (n === now) continue; const q = n.closest(".card").getBoundingClientRect(), dx = q.left - r.left, dy = q.top - r.top;
      const along = side ? dx * side : dy * up, across = side ? Math.abs(dy) : Math.abs(dx); if (along < 5) continue;
      const d = along + across * 4; if (d < far) far = d, best = n;
    }
    best?.focus();
  };
}

// ---- New topic: a pending change like the others
export function newTopic() {
  sheet("New topic", d => {
    const title = el("input", { maxLength: 40, required: true, placeholder: "Finance" }), when = el("textarea", { rows: 2, maxLength: 300, placeholder: "Taxes, invoices and money reports" }), id = el("input", { maxLength: 40, spellcheck: false, placeholder: "finance" }), bad = el("p.k-model", { role: "alert" });
    title.oninput = () => { if (!id.touched) id.value = title.value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }; id.oninput = () => id.touched = true;
    const field = (name, input, help) => el("label.field", {}, el("strong", {}, name), input, el("small", {}, help));
    d.body.append(el("p.soft", {}, "A topic is a folder of skills that agents open only when they need it. It waits in your changes until you apply."),
      field("Title", title, "What you see on the board."), field("When should agents use it?", when, "One line. Your agents read it to decide when to look here."), field("Folder name", id, "Small letters, numbers and -"), bad);
    const add = () => {
      const c = { kind: "topic", name: id.value.trim(), label: title.value.trim(), when: when.value.trim() };
      bad.textContent = !c.label ? "Write a title." : !c.when ? "Write when agents should use it." : !/^[a-z0-9][a-z0-9-]*$/.test(c.name) ? "Use only small letters, numbers and - in the folder name." : places().some(p => p.id === c.name) ? "There is already a topic with this folder name." : "";
      if (bad.textContent) return; d.close(); app.here = c.name; app.preset = null; put(c); say(`The topic ${c.label} is in your changes. You can already move skills into it.`);
    };
    d.onkeydown = e => { if (e.key === "Enter" && !e.isComposing && e.target.matches("input,textarea")) { e.preventDefault(); add(); } };
    d.foot.append(el("button.btn", { onclick: () => d.close() }, "Cancel"), el("button.btn.main", { onclick: add }, "Add the topic"));
  });
}

// ---- shared filter pills, preset header bar, and batch bar
function filterBar(scope) {
  const counts = FILTERS.map(([id, text, fn]) => [id, text, scope.filter(fn).length]);
  const nonAll = counts.slice(1).filter(([, , n]) => n > 0);
  if (!nonAll.length && app.filter === "all") return null;
  const bar = el(".filters", { role: "group", "aria-label": "Filter skills" });
  for (const [id, text, n] of counts) {
    if (id !== "all" && n === 0 && app.filter !== id) continue;
    bar.append(el("button.pill", {
      "aria-pressed": String(app.filter === id),
      onclick: () => { if (app.filter !== id) { app.filter = id; clearSelection(); redraw(); } }
    }, text, el("span.num", {}, n)));
  }
  return bar;
}

function presetBar(p) {
  const st = presetStats(p);
  const parts = [`${st.inDaily} of ${st.present} in Daily`];
  if (st.missingDaily) parts.push(`${st.missingDaily} in vault`);
  if (st.missingDisk) parts.push(`${many(st.missingDisk, "skill")} not on disk`);
  return el(".preset-bar", {},
    el(".preset-info", {},
      p.note && el("p", {}, p.note),
      el("p.soft.num", {}, parts.join(" · "))),
    el(".preset-acts", {},
      el("button.btn.main", { disabled: !st.missingDaily, onclick: () => activatePreset(p) }, "Move missing to Daily"),
      el("button.btn", { disabled: !st.canReturn, onclick: () => deactivatePreset(p) }, "Return to vault"),
      el("button.btn", { onclick: () => openPresetEditor(p) }, "Edit"),
      el("button.btn", { onclick: () => deletePreset(p) }, "Delete")));
}

function batchBar(shownNames) {
  if (!app.selected.size) return null;
  const selectable = shownNames.filter(n => app.by.has(n));
  const allPicked = selectable.length > 0 && selectable.every(n => app.selected.has(n));
  return el(".batch-bar", { role: "region", "aria-label": "Selected skills" },
    el("strong.num", {}, `${many(app.selected.size, "skill")} selected`),
    selectable.length > 0 && el("button.btn", { "data-batch": "all", onclick: () => { if (allPicked) selectable.forEach(n => app.selected.delete(n)); else selectable.forEach(n => app.selected.add(n)); redraw(); } }, allPicked ? "Unselect shown" : `Select all (${selectable.length})`),
    el("button.btn.main", { onclick: e => pickPlace(e.currentTarget, `Move ${many(app.selected.size, "skill")} to`, null, batchMove) }, "Move to…"),
    el("button.btn", { onclick: () => batchMove("archive") }, "Archive"),
    el("button.btn", { onclick: e => pickPresetForSkills([...app.selected], e.currentTarget) }, "Add to preset…"),
    el("button.btn", { "data-batch": "clear", onclick: () => { clearSelection(); redraw(); say("Selection cleared."); } }, "Clear"));
}

// ---- the looks
const inside = p => skills().filter(s => placeOf(s) === p);
const waitingFirst = list => list.sort((a, b) => !!change(b.name) - !!change(a.name));
const heading = (p, n) => el("h2", {}, dot(p.id), p.label, el("span.num", {}, n), topics().some(t => t.name === p.id) || p.id === "daily" || p.id === "archive" ? "" : el("button.bare.pen", { "aria-label": `Edit the ${p.label} index`, title: "Edit the index", onclick: () => openText({ topic: p.id }) }, icon("edit")));
export function goArchive() { app.view = "archive"; app.preset = null; clearSelection(); app.query = $("#search").value = ""; keep(); redraw(); $("#title").focus(); }
const dropArea = root => root.append(el(".drop", {}, icon("archive"), el("h2", {}, "Archive"), el("p", {}, "Drop a skill here to retire it. Nothing is deleted."), el("button.btn", { onclick: goArchive }, "Old copies")), ...inside("archive").filter(s => !s.copy).map(s => card(s)));

function syncSelected(shownNames) {
  if (!app.selected.size) return;
  const shown = new Set(shownNames);
  for (const n of [...app.selected]) if (!shown.has(n)) app.selected.delete(n);
  if (!app.selected.size) app.lastSelected = null;
}

function listOrCards(root, mode) {
  const isCards = mode === "cards";
  const title = $("#title"), activePreset = !app.query && app.preset ? presetBy(app.preset) : null;
  if (app.query) {
    const scope = skills().filter(matches), found = scope.filter(fitsFilter);
    title.replaceChildren("Found ", el("span.num", {}, found.length));
    const best = (a, b) => rank(a.name) - rank(b.name), groups = places().map(p => [p, found.filter(s => placeOf(s) === p.id).sort(best)]).filter(([, g]) => g.length).sort(([, a], [, b]) => best(a[0], b[0]));
    visibleOrder = groups.flatMap(([, g]) => g.map(s => s.name));
    syncSelected(visibleOrder);
    root.className = "board-wrap" + (app.selected.size ? " selecting" : "");
    const fb = filterBar(scope); if (fb) root.append(fb);
    if (isCards) {
      for (const [p, g] of groups) root.append(el("h3.group", {}, p.label), el(".cards", {}, g.map(s => card(s, "cards"))));
    } else {
      const wrap = el(".rows");
      for (const [p, g] of groups) wrap.append(el("h3.group", {}, p.label), ...g.map(s => card(s, "list")));
      if (groups.length) root.append(wrap);
    }
    if (!found.length) root.append(el("p.empty", {}, app.filter !== "all" ? "No matching skills have this filter. Clear the filter or try another word." : "No skill has these words. Try a shorter word, or look in the Archive."));
    const bb = batchBar(visibleOrder); if (bb) root.append(bb);
    return;
  }

  if (activePreset) {
    const scope = activePreset.skills.map(n => app.by.get(n)).filter(Boolean);
    const shown = waitingFirst([...scope.filter(fitsFilter)]);
    visibleOrder = shown.map(s => s.name);
    syncSelected(visibleOrder);
    root.className = "board-wrap" + (app.selected.size ? " selecting" : "");
    title.replaceChildren(activePreset.name + " ", el("span.num", {}, scope.length));
    root.append(presetBar(activePreset));
    const fb = filterBar(scope); if (fb) root.append(fb);
    if (shown.length) root.append(el(isCards ? ".cards" : ".rows", {}, shown.map(s => card(s, mode))));
    else if (!scope.length) root.append(el("p.empty", {}, "This preset has no skills yet. Click Edit to add skills, or drag skills onto it in the sidebar."));
    else root.append(el("p.empty", {}, "No skills in this preset match this filter."));
    const bb = batchBar(visibleOrder); if (bb) root.append(bb);
    return;
  }

  const scope = inside(app.here), shown = waitingFirst([...scope.filter(fitsFilter)]);
  visibleOrder = shown.map(s => s.name);
  syncSelected(visibleOrder);
  root.className = "board-wrap" + (app.selected.size ? " selecting" : "");
  title.replaceChildren(label(app.here) + " ", el("span.num", {}, app.filter === "all" ? scope.length : `${shown.length} of ${scope.length}`));
  if (app.here !== "daily" && !topics().some(t => t.name === app.here)) $("#tools").append(el("button.btn", { onclick: () => openText({ topic: app.here }) }, "Edit the index"));
  const fb = filterBar(scope); if (fb) root.append(fb);
  if (shown.length) root.append(el(isCards ? ".cards" : ".rows", {}, shown.map(s => card(s, mode))));
  else if (!scope.length) root.append(el("p.empty", {}, "This topic is empty. Drag a skill onto it, or open a skill and use Move to."));
  else root.append(el("p.empty", {}, "No skills here match this filter. Pick All to see every skill in this place."));
  const bb = batchBar(visibleOrder); if (bb) root.append(bb);
}

function columns(root) {
  root.className = "cols-wrap"; $("#title").textContent = "All skills";
  const allSkills = skills(), fb = filterBar(allSkills); if (fb) root.append(fb);
  const grid = el(".cols");
  for (const p of places()) {
    const c = zone(el("section.col", { "aria-label": p.label }), p.id);
    if (p.id === "archive") dropArea(c); else { const all = inside(p.id), shown = all.filter(visible), l = el("div.list"); l.dataset.scroll = p.id; l.append(...waitingFirst(shown).map(s => card(s))); c.append(heading(p, app.query || app.filter !== "all" ? `${shown.length} of ${all.length}` : all.length), l); }
    grid.append(c);
  }
  root.append(grid);
}
function map(root) {
  root.className = "map-wrap"; $("#title").textContent = "All skills";
  const allSkills = skills(), fb = filterBar(allSkills); if (fb) root.append(fb);
  const grid = el(".map");
  // Big places get a stack of their own, small ones share. The number of chip columns follows the height of the window.
  const rows = Math.max(12, Math.floor((root.parentNode.clientHeight - 96) / 24)), stacks = []; let small = null;
  for (const p of places()) {
    const all = inside(p.id), a = zone(tint(el("section.area", { "aria-label": p.label }), p.id), p.id);
    if (p.id === "archive") { a.classList.add("archive"); dropArea(a); } else { const g = el(".chips"); g.append(...all.map(s => tint(card(s), s.place))); a.append(heading(p, all.length), g); }
    const need = p.id === "archive" ? 7 : Math.ceil(all.length / 2) + 2;
    if (need > rows * .55 && p.id !== "archive") stacks.push({ cols: Math.max(2, Math.ceil(all.length / rows)), areas: [a] });
    else { if (!small || small.used + need > rows) stacks.push(small = { cols: 2, used: 0, areas: [] }); small.used += need; small.areas.push(a); }
  }
  grid.style.gridTemplateColumns = stacks.map(s => `minmax(0,${s.cols}fr)`).join(" ");
  for (const s of stacks) { for (const a of s.areas) { const g = $(".chips", a); if (g) g.style.gridTemplateColumns = `repeat(${s.cols},minmax(0,1fr))`; } grid.append(el(".stack", {}, s.areas)); }
  root.append(grid);
}
views.board = {
  label: "Board", icon: "board", search: true,
  places: () => app.board.choices.look === "list" || app.board.choices.look === "cards",
  side: () => app.board.choices.look === "list" || app.board.choices.look === "cards",
  draw(root) {
    if (!extra.usage) load("usage");
    const look = app.board.choices.look;
    if (look === "list" || look === "cards") listOrCards(root, look);
    else if (look === "columns") columns(root);
    else map(root);
    keys(root);
  }
};
let size; addEventListener("resize", () => { clearTimeout(size); size = setTimeout(() => app.board?.choices.look === "map" && app.view === "board" && redraw(), 150); });

// ---- the archive: old copies, one row for each skill
let copies = null;
export const forgetCopies = () => copies = null;
views.archive = { label: "Archive", hidden: true, places: () => views.board.places(), side: () => views.board.side(), draw(root) {
  root.className = "copies"; $("#title").textContent = "Archive";
  const leaving = inside("archive").filter(s => !s.copy); if (leaving.length) root.append(el("h3", {}, "Waiting for Apply"), ...leaving.map(s => el(".item", {}, el("p.t", {}, s.name), el("p.soft", {}, `Will move here from ${label(s.place)}.`))));
  if (!copies) { root.append(el("p.empty", {}, "Reading the archive...")); api("archive").then(r => { copies = r.copies; if (app.view === "archive") redraw(); }, e => { copies = null; root.replaceChildren(el("p.empty", {}, e.message)); }); return; }
  const by = Map.groupBy(copies.filter(c => !app.query || c.skill.toLowerCase().includes(app.query)), c => c.skill), names = [...by.keys()].sort();
  $("#title").replaceChildren("Archive ", el("span.num", {}, copies.length));
  root.append(el("p.soft", {}, copies.length ? `${many(copies.length, "old copy", "old copies")} of ${many(new Set(copies.map(c => c.skill)).size, "skill")}. Open one to restore it.` : "The archive is empty."));
  for (const n of names) {
    const all = by.get(n), here = app.by.get(n), d = el("details.group-row", { name: "copies" }, el("summary", {}, el("strong", {}, n), el("span.soft", {}, many(all.length, "copy", "copies")), el("span.soft.num", {}, all[0].date.slice(0, 10))));
    d.ontoggle = () => { if (!d.open || d.children.length > 1) return;
      d.append(here && el("p.note", {}, `${n} is in ${label(here.place)} today. Archive it first if you want an old copy back.`, all.some(c => c.batch.startsWith("updated-")) && !here.locked && el("button.btn", { onclick: () => older(n) }, "Go back to the version before an update")) || "", el("ul", {}, all.map(c => el("li", {}, el("span.num", {}, c.date), el("span", {}, c.origin), el("button.btn", { onclick: () => openText({ copy: c.code, name: n }) }, "Read"), !here && el("button.btn", { disabled: change(n)?.copy === c.code, onclick: e => pickPlace(e.currentTarget, `Restore ${n} to`, null, to => { put({ kind: "restore", copy: c.code, to, skill: n, date: c.date }); say(`${n} will be restored to ${label(to)}.`); }, false) }, change(n)?.copy === c.code ? "In your changes" : "Restore")))));
    };
    root.append(d);
  }
  if (!names.length && app.query) root.append(el("p.empty", {}, "No old copy has these words in its name."));
} };
export { topics };
