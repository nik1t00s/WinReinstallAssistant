const { test, expect, _electron: electron } = require("@playwright/test");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const root = path.resolve(__dirname, "../..");
let app, page, home;
const errors = [];

async function launch() {
  app = await electron.launch({
    executablePath: process.env.WRA_EXE || require("electron"),
    args: [
      ...(process.env.WRA_EXE ? [] : [root]),
      `--profile-dir=${path.join(home, "profile")}`,
    ],
    cwd: root,
    env: { ...process.env, APPDATA: path.join(home, "fake-appdata") },
  });
  page = await app.firstWindow();
  page.on("pageerror", (error) => errors.push(error.message));
  await expect(
    page.getByRole("heading", { name: "Проверьте самое важное." }),
  ).toBeVisible();
}
async function close() {
  const closed = app.waitForEvent("close");
  await app.evaluate(({ BrowserWindow }) =>
    BrowserWindow.getAllWindows()[0].close(),
  );
  await closed;
  app = null;
}

test.describe.configure({ mode: "serial" });
test.beforeAll(async () => {
  home = fs.mkdtempSync(path.join(os.tmpdir(), "wra-preparation-"));
  fs.mkdirSync(path.join(home, "destination"));
  fs.mkdirSync(path.join(home, "fake-appdata"));
  await launch();
});
test.afterAll(async () => {
  if (app) await close();
  // Remove only this test's generated directory after checking its absolute parent.
  if (
    home &&
    path.dirname(home) === path.resolve(os.tmpdir()) &&
    path.basename(home).startsWith("wra-preparation-")
  )
    fs.rmSync(home, { recursive: true, force: true });
});

test("manual preparation persists without implicit scan", async () => {
  const state = await page.evaluate(() => window.assistant.snapshot());
  expect(state.readiness).toBeNull();
  await page.getByRole("checkbox", { name: /^Вход в аккаунты/ }).click();
  await expect
    .poll(
      async () =>
        (await page.evaluate(() => window.assistant.snapshot())).preferences
          .preparation.checks.accounts,
    )
    .toBe(true);
  await close();
  await launch();
  await expect(
    page.getByRole("checkbox", { name: /^Вход в аккаунты/ }),
  ).toBeChecked();
  expect(
    (await page.evaluate(() => window.assistant.snapshot())).readiness,
  ).toBeNull();
});

test("explicit live metadata scan and write probe, collision and stale destination", async () => {
  test.setTimeout(90000);
  await app.evaluate(
    ({ dialog }, destination) => {
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [destination],
      });
    },
    path.join(home, "destination"),
  );
  await page
    .getByRole("button", { name: "Выбрать хранилище", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Проверить компьютер и хранилище" })
    .click();
  await expect
    .poll(
      async () =>
        (await page.evaluate(() => window.assistant.snapshot())).job.status,
      { timeout: 70000 },
    )
    .not.toBe("running");
  const state = await page.evaluate(() => window.assistant.snapshot());
  expect(state.job.status).toBe("done");
  expect(state.readiness.destination.writable).toBe(true);
  expect(fs.readdirSync(path.join(home, "destination"))).toEqual([]);
  await expect(
    page.getByRole("heading", { name: "Этот компьютер", exact: true }),
  ).toBeVisible();
  // On hosts exposing a physical map, verify the real temp folder is blocked as an erase target.
  if (state.assessment.destination_volume) {
    await page
      .getByLabel("Что собираетесь очистить")
      .selectOption(`volume:${state.assessment.destination_volume}`);
    await expect(
      page.getByRole("heading", { name: "Есть риск потери резервной копии" }),
    ).toBeVisible();
  } else {
    expect(
      state.assessment.risks.some((r) => r.code === "unknown_storage"),
    ).toBe(true);
  }
  fs.mkdirSync(path.join(home, "other"));
  await app.evaluate(
    ({ dialog }, destination) => {
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [destination],
      });
    },
    path.join(home, "other"),
  );
  await page
    .getByRole("button", { name: "Выбрать хранилище", exact: true })
    .click();
  await expect(
    page.getByText("Папка копии изменилась. Повторите проверку.", {
      exact: true,
    }),
  ).toBeVisible();
});

test("preparation layouts, dark theme, keyboard and navigation", async () => {
  for (const [width, height] of [
    [1400, 940],
    [940, 680],
  ]) {
    await app.evaluate(
      ({ BrowserWindow }, size) =>
        BrowserWindow.getAllWindows()[0].setSize(...size),
      [width, height],
    );
    await page
      .getByRole("heading", { name: "Проверьте самое важное." })
      .scrollIntoViewIfNeeded();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  }
  await page.getByRole("button", { name: "Сменить тему" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByLabel("Что планируете сделать").focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await page.screenshot({
    path: path.join(root, "test-results/preparation-dark.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Перейти к созданию копии" }).click();
  await expect(
    page.getByRole("heading", { name: "Сохраните привычное." }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
