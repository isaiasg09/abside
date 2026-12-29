// Presets: named bundles of skills that stage safe pending moves into Daily and return them to their vault topics.
import { $, api, app, busy, change, dot, el, icon, keep, label, many, placeOf, places, presetBy, presets, redraw, say, sheet, toast } from "./kit.js";
import { drop, put } from "./board.js";

const isVaultPlace = id => Boolean(id && id !== "daily" && id !== "archive" && places().some(p => p.id === id));
const was = n => n === 1 ? "was" : "were";
const is = n => n === 1 ? "is" : "are";
let saveQueue = Promise.resolve();
const enqueue = fn => (saveQueue = saveQueue.then(fn, fn));
const refreshing = new Map(), ownRefreshed = new Map();
async function writePreset(path, payload) {
  app.presetWrites++;
  try { const res = await api(path, payload); app.presetWrites++; app.board.presets = res.presets; return res; }
  catch (e) { app.presetWrites++; throw e; }
}

export function presetStats(p) {
  let present = 0, inDaily = 0, missingDaily = 0, canReturn = 0, noHome = 0, missingDisk = 0, locked = 0;
  for (const name of p.skills) {
    const s = app.by.get(name);
    if (!s) { missingDisk++; continue; }
    present++;
    if (s.locked) locked++;
    const at = placeOf(s);
    if (at === "daily") {
      inDaily++;
      if (!s.locked) {
        if (change(name)?.to === "daily" || isVaultPlace(p.homes?.[name])) canReturn++;
        else noHome++;
      }
    } else if (!s.locked && change(name)?.kind !== "archive") {
      missingDaily++;
    }
  }
  return { total: p.skills.length, present, inDaily, missingDaily, canReturn, noHome, missingDisk, locked };
}

export function activatePreset(p) {
  // Refresh remembered vault topics from current disk places before staging moves to Daily.
  const freshHomes = {};
  let homesChanged = false;
  for (const name of p.skills) {
    const s = app.by.get(name);
    if (s && s.place !== "daily" && s.place !== "archive") {
      freshHomes[name] = s.place;
      if (p.homes?.[name] !== s.place) homesChanged = true;
    }
  }
  if (homesChanged) {
    p.homes = { ...(p.homes || {}), ...freshHomes };
    if (!app.board.presets_error) {
      const pid = p.id;
      const job = enqueue(async () => {
        const cur = presetBy(pid);
        if (!cur) return null;
        try {
          const from = cur.rev || 1;
          const res = await writePreset("preset-save", { id: cur.id, base: from, name: cur.name, note: cur.note, skills: cur.skills, homes: { ...(cur.homes || {}), ...freshHomes } });
          ownRefreshed.set(pid, { from, to: res.preset.rev });
          redraw();
          return res.preset.rev;
        } catch (e) { toast("Could not update preset topics", [e.message], { bad: true }); return null; }
        finally { if (refreshing.get(pid) === job) refreshing.delete(pid); }
      });
      refreshing.set(pid, job);
    }
  }

  let staged = 0, keptInDaily = 0, archived = 0, already = 0, locked = 0, missing = 0;
  for (const name of p.skills) {
    const s = app.by.get(name);
    if (!s) { missing++; continue; }
    if (s.locked) { locked++; continue; }
    const c = change(name);
    if (c && c.kind === "archive") { archived++; continue; }
    if (s.place === "daily" && c && c.kind === "move") { drop(c); keptInDaily++; continue; }
    if (placeOf(s) === "daily") { already++; continue; }
    put({ kind: "move", skill: name, to: "daily" });
    staged++;
  }
  const lines = [];
  if (staged) lines.push("Nothing changed on disk yet. Open Review changes to apply.");
  if (keptInDaily) lines.push(`${many(keptInDaily, "pending move")} away from Daily ${was(keptInDaily)} cancelled.`);
  if (archived) lines.push(`${many(archived, "skill")} waiting for Archive ${was(archived)} left as-is.`);
  if (already && !staged && !keptInDaily) lines.push(`${already === 1 ? "1 skill is" : `All ${many(already, "skill")} are`} already in Daily.`);
  if (locked) lines.push(`${many(locked, "locked skill")} ${was(locked)} skipped.`);
  if (missing) lines.push(`${many(missing, "skill")} ${is(missing)} not installed right now.`);
  const title = staged ? `${p.name}: ${many(staged, "skill")} will move to Daily`
    : keptInDaily ? `${p.name}: ${many(keptInDaily, "skill")} will stay in Daily`
    : `${p.name}: nothing to move`;
  toast(title, lines, { sure: true });
  say(title);
}

