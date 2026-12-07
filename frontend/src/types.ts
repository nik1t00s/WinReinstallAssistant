export type Category =
  | "registry"
  | "winget"
  | "installers"
  | "wallpaper"
  | "taskbar"
  | "wifi"
  | "drivers";
export type Selection = Record<Category | "wifi_passwords", boolean>;
export type Preparation = {
  scenario: "clean" | "replace" | "other" | "repair";
  erase_target: string;
  checks: Record<string, boolean>;
};
export type Readiness = {
  checked_at: string;
  os: Record<string, string>;
  computer: string;
  firmware: string;
  network_up: boolean | null;
  disks: {
    id: string;
    number: number;
    model: string;
    size: number | null;
    bus: string;
    style: string;
  }[];
  volumes: {
    id: string;
    disk_id: string;
    partition: number;
    mounts: string[];
    label: string;
    filesystem: string;
    size: number | null;
    free: number | null;
  }[];
  encryption: { mount: string; protection: string; status: string }[];
  destination: {
    path: string;
    writable: boolean;
    free: number | null;
    error: string | null;
  };
  issues: string[];
};
export type Manifest = {
  schema_version: number;
  created_at: string;
  hostname: string;
  status: string;
  wifi_passwords: boolean;
  winget_export_path: string | null;
  winget_package_count: number;
  registry_programs: { name: string; version: string; publisher: string }[];
  installers: {
    original_path: string;
    backup_path: string;
    size_bytes: number;
    sha256: string;
  }[];
  system_settings: {
    wallpaper_backup_path: string | null;
    taskbar_pins_backup_path: string | null;
    wifi_profiles_backup_path: string | null;
    drivers_backup_path: string | null;
    taskbar_pins_count: number;
    wifi_profiles_count: number;
    drivers_count: number;
  };
  warnings: string[];
  files: Record<string, { size: number; sha256: string }>;
};
export type Plan = {
  id: string;
  kind: "backup" | "restore" | "personal_backup" | "personal_restore";
  selected: Partial<Record<Category, boolean>>;
  legacy?: boolean;
  target?: string;
  root?: string;
  steps: (Category | "personal")[];
  bytes?: number;
  free?: number;
  duplicates?: number;
  installer_count?: number;
  program_count?: number;
  file_count?: number;
  files?: string[];
  warnings: string[];
};
export type State = {
  preferences: {
    destination: string;
    sources: string[];
    restore: string;
    selected: Selection;
    preparation: Preparation;
    personal_sources: string[];
    personal_destination: string;
    personal_conflict: string;
  };
  readiness: Readiness | null;
  assessment: {
    status: "blocked" | "attention" | "reviewed";
    risks: { code: string; level: "blocked" | "attention"; message: string }[];
    destination_volume: string | null;
  };
  admin: boolean;
  winget: boolean;
  configuration_error: string | null;
  plan: Plan | null;
  inspected: { path: string; manifest: Manifest; verified: boolean } | null;
  history: {
    kind: string;
    time: string;
    path: string;
    warnings: string[];
    status: string;
  }[];
  job: {
    kind: string;
    status: "idle" | "running" | "done" | "error" | "cancelled";
    error?: string;
    result?: {
      path: string;
      warnings?: string[];
      manifest?: Manifest;
      details?: Record<string, unknown>;
      items?: Record<string, string>;
    };
    log: string[];
    progress: {
      current: number;
      total: number;
      name: string;
      file_current: number | null;
      file_total: number | null;
    } | null;
  };
};
type RestoreSelection = Partial<Record<Category, boolean>>;
declare global {
  interface Window {
    assistant: {
      personalPick: (which: "source" | "destination") => Promise<State | null>;
      personalPolicy: (policy: string) => Promise<State>;
      personalClear: () => Promise<State>;
      personalPlan: (restore: boolean) => Promise<State>;
      suite: (params: {
        action: string;
        folder?: number;
        selected?: string[];
        password?: string;
      }) => Promise<State | null>;
      archive: () => Promise<State | null>;
      bootstrap: () => Promise<State>;
      snapshot: () => Promise<State>;
      pick: (
        which: "destination" | "source" | "restore",
      ) => Promise<State | null>;
      removeSource: (index: number) => Promise<State>;
      configure: (selected: Partial<Selection>) => Promise<State>;
      configurePreparation: (params: Partial<Preparation>) => Promise<State>;
      scanReadiness: () => Promise<State>;
      prepareBackup: () => Promise<State>;
      inspect: () => Promise<State>;
      verify: () => Promise<State>;
      prepareRestore: (params: {
        selected: RestoreSelection;
        trust_legacy: boolean;
      }) => Promise<State>;
      execute: (id: string) => Promise<State | null>;
      cancel: () => Promise<State>;
      launch: (index: number) => Promise<boolean>;
      open: (params: {
        which: "backup" | "restore" | "history";
        index?: number;
      }) => Promise<boolean>;
      onState: (callback: (state: State) => void) => () => void;
      onError: (callback: (error: string) => void) => () => void;
    };
  }
}
