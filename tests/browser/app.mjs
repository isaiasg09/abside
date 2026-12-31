// Opens a copy of the app in a real Edge, for the browser tests. Needs playwright-cli (its Playwright is used) and Edge.
import { spawn, execSync } from "node:child_process"; import { createRequire } from "node:module"; import { existsSync, readFileSync, mkdirSync, writeFileSync } from "node:fs"; import path from "node:path"; import { fileURLToPath } from "node:url";
const cli = path.join(execSync("npm root -g").toString().trim(), "@playwright/cli/package.json"), { chromium } = createRequire(cli)("playwright-core"), here = path.dirname(fileURLToPath(import.meta.url)), root = path.join(here, "../..");
export const SHOTS = process.env.SHOTS || path.join(process.env.TEMP, "skill-manager-shots"); mkdirSync(SHOTS, { recursive: true });
export const python = code => execSync("python -", { cwd: root, input: `import sys; sys.path.insert(0, '.')\n${code}`, env: { ...process.env, PYTHONUTF8: "1" } }).toString().trim();
/** A practice copy only for this test: real names and texts, so the screens carry real content. */
export const fresh = name => python(`import json; from tests.practice import build; from tests.sandbox import ROOT; from pathlib import Path
p = build(True, ROOT / "b-${name}")
d = json.loads(p.read_text(encoding="utf-8")); d["locked"] = {"names": ["editar"], "starts_with": ["ed-"], "reason": "Locked for this test."}; p.write_text(json.dumps(d, indent=2), encoding="utf-8")
print(p)`);
export const remove = name => python(`from tests.sandbox import Sandbox, ROOT; Sandbox.remove(ROOT / "b-${name}")`);
export const results = []; export const check = (what, ok, more = "") => { results.push(ok); console.log(`${ok ? "ok  " : "FAIL"} ${what}${ok ? "" : ` ${more}`}`); };
/** Starts the app on a fresh copy, runs work(page tools), closes everything and says how it went. */
export async function test(name, work, before = () => 0) {
  const own = `${name}-${process.pid}`, settings = fresh(own); before(settings);
  if (name !== "onboarding") {
    const file = path.join(path.dirname(settings), "data/choices.json"), choices = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
    writeFileSync(file, JSON.stringify({ ...choices, welcome: true }));
  }
  const app = await start(settings), home = path.join(path.dirname(settings), "home/.agents"), opened = [];
  const at = async o => { const w = await open(app.url, o); w.page.setDefaultTimeout(25000); opened.push(w); return w; };
  try { await work({ at, home, settings, app }); for (const w of opened) { const bad = w.errors.filter(e => !w.expected?.test(e)); check("no console errors", !bad.length, bad.join("\n")); check("nothing asked from another address", !w.away.length, w.away.join(" ")); } }
  catch (e) { check("the whole test ran", false, String(e.stack).slice(0, 900)); await opened.at(-1)?.shot(`fail-${name}`); }
  for (const w of opened) await w.browser.close(); await app.stop(); if (results.some(r => !r)) try { console.log(readFileSync(path.join(path.dirname(settings), "data/log.txt"), "utf8").slice(-3000)); } catch {} remove(own); const bad = results.filter(r => !r).length; console.log(`${name}: ${results.length} checks, ${bad} failed`); process.exit(bad ? 1 : 0);
}
/** Starts app.pyw on this settings file with a stand-in for its window, and returns its address. */
export async function start(settings) {
  const data = path.join(path.dirname(settings), "data"), note = path.join(data, "running.json"), stop = path.join(data, `stop-${Date.now()}`);
  const wait = `import sys,time,pathlib\nwhile not pathlib.Path(sys.argv[1]).exists(): time.sleep(.2)`, file = path.join(SHOTS, "window.py"); writeFileSync(file, wait);
  const p = spawn("python", [path.join(root, "app.pyw"), "--settings", settings], { env: { ...process.env, SKILL_MANAGER_BROWSER: `python|${file}|${stop}` }, stdio: "inherit" });
  let port, token;   // a note from an earlier start that was killed doesn't answer
  for (let i = 0; i < 150; i++) { try { ({ port, token } = JSON.parse(readFileSync(note))); if ((await fetch(`http://127.0.0.1:${port}/`)).ok) break; } catch {} await new Promise(r => setTimeout(r, 100)); }
  return { url: `http://127.0.0.1:${port}/#${token}`, stop: () => new Promise(r => { p.on("exit", r); writeFileSync(stop, ""); }), kill: () => p.kill() };
}
/** Drags as a hand does. Playwright's dragAndDrop lets go at once, and on a busy PC the browser then waits for the end of the drag for ever. */
export async function drag(page, from, to) {
  // finds, scrolls and measures in one step, because the list may be drawn again at any moment
  const mid = async s => { await page.waitForSelector(s); return (await page.waitForFunction(s => { const e = document.querySelector(s); if (!e) return; e.scrollIntoView({ block: "nearest" }); const b = e.getBoundingClientRect(); return b.width && [b.x + b.width / 2, b.y + b.height / 2]; }, s)).jsonValue(); };
  for (let again = 2; ; again--) {   // a new list between press and drag: a hand grabs it again
    const [x, y] = await mid(from); await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(x + 12, y + 6, { steps: 3 });
    if (await page.waitForSelector("body.dragging", { timeout: again ? 3000 : 25000 }).catch(e => { if (!again) throw e; })) break; console.log("     grabbed again"); await page.mouse.up();
  }
  const [a, b] = await mid(to); await page.mouse.move(a, b, { steps: 5 }); await page.mouse.move(a + 2, b); await page.waitForSelector(".over"); await page.mouse.up(); await page.waitForSelector("body:not(.dragging)");
}
export async function open(url, { width = 1440, height = 900, dark = false, calm = true } = {}) {
  const browser = await chromium.launch({ channel: "msedge" }), page = await (await browser.newContext({ viewport: { width, height }, colorScheme: dark ? "dark" : "light", reducedMotion: calm ? "reduce" : "no-preference" })).newPage(), errors = [], away = [];
  page.on("console", m => ["error", "warning"].includes(m.type()) && errors.push(m.text())); page.on("pageerror", e => errors.push(String(e))); page.on("request", r => r.url().startsWith(url.split("#")[0]) || away.push(r.url()));
  page.on("response", async r => { if (r.status() === 500) console.log("     500", r.url(), await r.text().catch(() => "")); });
  await page.goto(url); await page.waitForSelector("#rail button"); return { browser, page, errors, away, shot: n => page.screenshot({ path: path.join(SHOTS, n + ".png") }) };
}
