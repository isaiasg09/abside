// Cards look, quick look-switcher, filter pills, multi-select batch bar, presets, and old-setup banner. node tests/browser/cards-presets.mjs
import { existsSync, mkdirSync, unlinkSync, writeFileSync } from "node:fs"; import path from "node:path"; import { check, drag, test } from "./app.mjs";

await test("cards-presets", async ({ at, home, settings }) => {
  const { page, shot } = await at({ width: 1440, height: 900 });
  const apply = async () => {
    await page.click("#review");
    await page.waitForSelector("dialog .box", { timeout: 20000 });
    const acc = page.locator("text=Accept all suggestions");
    if (await acc.count()) await acc.click();
    await page.waitForSelector("dialog .foot .main:enabled", { timeout: 20000 });
    await page.click("dialog .foot .main:enabled");
    await page.waitForSelector("dialog", { state: "detached", timeout: 30000 });
  };

  // 1. Switch to Cards look via the quick look-switcher and verify persistence + layout
  await page.click('.looks button[aria-label="Cards"]');
  await page.waitForSelector(".cards .card");
  await shot("cards-1440");
  check("Cards look renders cards with descriptions and place tags", await page.locator(".cards .card .says").count() > 0 && await page.locator(".cards .meta-place").count() > 0);
  await page.reload();
  await page.waitForSelector(".cards .card");
  check("Cards look persists after reload", await page.locator('.looks button[aria-label="Cards"]').getAttribute("aria-checked") === "true");

  // Clicking a card body opens the reader panel
  await page.locator('.cards .card[data-name="impeccable"] .says').click();
  await page.waitForSelector('#reader[data-name="impeccable"]');
  check("Clicking a card opens it in the reader", true);

  // 2. Filter pills
  await page.click('.filters button:has-text("Locked")');
  await page.waitForTimeout(100);
  const lockedCount = await page.locator(".cards .card").count();
  check("Locked filter shows only locked skills", lockedCount > 0 && lockedCount === await page.locator(".cards .card.locked").count());
  await page.click('.filters button:has-text("All")');
  await page.waitForTimeout(100);

  // 3. Multi-select & batch bar (skipping locked skills safely)
  await page.click(".place >> text=Web");
  await page.waitForSelector('.cards .card[data-name="favicon"]');
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.click('.cards .card[data-name="genjutsu"] .pick');
  await page.waitForSelector(".batch-bar");
  await shot("cards-batch");
  check("Batch bar shows 2 selected", (await page.locator(".batch-bar strong").innerText()).includes("2 skills selected"));

  // Save selection directly as a new preset
  await page.click('.batch-bar >> text=Add to preset');
  await page.waitForSelector("dialog");
  await page.fill('dialog input[placeholder="Frontend Sprint"]', "Web Focus");
  await page.fill('dialog input[placeholder*="Optional"]', "Core web helpers");
  // Also add one Daily skill (impeccable) to test daily-born skill staying in Daily on return
  await page.fill('dialog input[type="search"]', "impeccable");
  await page.locator('dialog .pick-row:has-text("impeccable") input').check();
  await shot("preset-modal");
  await page.click('dialog .foot .main');
  await page.waitForSelector("dialog", { state: "detached" });
  await page.click('.batch-bar >> text=Clear');

  // Verify preset appears in sidebar and is active on board
  await page.waitForSelector(".preset-bar");
  await shot("preset-view");
  check("Preset shows in sidebar with 1/3 progress", (await page.locator('.preset-item:has-text("Web Focus")').innerText()).includes("1/3"));

  // 4. Activate preset -> stages 2 vault skills to Daily, Apply moves them
  await page.click('.preset-bar >> text=Move missing to Daily');
  await page.waitForSelector("#tray li");
  check("Activate stages 2 missing skills to Daily", await page.locator("#tray li").count() === 2);
  await apply();
  check("Apply moved favicon and genjutsu to Daily", existsSync(`${home}/skills/favicon`) && existsSync(`${home}/skills/genjutsu`));
  await page.waitForSelector('.preset-item:has-text("Web Focus"):has-text("3/3")', { timeout: 20000 });
  check("Preset now shows 3/3 in Daily", true);

  // 5. Return to vault -> stages favicon & genjutsu back to Web, leaves impeccable in Daily with clear note
  await page.click('.preset-bar >> text=Return to vault');
  await page.waitForSelector("#tray li");
  check("Return to vault stages only skills with remembered vault topic", await page.locator("#tray li").count() === 2);
  check("Toast explains daily-born skill stayed in Daily", (await page.locator("#toasts").innerText()).includes("no remembered vault topic"));
  await apply();
  check("Apply returned both skills to Web", existsSync(`${home}/skill-vault/web/favicon`) && existsSync(`${home}/skill-vault/web/genjutsu`));

  // 6. Drag a skill onto the preset in the sidebar & toggle in Reader
  await page.click(".place >> text=Daily");
  await drag(page, '.cards .card[data-name="cro"] .name', '[data-preset="web-focus"]');
  await page.waitForSelector('.preset-item:has-text("Web Focus"):has-text("2/4")', { timeout: 15000 });
  check("Dragging a skill onto a preset adds it", true);

  // Keyboard X toggles selection on focused card
  await page.focus('.cards .card[data-name="cro"] .name');
  await page.keyboard.press("x");
  await page.waitForSelector(".batch-bar");
  check("Keyboard X selects focused skill", (await page.locator(".batch-bar strong").innerText()).includes("1 skill selected"));
  await page.keyboard.press("x");
  await page.waitForSelector(".batch-bar", { state: "detached" });
  check("Keyboard X again unselects it", true);

  await page.click('.cards .card[data-name="cro"] .name');
  await page.waitForSelector('#reader[data-name="cro"]');
  await page.click('#reader summary:has-text("preset")');
  await page.locator('#reader .preset-check:has-text("Web Focus") input').uncheck();
  await page.waitForSelector('.preset-item:has-text("Web Focus"):has-text("1/3")', { timeout: 15000 });
  check("Reader panel toggles preset membership", true);

  // 7. Columns look Presets button & delete preset
  await page.click('.looks button[aria-label="Columns"]');
  await page.waitForSelector(".cols");
  await page.click('#tools button:has-text("Presets")');
  await page.waitForSelector("dialog");
  await shot("presets-sheet");
  await page.click('dialog button:has-text("Delete")');
  await page.waitForSelector('dialog button:has-text("Delete preset")');
  await page.click('dialog button:has-text("Delete preset")');
  await page.waitForSelector("dialog", { state: "detached" });
  await page.click('.looks button[aria-label="Cards"]');
  check("Preset was deleted", await page.locator(".preset-item").count() === 0);

  // 8. Old-setup warning banner when toggle.py is in before mode
  const store = path.join(path.dirname(settings), "home/.agents/skill-toggle/store");
  mkdirSync(store, { recursive: true });
  writeFileSync(path.join(store, "state.json"), "[]");
  await page.reload();
  await page.waitForSelector("#old-setup:not([hidden])");
  await shot("old-setup-banner");
  check("Old setup banner appears when toggle is in before mode", (await page.locator("#old-setup").innerText()).includes("old setup"));
  unlinkSync(path.join(store, "state.json"));
});