export function deactivatePreset(p) {
  let staged = 0, cancelled = 0, noHome = 0, locked = 0;
  for (const name of p.skills) {
    const s = app.by.get(name);
    if (!s) continue;
    if (s.locked) { locked++; continue; }
    const c = change(name);
    if (c && c.kind === "move" && c.to === "daily") { drop(c); cancelled++; continue; }
    if (placeOf(s) === "daily") {
      const home = p.homes?.[name];
      if (isVaultPlace(home)) { put({ kind: "move", skill: name, to: home }); staged++; }
      else noHome++;
    }
  }
  const lines = [];
  if (staged) lines.push("Nothing changed on disk yet. Open Review changes to apply.");
  if (cancelled) lines.push(`${many(cancelled, "pending move")} to Daily ${was(cancelled)} taken off your list.`);
  if (noHome) lines.push(`${many(noHome, "skill")} stayed in Daily because ${noHome === 1 ? "it has" : "they have"} no remembered vault topic. Move ${noHome === 1 ? "it" : "them"} by hand if you want.`);
  if (locked) lines.push(`${many(locked, "locked skill")} ${was(locked)} skipped.`);
  const title = staged ? `${p.name}: ${many(staged, "skill")} will return to the vault`
    : cancelled ? `${p.name}: pending moves were cleared`
    : `${p.name}: no skills to return`;
  toast(title, lines, { sure: true });
  say(title);
}

export function addSkillsToPreset(p, names) {
  const pid = p.id;
  return enqueue(async () => {
    const cur = presetBy(pid);
    if (!cur) return;
    const added = names.filter(n => !cur.skills.includes(n));
    if (!added.length) { toast(cur.name, ["Those skills are already in this preset."], { sure: true }); return; }
    try {
      await writePreset("preset-save", { id: cur.id, base: cur.rev || 1, name: cur.name, note: cur.note, skills: [...cur.skills, ...added], homes: cur.homes });
      redraw();
      const title = `Added ${many(added.length, "skill")} to ${cur.name}`;
      toast(title, [], { sure: true }); say(title);
    } catch (e) { toast("Could not update preset", [e.message], { bad: true }); }
  });
}

export function toggleSkillInPreset(skillName, p) {
  const pid = p.id;
  return enqueue(async () => {
    const cur = presetBy(pid);
    if (!cur) return;
    const has = cur.skills.includes(skillName);
    const next = has ? cur.skills.filter(n => n !== skillName) : [...cur.skills, skillName];
    try {
      await writePreset("preset-save", { id: cur.id, base: cur.rev || 1, name: cur.name, note: cur.note, skills: next, homes: cur.homes });
      redraw();
      say(has ? `Removed ${skillName} from ${cur.name}.` : `Added ${skillName} to ${cur.name}.`);
    } catch (e) { toast("Could not update preset", [e.message], { bad: true }); }
  });
}

