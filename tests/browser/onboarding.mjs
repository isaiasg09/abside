import { check, test } from "./app.mjs";

await test("onboarding", async ({ at }) => {
  const { page, shot } = await at();
  const guide = page.locator('dialog[aria-label="Welcome guide"]');
  await guide.waitFor({ state: "visible" });
  await shot("welcome-guide-first-step");
  check("first launch opens the welcome guide", await guide.isVisible());
  check("the guide starts at step one", (await guide.innerText()).includes("Step 1 of 4"));
  check("keyboard focus stays inside the dialog", await guide.locator(":focus").count() === 1);
  check("the dialog offers a direct skip", await guide.getByRole("button", { name: "Skip" }).isVisible());
  await guide.getByRole("button", { name: "Skip" }).click();
  await guide.waitFor({ state: "detached" });
  await page.reload();
  await page.waitForSelector("#rail button");
  check("skipping stays remembered after reload", await guide.count() === 0);

  await page.setViewportSize({ width: 1024, height: 768 });
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.locator("#rail button").filter({ hasText: "Settings" }).click();
  await page.getByRole("button", { name: "Show welcome guide" }).click();
  await guide.waitFor({ state: "visible" });
  const frame = await guide.evaluate(d => {
    const r = d.getBoundingClientRect();
    return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: d.clientWidth, scroll: d.scrollWidth, background: getComputedStyle(d).backgroundColor };
  });
  check("the guide fits a 1024 by 768 dark screen", frame.left >= 0 && frame.top >= 0 && frame.right <= 1024 && frame.bottom <= 768 && frame.scroll <= frame.width && frame.background !== "rgb(255, 255, 255)", JSON.stringify(frame));
  await shot("welcome-guide-dark-1024");
  await page.keyboard.press("Enter");
  check("Enter advances the guide", (await guide.innerText()).includes("Step 2 of 4"));
  await guide.getByRole("button", { name: "Back" }).click();
  check("Back returns to the previous step", (await guide.innerText()).includes("Step 1 of 4"));
  for (const step of [2, 3, 4]) {
    await guide.getByRole("button", { name: "Next" }).click();
    check(`Next opens step ${step}`, (await guide.innerText()).includes(`Step ${step} of 4`));
  }
  check("the final step points to the organizer skill", (await guide.innerText()).includes("skill-vault-organizer"));
  await shot("welcome-guide-final-step");
  await guide.getByRole("button", { name: "Finish" }).click();
  await guide.waitFor({ state: "detached" });
  await page.reload();
  await page.waitForSelector("#rail button");
  check("finishing stays remembered after reload", await guide.count() === 0);

  await page.locator("#rail button").filter({ hasText: "Settings" }).click();
  await page.getByRole("button", { name: "Show welcome guide" }).click();
  await guide.waitFor({ state: "visible" });
  for (let step = 1; step < 4; step++) await guide.getByRole("button", { name: "Next" }).click();
  await guide.getByRole("button", { name: "Create a topic" }).click();
  await page.getByRole("dialog", { name: "New topic" }).waitFor({ state: "visible" });
  check("the optional action opens topic creation without adding one", !(await page.locator("#places .place").allInnerTexts()).some(text => text.includes("Welcome topic")));
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.waitForSelector('dialog[aria-label="New topic"]', { state: "detached" });
});
