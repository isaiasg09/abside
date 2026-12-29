// The app opens after a stop in the middle of an Apply, in the columns, wide and light. node tests/browser/recovery.mjs
import { existsSync } from "node:fs"; import { check, python, test } from "./app.mjs";
await test("recovery", async ({ at, home }) => {
  const { page, shot } = await at({ calm: false }); await page.waitForSelector("text=stopped halfway"); await page.waitForTimeout(300); await shot("recovery");
  for (let i = 0; i < 4; i++) await page.keyboard.press("Escape"); await page.waitForTimeout(100); check("Escape can't skip the question", await page.locator("dialog").count() === 1); check("it stopped after the folder moved", existsSync(`${home}/skill-vault/marketing/cro`));
  await page.click("text=Go back >> nth=-1"); await page.waitForSelector("dialog", { state: "detached", timeout: 20000 }); check("everything is back", existsSync(`${home}/skills/cro/SKILL.md`) && existsSync(`${home}/../.claude/skills/cro`)); await page.waitForTimeout(400); await shot("recovered");
}, settings => python(`
from core.config import Config; from core.apply import Engine; from core import plan
class Stop(BaseException): pass
def hook(what, i):
    if (what, i) == ("step did", 1): raise Stop
cfg = Config(r"${settings}"); e = Engine(cfg, hook); c = [{"kind": "move", "skill": "cro", "to": "marketing"}]; a = {l["key"]: {"do": "keep"} for l in plan.build(cfg, c, {})["lines"] if l["open"]}
try: e.apply(c, a, plan.build(cfg, c, a)["seen"])
except Stop: pass`));
