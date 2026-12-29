// Updates and Health: what needs a look, and the buttons to solve it.
import { $, api, app, busy, dot, el, icon, label, many, problem, redraw, sheet, toast, views } from "./kit.js";
import { open } from "./board.js";
import { bullets, fixPaths, undo } from "./review.js";

const reload = () => dispatchEvent(new Event("reload"));
const skillLink = name => app.by.has(name) ? el("button.link", { onclick: () => open(name) }, name) : name;
const STATUS = { SAFE: ["ok", "check", "Safe"], LOOK: ["care", "model", "Look first"], BLOCKED: ["no", "lock", "Blocked"], SAME: ["ok", "check", "Already the same"] };
const HELP = { SAFE: "Only text, and nothing of yours changes. Your daily check installs this one by itself, or you can do it now.", LOOK: "The daily check won't install this one. You decide, for these reasons:", BLOCKED: "Nothing will change. Your version stays as it is. If you want what is new, ask an agent to join the two versions.", SAME: "What you have is the same as the new version." };

/** The words of update.py and check.py, said for a person. What isn't known here is shown as it came. */
const PLAIN = [[/^(?:.*?: )?our fix and the new version clash in (.+)$/, "You and the author changed the same lines in $1."], [/^(?:.*?: )?we added (.+) and the new version has its own$/, "You added $1, and the new version has a different file with that name."], [/^(?:.*?: )?we fixed (.+), but the new version removed it$/, "You changed $1, and the new version doesn't have that file anymore."],
  [/^keeps our changes in (.+)$/, "Your own changes stay in $1."], [/^keeps (\d+) file\(s\) only we have$/, "$1 of your own files stay."], [/^drops our version of (\d+) file\(s\): (.+)$/, "Replaces $1 files that you changed: $2."], [/^(\d+) file\(s\) our copy never had stay out: (.+)$/, "$1 new files are left out, because your copy never had them: $2."],
  [/^(new|changed) script: (.+)$/, "It has a $1 script that agents can run: $2."], [/^program or packed file: (.+)$/, "It has a program or a packed file: $1."], [/^hooks or settings file: (.+)$/, "It changes hooks or settings: $1."], [/^will download a newer program: (.+)$/, "It downloads a newer program: $1."], [/^different skill name: .*$/, "The skill has another name in the new version."], [/^.*(URLError|RemoteDisconnected|Timeout|ConnectionError).*$/i, "The website didn't answer. The next check tries again."], [/^([^:]+): ((?:[\w./-]+\.\w+(?:, )?)+(?: \+\d+)?)$/, "The new version adds text about: $1. In $2."]];
const plain = t => { for (const [from, to] of PLAIN) if (from.test(t)) return t.replace(from, to); return t; };

