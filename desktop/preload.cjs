const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("assistant", {
  personalPick: (which) => ipcRenderer.invoke("personal:pick", which),
  personalPolicy: (policy) => ipcRenderer.invoke("personal:policy", policy),
  personalClear: () => ipcRenderer.invoke("personal:clear"),
  personalPlan: (restore) => ipcRenderer.invoke("personal:plan", restore),
  suite: (params) => ipcRenderer.invoke("suite:run", params),
  archive: () => ipcRenderer.invoke("suite:archive"),
  bootstrap: () => ipcRenderer.invoke("app:bootstrap"),
  snapshot: () => ipcRenderer.invoke("state:snapshot"),
  pick: (which) => ipcRenderer.invoke("folder:pick", which),
  removeSource: (index) => ipcRenderer.invoke("source:remove", index),
  configure: (options) => ipcRenderer.invoke("options:save", options),
  configurePreparation: (params) =>
    ipcRenderer.invoke("preparation:save", params),
  scanReadiness: () => ipcRenderer.invoke("operation:scan_readiness"),
  prepareBackup: () => ipcRenderer.invoke("operation:prepare_backup"),
  inspect: () => ipcRenderer.invoke("operation:inspect"),
  verify: () => ipcRenderer.invoke("operation:verify"),
  prepareRestore: (params) =>
    ipcRenderer.invoke("operation:prepare_restore", params),
  execute: (id) => ipcRenderer.invoke("plan:execute", id),
  cancel: () => ipcRenderer.invoke("operation:cancel"),
  launch: (index) => ipcRenderer.invoke("installer:launch", index),
  open: (params) => ipcRenderer.invoke("folder:open", params),
  onState: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on("state:changed", listener);
    return () => ipcRenderer.removeListener("state:changed", listener);
  },
  onError: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on("backend:error", listener);
    return () => ipcRenderer.removeListener("backend:error", listener);
  },
});
