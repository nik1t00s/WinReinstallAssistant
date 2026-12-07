const { test, expect, _electron: electron } = require("@playwright/test");
const fs = require("node:fs"),
  path = require("node:path"),
  os = require("node:os"),
  crypto = require("node:crypto");
const root = path.resolve(__dirname, "../..");
let app, page, home, backupPath;
const errors = [];
function sha(content) {
  return crypto.createHash("sha256").update(content).digest("hex");
}
async function launch() {
  app = await electron.launch({
    executablePath: process.env.WRA_EXE || require("electron"),
    args: [
      ...(process.env.WRA_EXE ? [] : [root]),
      `--profile-dir=${path.join(home, "profile")}`,
    ],
    cwd: root,
    env: {
      ...process.env,
      APPDATA: path.join(home, "fake-appdata"),
      ELECTRON_DISABLE_SECURITY_WARNINGS: "true",
    },
  });
  page = await app.firstWindow();
  page.on("pageerror", (e) => errors.push(e.message));
  await expect(
    page.getByRole("heading", { name: "Проверьте самое важное." }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Создать копию", exact: true })
    .click();
  await app.evaluate(({ dialog, shell }) => {
    global.dialogPaths = [];
    global.dialogAnswer = 1;
    global.opened = [];
    global.confirmations = [];
    dialog.showOpenDialog = async () => ({
      canceled: !global.dialogPaths.length,
      filePaths: global.dialogPaths.length ? [global.dialogPaths.shift()] : [],
    });
    dialog.showMessageBox = async (_window, options) => {
      global.confirmations.push(options);
      return { response: global.dialogAnswer };
    };
    shell.openPath = async (target) => {
      global.opened.push(target);
      return "";
    };
  });
}
async function pick(name, folder) {
  await app.evaluate((_, value) => global.dialogPaths.push(value), folder);
  await page.getByRole("button", { name, exact: true }).click();
}
async function state() {
  return page.evaluate(() => window.assistant.snapshot());
}
async function done() {
  await expect.poll(async () => (await state()).job.status).not.toBe("running");
  const result = await state();
  expect(result.job.status).toBe("done");
  return result;
}
async function close() {
  const exited = app.waitForEvent("close");
  await app.evaluate(({ BrowserWindow }) =>
    BrowserWindow.getAllWindows()[0].close(),
  );
  await exited;
}

test.describe.configure({ mode: "serial" });
test.beforeAll(async () => {
  home = fs.mkdtempSync(path.join(os.tmpdir(), "wra-ui-"));
  fs.mkdirSync(path.join(home, "source"));
  fs.mkdirSync(path.join(home, "backups"));
  fs.writeFileSync(
    path.join(home, "source", "one.exe"),
    "SYNTHETIC INSTALLER - NEVER EXECUTE",
  );
  fs.writeFileSync(
    path.join(home, "source", "same.msi"),
    "SYNTHETIC INSTALLER - NEVER EXECUTE",
  );
  fs.writeFileSync(
    path.join(home, "source", "two.msi"),
    "SECOND SYNTHETIC INSTALLER",
  );
  fs.mkdirSync(path.join(home, "fake-appdata"), { recursive: true });
  const fixture = path.join(home, "restore-fixture");
  fs.mkdirSync(path.join(fixture, "System/TaskbarPins"), { recursive: true });
  fs.mkdirSync(path.join(fixture, "Installers"));
  const shortcut = Buffer.from("SYNTHETIC LINK - ONLY COPYING");
  fs.writeFileSync(path.join(fixture, "System/TaskbarPins/Own.lnk"), shortcut);
  const installer = Buffer.from("FAKE DO NOT EXECUTE");
  fs.writeFileSync(path.join(fixture, "Installers/own.exe"), installer);
  fs.writeFileSync(
    path.join(fixture, "manifest.json"),
    JSON.stringify({
      schema_version: 2,
      hostname: "Тестовый компьютер",
      created_at: "2026-10-15T12:00:00",
      system_settings: {
        taskbar_pins_backup_path: "System/TaskbarPins",
        taskbar_pins_count: 1,
      },
      installers: [
        {
          original_path: "synthetic",
          backup_path: "Installers/own.exe",
          sha256: sha(installer),
          size_bytes: installer.length,
        },
      ],
      files: {
        "System/TaskbarPins/Own.lnk": {
          size: shortcut.length,
          sha256: sha(shortcut),
        },
        "Installers/own.exe": {
          size: installer.length,
          sha256: sha(installer),
        },
      },
      registry_programs: [
        { name: "Тестовое приложение", version: "1.0", publisher: "Synthetic" },
      ],
    }),
  );
  await launch();
});
test.afterAll(async () => {
  if (app) {
    try {
      await close();
    } catch {
      await app.close();
    }
  }
  if (home) fs.rmSync(home, { recursive: true, force: true });
});

test("safe initial state and isolated renderer", async () => {
  await expect(
    page.getByRole("button", { name: "Подготовить план", exact: true }),
  ).toBeDisabled();
  expect(
    await page.evaluate(() => ({
      require: typeof window.require,
      process: typeof window.process,
    })),
  ).toEqual({ require: "undefined", process: "undefined" });
  expect((await state()).job.status).toBe("idle");
});

test("backup review, deduplication, native confirmation cancellation and execution", async () => {
  // This test explicitly disables every real system operation before preparing a plan.
  await page.evaluate(() =>
    window.assistant.configure({
      registry: false,
      winget: false,
      installers: true,
      wallpaper: false,
      taskbar: false,
      wifi: false,
      drivers: false,
      wifi_passwords: false,
    }),
  );
  await pick("Выбрать папку", path.join(home, "backups"));
  await pick("Добавить папку с установщиками", path.join(home, "source"));
  await page
    .getByRole("button", { name: "Подготовить план", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "План готов к проверке" }),
  ).toBeVisible();
  const prepared = await state();
  expect(prepared.plan.duplicates).toBe(1);
  await app.evaluate(() => (global.dialogAnswer = 0));
  await page
    .getByRole("button", { name: "Создать резервную копию", exact: true })
    .click();
  expect(fs.readdirSync(path.join(home, "backups"))).toHaveLength(0);
  await app.evaluate(() => (global.dialogAnswer = 1));
  await page
    .getByRole("button", { name: "Создать резервную копию", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Резервная копия создана", exact: true }),
  ).toBeVisible();
  const result = await done();
  backupPath = result.job.result.path;
  expect(result.job.result.manifest.installers).toHaveLength(2);
  expect(fs.existsSync(path.join(backupPath, "manifest.json"))).toBe(true);
  const confirmations = await app.evaluate(() => global.confirmations);
  expect(confirmations.at(-1).defaultId).toBe(0);
});

test("load backup, verify checksum, search and installer launch confirmation", async () => {
  await page.getByRole("button", { name: "Восстановить", exact: true }).click();
  await pick("Выбрать папку", backupPath);
  await page
    .getByRole("button", { name: "Открыть копию", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Установочные файлы", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Только проверить копию", exact: true })
    .click();
  await expect(
    page.getByText("Проверено на момент просмотра", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Поиск установщика").fill("two");
  await expect(
    page.getByRole("button", { name: "Запустить", exact: true }),
  ).toHaveCount(1);
  await app.evaluate(() => (global.dialogAnswer = 0));
  await page.getByRole("button", { name: "Запустить", exact: true }).click();
  expect(await app.evaluate(() => global.opened)).toHaveLength(0);
  await app.evaluate(() => (global.dialogAnswer = 1));
  await page.getByRole("button", { name: "Запустить", exact: true }).click();
  expect((await app.evaluate(() => global.opened)).at(-1)).toMatch(/two.msi$/);
});

test("corrupt installer is blocked before launch", async () => {
  const manifest = JSON.parse(
    fs.readFileSync(path.join(backupPath, "manifest.json"), "utf8"),
  );
  const entry = manifest.installers.find((e) =>
    e.backup_path.endsWith("two.msi"),
  );
  fs.writeFileSync(
    path.join(backupPath, entry.backup_path),
    "corrupted own test file",
  );
  const before = (await app.evaluate(() => global.opened)).length;
  await page.getByRole("button", { name: "Запустить", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Контрольная сумма");
  expect((await app.evaluate(() => global.opened)).length).toBe(before);
});

test("verified restore copies shortcuts only into the fake taskbar", async () => {
  await pick("Выбрать папку", path.join(home, "restore-fixture"));
  await page
    .getByRole("button", { name: "Открыть копию", exact: true })
    .click();
  await expect(
    page.getByText("Тестовый компьютер", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Закреплённые ярлыки", { exact: false }).check();
  await page
    .getByRole("button", { name: "Проверить и подготовить план", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Проверка пройдена" }),
  ).toBeVisible();
  // Changing the selection must hide the old execution button.
  await page.getByLabel("Закреплённые ярлыки", { exact: false }).uncheck();
  await expect(
    page.getByRole("button", { name: "Выполнить план", exact: true }),
  ).toHaveCount(0);
  await page.getByLabel("Закреплённые ярлыки", { exact: false }).check();
  await page
    .getByRole("button", { name: "Выполнить план", exact: true })
    .click();
  await done();
  const target = path.join(
    home,
    "fake-appdata/Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar/Own.lnk",
  );
  expect(fs.readFileSync(target, "utf8")).toBe("SYNTHETIC LINK - ONLY COPYING");
});

test("history survives complete restart", async () => {
  await page.getByRole("button", { name: "Журнал", exact: true }).click();
  expect((await state()).history).toHaveLength(2);
  await close();
  app = null;
  await launch();
  await page.getByRole("button", { name: "Журнал", exact: true }).click();
  expect((await state()).history).toHaveLength(2);
  await expect(
    page.getByRole("heading", { name: "Что уже сделано." }),
  ).toBeVisible();
});

for (const [width, height, theme] of [
  [1400, 940, "light"],
  [1100, 760, "dark"],
  [940, 680, "light"],
]) {
  test(`layout ${width}x${height} ${theme}`, async () => {
    await app.evaluate(
      ({ BrowserWindow }, size) =>
        BrowserWindow.getAllWindows()[0].setContentSize(...size),
      [width, height],
    );
    await page.evaluate((value) => {
      localStorage.setItem("wra-theme", value);
      location.reload();
    }, theme);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    for (const name of ["Создать копию", "Восстановить", "Журнал"]) {
      await page.getByRole("button", { name, exact: true }).click();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      ).toBe(true);
    }
    await page
      .getByRole("button", { name: "Создать копию", exact: true })
      .click();
    fs.mkdirSync(path.join(root, "docs/screenshots"), { recursive: true });
    await page.screenshot({
      path: path.join(root, `docs/screenshots/${width}-${theme}.png`),
    });
  });
}

test("zoom 150 percent, theme persistence, keyboard and no renderer errors", async () => {
  await app.evaluate(({ BrowserWindow }) => {
    BrowserWindow.getAllWindows()[0].setContentSize(1400, 940);
    BrowserWindow.getAllWindows()[0].webContents.setZoomFactor(1.5);
  });
  await page.keyboard.press("Tab");
  expect(await page.evaluate(() => document.activeElement.tagName)).not.toBe(
    "BODY",
  );
  expect(
    await page.evaluate(
      () =>
        document.documentElement.getBoundingClientRect().right <=
        innerWidth + 1,
    ),
  ).toBe(true);
  expect(errors).toEqual([]);
});

test("graceful application exit", async () => {
  await close();
  app = null;
});