export const updateCount = () => app.board.updates.plan.filter(p => !p.installed && p.status !== "SAME").length;
views.updates = { label: "Updates", icon: "updates", count: updateCount, draw(root) {
  root.className = "page"; const u = app.board.updates, job = app.jobs.check || {}, running = job.running || u.checking; $("#title").textContent = "Updates";
  $("#tools").append(el("button.btn", { disabled: running, onclick: async () => { app.jobs.check = { running: true }; redraw(); try { await api("check", {}); } catch (e) { toast("The check didn't start", [e.message], { bad: true }); } } }, running ? "Checking..." : "Check now"));
  root.append(el("p.soft", {}, running ? "Looking for new versions. This can take a few minutes. You can keep working." : u.checked ? `Last check: ${u.checked}. The button only looks. Your daily check also installs the ones marked Safe. The others wait for you.` : "No check yet. The button only looks, it installs nothing."));
  if (!running && job.error) root.append(problem(job.error)); if (u.problem) root.append(problem(u.problem)); if (u.news) root.append(el(".note", {}, u.news));
  const rows = u.plan.filter(p => p.status !== "SAME" || p.installed); root.append(el("h2", {}, "New versions"));
  if (!rows.length) root.append(el("p.soft", {}, "Nothing new."));
  for (const p of rows) { const [cls, i, word] = p.installed ? ["ok", "check", "Already installed"] : STATUS[p.status] || ["no", "failed", p.status];
    root.append(el(".item", {}, el("p.t", {}, skillLink(p.name)), el("p", {}, el("span.kind." + cls, {}, icon(i), word), el("span.soft", {}, `  ${p.date ? `from ${p.date}` : ""}`)), p.installed ? null : [...p.bad, ...p.why, ...p.notes].slice(0, 6).map(plain).map(w => el("p.soft", {}, w)), el(".btns", {}, p.installed ? el("button.btn", { onclick: () => older(p.name) }, "Go back to the old version") : el("button.btn", { onclick: () => update(p) }, p.status === "BLOCKED" ? "See the changes" : "See and install")))); }
  const kinds = [["model", "Use an old image model"], ["old", "No news from the author for a long time"], ["failed", "Could not be checked"]];
  for (const [kind, title] of kinds) { const found = Object.entries(u.badges).flatMap(([n, b]) => b.filter(x => x.kind === kind).map(x => [n, x.text])); if (!found.length) continue;
    root.append(el("h2", {}, title), ...found.map(([n, text]) => el(".item", {}, el("p.t", {}, skillLink(n)), el("p.soft", {}, text)))); }
} };

function update(p) {
  sheet(p.status === "BLOCKED" ? `Changes in ${p.name}` : `Install the new version of ${p.name}?`, async d => {
    const cancel = el("button.btn", { onclick: () => d.close() }, "Cancel"); d.body.append(el("p.soft", {}, "Opening the changes...")); d.foot.append(cancel);
    const show = async note => { try {
      const r = await api("diff", { skill: p.name }), view = el(".diff", { tabIndex: 0, role: "region", "aria-label": "The changes, line by line" }), lines = r.diff.split("\n");
      for (const l of lines.slice(0, 4000)) if (/^@@ /.test(l)) view.append(el(".h", {}, `Around line ${/\+(\d+)/.exec(l)?.[1] || "?"}`)); else if (/^(--- |diff |index )/.test(l)) continue; else if (l.startsWith("+++ ")) view.append(el(".h", {}, el("strong", {}, l.slice(4)))); else view.append(el(/^(\+\+\+|---|@@|diff )/.test(l) ? ".h" : l[0] === "+" ? ".p" : l[0] === "-" ? ".m" : "div", {}, l));
      if (lines.length > 4000) view.append(el(".h", {}, `${lines.length - 4000} more lines are in the file review\\${p.name}.diff.`));
      d.body.replaceChildren(...[note && problem(note), el("p", {}, HELP[p.status]), ...p.bad.map(b => problem(plain(b))), (p.why.length || p.notes.length) && bullets([...p.why, ...p.notes].map(plain)), !r.diff.trim() ? el("p.soft", {}, "There is no list of changes for this update.") : p.status === "BLOCKED" ? el("details", {}, el("summary", {}, "Compare the two versions"), el("p.soft", {}, "Green is in the new version, orange is only in yours."), view) : [el("h3", {}, "Green lines are new, orange lines go away"), view]].flat().filter(Boolean));
      const go = p.status !== "BLOCKED" && el("button.btn.main", { onclick: async () => {
        try { await busy(d, "Installing. Keep this window open.", () => api("install", { skill: p.name, seen: r.seen })); d.close(); toast(`${p.name} was updated`, ["The old version is in the archive."], { acts: [["Go back to it", () => older(p.name)]] }); }
        catch (e) { await show(e.message); } reload();
      } }, `Install ${p.name}`); d.foot.replaceChildren(cancel, go || ""); if (p.status === "BLOCKED") cancel.textContent = "Close";
    } catch (e) { d.body.replaceChildren(problem(e.message)); } };
    await show();
  }, { wide: true });
}