export function openPresetEditor(existing = null, initialSkills = null) {
  if (app.board.presets_error) { toast("Presets can't be changed right now", [app.board.presets_error], { bad: true }); return; }
  sheet(existing ? `Edit ${existing.name}` : "New preset", d => {
    const picked = new Set(existing ? existing.skills : initialSkills || []);
    const nameIn = el("input", { maxLength: 60, required: true, value: existing?.name || "", placeholder: "Frontend Sprint", "data-first": true });
    const noteIn = el("input", { maxLength: 240, value: existing?.note || "", placeholder: "Optional short note, e.g. UI design and Tailwind work" });
    const filterIn = el("input", { type: "search", placeholder: "Filter skills...", "aria-label": "Filter skills", autocomplete: "off", spellcheck: false });
    const countEl = el("span.num.soft");
    const bad = el("p.k-model", { id: "preset-err", role: "alert" });
    const listEl = el("div.pick-list", { role: "group", "aria-label": "Skills in this preset" });

    const allSkills = [...app.board.skills].sort((a, b) => a.name.localeCompare(b.name));
    const known = new Set(allSkills.map(s => s.name));
    const missing = [...picked].filter(n => !known.has(n)).sort();

    const drawList = () => {
      const q = filterIn.value.trim().toLowerCase();
      countEl.textContent = `${many(picked.size, "skill")} selected`;
      const rows = [];
      for (const n of missing) {
        if (q && !n.toLowerCase().includes(q)) continue;
        const cb = el("input", { type: "checkbox", checked: picked.has(n), onchange: () => { cb.checked ? picked.add(n) : picked.delete(n); countEl.textContent = `${many(picked.size, "skill")} selected`; } });
        rows.push(el("label.pick-row", {}, cb, el("strong.pick-name", {}, n), el("span.soft", {}, "Not on disk")));
      }
      for (const s of allSkills) {
        if (q && !(s.name + " " + s.description).toLowerCase().includes(q)) continue;
        const cb = el("input", { type: "checkbox", checked: picked.has(s.name), onchange: () => { cb.checked ? picked.add(s.name) : picked.delete(s.name); countEl.textContent = `${many(picked.size, "skill")} selected`; } });
        rows.push(el("label.pick-row", {}, cb, el("strong.pick-name", {}, s.name), el("span.pick-place", {}, dot(s.place), label(s.place))));
      }
      listEl.replaceChildren(...(rows.length ? rows : [el("p.empty", {}, "No skills match that filter.")]));
    };

    const placePick = el("select", { "aria-label": "Pick a place to add all its skills" },
      ...places().filter(p => p.id !== "archive").map(p => el("option", { value: p.id }, p.label)));
    const quick = el(".pick-quick", {},
      el("button.btn", { onclick: () => { for (const s of app.board.skills) if (placeOf(s) === "daily") picked.add(s.name); drawList(); } }, "Add all in Daily"),
      el(".pick-from", {}, placePick, el("button.btn", { onclick: () => { for (const s of app.board.skills) if (placeOf(s) === placePick.value) picked.add(s.name); drawList(); } }, "Add place")),
      el("button.btn", { onclick: () => { picked.clear(); drawList(); } }, "Clear"));

    filterIn.oninput = drawList;
    const field = (title, input, help) => el("label.field", {}, el("strong", {}, title), input, help && el("small", {}, help));
    d.body.append(
      el("p.soft", {}, "A preset is a reusable bundle of skills. Activating it stages moves to Daily without touching disk until you Review and Apply."),
      el(".preset-fields", {}, field("Preset name", nameIn), field("Note (optional)", noteIn)),
      quick,
      el(".pick-bar", {}, filterIn, countEl),
      listEl,
      bad);
    drawList();

    const save = async () => {
      const name = nameIn.value.trim();
      bad.textContent = !name ? "Write a name for this preset." : "";
      nameIn.setAttribute("aria-invalid", String(Boolean(bad.textContent)));
      if (bad.textContent) { nameIn.setAttribute("aria-describedby", "preset-err"); nameIn.focus(); return; }
      nameIn.removeAttribute("aria-describedby");
      try {
        const res = await busy(d, "Saving...", async () => {
          let base = existing?.rev || 1, homes = existing?.homes || {};
          if (existing) {
            if (refreshing.has(existing.id)) await refreshing.get(existing.id);
            const own = ownRefreshed.get(existing.id), cur = presetBy(existing.id);
            if (own && own.from === base && cur?.rev === own.to) { base = own.to; homes = cur.homes || homes; }
          }
          const payload = { id: existing?.id || null, name, note: noteIn.value.trim(), skills: [...picked], homes };
          if (existing) payload.base = base;
          return await writePreset("preset-save", payload);
        });
        if (!existing) { app.preset = res.preset.id; app.view = "board"; app.query = ""; const q = $("#search"); if (q) q.value = ""; }
        d.close(); keep(); redraw();
        say(existing ? `Saved preset ${res.preset.name}.` : `Created preset ${res.preset.name}.`);
      } catch (e) { bad.textContent = e.message; nameIn.setAttribute("aria-invalid", "true"); nameIn.setAttribute("aria-describedby", "preset-err"); }
    };
    d.onkeydown = e => { if (e.key === "Enter" && !e.isComposing && e.target.matches("input:not([type=search]):not([type=checkbox])")) { e.preventDefault(); save(); } };
    d.foot.append(el("button.btn", { onclick: () => d.close() }, "Cancel"), el("button.btn.main", { onclick: save }, existing ? "Save preset" : "Create preset"));
  }, { wide: true });
}

