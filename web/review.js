// Review and Apply, Undo, Fix paths, and what to do after a stop. Each shows everything first and asks before it changes anything.
import { api, app, busy, el, keep, label, many, problem, redraw, sheet, toast } from "./kit.js";
import { settle, unsaved } from "./editor.js";
import { older } from "./pages.js";

export const bullets = lines => el("ul.bullets", {}, lines.map(l => el("li", {}, l)));
const reload = () => dispatchEvent(new Event("reload"));
const payload = () => ({ changes: app.changes, answers: app.answers });

/** Marks the words that differ between two lines. */
function compare(a, b) {
  const x = a.match(/\s+|[^\s`(),.:]+|./g) || [], y = b.match(/\s+|[^\s`(),.:]+|./g) || [], n = x.length, m = y.length, L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n; i--;) for (let j = m; j--;) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const p = [], q = []; let i = 0, j = 0;
  while (i < n || j < m) if (i < n && j < m && x[i] === y[j]) p.push(x[i++]), q.push(y[j++]); else if (j >= m || i < n && L[i + 1][j] >= L[i][j + 1]) p.push(el("mark", {}, x[i++])); else q.push(el("mark", {}, y[j++]));
  return [p, q];
}
export function beforeAfter(old, now) {
  const [p, q] = old != null && now != null && old !== now ? compare(old, now) : [[old], [now]];
  return el(".lines", {}, old != null && el(now == null ? ".gone" : ".old", {}, el("span", {}, now == null ? "Goes" : old === now ? "Stays" : "Now"), el("span", {}, p)), now != null && now !== old && el(".new", {}, el("span", {}, old == null ? "New" : "After"), el("span", {}, q)));
}

