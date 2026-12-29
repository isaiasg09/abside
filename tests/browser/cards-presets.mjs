// Cards look, quick look-switcher, filter pills, multi-select batch bar, presets, and old-setup banner. node tests/browser/cards-presets.mjs
import { existsSync, mkdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs"; import path from "node:path"; import { check, drag, test } from "./app.mjs";

const addLockedVaultSkill = settings => {
  const d = path.join(path.dirname(settings), "home/.agents/skill-vault/video/ed-test-vault");
  mkdirSync(d, { recursive: true });
  writeFileSync(path.join(d, "SKILL.md"), "---\nname: ed-test-vault\ndescription: Locked video skill in vault for testing Activate skip.\n---\n\n# ed-test-vault\n");
};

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

  // 0. Unused pill loads in the default List look without opening Cards or any skill
  await page.waitForSelector('.filters button:has-text("Unused")', { timeout: 30000 });
  check("Unused pill appears in default List look", true);

  // 1. Switch to Cards look via the quick look-switcher and verify keyboard focus + persistence + layout
  await page.focus('.looks button[aria-label="Cards"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector(".cards .card");
  check("Look switcher keeps keyboard focus", await page.evaluate(() => document.activeElement?.getAttribute("aria-label") === "Cards"));
  await shot("cards-1440");
  check("Cards look renders cards with descriptions and place tags", await page.locator(".cards .card .says").count() > 0 && await page.locator(".cards .meta-place").count() > 0);
  await page.reload();
  await page.waitForSelector(".cards .card");
  check("Cards look persists after reload", await page.locator('.looks button[aria-label="Cards"]').getAttribute("aria-checked") === "true");

  // Clicking a card body opens the reader panel
  await page.locator('.cards .card[data-name="impeccable"] .says').click();
  await page.waitForSelector('#reader[data-name="impeccable"]');
  check("Clicking a card opens it in the reader", true);

  // 2. Filter pills: Locked
  await page.click('.filters button:has-text("Locked")');
  await page.waitForTimeout(100);
  const lockedCount = await page.locator(".cards .card").count();
  check("Locked filter shows only locked skills", lockedCount > 0 && lockedCount === await page.locator(".cards .card.locked").count());
  await page.click('.filters button:has-text("All")');
  await page.waitForTimeout(100);

  // 3. Multi-select: locked skill skipped in batch Archive, Shift+click, Select all/Clear focus, hidden selection dropped on EVERY navigation
  await page.click('.cards .card[data-name="editar"] .pick');
  await page.click('.cards .card[data-name="cro"] .pick');
  await page.waitForSelector(".batch-bar");
  await page.click('.batch-bar >> text=Archive');
  await page.waitForSelector("#tray li");
  check("Batch Archive skips locked skill and stages unlocked one", await page.locator("#tray li").count() === 1 && (await page.locator("#toasts").innerText()).includes("1 locked skill was skipped"));
  await page.click('#tray .bare');

  // Search -> tick -> Health -> Board clears hidden selection
  await page.fill("#search", "fav");
  await page.waitForSelector('.cards .card[data-name="favicon"]');
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.waitForSelector(".batch-bar");
  await page.click("#rail >> text=Health");
  await page.click("#rail >> text=Board");
  check("Leaving Board via rail clears search selection", await page.locator(".batch-bar").count() === 0);

  // Tick two in Web, move one via its own menu -> batch bar drops the moved skill immediately
  await page.click(".place >> text=Web");
  await page.waitForSelector('.cards .card[data-name="favicon"]');
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.click('.cards .card[data-name="genjutsu"] .pick');
  await page.click('.cards .card[data-name="favicon"] .more');
  await page.click("#menu >> text=3D");
  check("Moving one selected skill drops it from the batch selection", (await page.locator(".batch-bar strong").innerText()).includes("1 skill selected"));
  await page.click('#tray .bare');
  await page.click('.batch-bar >> text=Clear');

  // Search change clears selection; look change clears selection
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.fill("#search", "cro");
  await page.waitForTimeout(120);
  check("Searching clears selection", await page.locator(".batch-bar").count() === 0);
  await page.fill("#search", "");
  await page.waitForTimeout(120);

  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.click('.looks button[aria-label="Columns"]');
  await page.click('.looks button[aria-label="Cards"]');
  check("Switching look clears selection", await page.locator(".batch-bar").count() === 0);

  // Shift+click range select + Select all focus + switching place clears selection
  const webCards = page.locator(".cards .card .pick");
  await webCards.nth(0).click();
  await webCards.nth(2).click({ modifiers: ["Shift"] });
  check("Shift+click selects a range of 3 skills", (await page.locator(".batch-bar strong").innerText()).includes("3 skills selected"));
  await page.focus('[data-batch="all"]');
  await page.keyboard.press("Enter");
  check("Select all selects all shown and keeps focus", (await page.locator('[data-batch="all"]').innerText()) === "Unselect shown" && await page.evaluate(() => document.activeElement?.dataset.batch === "all"));
  await page.click(".place >> text=Daily");
  check("Switching place clears selection so hidden skills aren't acted on", await page.locator(".batch-bar").count() === 0);

  // Batch drag moves all selected skills together
  await page.click(".place >> text=Web");
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.click('.cards .card[data-name="genjutsu"] .pick');
  await shot("cards-batch");
  await drag(page, '.cards .card[data-name="favicon"] .name', '[data-zone="3d"]');
  check("Dragging one selected skill moves all selected skills", await page.locator("#tray li").count() === 2);
  await page.click('#tray >> text=Clear');

  // Create preset from batch selection (favicon + genjutsu in Web, impeccable in Daily, ed-test-vault locked in Video)
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.click('.cards .card[data-name="genjutsu"] .pick');
  await page.click('.batch-bar >> text=Add to preset');
  await page.waitForSelector("dialog");
  await page.fill('dialog input[placeholder="Frontend Sprint"]', "Web Focus");
  await page.fill('dialog input[placeholder*="Optional"]', "Core web helpers");
  await page.fill('dialog input[type="search"]', "impeccable");
  await page.locator('dialog .pick-row:has-text("impeccable") input').check();
  await page.fill('dialog input[type="search"]', "ed-test-vault");
  await page.locator('dialog .pick-row:has-text("ed-test-vault") input').check();
  await shot("preset-modal");
  await page.click('dialog .foot .main');
  await page.waitForSelector("dialog", { state: "detached" });
  await page.click('.batch-bar >> text=Clear');
  check("Clear moves focus back into the board", await page.evaluate(() => document.activeElement?.matches("#content .name, #title")));

  // Selecting a skill in Web then clicking a preset clears selection
  await page.click(".place >> text=Web");
  await page.click('.cards .card[data-name="favicon"] .pick');
  await page.click('[data-preset="web-focus"]');
  check("Switching to a preset clears selection", await page.locator(".batch-bar").count() === 0);

  // Verify preset appears in sidebar and is active on board
  await page.waitForSelector(".preset-bar");
  await shot("preset-view");
  check("Preset shows in sidebar with 1/4 progress", (await page.locator('.preset-item:has-text("Web Focus")').innerText()).includes("1/4"));

  // 4. Move favicon from Web to Marketing first; then Activate + immediate Edit with delayed preset-save (no false conflict!), and locked skill in vault is skipped!
  await page.click(".place >> text=Web");
  await drag(page, '.cards .card[data-name="favicon"] .name', '[data-zone="marketing"]');
  await apply();
  await page.waitForSelector('.cards .card[data-name="favicon"]', { state: "detached", timeout: 15000 });
  check("Moved favicon from Web to Marketing", existsSync(`${home}/skill-vault/marketing/favicon`));

  await page.click('[data-preset="web-focus"]');
  await page.waitForSelector(".preset-bar");
  // Pending Archive is NOT overwritten by Activate; locked vault skill ed-test-vault is skipped
  await page.click('.cards .card[data-name="genjutsu"] .more');
  await page.click("#menu >> text=Archive");
  // Delay the background homes-refresh save by 450ms, then immediately click Edit and Save -> no false conflict
  let delayedOnce = false;
  await page.route("**/api/preset-save", async r => {
    if (!delayedOnce) { delayedOnce = true; await new Promise(ok => setTimeout(ok, 450)); }
    await r.continue();
  });
  await page.click('.preset-bar >> text=Move missing to Daily');
  const toastAfterAct = await page.locator("#toasts").innerText();
  check("Activate keeps pending Archive and skips locked vault skill", (await page.locator("#tray").innerText()).includes("Archive") && toastAfterAct.includes("waiting for Archive") && toastAfterAct.includes("1 locked skill was skipped"));
  await page.click('.preset-bar >> text=Edit');
  await page.waitForSelector("dialog");
  await page.fill('dialog input[placeholder*="Optional"]', "Updated right after activate");
  await page.click('dialog .foot .main');
  await page.waitForSelector("dialog", { state: "detached", timeout: 15000 });
  await page.unroute("**/api/preset-save");
  check("Edit immediately after Activate succeeds with no false conflict", (await page.locator(".preset-bar").innerText()).includes("Updated right after activate"));

  // Drop genjutsu's archive, activate again so both favicon and genjutsu move to Daily (ed-test-vault still skipped)
  await page.locator('#tray li:has-text("genjutsu") .bare').click();
  await page.click('.preset-bar >> text=Move missing to Daily');
  await page.waitForSelector("#tray li");
  check("Activate stages only unlocked missing skills to Daily", await page.locator("#tray li").count() === 2);
  await apply();
  check("Apply moved favicon and genjutsu to Daily", existsSync(`${home}/skills/favicon`) && existsSync(`${home}/skills/genjutsu`));
  await page.waitForSelector('.preset-item:has-text("Web Focus"):has-text("3/4")', { timeout: 20000 });

  // Pending move away from Daily shows accurate message (not "will move to Daily")
  await page.click('.cards .card[data-name="impeccable"] .more');
  await page.click("#menu >> text=Web");
  await page.click('.preset-bar >> text=Move missing to Daily');
  check("Activate cancels pending move away from Daily with accurate message", await page.locator("#tray li").count() === 0 && (await page.locator("#toasts").innerText()).includes("away from Daily"));

  // 5. Return to vault -> favicon goes back to Marketing (refreshed home), genjutsu to Web, impeccable stays in Daily
  await page.click('.preset-bar >> text=Return to vault');
  await page.waitForSelector("#tray li");
  const trayText = await page.locator("#tray").innerText();
  check("Return sends favicon back to Marketing (refreshed home) and genjutsu to Web", trayText.includes("Marketing") && trayText.includes("Web") && await page.locator("#tray li").count() === 2);
  check("Toast explains daily-born skill stayed in Daily", (await page.locator("#toasts").innerText()).includes("no remembered vault topic"));
  await apply();
  check("Apply returned favicon to Marketing and genjutsu to Web", existsSync(`${home}/skill-vault/marketing/favicon`) && existsSync(`${home}/skill-vault/web/genjutsu`));

  // 6. Drag a skill onto the preset + keyboard X + Reader toggle keeps Presets <details> open
  await page.click(".place >> text=Daily");
  await drag(page, '.cards .card[data-name="cro"] .name', '[data-preset="web-focus"]');
  await page.waitForSelector('.preset-item:has-text("Web Focus"):has-text("2/5")', { timeout: 15000 });
  check("Dragging a skill onto a preset adds it", true);

  await page.focus('.cards .card[data-name="cro"] .name');
  await page.keyboard.press("x");
  await page.waitForSelector(".batch-bar");
  check("Keyboard X selects focused skill", (await page.locator(".batch-bar strong").innerText()).includes("1 skill selected"));
  await page.keyboard.press("x");
  await page.waitForSelector(".batch-bar", { state: "detached" });
  check("Keyboard X again unselects it", true);

  await page.click('.cards .card[data-name="cro"] .name');
  await page.waitForSelector('#reader[data-name="cro"]');
  await page.click('#reader details[data-fold="presets"] summary');
  await page.locator('#reader .preset-check:has-text("Web Focus") input').uncheck();
  await page.waitForSelector('.preset-item:has-text("Web Focus"):has-text("1/4")', { timeout: 15000 });
  check("Reader panel toggles preset and keeps section open", await page.locator('#reader details[data-fold="presets"]').evaluate(d => d.open));

  // 7. Finding 1: a stale /api/board answer arriving after a preset save does NOT bring back old presets (holds retry so a revert would be caught immediately)
  let releaseOldBoard, oldBoardHeld = new Promise(r => releaseOldBoard = r);
  let oldBoardStarted, sawOldBoard = new Promise(r => oldBoardStarted = r);
  let releaseRetry, retryHeld = new Promise(r => releaseRetry = r);
  let boardCalls = 0;
  await page.route("**/api/board", async r => {
    boardCalls++;
    if (boardCalls === 1) { const resp = await r.fetch(); oldBoardStarted(); await oldBoardHeld; await r.fulfill({ response: resp }); }
    else if (boardCalls === 2) { await retryHeld; await r.continue(); }
    else await r.continue();
  });
  await page.evaluate(() => dispatchEvent(new Event("reload")));
  await sawOldBoard;
  await page.click('#places button:has-text("New preset")');
  await page.waitForSelector("dialog");
  await page.fill('dialog input[placeholder="Frontend Sprint"]', "Race Safe");
  await page.click('dialog .foot .main');
  await page.waitForSelector("dialog", { state: "detached" });
  releaseOldBoard();
  await page.waitForTimeout(250);
  check("Stale board response does not erase a newly saved preset", await page.locator('[data-preset="race-safe"]').count() === 1);
  releaseRetry();
  await page.waitForTimeout(150);
  await page.unroute("**/api/board");
  await page.click('[data-preset="race-safe"]');
  await page.click('.preset-bar >> text=Delete');
  await page.click('dialog button:has-text("Delete preset")');
  await page.waitForSelector("dialog", { state: "detached" });

  // 8. Columns: X does not select (verified by switching back to Cards!), horizontal scroll survives redraw, Presets sheet deletes preset
  await page.click('.looks button[aria-label="Columns"]');
  await page.waitForSelector(".cols");
  await page.focus('.cols .card[data-name="cro"] .name');
  await page.keyboard.press("x");
  await page.click('.looks button[aria-label="Cards"]');
  await page.waitForSelector(".cards .card");
  check("X does not select in Columns look (verified back in Cards)", await page.locator(".batch-bar").count() === 0 && !(await page.locator('.cards .card[data-name="cro"] .pick').isChecked()));
  await page.click('.looks button[aria-label="Columns"]');
  await page.waitForSelector(".cols");
  await page.evaluate(() => { const c = document.querySelector(".cols"); c.scrollLeft = 180; });
  const beforeScroll = await page.evaluate(() => document.querySelector(".cols").scrollLeft);
  await page.evaluate(() => dispatchEvent(new Event("redraw")));
  await page.waitForTimeout(100);
  check("Columns keeps horizontal scroll on redraw", beforeScroll > 0 && await page.evaluate(() => document.querySelector(".cols").scrollLeft) === beforeScroll);
  await page.click('#tools button:has-text("Presets")');
  await page.waitForSelector("dialog");
  await shot("presets-sheet");
  await page.click('dialog button:has-text("Delete")');
  await page.waitForSelector('dialog button:has-text("Delete preset")');
  await page.click('dialog button:has-text("Delete preset")');
  await page.waitForSelector("dialog", { state: "detached" });
  await page.click('.looks button[aria-label="Cards"]');
  check("Preset was deleted", await page.locator(".preset-item").count() === 0);

  // Recreating a deleted preset with the same name (after Activate refresh) can still be edited and deleted cleanly
  await page.click('#places button:has-text("New preset")');
  await page.waitForSelector("dialog");
  await page.fill('dialog input[placeholder="Frontend Sprint"]', "Web Focus");
  await page.click('dialog .foot .main');
  await page.waitForSelector("dialog", { state: "detached" });
  await page.click('.preset-bar >> text=Edit');
  await page.waitForSelector("dialog");
  await page.fill('dialog input[placeholder*="Optional"]', "Recreated note");
  await page.click('dialog .foot .main');
  await page.waitForSelector("dialog", { state: "detached" });
  check("Recreated preset with same name can be edited without false conflict", (await page.locator(".preset-bar").innerText()).includes("Recreated note"));
  await page.click('.preset-bar >> text=Delete');
  await page.click('dialog button:has-text("Delete preset")');
  await page.waitForSelector("dialog", { state: "detached" });
  check("Recreated preset can be deleted", await page.locator(".preset-item").count() === 0);

  // 9. Damaged presets.json: board still loads with warning, New preset disabled, file untouched
  const pfile = path.join(path.dirname(settings), "data/presets.json");
  const broken = '{"presets": [bad]}';
  writeFileSync(pfile, broken);
  await page.reload();
  await page.waitForSelector(".side-note");
  check("Damaged presets.json shows sidebar warning and keeps board working", (await page.locator(".side-note").innerText()).includes("couldn't be read") && await page.locator('#places button:has-text("New preset")').isDisabled() && readFileSync(pfile, "utf8") === broken);
  unlinkSync(pfile);

  // 10. Old-setup warning banner when toggle.py is in before mode
  const store = path.join(path.dirname(settings), "home/.agents/skill-toggle/store");
  mkdirSync(store, { recursive: true });
  writeFileSync(path.join(store, "state.json"), "[]");
  await page.reload();
  await page.waitForSelector("#old-setup:not([hidden])");
  await shot("old-setup-banner");
  check("Old setup banner appears when toggle is in before mode", (await page.locator("#old-setup").innerText()).includes("old setup"));
  unlinkSync(path.join(store, "state.json"));
}, addLockedVaultSkill);