/** Go back to the version before an update. */
export function older(name) {
  sheet(`Older versions of ${name}`, async d => {
    const close = el("button.btn", { onclick: () => d.close() }, "Close"); d.foot.append(close); d.body.append(el("p.soft", {}, "Looking in the archive..."));
    const pick = async (code, note) => { try {
      const p = await api("previous-preview", { skill: name, copy: code });
      d.body.replaceChildren(...[note && problem(note), el("h2", {}, p.title), bullets(p.does), ...p.problems.map(problem), ...p.warnings.map(w => el(".note", {}, w))].filter(Boolean));
      d.foot.replaceChildren(close, el("button.btn.main", { disabled: p.problems.length > 0, onclick: async () => {
        try { await busy(d, "Backing up, then going back.", () => api("previous", { skill: name, copy: code, seen: p.seen })); d.close(); toast("Done", [p.title], { acts: [["Undo", undo]] }); }
        catch (e) { await pick(code, e.kind === "changed" ? "Something changed on disk. Look again, then confirm." : e.message); } reload();
      } }, "Use this version"));
    } catch (e) { d.body.replaceChildren(problem(e.message)); } };
    try { const { copies } = await api("copies", { skill: name });
      d.body.replaceChildren(copies.length ? el("p", {}, "These are the copies that were saved before each update.") : el("p", {}, "There is no saved copy from before an update. Other old copies, if any, are in the Archive."), ...copies.map(c => el("button.btn", { onclick: () => pick(c.code) }, `Version from ${c.date}`)));
    } catch (e) { d.body.replaceChildren(problem(e.message)); }
  });
}

const FIX = { "missing link": "Start Claude Code once: it makes its missing links. For Antigravity, ask an agent to run sync-agent-skills.", "broken link": "Ask an agent to look at this link.", "real folder": "Ask an agent to compare the two copies and keep one.", "not in index": "Ask an agent to add a line for it to this index.", "index line without skill": "Ask an agent to remove or correct this line.", "two places": "Ask an agent which copy is the right one, and archive the other.", "link inside": "Ask an agent to replace the link with the real files." };
const TITLE = { "missing link": "An agent can't see the skill", "broken link": "A link that leads nowhere", "real folder": "A copy instead of a link", "not in index": "Not in its index", "index line without skill": "Index lines without a skill", "two places": "In two places", "link inside": "A link inside the skill" };
export const healthCount = () => app.board.health.length + Object.values(app.board.paths).filter(p => p.show).length;
views.health = { label: "Health", icon: "health", count: healthCount, warn: true, draw(root) {
  root.className = "page"; $("#title").textContent = "Health"; const paths = Object.entries(app.board.paths).filter(([, p]) => p.show), groups = Map.groupBy(app.board.health, h => h.kind);
  if (!paths.length && !groups.size) { root.append(el(".item", {}, el("p.t.kind.ok", {}, icon("check"), "Everything fits together"), el("p.soft", {}, "Every skill is in one place, every agent finds its skills, and every index matches the folders."))); return; }
  if (paths.length) root.append(el("h2", {}, "Old folder paths"), ...paths.map(([n, p]) => el(".item", {}, el("p.t", {}, skillLink(n)), el("p.soft", {}, `${many(p.files, "file")} still ${p.files === 1 ? "has" : "have"} the folder where it was before.${p.can_fix ? "" : " These must be fixed by hand."}`), el(".btns", {}, p.can_fix && el("button.btn", { onclick: () => fixPaths([n]) }, "Fix paths"), el("button.btn", { onclick: async () => { await api("fix-close", { skill: n }); reload(); } }, "Close")))));
  for (const [kind, all] of groups) root.append(el("h2", {}, TITLE[kind] || kind), el("p.soft", {}, FIX[kind] || ""), ...all.map(h => el(".item", {}, el("p.t", {}, dot(h.place), " ", skillLink(h.skill)), el("p", {}, h.text))));
} };
export { label };
