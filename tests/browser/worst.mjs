// Awkward but real skills on every screen: long names, no description, other alphabets, 1 skill, none. Then names, sizes and contrast of every control. node tests/browser/worst.mjs
import { mkdirSync, writeFileSync } from "node:fs"; import path from "node:path"; import { check, test } from "./app.mjs";
const ODD = {
  "enterprise-kubernetes-observability-and-incident-response-playbook": "Use when an on-call engineer needs to work out which deployment, node pool or upstream dependency caused an incident. ".repeat(6),
  "x": "One.", "sem-descricao": null, "https-links": "See https://github.com/northwind-industries-holdings/observability-platform-documentation/blob/main/runbooks/kubernetes/README.md",
  "小红书-内容助手": "搜索、读帖、看评论、取字幕、查行情和职位。只读取，不发布。", "acentuação-e-revisão": "Revisa textos: ação, pão, “aspas” e emojis 👩🏽‍💻🇧🇷.", "arabic-helper": "مساعد لكتابة النصوص العربية ومراجعتها قبل النشر",
  "markup": "<img src=x onerror=alert(1)> <b>bold</b> & \"quotes\"" };
const add = settings => {
  const root = path.join(path.dirname(settings), "home/.agents/skill-vault/web");
  for (const [n, d] of Object.entries(ODD)) { mkdirSync(`${root}/${n}`); writeFileSync(`${root}/${n}/SKILL.md`, `---\nname: ${n}\n${d === null ? "" : `description: ${JSON.stringify(d)}\n`}---\n\n# ${n}\n\n${d || ""}\n`); }
  const data = path.join(path.dirname(settings), "data"); mkdirSync(data, { recursive: true });
  writeFileSync(`${data}/presets.json`, JSON.stringify({ presets: [{ id: "wide-preset", name: "WWWWWWWWWW-WWWWWWWWWW-WWWWWWWWWW-WWWWWWWWWW-WWWWWWWWWW-12345", note: "A long note to check wrapping across every screen width and color scheme.", skills: ["enterprise-kubernetes-observability-and-incident-response-playbook", "markup", "小红书-内容助手", "impeccable"], homes: { "markup": "web" }, rev: 1 }] }));
};
const LOOK = () => { // runs in the page: what sticks out, has no name, is too small or too pale. Chart bars and treemap tiles take their size from the number, so the lists beside them stand in
  const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && +s.opacity > .1 && e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true }) && !e.closest("[aria-hidden=true],[inert]"); }, out = { wide: document.documentElement.scrollWidth - innerWidth, unnamed: [], small: [], pale: [], ids: [] };
  const say = e => `${e.tagName.toLowerCase()}.${e.className?.baseVal ?? e.className} "${(e.innerText || "").slice(0, 30).replace(/\n/g, " ")}"`, c = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgb = v => { c.clearRect(0, 0, 1, 1); c.fillStyle = "#000"; c.fillStyle = v; c.fillRect(0, 0, 1, 1); const d = c.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; }, over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1), lum = v => { const [r, g, b] = v.map(x => (x /= 255) <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
  const under = e => { const up = []; for (let x = e; x; x = x.parentElement) { const s = getComputedStyle(x); if (s.backgroundImage !== "none") return null; const v = rgb(s.backgroundColor); up.push(v); if (v[3] > .99) break; } return up.reverse().reduce((b, a) => over(a, b), [255, 255, 255, 1]); };
  for (const e of document.querySelectorAll("button,a[href],input,select,textarea,summary,[role=button],[tabindex='0']")) { if (!seen(e)) continue; const r = e.getBoundingClientRect();
    if (!(e.innerText?.trim() || e.getAttribute("aria-label") || e.getAttribute("aria-labelledby") || e.title || e.labels?.length)) out.unnamed.push(say(e));
    if (Math.min(r.width, r.height) < 23.5 && !["checkbox", "radio"].includes(e.type) && !e.matches(".tile,.slot")) out.small.push(`${say(e)} ${r.width.toFixed(0)}x${r.height.toFixed(0)}`); }
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); for (let t; t = w.nextNode();) { const e = t.parentElement; if (!t.data.trim() || !seen(e) || e.closest(":disabled,[aria-disabled=true],svg")) continue; const s = getComputedStyle(e), b = under(e); if (!b) continue;
    const f = over(rgb(s.color), b), [hi, lo] = [lum(f), lum(b)].sort((a, b) => b - a), n = (hi + .05) / (lo + .05), size = parseFloat(s.fontSize), big = size >= 24 || size >= 18.66 && s.fontWeight >= 700; if (n < (big ? 3 : 4.5) - .02) out.pale.push(`${say(e)} ${n.toFixed(2)}`); }
  const ids = [...document.querySelectorAll("[id]")].map(e => e.id); out.ids = ids.filter((x, i) => ids.indexOf(x) !== i); for (const k of ["unnamed", "small", "pale"]) out[k] = [...new Set(out[k])].slice(0, 12); return out; };
