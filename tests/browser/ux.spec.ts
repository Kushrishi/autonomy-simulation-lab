import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("has no WCAG 2.1 A/AA violations before and after a run", async ({ page }) => {
  await page.goto("./");
  const tags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
  let results = await new AxeBuilder({ page }).withTags(tags).analyze();
  expect(results.violations).toEqual([]);

  await page.getByRole("button", { name: "Plan Path", exact: true }).click();
  results = await new AxeBuilder({ page }).withTags(tags).analyze();
  expect(results.violations).toEqual([]);
});

test("links the demo to the replay result", async ({ page }) => {
  await page.goto("./");
  const band = page.getByRole("complementary", { name: "About this page" });
  await expect(band).toContainText("80.1% less time (95% interval 78.8 to 80.8)");
  await expect(band.getByRole("link", { name: "Read the result" })).toHaveAttribute(
    "href",
    "https://github.com/Kushrishi/navigation-replay#result"
  );
});

test("does not overflow horizontally and keeps Run reachable", async ({ page }) => {
  await page.goto("./");
  const widths = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    inner: window.innerWidth,
  }));
  expect(widths.scroll).toBeLessThanOrEqual(widths.inner);
  await expect(page.getByRole("button", { name: "Run Simulation", exact: true })).toBeInViewport();
  const cell = await page.locator(".grid-cell").first().boundingBox();
  expect(cell?.width ?? 0).toBeGreaterThanOrEqual(24);
});

test("import errors are shown inline and name the bad field", async ({ page }) => {
  await page.goto("./");
  let dialogShown = false;
  page.on("dialog", (dialog) => {
    dialogShown = true;
    void dialog.dismiss();
  });
  const [chooser] = await Promise.all([
    page.waitForEvent("filechooser"),
    page.getByRole("button", { name: "Import Scenario" }).click(),
  ]);
  await chooser.setFiles({
    name: "bad.json",
    mimeType: "application/json",
    buffer: Buffer.from(
      JSON.stringify({ name: "x", rows: 4, cols: 4, start: { row: 0, col: 0 }, goal: { row: 9, col: 0 }, obstacles: [] })
    ),
  });
  await expect(page.getByRole("alert")).toContainText('"goal"');
  expect(dialogShown).toBe(false);
});

test("editor tools are a segmented control with one pressed tool", async ({ page }) => {
  await page.goto("./");
  const tools = page.getByRole("group", { name: "Editor tool" });
  await expect(tools.locator('[aria-pressed="true"]')).toHaveCount(1);
  await tools.getByRole("button", { name: "Goal" }).click();
  await expect(tools.getByRole("button", { name: "Goal" })).toHaveAttribute("aria-pressed", "true");
  await expect(tools.getByRole("button", { name: "Obstacle" })).toHaveAttribute("aria-pressed", "false");
});

test("pause, step and replay a run", async ({ page }) => {
  const time = new Date("2026-12-03T12:00:00Z");
  await page.clock.install({ time });
  await page.goto("./");
  await page.clock.pauseAt(new Date(time.getTime() + 60_000));

  const status = page.getByRole("status");
  const step = page.locator(".telemetry-pill").filter({ hasText: "Step" }).locator("strong");
  await page.getByRole("button", { name: "Run Simulation", exact: true }).click();
  await page.clock.runFor(800);
  await page.getByRole("button", { name: "Pause" }).click();
  await expect(status).toHaveText(/paused/);
  const paused = await step.textContent();

  await page.getByRole("button", { name: "Step back" }).click();
  const back = await step.textContent();
  expect(parseInt(back ?? "0")).toBe(parseInt(paused ?? "0") - 1);
  await page.getByRole("button", { name: "Step forward" }).click();
  await page.getByRole("button", { name: "Step forward" }).click();
  expect(parseInt((await step.textContent()) ?? "0")).toBe(parseInt(paused ?? "0") + 1);

  await page.getByRole("button", { name: "Resume" }).click();
  await page.clock.runFor(20_000);
  await expect(status).toHaveText(/complete/);
  const slider = page.getByRole("slider", { name: "Replay step" });
  await slider.fill("3");
  await expect(step).toHaveText(/^3 \//);
});

test("the URL hash restores the scenario and planner", async ({ page }) => {
  await page.goto("./");
  await page.getByRole("combobox", { name: "Path planner" }).selectOption("A*");
  await page.getByRole("combobox", { name: "Scenario" }).selectOption("Maze Navigation Demo");
  const url = page.url();
  expect(url).toContain("planner=A*");

  await page.goto("about:blank");
  await page.goto(url);
  await expect(page.getByRole("combobox", { name: "Path planner" })).toHaveValue("A*");
  await expect(page.getByRole("combobox", { name: "Scenario" })).toHaveValue("Maze Navigation Demo");

  // An edited grid is embedded in the hash.
  await page.locator(".grid-cell").nth(5).click();
  expect(page.url()).toContain("grid=");
  const edited = page.url();
  await page.goto("about:blank");
  await page.goto(edited);
  await expect(page.locator(".grid-cell").nth(5)).toHaveClass(/obstacle/);
});
