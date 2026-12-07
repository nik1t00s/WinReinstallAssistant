const { test, expect, _electron: electron } = require("@playwright/test");
const fs = require("node:fs"),
  os = require("node:os"),
  path = require("node:path"),
  crypto = require("node:crypto");
test("encrypted transfer and portable kit open the included backup", async () => {
  test.setTimeout(120000);
  const root = path.resolve(__dirname, "../.."),
    home = fs.mkdtempSync(path.join(os.tmpdir(), "wra-kit-"));
  let app, portable;
  try {
    for (const name of ["backup", "output", "profile"])
      fs.mkdirSync(path.join(home, name));
    fs.mkdirSync(path.join(home, "backup/Personal/Folder-1"), {
      recursive: true,
    });
    const data = Buffer.from("synthetic transfer");
    fs.writeFileSync(
      path.join(home, "backup/Personal/Folder-1/test.txt"),
      data,
    );
    fs.writeFileSync(
      path.join(home, "backup/manifest.json"),
      JSON.stringify({
        schema_version: 3,
        status: "complete",
        personal_folders: ["Synthetic"],
        files: {
          "Personal/Folder-1/test.txt": {
            size: data.length,
            sha256: crypto.createHash("sha256").update(data).digest("hex"),
          },
        },
      }),
    );
    const exe = process.env.WRA_EXE || require("electron");
    app = await electron.launch({
      executablePath: exe,
      args: [
        ...(process.env.WRA_EXE ? [] : [root]),
        `--profile-dir=${path.join(home, "profile")}`,
      ],
      cwd: root,
    });
    const page = await app.firstWindow();
    await page.getByRole("button", { name: "Перенос", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Вернитесь к работе." }),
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
          { timeout: 90000 },
        )
        .toBe("done");
      return page.evaluate(() => window.assistant.snapshot());
    };
    await pick("Выбрать исходную копию", path.join(home, "backup"));
    await pick(
      "Выбрать папку для комплекта или архива",
      path.join(home, "output"),
    );
    await page.getByLabel("Пароль архива").fill("Synthetic-secret-12345");
    await page
      .getByRole("button", { name: "Создать защищённый архив" })
      .click();
    const protectedState = await done();
    expect(fs.existsSync(protectedState.job.result.path)).toBe(true);
    await pick("Выбрать защищённый 7z", protectedState.job.result.path);
    await page.getByLabel("Пароль архива").fill("Synthetic-secret-12345");
    await page
      .getByRole("button", { name: "Открыть архив в новой папке" })
      .click();
    const unlocked = await done();
    expect(
      fs.readFileSync(
        path.join(unlocked.job.result.path, "Personal/Folder-1/test.txt"),
        "utf8",
      ),
    ).toBe("synthetic transfer");
    await page
      .getByRole("button", { name: "Собрать комплект восстановления" })
      .click();
    const kit = (await done()).job.result.path;
    expect(fs.existsSync(path.join(kit, "START.cmd"))).toBe(true);
    portable = await electron.launch({
      executablePath: path.join(kit, "App/WinReinstallAssistant.exe"),
      args: ["--portable-kit"],
      cwd: kit,
    });
    const portablePage = await portable.firstWindow();
    await expect
      .poll(
        async () =>
          (await portablePage.evaluate(() => window.assistant.snapshot()))
            .preferences.restore,
      )
      .toBe(path.join(kit, "Backup"));
    await portable.close();
    portable = null;
    await app.evaluate(({ BrowserWindow }) =>
      BrowserWindow.getAllWindows()[0].setSize(940, 680),
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  } finally {
    if (portable) await portable.close();
    if (app) await app.close();
    if (
      path.dirname(home) === path.resolve(os.tmpdir()) &&
      path.basename(home).startsWith("wra-kit-")
    )
      fs.rmSync(home, { recursive: true, force: true });
  }
});
