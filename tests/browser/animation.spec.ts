import { expect, test } from "@playwright/test";

for (const action of ["Visualize Search", "Run Simulation"]) {
  test(`Reset stops ${action} and allows a fresh run`, async ({ page }) => {
    const time = new Date("2026-12-03T12:00:00Z");
    await page.clock.install({ time });
    await page.goto("./");
    await page.clock.pauseAt(new Date(time.getTime() + 60_000));

    const status = page.locator(".telemetry-pill").filter({ hasText: "Status" }).locator("strong");
    const reset = page.getByRole("button", { name: "Reset", exact: true });
    const run = page.getByRole("button", { name: action, exact: true });
    await run.click();
    await page.clock.runFor(400);
    await expect(status).toHaveText(action === "Visualize Search" ? "searching" : "running");
    await expect(reset).toBeEnabled();
    if (action === "Visualize Search") {
      expect(await page.locator(".grid-cell.visited").count()).toBeGreaterThan(0);
    } else {
      await expect(page.locator(".grid-cell.robot")).not.toHaveClass(/\bstart\b/);
    }

    await reset.click();
    await expect(status).toHaveText("idle");
    await expect(page.locator(".grid-cell.robot")).toHaveClass(/\bstart\b/);
    await expect(page.locator(".grid-cell.visited, .grid-cell.path")).toHaveCount(0);
    const resetState = await page.locator(".simulator-card").innerHTML();
    await page.clock.runFor(2000);
    await expect(status).toHaveText("idle");
    expect(await page.locator(".simulator-card").innerHTML()).toBe(resetState);

    await run.click();
    await page.clock.runFor(400);
    await expect(status).toHaveText(action === "Visualize Search" ? "searching" : "running");
    await reset.click();
    await page.clock.runFor(1000);
    await expect(status).toHaveText("idle");
  });
}

test("scenario and planner selects expose keyboard focus", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("./");
  await page.keyboard.press("Tab");
  for (const name of ["Scenario", "Path planner"]) {
    const select = page.getByRole("combobox", { name, exact: true });
    await select.focus();
    expect(await select.evaluate((element) => {
      const style = getComputedStyle(element);
      return element.matches(":focus-visible") && style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0;
    })).toBe(true);
  }
  for (const selector of [".grid-cell", ".editor-tool-button", "select"]) {
    expect(await page.locator(selector).first().evaluate((element) =>
      getComputedStyle(element).transitionDuration
    )).toBe("0s");
  }
});