let opening = false;
export async function review() {
  if (opening || !app.changes.length) return; const text = unsaved(); if (text && app.changes.some(c => text.topic ? c.kind !== "topic" : c.skill === text.skill) && !await settle(text.topic ? `The changes you want to apply can also change the ${text.name}, and your text there isn't saved yet.` : `${text.skill} is in the changes you want to apply, and its text isn't saved yet.`)) return; opening = true;
  let plan = null, files = null, before = null, note = null, turn = 0, editing = null, draft = null, checking = true; const list = () => plan.lines.filter(l => l.kind !== "note");
  sheet("Review changes", d => {
    d.done = () => { opening = false; redraw(); if (!app.changes.length) document.querySelector("#title").focus(); };
    async function load(changed) {
      const mine = ++turn; checking = true; d.foot.querySelector(".main")?.setAttribute("disabled", "");
      try { const p = await api("review", payload()); if (mine !== turn) return; if (changed && plan) before = new Set(plan.lines.map(l => l.key + l.old)); plan = p; checking = false; }
      catch (e) { if (mine !== turn) return; plan = null; d.body.replaceChildren(problem(e.message)); d.foot.replaceChildren(el("button.btn", { onclick: () => d.close() }, "Back to the board")); return; }
      draw(); if (!files || changed) loadFiles();
    }
    const loadFiles = () => { files = null; api("review-paths", payload()).then(r => files = r.files, e => files = e.message).then(() => plan && draw()); };
    const answer = (l, a) => { a ? app.answers[l.key] = a : delete app.answers[l.key]; editing = draft = null; keep(); show(l); draw(); load(); };
    const show = l => { const a = app.answers[l.key]; if (l.kind === "add") return; l.open = l.kind === "ask" && !a; l.final = !a ? l.kind === "ask" ? l.old : l.new : a.do === "remove" ? null : a.do === "keep" ? l.old : a.text; };   // at once, the server confirms it
    const suggestion = l => l.new == null ? { do: "remove" } : { do: "text", text: l.new };

    function edit(l) {
      const text = el("textarea", { rows: 3, value: draft?.text ?? (l.kind === "add" ? l.text : l.final ?? l.new ?? l.old), "aria-label": "The new line" }), part = l.kind === "add" && el("select", { "aria-label": "Section. The app only guesses it", title: "The app only guesses the section. Choose another if it is wrong." }, l.parts.map(p => el("option", { value: p, selected: p === (draft?.part ?? l.part) }, p)));
      const done = () => { const v = text.value.replace(/\s*\n\s*/g, " ").trim(); if (!v) { text.focus(); return; } answer(l, l.kind === "add" ? { text: v, part: part.value } : { do: "text", text: v }); };
      text.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); done(); } if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); editing = draft = null; draw(); } };
      const type = () => draft = { text: text.value, part: part?.value, at: [text.selectionStart, text.selectionEnd] }; text.oninput = text.onselect = type; if (part) part.onchange = type;   // the dialog is drawn again when the search ends
      setTimeout(() => { if (!text.isConnected || part && document.activeElement === part) return; text.focus(); if (draft) text.setSelectionRange(...draft.at); });
      return el(".field", {}, text, part && el("label.field", {}, el("small", {}, "Section of the index"), part), el(".choices", {}, el("button.btn.main", { onclick: done }, "Use this text"), el("button.btn", { onclick: () => { editing = draft = null; draw(); } }, "Cancel")));
    }
    function line(l) {
      const a = app.answers[l.key], box = el(".box", {}), pick = (text, on, fn) => el("button.btn", { "aria-pressed": String(!!on), onclick: fn }, text); box.dataset.key = l.key;
      box.classList.toggle("todo", l.open); const fresh = before && !before.has(l.key + l.old); if (fresh) box.classList.add("new");
      box.append(el("p.soft", {}, fresh && el("strong", {}, "New since you looked. "), `${l.index} index, line ${l.line}`, l.kind === "add" ? `, section ${l.part}` : ""), l.kind === "add" && l.final == null ? el("p", {}, "No line is added, so agents won't find it in this index. Health will remind you.") : beforeAfter(l.old, l.open ? l.new : l.final));
      if (editing === l.key) { box.append(edit(l)); return box; }
      const taken = a?.do === "remove" ? (l.new == null ? "ok" : "remove") : a?.do === "keep" ? "keep" : a?.do === "text" ? (a.text === l.new ? "ok" : "text") : l.kind === "add" && a ? "text" : l.open ? null : "ok";
      box.append(el(".choices", { role: "group", "aria-label": "What to do with this line" }, pick(l.kind === "ask" ? "Accept" : "As suggested", taken === "ok", () => answer(l, l.kind === "ask" ? suggestion(l) : null)), pick("Edit", taken === "text", () => { editing = l.key; draft = null; draw(); }),
        l.new != null && pick(l.kind === "add" ? "Don't add a line" : "Remove line", taken === "remove", () => answer(l, { do: "remove" })), l.kind !== "add" && pick("Leave as it is", taken === "keep", () => answer(l, { do: "keep" }))));
      return box;
    }
    function draw() {
      const y = d.body.scrollTop, at = document.activeElement?.closest?.("[data-key]")?.dataset.key, word = document.activeElement?.textContent, asks = plan.lines.filter(l => l.kind === "ask"), auto = plan.lines.filter(l => l.kind === "auto" || l.kind === "add"), notes = plan.lines.filter(l => l.kind === "note"), open = asks.filter(l => l.open), named = plan.cards.filter(c => c.projects.length);
      d.head.textContent = `Review ${many(app.changes.length, "change")}`;
      d.body.replaceChildren(...[note && problem(note), ...plan.problems.map(problem),
        ...plan.cards.map(c => el(".box", {}, el("h2", {}, c.title), bullets(c.does))),
        asks.length && el(".section", {}, el("h3", {}, open.length ? `${many(open.length, "line")} in your indexes ${open.length === 1 ? "needs" : "need"} your answer` : "Your answers"), open.length > 0 && el("button.btn", { onclick: () => { for (const l of open) { app.answers[l.key] = suggestion(l); show(l); } keep(); draw(); load(); } }, "Accept all suggestions")),
        asks.length && el("p.soft", {}, "Indexes are the lists your agents read to find a skill. These lines name more than one skill, so check that each one still makes sense. A wrong line loses no files, but an agent may not find the skill. Undo puts the lines back too."),
        ...asks.map(line),
        auto.length && el(".section", {}, el("h3", {}, `${many(auto.length, "line")} that ${auto.length === 1 ? "changes" : "change"} by ${auto.length === 1 ? "itself" : "themselves"}`)), ...auto.map(line),
        named.length && el(".section", {}, el("h3", {}, "Projects that name these skills")), ...named.map(c => el(".box", {}, el("p", {}, `${c.skill} is named here. Nothing in your projects changes, so check if they still find it.`), bullets(c.projects.map(p => `${p.file}, line ${p.line}: ${p.text}`)))),
        el(".section", {}, el("h3", {}, "Folder paths inside skills")), typeof files === "string" ? problem(files) : !files ? el("p.soft", { role: "status" }, "Searching the text of your skills...") : !files.length ? el("p.soft", {}, "No skill has a path that will be wrong.") : el(".box", {}, el("p", {}, `${many(files.length, "file")} will still have the old folder. After Apply, use Fix paths on the skill to correct the ones that can be corrected.`), el("details", {}, el("summary", {}, "Show the files"), bullets(files.map(f => `${f.id}${f.hand ? ". " + f.hand : ""}`)))),
        notes.length && el("details", {}, el("summary", {}, `${many(notes.length, "line")} where the name may be just a word`), el("p.soft", {}, "Nothing happens to these."), bullets(notes.map(l => `${l.index} index, line ${l.line}: ${l.old}`)))].filter(Boolean));
      d.body.scrollTop = y; const box = at && d.body.querySelector(`[data-key="${CSS.escape(at)}"]`); if (box && editing !== at) ([...box.querySelectorAll("button")].find(b => b.textContent === word) || box.querySelector("button"))?.focus({ preventScroll: true });
      const go = el("button.btn.main", { disabled: !!(open.length || plan.problems.length || editing || checking), onclick: apply }, "Apply");
      d.foot.replaceChildren(el("p.say", { role: "status" }, plan.problems.length ? "Solve the problems above first." : open.length ? `${many(open.length, "answer")} left.` : "Everything is backed up first. You can undo it."), el("button.btn", { onclick: () => d.close() }, "Back to the board"), go);
    }
    async function apply() {
      const names = plan.cards.map(c => c.title), seen = plan.seen, moved = plan.cards.filter(c => c.skill).map(c => c.skill);
      try { await busy(d, "Backing up, then moving. Keep this window open.", () => api("apply", { ...payload(), seen })); }
      catch (e) {
        if (e.kind === "changed") { note = "Something changed on disk while you were reading, so nothing was applied. Your answers are kept. Look at the lines marked new, then press Apply again."; await load(true); d.body.scrollTop = 0; return; }
        reload(); if (e.kind === "by hand") { d.close(); return; } note = e.message; await load(); d.body.scrollTop = 0; return;
      }
      app.changes = []; app.answers = {}; keep(); d.close(); reload(); done(names, moved);
    }
    d.body.append(el("p.soft", { role: "status" }, "Checking what each change needs...")); load();
  }, { wide: true });
}
function done(names, moved) {
  toast(names.length === 1 ? "Done" : `${names.length} changes done`, names, { acts: [["Undo", undo]] });
  app.fix = moved; app.jobs.paths = { running: true };   // the board says when their old paths were counted
}

