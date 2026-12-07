const { test, expect, _electron: electron } = require("@playwright/test");
const fs = require("node:fs"),
  path = require("node:path"),
  os = require("node:os");
test("personal folders backup and restore in a separate directory", async () => {
  const root = path.resolve(__dirname, "../..");
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "wra-personal-"));
  let app;
  try {
    for (const name of ["source", "backup", "restore", "profile"])
      fs.mkdirSync(path.join(home, name));
    fs.writeFileSync(path.join(home, "source", "заметка.txt"), "PERSONAL TEST");
    fs.writeFileSync(path.join(home, "restore", "заметка.txt"), "KEEP");
    app = await electron.launch({
      executablePath: process.env.WRA_EXE || require("electron"),
      args: [
        ...(process.env.WRA_EXE ? [] : [root]),
        `--profile-dir=${path.join(home, "profile")}`,
      ],
      cwd: root,
    });
    const page = await app.firstWindow();
    await page
      .getByRole("button", { name: "Личные файлы", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Сохраните личные файлы." }),
    ).toBeVisible();
    await app.evaluate(({ dialog }) => {
      global.paths = [];
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [global.paths.shift()],
      });
      dialog.showMessageBox = async () => ({ response: 1 });
    });
    const pick = async (name, folder) => {
      await app.evaluate((_, p) => global.paths.push(p), folder);
      await page.getByRole("button", { name, exact: true }).click();
    };
    const done = async () => {
      await expect
        .poll(
          async () =>
            (await page.evaluate(() => window.assistant.snapshot())).job.status,
        )
        .toBe("done");
      return page.evaluate(() => window.assistant.snapshot());
    };
    await pick("Добавить личную папку", path.join(home, "source"));
    await pick("Выбрать хранилище файлов", path.join(home, "backup"));
    await page
      .getByRole("button", { name: "Рассчитать копию личных файлов" })
      .click();
    await expect(
      page.getByRole("heading", { name: "План личных файлов" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Подтвердить план файлов" }).click();
    const copied = await done();
    expect(copied.job.kind).toBe("personal_backup");
    const backup = copied.job.result.path;
    expect(
      fs.readFileSync(
        path.join(backup, "Personal/Folder-1/заметка.txt"),
        "utf8",
      ),
    ).toBe("PERSONAL TEST");
    await pick("Выбрать копию личных файлов", backup);
    await pick("Куда восстановить файлы", path.join(home, "restore"));
    await page
      .getByRole("button", {
        name: "Проверить и рассчитать восстановление файлов",
      })
      .click();
    await expect(
      page.getByRole("heading", { name: "План личных файлов" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Подтвердить план файлов" }).click();
    const restored = await done();
    expect(restored.job.kind).toBe("personal_restore");
    expect(
      fs.readFileSync(
        path.join(restored.job.result.path, "Personal/Folder-1/заметка.txt"),
        "utf8",
      ),
    ).toBe("PERSONAL TEST");
    expect(
      fs.readFileSync(path.join(home, "restore", "заметка.txt"), "utf8"),
    ).toBe("KEEP");
    await app.evaluate(({ BrowserWindow }) =>
      BrowserWindow.getAllWindows()[0].setSize(940, 680),
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({path:path.join(root,"test-results/personal.png"),fullPage:true});
  } finally {
    if (app) await app.close();
    if (
      path.dirname(home) === path.resolve(os.tmpdir()) &&
      path.basename(home).startsWith("wra-personal-")
    )
      fs.rmSync(home, { recursive: true, force: true });
  }
});
