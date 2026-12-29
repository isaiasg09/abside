// The page you write on: markdown that looks finished, with its signs shown only on the line you are editing. It never changes the text by itself.
import { EditorState, StateField, Compartment, EditorSelection, EditorView, ViewPlugin, Decoration, WidgetType, keymap, drawSelection, highlightSpecialChars, showTooltip, defaultKeymap, history, historyKeymap, indentWithTab, syntaxTree, ensureSyntaxTree, syntaxHighlighting, markdown, markdownKeymap, GFM, classHighlighter, search, searchKeymap, highlightSelectionMatches, autocompletion } from "./vendor/codemirror.js";
import { el } from "./kit.js";
import { md } from "./md.js";

// ---- the part between the --- lines at the top
const HEAD = /^---[ \t]*\n(?:[\s\S]*?\n)?---[ \t]*(?=\n|$)/;
const headOf = state => HEAD.exec(state.sliceDoc(0, 20000))?.[0].length || 0;
/** [{key, value}] for the properties panel. Only simple lines, the rest stays readable in the text. */
export function properties(text) {
  const n = HEAD.exec(text)?.[0].length; if (!n) return null; const out = [];
  for (const l of text.slice(0, n).split("\n").slice(1, -1)) { const m = /^([\w-]+):[ \t]*(.*)$/.exec(l); if (m) out.push({ key: m[1], value: /^[>|][+-]?$/.test(m[2]) ? "" : m[2].replace(/^(["'])(.*)\1$/, "$2") }); else if (out.length && l.trim()) out.at(-1).value += (out.at(-1).value ? " " : "") + l.trim(); }
  return out;
}
// Without this the parser takes the header for a line and a title.
const Front = { defineNodes: [{ name: "Front", block: true }], parseBlock: [{ name: "Front", before: "HorizontalRule", parse(cx, line) {
  if (cx.lineStart !== 0 || !/^---[ \t]*$/.test(line.text)) return false;
  while (cx.nextLine()) if (/^---[ \t]*$/.test(line.text)) { cx.nextLine(); break; }
  cx.addElement(cx.elt("Front", 0, cx.prevLineEnd())); return true;
} }] };

// ---- which lines show their signs
const active = state => { const s = new Set(); if (!state.readOnly) for (const r of state.selection.ranges) for (let a = state.doc.lineAt(r.from).number, b = state.doc.lineAt(r.to).number; a <= b; a++) s.add(a); return s; };
const touches = (state, from, to) => !state.readOnly && state.selection.ranges.some(r => r.from <= to && r.to >= from);

class Text extends WidgetType { constructor(text, cls) { super(); this.text = text; this.cls = cls; } eq(o) { return o.text === this.text && o.cls === this.cls; } toDOM() { return el("span." + this.cls, {}, this.text); } ignoreEvent() { return false; } }
class Box extends WidgetType {
  constructor(on, off) { super(); this.on = on; this.off = off; } eq(o) { return o.on === this.on && o.off === this.off; } ignoreEvent(e) { return e.type !== "mousedown" ? false : true; }
  toDOM(view) { const b = el("input", { type: "checkbox", checked: this.on, disabled: this.off, "aria-label": "Done" }); b.onclick = e => { e.preventDefault(); const at = view.posAtDOM(b); if (/^\[[ xX]\]$/.test(view.state.sliceDoc(at, at + 3))) view.dispatch({ changes: { from: at + 1, to: at + 2, insert: this.on ? " " : "x" }, userEvent: "input" }); view.focus(); }; return b; }
}
class Table extends WidgetType {
  constructor(text) { super(); this.text = text; } eq(o) { return o.text === this.text; }
  toDOM(view) {
    const d = el(".md.table"); d.innerHTML = md.render(this.text);
    d.onmousedown = e => { if (view.state.readOnly || e.target.closest("a")) return; e.preventDefault(); const row = [...d.querySelectorAll("tr")].indexOf(e.target.closest("tr")), first = view.state.doc.lineAt(view.posAtDOM(d)).number, line = view.state.doc.line(Math.min(view.state.doc.lines, first + (row > 0 ? row + 1 : 0))); view.dispatch({ selection: { anchor: line.to }, scrollIntoView: true }); view.focus(); };
    return d;
  }
  ignoreEvent() { return true; }
}
class Head extends WidgetType {
  constructor(n) { super(); this.n = n; } eq(o) { return o.n === this.n; } ignoreEvent() { return true; }
  toDOM(view) { return el(".front", {}, el("button", { disabled: view.state.readOnly, onclick: () => { view.dispatch({ selection: { anchor: 4 } }); view.focus(); } }, view.state.readOnly ? `Header, ${this.n} properties` : `Header, ${this.n} properties. Click to edit.`)); }
}
/** Tables and the header take the place of whole lines, so they come from the state and not from what is on the screen. */
function blocks(state) {
  const out = [], n = headOf(state);
  if (n && !touches(state, 0, n)) out.push(Decoration.replace({ widget: new Head(properties(state.sliceDoc(0, n)).length), block: true }).range(0, n));
  syntaxTree(state).iterate({ enter(node) {
    if (node.name === "Table") { const a = state.doc.lineAt(node.from), b = state.doc.lineAt(node.to); if (!a.text.slice(0, node.from - a.from).trim() && !touches(state, a.from, b.to)) out.push(Decoration.replace({ widget: new Table(state.sliceDoc(a.from, b.to)), block: true }).range(a.from, b.to)); return false; }
    return /^(Document|Blockquote|BulletList|OrderedList|ListItem)$/.test(node.name);
  } });
  return Decoration.set(out, true);
}
const blockField = StateField.define({ create: blocks, update: (v, tr) => tr.docChanged || tr.selection || tr.reconfigured || syntaxTree(tr.startState) !== syntaxTree(tr.state) ? blocks(tr.state) : v, provide: f => [EditorView.decorations.from(f), EditorView.atomicRanges.of(v => v.state.field(f))] });

const hide = Decoration.replace({}), lineOf = {}, line = c => lineOf[c] ||= Decoration.line({ class: c }), markOf = {}, mark = c => markOf[c] ||= Decoration.mark({ class: c });
const STYLE = { StrongEmphasis: "b", Emphasis: "i", Strikethrough: "s", InlineCode: "code", Comment: "quiet", CommentBlock: "quiet", HTMLTag: "quiet" };
export const web = url => /^https?:\/\//i.test(url);

/** Names of skills in one line of text: [from, to, name]. The same rule as core/mentions.py. */
export function names(text, by) {
  const out = [];
  for (const m of text.matchAll(/[A-Za-z0-9_][\w-]*/g)) {
    const n = by.get(m[0].toLowerCase()); if (!n) continue; const a = m.index, b = a + m[0].length;
    if (!/[-\d]/.test(n)) { const before = text.slice(Math.max(0, a - 30), a), after = text[b] || ""; if (!(before.endsWith("`") && after === "`" || /(^|[\s(`"'])\/$/.test(before) && !/[\\/]/.test(after) || /(skills|skill-vault[\\/]+[\w-]+)[\\/]+$/i.test(before))) continue; }
    out.push([a, b, n]);
  }
  return out;
}
function inline(view, by) {
  const { state } = view, out = [], on = active(state), front = headOf(state), at = p => state.doc.lineAt(p), quiet = p => !on.has(at(p).number), done = new Set();
  const add = (d, a, b = a) => { if (d.spec.class && a === b && !d.spec.widget || a < b && a >= front) out.push(d.range(a, b)); }, off = (a, b) => { if (a < b && b <= at(a).to && a >= front) out.push(hide.range(a, b)); };
  const lines = (node, c) => { for (let p = Math.max(node.from, view.viewport.from), l; p <= Math.min(node.to, view.viewport.to); p = l.to + 1) { l = at(p); if (l.from >= front) add(line(typeof c === "string" ? c : c(l)), l.from); } };
  for (let p = 0, l; p < front && p <= state.doc.length; p = l.to + 1) { l = at(p); add(line("raw"), l.from); }
  for (const { from, to } of view.visibleRanges) {
    syntaxTree(state).iterate({ from, to, enter(node) {
      const { name: n, from: a, to: b } = node; if (a < front && n !== "Document") return false; const h = /^(?:ATX|Setext)Heading(\d)$/.exec(n);
      if (h) lines(node, "h" + h[1]); else if (STYLE[n]) add(mark(STYLE[n]), a, b);
      else if (n === "HeaderMark") { if (quiet(a) && node.node.parent.name.startsWith("ATX")) { const l = at(a); off(a, a === l.from + /^\s*/.exec(l.text)[0].length ? Math.min(l.to, b + (/^[ \t]*/.exec(state.sliceDoc(b, l.to))[0].length)) : b); } }
      else if (/^(EmphasisMark|StrikethroughMark)$/.test(n) || n === "CodeMark" && node.node.parent.name === "InlineCode") { if (quiet(a)) off(a, b); }
      else if (n === "Escape") { if (quiet(a)) off(a, a + 1); }
      else if (n === "FencedCode" || n === "CodeBlock") lines(node, l => "pre" + (l.from <= a ? " first" : "") + (l.to >= b ? " last" : ""));
      else if (n === "CodeMark" || n === "CodeInfo") add(mark("quiet"), a, b);
      else if (n === "Table") { lines(node, "raw"); return false; }
      else if (n === "HTMLBlock") lines(node, "raw");
      else if (n === "Blockquote") lines(node, "quote");
      else if (n === "QuoteMark") { if (quiet(a)) off(a, state.sliceDoc(b, b + 1) === " " ? b + 1 : b); }
      else if (n === "HorizontalRule") { if (quiet(a)) { add(line("hr"), at(a).from); off(a, b); } }
      else if (n === "ListItem") { const l = at(a); if (!done.has(l.from)) { done.add(l.from); const m = /^([ \t]*)([-*+]|\d+[.)])/.exec(l.text), w = m ? (m[1].length * .27 + (/\d/.test(m[2]) ? m[2].length * .5 : .62) + .28).toFixed(2) : 0; if (w) out.push((lineOf["li" + w] ||= Decoration.line({ class: "li", attributes: { style: `padding-left:${w}em;text-indent:-${w}em` } })).range(l.from)); } }
      else if (n === "ListMark") { const task = /^[ \t]+\[[ xX]\](?=\s)/.exec(state.sliceDoc(b, at(b).to)); if (quiet(a)) { if (task) off(a, b + 1); else if (/[-*+]/.test(state.sliceDoc(a, b))) out.push(Decoration.replace({ widget: new Text("•", "dot-mark") }).range(a, b)); } }
      else if (n === "TaskMarker") { if (quiet(a)) out.push(Decoration.replace({ widget: new Box(/x/i.test(state.sliceDoc(a, b)), state.readOnly) }).range(a, b)); if (/x/i.test(state.sliceDoc(a, b))) add(mark("done"), b, at(b).to); }
      else if (n === "Image") { if (quiet(a) && b <= at(a).to) { const m = /^!\[([^\]]*)\]/.exec(state.sliceDoc(a, b)); out.push(Decoration.replace({ widget: new Text(`[picture: ${m?.[1] || "no name"}]`, "a") }).range(a, b)); return false; } add(mark("a"), a, b); return false; }
      else if (n === "Link") {
        const kids = []; for (let k = node.node.firstChild; k; k = k.nextSibling) kids.push(k); const close = kids.find((k, i) => i && k.name === "LinkMark"), url = kids.find(k => k.name === "URL"); if (!url || !close) return;   // [ ] and [text] alone stay as they are
        if (web(state.sliceDoc(url.from, url.to))) add(mark("a"), a, b); else add(mark("quiet-link"), a, b); if (quiet(a) && b <= at(a).to && close.from > a + 1) { off(a, a + 1); off(close.from, b); }
      } else if (n === "URL" && !/Link|Image/.test(node.node.parent.name) && web(state.sliceDoc(a, b))) add(mark("a"), a, b);
    } });
    for (let p = Math.max(from, front), l; p <= to; p = l.to + 1) { l = at(p); if (l.length < 5000) for (const [a, b] of names(l.text, by)) add(mark("skill"), l.from + a, l.from + b); }
  }
  // Two signs can't hide the same letters twice.
  const seen = []; return Decoration.set(out.sort((x, y) => x.from - y.from || x.value.startSide - y.value.startSide).filter(r => { if (r.value.spec.class) return true; if (r.from < (seen.at(-1) ?? -1)) return false; seen.push(r.to); return true; }), true);
}

// ---- opening a link or a skill, and the small toolbar
/** What the cursor is on: {skill}, {file} of this skill, or {url}. */
function under(state, p, by, file) {
  const l = state.doc.lineAt(p), s = names(l.text, by).find(([a, b]) => l.from + a <= p && p <= l.from + b);
  for (const side of [-1, 1]) for (let n = syntaxTree(state).resolveInner(p, side); n; n = n.parent) {
    if (n.name === "Link" || n.name === "Image") { const m = n.getChild("URL"), url = m && state.sliceDoc(m.from, m.to); if (url && web(url)) return { url, from: n.from }; if (url && file(url)) return { file: file(url), from: n.from }; }
    if (n.name === "URL") { const url = state.sliceDoc(n.from, n.to); if (web(url)) return { url, from: n.from }; }
  }
  return s ? { skill: s[2], from: l.from + s[0] } : null;
}
const stars = (state, a, b, c) => { let x = 0, y = 0; while (state.sliceDoc(a - x - 1, a - x) === c && a - x > 0) x++; while (state.sliceDoc(b + y, b + y + 1) === c) y++; return Math.min(x, y); };
/** Puts signs around the selection, or takes them away. */
export const wrap = sign => view => {
  const { state } = view; if (state.readOnly) return false;
  view.dispatch(state.changeByRange(r => {
    let { from: a, to: b } = r; if (a === b) { const w = state.wordAt(a); if (w) ({ from: a, to: b } = w); } else { const t = state.sliceDoc(a, b); a += t.length - t.trimStart().length; b -= t.length - t.trimEnd().length; if (a > b) a = b; }
    const n = sign.length, c = sign[0], t = state.sliceDoc(a, b), has = k => sign === "*" ? k % 2 === 1 : k >= n;
    if (a < b && has(stars(state, a, b, c))) return { changes: [{ from: a - n, to: a }, { from: b, to: b + n }], range: EditorSelection.range(a - n, b - n) };
    if (t.length > 2 * n && has(Math.min(/^(.)\1*/.exec(t)?.[0].length * (t[0] === c), /(.)\1*$/.exec(t)?.[0].length * (t.at(-1) === c)))) return { changes: [{ from: a, to: a + n }, { from: b - n, to: b }], range: EditorSelection.range(a, b - 2 * n) };
    return { changes: [{ from: a, insert: sign }, { from: b, insert: sign }], range: EditorSelection.range(a + n, b + n) };
  }), { userEvent: "input", scrollIntoView: true }); return true;
};
export const link = view => {
  const { state } = view, { from, to } = state.selection.main, t = state.sliceDoc(from, to); if (state.readOnly || t.includes("\n")) return false; const url = web(t.trim());
  view.dispatch(url ? { changes: { from, to, insert: `[](${t.trim()})` }, selection: { anchor: from + 1 } } : { changes: { from, to, insert: `[${t}](https://)` }, selection: t ? { anchor: from + t.length + 3, head: from + t.length + 11 } : { anchor: from + 1 }, userEvent: "input" }); return true;
};
const heading = view => { const l = view.state.doc.lineAt(view.state.selection.main.head), m = /^(#{1,6}) +/.exec(l.text), next = !m ? "## " : m[1].length === 2 ? "### " : ""; view.dispatch({ changes: { from: l.from, to: l.from + (m?.[0].length || 0), insert: next }, userEvent: "input" }); return true; };
const TOOLS = [["Bold", "b", "B", wrap("**"), "Ctrl+B"], ["Italic", "i", "I", wrap("*"), "Ctrl+I"], ["Crossed out", "s", "S", wrap("~~"), ""], ["Code", "code", "Code", wrap("`"), "Ctrl+E"], ["Link", "", "Link", link, "Ctrl+K"], ["Heading", "", "Heading", heading, ""]];
const tips = ({ by, file, open }) => StateField.define({
  create: () => null, provide: f => showTooltip.from(f),
  update(old, tr) {
    if (!tr.docChanged && !tr.selection) return old; const { state } = tr, r = state.selection.main;
    if (!r.empty) { if (state.readOnly || state.selection.ranges.length > 1 || !state.sliceDoc(r.from, r.to).trim()) return null; const pos = Math.min(r.from, r.to); if (old?.bar && old.pos === pos) return old; return { bar: true, pos, above: true, create: view => ({ dom: el(".tools", { role: "toolbar", "aria-label": "Change the selected text", onmousedown: e => e.preventDefault() }, TOOLS.map(([name, cls, text, fn, key]) => el("button" + (cls ? "." + cls : ""), { "aria-label": name, title: key ? `${name} (${key})` : name, onclick: () => { fn(view); view.focus(); } }, text))) }) }; }
    if (tr.docChanged) return null; const u = under(state, r.head, by(), file); if (!u) return null; if (old?.to === (u.skill || u.file || u.url) && old.pos === u.from) return old;
    return { pos: u.from, above: true, to: u.skill || u.file || u.url, create: () => ({ dom: el(".tools", { onmousedown: e => e.preventDefault() }, el("button", { title: "Ctrl+Enter", onclick: () => open(u) }, u.skill || u.file ? `Open ${u.skill || u.file}` : `Open ${u.url.replace(/^https?:\/\//i, "").slice(0, 40)}`)) }) };
  },
});

// ---- the / menu
const put = (text, cursor = text.length) => (view, _, from, to) => { const l = view.state.doc.lineAt(from), gap = /^[|`-]/.test(text) && /\n/.test(text) && l.number > 1 && view.state.doc.line(l.number - 1).text.trim() ? "\n" : ""; view.dispatch({ changes: { from, to, insert: gap + text }, selection: { anchor: from + gap.length + cursor }, userEvent: "input" }); };
const MENU = [["Heading", "Title of a part", put("## ")], ["Small heading", "Title inside a part", put("### ")], ["List", "Lines with dots", put("- ")], ["Numbered list", "Steps in order", put("1. ")], ["Checklist", "Lines to tick off", put("- [ ] ")], ["Table", "Two columns to start", put("| Name | About |\n| --- | --- |\n|  |  |\n", 2)], ["Code", "A block of code", put("```\n\n```\n", 4)], ["Quote", "Words from someone", put("> ")], ["Divider", "A line across the page", put("---\n")]].map(([label, detail, apply]) => ({ label, detail, apply }));
function slash(c) {
  const m = c.matchBefore(/\/[A-Za-z ]*/), l = c.state.doc.lineAt(c.pos); if (!m || c.state.readOnly || c.state.sliceDoc(l.from, m.from).trim() || m.from < headOf(c.state) || /Code/.test(syntaxTree(c.state).resolveInner(c.pos, -1).name)) return null;
  const q = m.text.slice(1).toLowerCase(), options = MENU.filter(o => o.label.toLowerCase().includes(q)); return options.length ? { from: m.from, options, filter: false } : null;
}

// ---- putting it together
const locks = new Compartment(), readonly = on => [EditorState.readOnly.of(!!on), EditorView.editable.of(!on), EditorView.contentAttributes.of(on ? { tabindex: "0", "aria-readonly": "true" } : {})];
/** by(): Map of small name to name. open({skill}|{url}), save(), change(). */
export function page({ root, parent, text, locked, by, file, open, save, change }) {
  const go = view => { const u = under(view.state, view.state.selection.main.head, by(), file); if (u) open(u); return !!u; };
  const live = ViewPlugin.fromClass(class { constructor(v) { this.decorations = inline(v, by()); } update(u) { if (u.docChanged || u.selectionSet || u.viewportChanged || u.startState.readOnly !== u.state.readOnly || syntaxTree(u.startState) !== syntaxTree(u.state)) this.decorations = inline(u.view, by()); } }, { decorations: v => v.decorations });
  return new EditorView({ root, parent, state: EditorState.create({ doc: text, selection: { anchor: Math.min(text.length, (HEAD.exec(text)?.[0].length ?? -1) + 1) }, extensions: [
    EditorView.domEventHandlers({ keydown(e, view) { if (e.key === "Escape") view.setTabFocusMode(2000); return false; } }),   // also when Escape first takes a selection away
    keymap.of([{ key: "Mod-s", run: () => { save(); return true; }, preventDefault: true }, { key: "Mod-b", run: wrap("**") }, { key: "Mod-i", run: wrap("*"), preventDefault: true }, { key: "Mod-e", run: wrap("`") }, { key: "Mod-k", run: link, preventDefault: true }, { key: "Mod-Enter", run: go }]),
    history(), drawSelection(), highlightSpecialChars(), EditorView.lineWrapping, search({ top: true }), highlightSelectionMatches(), autocompletion({ override: [slash], icons: false }), markdown({ extensions: [GFM, Front], completeHTMLTags: false }), syntaxHighlighting(classHighlighter),
    keymap.of([...markdownKeymap, ...searchKeymap, ...historyKeymap, ...defaultKeymap, indentWithTab]), blockField, live, tips({ by, file, open }), locks.of(readonly(locked)),
    EditorView.contentAttributes.of({ "aria-label": "Text of the skill. Press Escape and then Tab to leave the text.", spellcheck: "false" }), EditorView.updateListener.of(u => u.docChanged && change()),
    EditorView.domEventHandlers({ click(e, view) { const p = view.posAtCoords({ x: e.clientX, y: e.clientY }); if (p == null || !(e.ctrlKey || e.metaKey || view.state.readOnly)) return false; const u = e.target.closest?.(".a,.skill,.quiet-link") && under(view.state, p, by(), file); if (u) open(u); return !!u; } }),
  ] }) });
}
export const lock = (view, on) => view.dispatch({ effects: locks.reconfigure(readonly(on)) });
/** Another text in the same page. Ctrl+Z brings the one before back. */
export function replace(view, text) { const { anchor } = view.state.selection.main; view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text }, selection: { anchor: Math.min(anchor, text.length) } }); }
export function headings(state) {
  const out = [], n = headOf(state); (ensureSyntaxTree(state, state.doc.length, 60) || syntaxTree(state)).iterate({ enter(node) { const h = /^(?:ATX|Setext)Heading(\d)$/.exec(node.name); if (h && node.from >= n) { const text = state.sliceDoc(node.from, node.to).split("\n")[0].replace(/^#+\s*|\s*#+$/g, "").replace(/[*`]|\[([^\]]*)\]\([^)]*\)/g, "$1"); if (text) out.push({ level: +h[1], text, from: node.from }); } return !h && node.name !== "FencedCode"; } }); return out;
}
export function jump(view, from) { view.dispatch({ selection: { anchor: from }, effects: EditorView.scrollIntoView(from, { y: "start", yMargin: 24 }) }); view.focus(); }