/** An installed update has its own way back, because the old version is a copy in the archive. */
const updated = d => { const names = app.board.updates.plan.filter(p => p.installed).map(p => p.name); return names.length ? el(".note", {}, el("p", {}, `This button doesn't undo updates. To go back to the version before an update:`), el(".choices", {}, names.map(n => el("button.btn", { onclick: () => { d.close(); older(n); } }, n)))) : ""; };
export function undo() {
  sheet("Undo the last change", async d => {
    d.body.append(el("p.soft", {}, "Looking at what can go back..."));
    const back = el("button.btn", { onclick: () => d.close() }, "Cancel"); d.foot.append(back);
    const show = async note => {
      try {
        const p = await api("undo"); if (!p.title) { d.body.replaceChildren(el("p", {}, "There is nothing to undo."), updated(d)); return; }
        d.body.replaceChildren(...[note && problem(note), el("h2", {}, p.title), el("p", {}, "This will happen:"), bullets(p.does), updated(d)].filter(Boolean));
        const go = el("button.btn.main", { onclick: async () => {
          try { await busy(d, "Putting it back. Keep this window open.", () => api("undo", { seen: p.seen })); d.close(); toast("Undone", [p.title], { sure: true }); }
          catch (e) { e.kind === "changed" ? await show("Something changed on disk in the meantime. Look again, then press Undo.") : d.body.replaceChildren(problem(e.message)); if (e.kind !== "changed") go.remove(); }
          reload();
        } }, "Undo"); d.foot.replaceChildren(back, go); go.focus();
      } catch (e) { d.body.replaceChildren(problem(e.message)); }
    };
    await show();
  });
}

