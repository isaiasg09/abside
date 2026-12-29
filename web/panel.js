// The panel beside the board: one skill to read, and the list of pending changes.
import { page } from "./md.js";
import { extra, lastUse, load } from "./data.js";
import { $, api, app, change, dot, el, goal, icon, keep, label, many, placeOf, presets, presetsOf, redraw, skills, views } from "./kit.js";
import { card$, drop, MARKS, menu, newTopic } from "./board.js";
import { openPresetEditor, toggleSkillInPreset } from "./presets.js";
import { openText } from "./editor.js";
import { fixPaths, review } from "./review.js";
import { older } from "./pages.js";

let shown = null;   // {name, version, data | error}
export function reader() {
  const r = $("#reader"), s = skills().find(s => s.name === app.open), was = r.dataset.name; r.classList.toggle("none", !s); document.body.toggleAttribute("data-reader", !!s);
  if (!s) { app.open = null; delete r.dataset.name; r.replaceChildren(el("p.empty", {}, "Click a skill to read it here."), el("p.soft", {}, "Drag it onto a place to move it, or press M on the keyboard. Nothing changes on disk until you review and apply.")); return; }
  if (!extra.usage) load("usage"); load("mentions");
  const y = r.scrollTop, waiting = change(s.name), marks = app.board.updates.badges[s.name] || [], p = app.board.paths[s.name], locked = s.locked;
  const close = () => { app.open = null; redraw(); if (!views[app.view].focus?.(s.name)) (card$(s.name) && $(".name", card$(s.name)) || $("#title")).focus(); };
  r.classList.toggle("in", !was); r.dataset.name = s.name;
  r.replaceChildren(el(".head", {}, el("h2", {}, s.name), el("button.bare", { "aria-label": "Close", onclick: close }, icon("close"))),
    el("dl", {}, el("dt", {}, "Lives in"), el("dd.at", {}, dot(s.place), label(s.place)), ...(waiting ? [el("dt", {}, "Will go to"), el("dd.at", {}, dot(goal(waiting)), label(goal(waiting)))] : []), ...(extra.usage && !s.copy ? [el("dt", {}, "Last used"), el("dd", {}, lastUse(s.name))] : [])),
    el(".acts", {}, !locked && el("button.btn", { onclick: e => menu(s, e.currentTarget) }, "Move to"), !s.copy && el("button.btn", { onclick: () => openText({ skill: s.name }) }, locked ? "Open the text" : "Edit the text"), waiting && el("button.btn", { onclick: () => drop(waiting) }, "Keep where it is")));
  if (locked) r.append(el(".note", {}, el("strong", {}, "Locked"), el("p", {}, `${locked} You can read it, but the app won't move, archive or update it.`)));
  for (const b of marks) r.append(el(".note" + (b.kind === "update" ? ".good" : b.kind === "model" || b.kind === "failed" ? ".warn" : ""), {}, el("strong", {}, MARKS[b.kind]), el("p", {}, b.text), b.kind === "update" && !locked && el("button.btn", { onclick: () => { app.view = "updates"; redraw(); } }, "See the update")));
  if (p?.show) r.append(el(".note.warn", {}, el("strong", {}, "Old folder path"), el("p", {}, `${many(p.files, "file")} still ${p.files === 1 ? "has" : "have"} the folder where this skill was before.`), p.can_fix && el("button.btn", { onclick: () => fixPaths([s.name]) }, "Fix paths"), el("button.link", { onclick: async () => { await api("fix-close", { skill: s.name }); dispatchEvent(new Event("reload")); } }, "Close this warning")));
  if (s.copy) { r.append(el("p", {}, "This is an old copy from the archive. You can read it after it is restored.")); return; }
  const inPresets = presetsOf(s.name), allPresets = presets();
  r.append(el("details", { "data-fold": "presets" },
    el("summary", {}, inPresets.length ? `In ${many(inPresets.length, "preset")}` : "Presets"),
    app.board.presets_error
      ? el("p.note.warn", {}, app.board.presets_error)
      : allPresets.length
        ? el(".preset-checks", {}, allPresets.map(p => el("label.preset-check", {},
            el("input", { type: "checkbox", checked: p.skills.includes(s.name), onchange: () => toggleSkillInPreset(s.name, p) }),
            el("span", {}, p.name))))
        : el("p.soft", {}, "No presets yet."),
    !app.board.presets_error && el("button.link", { onclick: () => openPresetEditor(null, [s.name]) }, "New preset with this skill")));
  if (extra.mentions) { const out = extra.mentions[s.name] || [], into = app.board.skills.map(x => x.name).filter(n => extra.mentions[n]?.includes(s.name)), go = n => el("li", {}, el("button.link", { onclick: () => { app.open = n; redraw(); } }, n)), both = new Set([...out, ...into]);
    r.append(el("details", {}, el("summary", {}, both.size ? `Linked with ${many(both.size, "skill")}` : "Linked with no other skill"), out.length ? [el("p.soft", {}, "Its text names"), el("ul.linked", {}, out.map(go))] : "", into.length ? [el("p.soft", {}, "Named in the text of"), el("ul.linked", {}, into.map(go))] : "", both.size ? "" : el("p.soft", {}, "Its text names no other skill, and no other skill names it."))); }
  const main = el("div"); r.append(main);
  const fill = (d, into = main) => {
    into.replaceChildren(d.pack && el("details", {}, el("summary", {}, `${many(d.inner.length, "skill")} inside`), el("p.soft", {}, d.inner.join(", "))) || "",
      el("details", {}, el("summary", {}, "Folder and source"), el("dl", {}, el("dt", {}, "Folder"), el("dd", {}, d.folder), el("dt", {}, "Source"), el("dd", {}, d.source ? el("a", { href: d.source, target: "_blank", rel: "noopener noreferrer" }, d.source.replace("https://github.com/", "")) : "Not known")), !locked && el("button.link", { onclick: () => older(s.name) }, "Go back to an older version"), d.notes && page(d.notes) || ""),
      el("details", { open: true }, el("summary", {}, "What it says"), page(d.text)));
  };
  if (shown?.name === s.name && shown.version === app.board.version) { shown.main = main; shown.data ? fill(shown.data) : main.append(el("p.note", {}, shown.error || "Reading...")); r.scrollTop = was === s.name ? y : 0; return; }
  const before = shown?.name === s.name && shown.data, mine = shown = { name: s.name, version: app.board.version, main }; before ? fill(before) : main.append(el("p.soft", {}, s.description)); if (was !== s.name) r.scrollTop = 0;
  api("skill", { skill: s.name }).then(d => mine.data = d, e => mine.error = e.message).then(() => { if (shown === mine && mine.main.isConnected) mine.data ? fill(mine.data, mine.main) : mine.main.replaceChildren(el("p.note", {}, mine.error)); if (was === s.name) r.scrollTop = y; });
}

export function tray() {
  const t = $("#tray"), n = app.changes.length; t.classList.toggle("none", !n); document.body.toggleAttribute("data-tray", !!n);
  const words = c => c.kind === "topic" ? "New topic" : c.kind === "restore" ? `Archive to ${label(c.to)}` : `${label(app.by.get(c.skill)?.place)} to ${label(goal(c))}`;
  t.replaceChildren(el("h2", {}, n ? many(n, "pending change") : "No pending changes"),
    n ? el("ul", {}, app.changes.map(c => el("li", {}, el("strong", {}, c.skill || c.label), el("span", {}, words(c)), el("button.bare", { "aria-label": `Take ${c.skill || c.label} off the list`, onclick: () => { drop(c); ($("#tray .bare") || $("#title")).focus(); } }, icon("close"))))) : el("p.soft", {}, "What you move waits here until you review it."),
    el(".go", {}, n > 1 && el("button.btn", { onclick: () => { app.changes = []; app.answers = {}; keep(); redraw(); } }, "Clear"), el("button.btn.main", { id: "review", disabled: !n, onclick: review }, "Review changes")));
}
export { newTopic };