await test("worst", async ({ at }) => {
  for (const o of [{ width: 1440, height: 900 }, { width: 1024, height: 768, dark: true }, { width: 720, height: 450 }]) { const { page, shot } = await at(o), tag = `${o.width}${o.dark ? " dark" : ""}`;
    const walk = async (name, sel) => { await page.waitForTimeout(500); await shot(`worst-${name}-${o.width}`); const r = await page.evaluate(LOOK); check(`${tag} ${name}: nothing sticks out of the window`, r.wide <= 0); for (const k of ["unnamed", "small", "pale", "ids"]) { if (r[k].length) console.log(`     ${k}: ${r[k].join(" | ")}`); check(`${tag} ${name}: ${k}`, !r[k].length); } };
    for (const n of ["Board", "Usage", "Treemap", "Graph", "Galaxy", "Updates", "Health"]) { await page.click(`#rail >> text=${n}`); await walk(n.toLowerCase()); }
    await page.click("#rail >> text=Board");
    await page.click('.looks button[aria-label="Cards"]'); await walk("cards");
    await page.click('[data-preset="wide-preset"]'); await walk("preset-wide");
    check(`${tag}: search box stays readable next to a 60-char preset name`, (await page.locator("#search").boundingBox()).width > 120);
    await page.locator(".cards .card .pick").first().click(); await walk("batch-bar");
    await page.click('.batch-bar >> text=Clear');
    await page.click('.preset-bar >> text=Edit'); await page.waitForSelector("dialog"); await walk("preset-editor");
    await page.keyboard.press("Escape"); await page.waitForSelector("dialog", { state: "detached" });
    await page.click('.place[data-zone="daily"]');
    await page.click('.looks button[aria-label="List"]');
    for (const n of Object.keys(ODD)) { await page.fill("#search", n); await page.waitForTimeout(150); const hit = page.getByText(n, { exact: true }).first(); check(`${tag} finds ${n}`, await hit.count() > 0); if (n.length > 40 || n === "sem-descricao" || n === "markup") { await hit.click(); await page.waitForSelector("#reader h2"); await walk(`panel ${n.slice(0, 10)}`); await page.keyboard.press("Escape"); } }
    await page.fill("#search", "enterprise-kub"); await page.waitForTimeout(150); if (o.width > 900) check(`${tag}: a long description ends in …`, await page.locator(".rows .says").first().evaluate(e => { const s = getComputedStyle(e); return e.scrollWidth > e.clientWidth && s.display === "block" && s.textOverflow === "ellipsis"; }));
    check(`${tag}: the search box is wide enough to read`, (await page.locator("#search").boundingBox()).width > 120);
    await page.fill("#search", "zzzz-nothing"); await walk("no match"); check(`${tag}: markup in a description stays text`, !(await page.locator("img[src=x]").count())); }
}, add);