export function fixPaths(skills) {
  const skip = new Set();
  sheet("Fix paths", d => {
    const show = async note => {
      let p; try { p = await api("fix-preview", { skills, skip: [...skip] }); } catch (e) { d.body.replaceChildren(problem(e.message)); d.foot.replaceChildren(el("button.btn", { onclick: () => d.close() }, "Close")); return; }
      const can = p.files.filter(f => !f.hand), hand = p.files.filter(f => f.hand || f.short.length);
      d.body.replaceChildren(...[note && problem(note), el("p", {}, `These files still have the old folder of ${skills.join(", ")}. Only the path changes, the rest of each file stays the same.`),
        p.others.length && el(".note.warn", {}, el("p", {}, `This also edits files of other skills: ${p.others.join(", ")}.`)), can.length > 0 && el(".note", {}, el("p", {}, "The daily check will see these as your own edits. Later updates of these skills will wait for you to look at them.")),
        ...can.map(f => el(".box", {}, el("label.choices", {}, el("input", { type: "checkbox", checked: !skip.has(f.id), onchange: e => { e.target.checked ? skip.delete(f.id) : skip.add(f.id); show(); } }), el("strong", {}, f.id)), !skip.has(f.id) && f.lines.map(l => el("div", {}, el("p.soft", {}, `Line ${l.line}`), beforeAfter(l.old, l.new))))),
        hand.length && el(".section", {}, el("h3", {}, "To fix by hand")), ...hand.map(f => el(".box", {}, el("strong", {}, f.id), el("p.soft", {}, f.hand || "Short paths, which can mean a folder of a project."), bullets(f.short.map(s => `Line ${s.line}: ${s.old}`))))].filter(Boolean));
      const n = can.length - skip.size;
      d.foot.replaceChildren(el("button.btn", { onclick: () => d.close() }, "Cancel"), el("button.btn.main", { disabled: !n, onclick: async () => {
        try { await busy(d, "Backing up, then fixing.", () => api("fix", { skills, skip: [...skip], seen: p.seen })); d.close(); toast("Paths fixed", [`${many(n, "file")} changed.`], { acts: [["Undo", undo]] }); }
        catch (e) { await show(e.kind === "changed" ? "One of the files changed in the meantime. Look again, then press Fix." : e.message); d.body.scrollTop = 0; }
        reload();
      } }, `Fix ${many(n, "file")}`));
    };
    d.body.append(el("p.soft", {}, "Searching the text of your skills...")); show();
  }, { wide: true });
}

// ---- the app or the PC stopped in the middle of a change
let stopped = null;
export function recovery() {
  const u = app.board.unfinished; if (!u) { stopped?.close(); stopped = null; return; }
  if (stopped?.dataset.id === u.id + u.status) return; stopped?.close();
  const hand = u.status === "by hand";
  stopped = sheet(hand ? "This change needs your hand" : "The last change stopped halfway", d => {
    d.body.append(el("h2", {}, u.title), el("p", {}, hand ? "The app stopped so it wouldn't overwrite newer work. It won't change anything else until this is solved." : "The app or the PC closed before it was finished. Choose what to do. Nothing else can change until then."), hand && u.why && problem(u.why) || "",
      hand ? el("p", {}, "The easy way: ask an agent to read WHAT-CHANGED.txt in this folder and put the skills right.") : bullets(["Finish: does the steps that are missing.", "Go back: puts everything as it was before."]), el("p.soft", {}, `Backup folder: ${u.folder}`));
    const run = choice => async () => {
      try { await busy(d, choice === "finish" ? "Finishing..." : "Going back...", () => api("recover", { choice })); toast(choice === "finish" ? "The change is finished" : "Everything is back as it was", [u.title], { sure: true }); if (choice === "finish") { app.changes = []; app.answers = {}; keep(); } }
      catch (e) { d.body.querySelector(".note.warn")?.remove(); d.body.prepend(problem(e.message)); }
      reload();
    };
    if (hand) d.foot.append(el("button.btn.main", { onclick: async () => { await busy(d, "One moment...", () => api("by-hand", {})); reload(); } }, "I solved it by hand"));
    else d.foot.append(...[u.choices.includes("back") && el("button.btn", { onclick: run("back") }, "Go back"), u.choices.includes("finish") && el("button.btn.main", { onclick: run("finish") }, "Finish")].filter(Boolean));
  }, { stay: true });
  stopped.dataset.id = u.id + u.status;
}
export { label };
