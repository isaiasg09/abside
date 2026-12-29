// Markdown to a page, for reading.
import MarkdownIt from "./vendor/markdown-it.js";
import { el } from "./kit.js";

// HTML in a skill stays plain text, images become a link, and only web links work.
export const md = new MarkdownIt({ html: false, linkify: false });
const web = url => /^https?:\/\//i.test(url.trim());
md.validateLink = () => true;   // what isn't a web address is shown as plain text below, never as a link
md.renderer.rules.image = (t, i, o, env, self) => { const url = t[i].attrGet("src"), text = md.utils.escapeHtml(t[i].content || "picture"); return !web(url) ? `<span class="quiet-link">[picture: ${text}]</span>` : `<a href="${md.utils.escapeHtml(url)}" target="_blank" rel="noopener noreferrer">[picture: ${text}]</a>`; };
md.renderer.rules.link_open = (t, i, o, env, self) => { env.plain = !web(t[i].attrGet("href")); if (env.plain) return `<span class="quiet-link">`; t[i].attrSet("target", "_blank"); t[i].attrSet("rel", "noopener noreferrer"); return self.renderToken(t, i, o); };
md.renderer.rules.link_close = (t, i, o, env) => env.plain ? "</span>" : "</a>";
for (const k of ["th_open", "td_open"]) md.renderer.rules[k] = (t, i, o, env, self) => { const a = /text-align:(\w+)/.exec(t[i].attrGet("style") || ""); t[i].attrs = a && a[1] !== "left" ? [["class", a[1]]] : null; return self.renderToken(t, i, o); };
export const body = text => text.replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---[ \t]*(\r?\n|$)/, "");
export function page(text) { const e = el(".md"); e.innerHTML = md.render(body(text)); return e; }
