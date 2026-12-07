const { app, BrowserWindow, ipcMain, dialog, shell } = require("electron");
const path = require("node:path"),
  fs = require("node:fs");
const { pathToFileURL } = require("node:url");
const { BackendBridge } = require("./backend-bridge.cjs");
app.commandLine.appendSwitch("lang", "ru-RU");
const isolated = process.argv.find((v) => v.startsWith("--profile-dir="));
if (isolated) app.setPath("userData", path.resolve(isolated.slice(14)));
const portableKit = process.argv.includes("--portable-kit");
if (portableKit)
  app.setPath(
    "userData",
    path.resolve(path.dirname(process.execPath), "../Profile"),
  );
const root = path.resolve(__dirname, ".."),
  renderer = path.join(root, "renderer/index.html");
let window,
  bridge,
  closing = false,
  confirming = false,
  closingPrompt = false;
const names = {
  personal: "Личные файлы",
  registry: "Список программ из реестра",
  winget: "Программы через winget",
  installers: "Установочные файлы",
  wallpaper: "Обои",
  taskbar: "Закреплённые ярлыки",
  wifi: "Wi-Fi профили",
  drivers: "Драйверы",
};
function backend() {
  if (!bridge)
    bridge = new BackendBridge({
      packaged: app.isPackaged,
      root,
      resources: process.resourcesPath,
      profile: app.getPath("userData"),
      onJob: (value) => {
        if (window && !window.isDestroyed())
          window.webContents.send("state:changed", value);
      },
      onError: (error) => {
        if (window && !window.isDestroyed())
          window.webContents.send("backend:error", error);
      },
    });
  return bridge;
}
function register(channel, handler) {
  ipcMain.handle(channel, (event, ...args) => {
    if (
      event.sender !== window.webContents ||
      event.senderFrame?.url !== pathToFileURL(renderer).href
    )
      throw new Error("Недопустимый источник команды.");
    return handler(...args);
  });
}
function createWindow() {
  window = new BrowserWindow({
    width: 1340,
    height: 920,
    minWidth: 940,
    minHeight: 680,
    title: "WinReinstallAssistant",
    icon: path.join(root, "assets/icon.ico"),
    backgroundColor: "#f5f5f7",
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  window.setMenuBarVisibility(false);
  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  window.webContents.on("will-navigate", (event, url) => {
    if (url !== pathToFileURL(renderer).href) event.preventDefault();
  });
  register("personal:pick", async (which) => {
    if (!["source", "destination"].includes(which))
      throw new Error("Неверный выбор папки.");
    const result = await dialog.showOpenDialog(window, {
      title:
        which === "source"
          ? "Личная папка для сохранения"
          : "Куда восстановить файлы",
      properties: ["openDirectory", "createDirectory"],
    });
    return result.canceled
      ? null
      : backend().request("personal_configure", {
          [which]: result.filePaths[0],
        });
  });
  register("personal:policy", (policy) =>
    backend().request("personal_policy", { policy }),
  );
  register("personal:clear", () =>
    backend().request("personal_configure", { clear: true }),
  );
  register("personal:plan", (restore) =>
    backend().request("personal_plan", { restore: restore === true }),
  );
  register("suite:run", async (params) => {
    const actions = [
      "known",
      "packages",
      "install",
      "kit",
      "protect",
      "unlock",
      "report",
      "resume",
      "reset_queue",
      "settings",
      "known_add",
      "hydrate",
      "network",
    ];
    if (!params || !actions.includes(params.action))
      throw new Error("Неизвестная операция.");
    if (!["known", "packages", "report"].includes(params.action)) {
      const answer = await dialog.showMessageBox(window, {
        type: "question",
        buttons: ["Отмена", "Продолжить"],
        defaultId: 0,
        cancelId: 0,
        message: "Выполнить выбранный шаг переноса?",
        detail:
          params.action === "hydrate"
            ? "Запросить постоянное локальное хранение всех выбранных личных папок? Облачный провайдер может загрузить их содержимое и занять место на диске. Дождитесь завершения синхронизации."
            : params.action === "install"
              ? "Установка выбранных пакетов winget принимает их соглашения. Возможны UAC и запросы установщиков."
              : "Проверьте источник и назначение в разделе «Перенос». Исходные файлы не удаляются.",
      });
      if (answer.response !== 1) return null;
    }
    const clean = {
      action: params.action,
      selected: params.selected,
      password: params.password,
      folder: params.folder,
    };
    if (params.action === "kit")
      clean.runtime = app.isPackaged
        ? path.dirname(process.execPath)
        : path.join(root, "dist/win-unpacked");
    return backend().request("suite", clean);
  });
  register("suite:archive", async () => {
    const result = await dialog.showOpenDialog(window, {
      properties: ["openFile"],
      filters: [{ name: "AES 7z", extensions: ["7z"] }],
    });
    if (result.canceled) return null;
    return backend().request("configure_archive", {
      path: result.filePaths[0],
    });
  });
  register("app:bootstrap", async () => {
    let state = await backend().request("bootstrap");
    if (portableKit && !state.preferences.restore)
      state = await backend().request("configure", {
        restore: path.resolve(path.dirname(process.execPath), "../Backup"),
      });
    return state;
  });
  register("state:snapshot", () => backend().request("snapshot"));
  register("folder:pick", async (which) => {
    if (!["destination", "source", "restore"].includes(which))
      throw new Error("Неизвестная папка.");
    const value = await dialog.showOpenDialog(window, {
      title:
        which === "source"
          ? "Папка с установщиками"
          : which === "restore"
            ? "Папка с manifest.json"
            : "Где хранить резервные копии",
      properties:
        which === "destination"
          ? ["openDirectory", "createDirectory"]
          : ["openDirectory"],
    });
    if (value.canceled) return null;
    return backend().request("configure", { [which]: value.filePaths[0] });
  });
  register("source:remove", (index) =>
    backend().request("configure", { remove_source: index }),
  );
  register("options:save", (selected) =>
    backend().request("configure", { selected }),
  );
  register("preparation:save", (params) =>
    backend().request("configure_preparation", params),
  );
  for (const method of [
    "prepare_backup",
    "inspect",
    "verify",
    "prepare_restore",
    "cancel",
    "scan_readiness",
  ])
    register("operation:" + method, (params = {}) =>
      backend().request(method, params),
    );
  register("plan:execute", async (id) => {
    if (confirming) throw new Error("Подтверждение уже открыто.");
    confirming = true;
    try {
      const plan = await backend().request("describe_plan", { id });
      const restore = plan.kind.endsWith("restore");
      const response = await dialog.showMessageBox(window, {
        type: "question",
        buttons: [
          "Отмена",
          restore ? "Восстановить выбранное" : "Создать копию",
        ],
        defaultId: 0,
        cancelId: 0,
        message: restore
          ? plan.kind === "personal_restore"
            ? "Восстановить файлы в новую папку?"
            : "Применить выбранные изменения к Windows?"
          : "Создать отдельную резервную копию?",
        detail: `${restore ? "Источник" : "Новая папка"}: ${restore ? plan.root + "\nНазначение: " + (plan.target || "Windows") : plan.target}\n\n${plan.steps.map((v) => "• " + names[v]).join("\n")}\n\n${plan.warnings.join("\n")}\n\n${restore ? "Установки и системные настройки могут потребовать прав администратора. Уже выполненные изменения не откатываются автоматически." : "Существующие копии не перезаписываются. Сохраняется только выбранный состав; это не образ Windows."}`,
      });
      if (response.response !== 1) return null;
      return backend().request("execute", { id });
    } finally {
      confirming = false;
    }
  });
  register("installer:launch", async (index) => {
    if (confirming) throw new Error("Подтверждение уже открыто.");
    confirming = true;
    try {
      const item = await backend().request("installer", { index });
      const response = await dialog.showMessageBox(window, {
        type: "question",
        buttons: ["Отмена", "Запустить"],
        defaultId: 0,
        cancelId: 0,
        message: `Запустить установщик ${item.name}?`,
        detail:
          "Запускайте только установщики из доверенной копии. Контрольная сумма проверена; она не подтверждает безопасность программы.\n\n" +
          item.path,
      });
      if (response.response !== 1) return false;
      const checked = await backend().request("installer", { index });
      if (checked.path !== item.path)
        throw new Error("Состав копии изменился.");
      const error = await shell.openPath(checked.path);
      if (error) throw new Error(error);
      return true;
    } finally {
      confirming = false;
    }
  });
  register("folder:open", async (params) => {
    const folder = await backend().request("open_folder", params);
    if (!fs.statSync(folder).isDirectory()) throw new Error("Ожидалась папка.");
    const error = await shell.openPath(folder);
    if (error) throw new Error(error);
    return true;
  });
  window.on("close", async (event) => {
    if (closing) return;
    event.preventDefault();
    if (bridge?.closed) {
      closing = true;
      window.close();
      return;
    }
    if (closingPrompt || confirming) return;
    closingPrompt = true;
    try {
      const state = await backend().request("snapshot");
      if (state.job.status === "running") {
        const answer = await dialog.showMessageBox(window, {
          type: "info",
          buttons: ["Продолжить работу", "Остановить после текущего шага"],
          defaultId: 0,
          cancelId: 0,
          message: "Операция ещё выполняется.",
          detail:
            "Системные команды не прерываются посередине. После остановки дождитесь результата и повторите выход. Уже выполненные изменения сохранятся.",
        });
        if (answer.response === 1) await backend().request("cancel");
        return;
      }
      if (bridge && !(await bridge.dispose()))
        throw new Error("Обработчик ещё завершается. Повторите выход позже.");
      closing = true;
      window.close();
    } catch (error) {
      await dialog.showMessageBox(window, {
        type: "error",
        message: error.message,
      });
    } finally {
      closingPrompt = false;
    }
  });
  window
    .loadFile(renderer)
    .catch((error) =>
      dialog.showErrorBox("WinReinstallAssistant", error.message),
    );
}
if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.whenReady().then(createWindow);
  app.on("second-instance", () => {
    window?.show();
    window?.focus();
  });
  app.on("before-quit", (event) => {
    if (bridge && !bridge.closed && !closing) {
      event.preventDefault();
      window?.close();
    }
  });
  app.on("window-all-closed", () => app.quit());
}