export function deletePreset(p) {
  sheet("Delete preset", d => {
    const bad = el("p.k-model", { role: "alert" });
    d.body.append(el("p", {}, `Delete "${p.name}"?`), el("p.soft", {}, "This only deletes the preset list (there is no Undo for deleting a preset). None of your skills will be moved or deleted."), bad);
    const go = async () => {
      try {
        await busy(d, "Deleting...", async () => {
          let base = p.rev || 1;
          if (refreshing.has(p.id)) await refreshing.get(p.id);
          const own = ownRefreshed.get(p.id), cur = presetBy(p.id);
          if (own && own.from === base && cur?.rev === own.to) base = own.to;
          const res = await writePreset("preset-delete", { id: p.id, base });
          ownRefreshed.delete(p.id);
          return res;
        });
        if (app.preset === p.id) app.preset = null;
        d.close(); keep(); redraw(); say(`Deleted preset ${p.name}.`);
      } catch (e) { bad.textContent = e.message; }
    };
    d.foot.append(el("button.btn", { onclick: () => d.close(), "data-first": true }, "Cancel"), el("button.btn.main", { onclick: go }, "Delete preset"));
  });
}

export function pickPresetForSkills(names, at) {
  if (app.board.presets_error) { toast("Presets can't be changed right now", [app.board.presets_error], { bad: true }); return; }
  const list = presets();
  if (!list.length) { openPresetEditor(null, names); return; }
  const m = $("#menu"), focus = document.activeElement;
  m.replaceChildren(el("p", {}, `Add ${many(names.length, "skill")} to preset`));
  let picked = false;
  for (const p of list) {
    m.append(el("button", { role: "menuitem", onclick: () => { picked = true; m.hidePopover(); addSkillsToPreset(p, names); } }, icon("preset"), p.name, el("span.soft.num.menu-count", {}, `${p.skills.length}`)));
  }
  m.append(el("hr"), el("button", { role: "menuitem", onclick: () => { picked = true; m.hidePopover(); openPresetEditor(null, names); } }, icon("plus"), "New preset from selection"));
  m.showPopover();
  const r = at.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8)) + "px";
  $("button:enabled", m)?.focus();
  m.ontoggle = e => { if (e.newState === "closed" && !picked && focus?.isConnected) focus.focus(); };
}

export function openPresetsSheet() {
  sheet("Presets", d => {
    const list = presets();
    if (app.board.presets_error) {
      d.body.append(el(".note.warn", { role: "alert" }, el("p", {}, app.board.presets_error)));
    } else if (!list.length) {
      d.body.append(el("p.soft", {}, "No presets yet. Group skills you often use together so you can move them into Daily in one click."));
    } else {
      for (const p of list) {
        const st = presetStats(p);
        d.body.append(el(".item", {},
          el("p.t", {}, p.name, " ", el("span.soft.num", {}, `${st.inDaily}/${st.total} in Daily`)),
          p.note && el("p.soft", {}, p.note),
          el(".btns", {},
            el("button.btn.main", { disabled: !st.missingDaily, onclick: () => { d.close(); activatePreset(p); } }, "Move missing to Daily"),
            el("button.btn", { disabled: !st.canReturn, onclick: () => { d.close(); deactivatePreset(p); } }, "Return to vault"),
            el("button.btn", { onclick: () => { d.close(); openPresetEditor(p); } }, "Edit"),
            el("button.btn", { onclick: () => { d.close(); deletePreset(p); } }, "Delete"))));
      }
    }
    d.foot.append(el("button.btn", { disabled: !!app.board.presets_error, onclick: () => { d.close(); openPresetEditor(); } }, icon("plus"), "New preset"), el("button.btn.main", { onclick: () => d.close(), "data-first": true }, "Done"));
  }, { wide: true });
}
