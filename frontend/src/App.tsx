import { useEffect, useState, type ReactNode } from "react";
import {
  Archive,
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Clock3,
  Download,
  FileCheck2,
  FileCode2,
  Folder,
  FolderOpen,
  HardDrive,
  History,
  Image,
  Layers,
  LoaderCircle,
  LockKeyhole,
  Moon,
  Package,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sun,
  Trash2,
  Wifi,
  X,
} from "lucide-react";
import type { Category, Manifest, State } from "./types";
import Preparation from "./Preparation";
import Personal from "./Personal";
import Transfer from "./Transfer";

const categories = [
  {
    key: "registry",
    label: "Список программ",
    description:
      "Названия, версии и издатели из реестра. Для ручной установки.",
    icon: Layers,
  },
  {
    key: "winget",
    label: "Программы через winget",
    description:
      "Список пакетов для автоматической установки на новой Windows.",
    icon: Package,
  },
  {
    key: "installers",
    label: "Установочные файлы",
    description:
      "EXE и MSI из выбранных папок. Дубликаты исключаются по SHA-256.",
    icon: Download,
  },
  {
    key: "wallpaper",
    label: "Обои рабочего стола",
    description: "Файл текущего фонового изображения.",
    icon: Image,
  },
  {
    key: "taskbar",
    label: "Закреплённые ярлыки",
    description:
      "Сохранение .lnk. На новой панели задач может потребоваться ручное закрепление.",
    icon: Layers,
  },
  {
    key: "wifi",
    label: "Wi-Fi профили",
    description: "Профили сетей. Сохранение паролей включается отдельно.",
    icon: Wifi,
  },
  {
    key: "drivers",
    label: "Сторонние драйверы",
    description: "Экспорт драйверов Windows. Нужны права администратора.",
    icon: HardDrive,
  },
] as const;
const title = (key: string) =>
  categories.find((c) => c.key === key)?.label || key;
const jobTitle = (key: string) =>
  ({
    prepare_backup: "Изучаем состав копии",
    backup: "Создаём резервную копию",
    inspect: "Открываем копию",
    verify: "Проверяем контрольные суммы",
    prepare_restore: "Проверяем план восстановления",
    restore: "Восстанавливаем выбранное",
    personal_plan: "Проверяем личные файлы",
    personal_backup: "Сохраняем личные файлы",
    personal_restore: "Восстанавливаем личные файлы",
    suite_kit: "Собираем комплект восстановления",
    suite_known: "Определяем папки Windows",
    suite_packages: "Проверяем список программ",
    suite_install: "Устанавливаем выбранные программы",
    suite_protect: "Создаём защищённый архив",
    suite_unlock: "Проверяем и открываем архив",
    suite_settings: "Сохраняем выбранные настройки",
    suite_report: "Проверяем результат переноса",
    scan_readiness: "Проверяем компьютер и хранилище",
  })[key] || key;
const bytes = (value = 0) =>
  value < 1024 * 1024
    ? `${(value / 1024).toFixed(1)} КБ`
    : value < 1024 ** 3
      ? `${(value / 1024 ** 2).toFixed(1)} МБ`
      : `${(value / 1024 ** 3).toFixed(2)} ГБ`;
const date = (value: string) => {
  const result = new Date(value);
  return Number.isNaN(result.valueOf())
    ? value
    : result.toLocaleString("ru-RU", {
        day: "numeric",
        month: "long",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
};
const restoreDefaults = {
  winget: false,
  wallpaper: false,
  taskbar: false,
  wifi: false,
  drivers: false,
};
function Notice({
  children,
  tone = "info",
}: {
  children: ReactNode;
  tone?: string;
}) {
  return (
    <div className={`notice ${tone}`}>
      <CircleHelp size={18} />
      <div>{children}</div>
    </div>
  );
}
function Empty({
  icon,
  heading,
  children,
}: {
  icon: ReactNode;
  heading: string;
  children: ReactNode;
}) {
  return (
    <div className="empty">
      <span>{icon}</span>
      <h3>{heading}</h3>
      <p>{children}</p>
    </div>
  );
}

export default function App() {
  const [state, setState] = useState<State | null>(null),
    [tab, setTab] = useState<
      "transfer" | "preparation" | "personal" | "backup" | "restore" | "history"
    >("preparation"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [theme, setTheme] = useState(
      () => localStorage.getItem("wra-theme") || "light",
    ),
    [restore, setRestore] = useState(restoreDefaults),
    [trust, setTrust] = useState(false),
    [query, setQuery] = useState(""),
    [page, setPage] = useState(0),
    [programQuery, setProgramQuery] = useState(""),
    [programPage, setProgramPage] = useState(0);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("wra-theme", theme);
  }, [theme]);
  useEffect(() => {
    let active = true;
    const off = window.assistant.onState((value) => {
        if (active) setState(value);
      }),
      offError = window.assistant.onError((value) => {
        if (active) setError(value);
      });
    window.assistant
      .bootstrap()
      .then((value) => {
        if (active) setState(value);
      })
      .catch((e) => setError(e.message));
    return () => {
      active = false;
      off();
      offError();
    };
  }, []);
  async function perform(action: () => Promise<State | null | void | boolean>) {
    setBusy(true);
    setError("");
    try {
      const value = await action();
      if (value && typeof value === "object") setState(value);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const running = state?.job.status === "running",
    disabled = busy || running;
  const manifest = state?.inspected?.manifest;
  const available = (key: string, m: Manifest) =>
    key === "winget"
      ? !!m.winget_export_path
      : key === "wallpaper"
        ? !!m.system_settings.wallpaper_backup_path
        : key === "taskbar"
          ? !!m.system_settings.taskbar_pins_backup_path
          : key === "wifi"
            ? !!m.system_settings.wifi_profiles_backup_path
            : key === "drivers"
              ? !!m.system_settings.drivers_backup_path
              : false;
  const candidate = state?.plan?.kind === tab ? state.plan : null;
  const plan =
    candidate &&
    (candidate.kind !== "restore" ||
      (Object.entries(restore).every(
        ([key, value]) =>
          Boolean(candidate.selected[key as Category]) === value,
      ) &&
        (!candidate.legacy || trust)))
      ? candidate
      : null;
  const installers = (manifest?.installers || [])
    .map((value, index) => ({ ...value, index }))
    .filter((item) =>
      item.backup_path.toLowerCase().includes(query.toLowerCase()),
    );
  const pageCount = Math.max(1, Math.ceil(installers.length / 25)),
    currentPage = Math.min(page, pageCount - 1);
  const programs = (manifest?.registry_programs || []).filter((p) =>
    `${p.name} ${p.publisher}`
      .toLowerCase()
      .includes(programQuery.toLowerCase()),
  );
  const programPages = Math.max(1, Math.ceil(programs.length / 50)),
    currentProgramPage = Math.min(programPage, programPages - 1);
  return (
    <div className="app">
      <header className="header">
        <div className="brand">
          <img src="../assets/icon.png" alt="" />
          <div>
            <strong>
              WinReinstall<span>Assistant</span>
            </strong>
            <small>Спокойная подготовка к новой Windows</small>
          </div>
        </div>
        <div className="header-right">
          <span className="permission">
            <ShieldCheck size={15} />
            {state?.admin ? "Права администратора" : "Обычный запуск"}
          </span>
          <button
            className="icon-button"
            aria-label="Сменить тему"
            title="Сменить тему"
            onClick={() => setTheme(theme === "light" ? "dark" : "light")}
          >
            {theme === "light" ? <Moon size={18} /> : <Sun size={18} />}
          </button>
        </div>
      </header>
      <div className="navigation">
        <div className="segmented">
          {[
            { key: "preparation", label: "Подготовка", icon: ShieldCheck },
            { key: "personal", label: "Личные файлы", icon: Folder },
            { key: "backup", label: "Создать копию", icon: Archive },
            { key: "restore", label: "Восстановить", icon: RotateCcw },
            { key: "transfer", label: "Перенос", icon: HardDrive },
            { key: "history", label: "Журнал", icon: History },
          ].map((item) => (
            <button
              key={item.key}
              aria-current={tab === item.key ? "page" : undefined}
              className={tab === item.key ? "active" : ""}
              onClick={() => setTab(item.key as typeof tab)}
            >
              <item.icon size={16} />
              {item.label}
            </button>
          ))}
        </div>
        <span>
          <LockKeyhole size={13} /> Данные остаются у вас
        </span>
      </div>
      <main>
        {error && (
          <div role="alert" className="notice error">
            <CircleHelp size={18} />
            <div>{error}</div>
            <button
              className="icon-button"
              aria-label="Закрыть сообщение"
              onClick={() => setError("")}
            >
              <X size={17} />
            </button>
          </div>
        )}
        {!state ? (
          <section className="panel">
            <Empty
              icon={<LoaderCircle className="spin" />}
              heading="Подготавливаем мастерскую"
            >
              {error ? (
                <button
                  className="primary"
                  onClick={() => perform(() => window.assistant.bootstrap())}
                >
                  Повторить подключение
                </button>
              ) : (
                "Получаем состояние приложения…"
              )}
            </Empty>
          </section>
        ) : (
          <>
            {state.configuration_error && (
              <Notice tone="error">{state.configuration_error}</Notice>
            )}
            {state.job.status === "error" && (
              <div role="alert">
                <Notice tone="error">{state.job.error}</Notice>
              </div>
            )}
            {state.job.status === "cancelled" && (
              <Notice tone="caution">
                Операция остановлена. Выполненные действия сохранены.
                Незавершённая копия не будет доступна для восстановления.
              </Notice>
            )}
            {running && (
              <section className="operation" role="status">
                <div className="operation-heading">
                  <span className="operation-icon">
                    <LoaderCircle className="spin" size={21} />
                  </span>
                  <div>
                    <strong>{jobTitle(state.job.kind)}</strong>
                    <p>
                      {state.job.progress
                        ? title(state.job.progress.name)
                        : "Подготавливаем файлы. Это может занять некоторое время."}
                      {state.job.progress?.file_total
                        ? ` · ${state.job.progress.file_current} из ${state.job.progress.file_total}`
                        : ""}
                    </p>
                  </div>
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => perform(() => window.assistant.cancel())}
                  >
                    Остановить после шага
                  </button>
                </div>
                {state.job.progress && state.job.progress.total > 0 ? (
                  <progress
                    max={state.job.progress.total}
                    value={state.job.progress.current}
                  />
                ) : (
                  <div className="indeterminate" />
                )}
                <p className="operation-note">
                  Остановка не прерывает текущую системную команду. Приложение
                  можно свернуть.
                </p>
              </section>
            )}
            {state.job.status === "done" &&
              ["backup", "restore"].includes(state.job.kind) && (
                <section
                  className={`completion ${state.job.result?.warnings?.length ? "partial" : ""}`}
                >
                  <CheckCircle2 size={23} />
                  <div>
                    <h3>
                      {state.job.result?.warnings?.length
                        ? "Готово, есть замечания"
                        : state.job.kind === "backup"
                          ? "Резервная копия создана"
                          : "Выбранные шаги выполнены"}
                    </h3>
                    <p>{state.job.result?.path}</p>
                    {state.job.result?.warnings?.length ? (
                      <details>
                        <summary>
                          Показать замечания ({state.job.result.warnings.length}
                          )
                        </summary>
                        {state.job.result.warnings.map((w, i) => (
                          <p key={i}>{w}</p>
                        ))}
                      </details>
                    ) : null}
                  </div>
                  <button
                    className="secondary"
                    onClick={() =>
                      perform(() =>
                        window.assistant.open({
                          which:
                            state.job.kind === "backup" ? "backup" : "restore",
                        }),
                      )
                    }
                  >
                    <FolderOpen size={16} />
                    Открыть папку
                  </button>
                </section>
              )}
            {tab === "preparation" && (
              <Preparation
                state={state}
                disabled={!!disabled}
                perform={perform}
                next={() => setTab("backup")}
              />
            )}
            {tab === "personal" && (
              <Personal state={state} disabled={!!disabled} perform={perform} />
            )}
            {tab === "transfer" && (
              <Transfer state={state} disabled={!!disabled} perform={perform} />
            )}
            {tab === "backup" && (
              <>
                <div className="page-heading">
                  <div>
                    <div className="eyebrow">ПЕРЕД НОВЫМ НАЧАЛОМ</div>
                    <h1>Сохраните привычное.</h1>
                    <p>
                      Соберите программы и настройки в одну проверяемую копию.
                    </p>
                  </div>
                  <div className="heading-symbol">
                    <Archive size={37} strokeWidth={1.35} />
                  </div>
                </div>
                <div className="workflow">
                  <aside className="workflow-rail">
                    <div className="rail-item active">
                      <span>1</span>
                      <div>
                        <strong>Выберите состав</strong>
                        <p>Только то, что пригодится</p>
                      </div>
                    </div>
                    <div className={`rail-item ${plan ? "active" : ""}`}>
                      <span>{plan ? <Check size={14} /> : 2}</span>
                      <div>
                        <strong>Посмотрите план</strong>
                        <p>Папка, объём и компоненты</p>
                      </div>
                    </div>
                    <div className="rail-item">
                      <span>3</span>
                      <div>
                        <strong>Сохраните копию</strong>
                        <p>Дождитесь отчёта о результате</p>
                      </div>
                    </div>
                    <div className="rail-note">
                      <ShieldCheck size={23} />
                      <p>
                        Это копия программ и настроек. Документы и полный образ
                        Windows сохраняются отдельно.
                      </p>
                    </div>
                  </aside>
                  <div className="workflow-main">
                    <section className="panel destination">
                      <div className="section-top">
                        <div>
                          <span className="section-number">01</span>
                          <h2>Где хранить копию</h2>
                        </div>
                        <button
                          className="secondary"
                          disabled={disabled}
                          onClick={() =>
                            perform(() => window.assistant.pick("destination"))
                          }
                        >
                          <FolderOpen size={16} />
                          {state.preferences.destination
                            ? "Изменить"
                            : "Выбрать папку"}
                        </button>
                      </div>
                      <div
                        className={`path-card ${state.preferences.destination ? "chosen" : ""}`}
                      >
                        <Folder size={20} />
                        <div>
                          <strong>
                            {state.preferences.destination ||
                              "Папка ещё не выбрана"}
                          </strong>
                          <p>
                            Внутри появится отдельная папка Backup с датой.
                            Предыдущие копии сохранятся.
                          </p>
                        </div>
                      </div>
                      <p className="helper">
                        Выберите диск или носитель, который сохранится при
                        переустановке. Буква диска сама по себе этого не
                        гарантирует.
                      </p>
                    </section>
                    <section className="panel">
                      <div className="section-top">
                        <div>
                          <span className="section-number">02</span>
                          <h2>Что взять с собой</h2>
                        </div>
                        <span className="muted-count">
                          {
                            categories.filter(
                              (c) => state.preferences.selected[c.key],
                            ).length
                          }{" "}
                          из {categories.length}
                        </span>
                      </div>
                      <div className="component-list">
                        {categories.map((item) => {
                          const checked = state.preferences.selected[item.key];
                          const unavailable =
                            (item.key === "winget" && !state.winget) ||
                            (item.key === "drivers" && !state.admin);
                          return (
                            <div
                              className={`component ${checked ? "selected" : ""}`}
                              key={item.key}
                            >
                              <label>
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  disabled={
                                    disabled || (unavailable && !checked)
                                  }
                                  onChange={(e) =>
                                    perform(() =>
                                      window.assistant.configure({
                                        [item.key]: e.target.checked,
                                      }),
                                    )
                                  }
                                />
                                <span className="component-icon">
                                  <item.icon size={20} />
                                </span>
                                <span>
                                  <strong>
                                    {item.label}
                                    {unavailable && (
                                      <em>
                                        {item.key === "winget"
                                          ? "winget недоступен"
                                          : "нужны права администратора"}
                                      </em>
                                    )}
                                  </strong>
                                  <small>{item.description}</small>
                                </span>
                              </label>
                              {item.key === "installers" && checked && (
                                <div className="component-extra">
                                  <div className="source-list">
                                    {state.preferences.sources.map(
                                      (source, index) => (
                                        <div key={source}>
                                          <Folder size={14} />
                                          <span title={source}>{source}</span>
                                          <button
                                            className="icon-button"
                                            disabled={disabled}
                                            aria-label={`Убрать папку ${index + 1}`}
                                            onClick={() =>
                                              perform(() =>
                                                window.assistant.removeSource(
                                                  index,
                                                ),
                                              )
                                            }
                                          >
                                            <X size={14} />
                                          </button>
                                        </div>
                                      ),
                                    )}
                                  </div>
                                  <button
                                    className="text-button"
                                    disabled={disabled}
                                    onClick={() =>
                                      perform(() =>
                                        window.assistant.pick("source"),
                                      )
                                    }
                                  >
                                    <Plus size={15} />
                                    Добавить папку с установщиками
                                  </button>
                                  {!state.preferences.sources.length && (
                                    <p className="helper">
                                      Нужна хотя бы одна папка. Поиск
                                      выполняется также во вложенных папках.
                                    </p>
                                  )}
                                </div>
                              )}
                              {item.key === "wifi" && checked && (
                                <div className="component-extra">
                                  <label className="password-option">
                                    <input
                                      type="checkbox"
                                      disabled={disabled || !state.admin}
                                      checked={
                                        state.preferences.selected
                                          .wifi_passwords
                                      }
                                      onChange={(e) =>
                                        perform(() =>
                                          window.assistant.configure({
                                            wifi_passwords: e.target.checked,
                                          }),
                                        )
                                      }
                                    />
                                    <span>Сохранить также пароли сетей</span>
                                  </label>
                                  <p className="helper">
                                    {state.preferences.selected.wifi_passwords
                                      ? "Пароли попадут в XML открытым текстом. Храните копию в защищённом месте."
                                      : "Без этой опции пароли открытым текстом не экспортируются. Для сохранения паролей нужны права администратора."}
                                  </p>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </section>
                  </div>
                  <aside className="review-column">
                    <section className="panel review-card">
                      <div className="eyebrow">ВАША КОПИЯ</div>
                      <h2>
                        {plan
                          ? "План готов к проверке"
                          : "Всё начинается с плана"}
                      </h2>
                      <p>
                        {plan
                          ? "Проверьте состав и место хранения."
                          : "Приложение проверит папки и оценит объём установщиков до копирования."}
                      </p>
                      <div className="review-items">
                        {categories
                          .filter((c) => state.preferences.selected[c.key])
                          .map((c) => (
                            <div key={c.key}>
                              <Check size={14} />
                              <span>{c.label}</span>
                            </div>
                          ))}
                      </div>
                      {plan ? (
                        <>
                          <div className="estimate">
                            <span>Установщики</span>
                            <strong>{bytes(plan.bytes)}</strong>
                            <small>Без учёта объёма системного экспорта</small>
                          </div>
                          <div className="plan-facts">
                            <div>
                              <span>Найдено установщиков</span>
                              <strong>{plan.installer_count}</strong>
                            </div>
                            <div>
                              <span>Дубликатов</span>
                              <strong>{plan.duplicates}</strong>
                            </div>
                            <div>
                              <span>Программ в реестре</span>
                              <strong>{plan.program_count}</strong>
                            </div>
                            <div>
                              <span>Свободно на диске</span>
                              <strong>{bytes(plan.free)}</strong>
                            </div>
                          </div>
                          <div className="plan-path">
                            <Folder size={15} />
                            <span>{plan.target}</span>
                          </div>
                          {plan.warnings.map((w, i) => (
                            <p className="review-warning" key={i}>
                              {w}
                            </p>
                          ))}
                          <button
                            className="primary full"
                            disabled={disabled}
                            onClick={() =>
                              perform(() => window.assistant.execute(plan.id))
                            }
                          >
                            <Archive size={16} />
                            Создать резервную копию
                          </button>
                          <button
                            className="text-button centered"
                            disabled={disabled}
                            onClick={() =>
                              perform(() => window.assistant.prepareBackup())
                            }
                          >
                            Пересчитать план
                          </button>
                        </>
                      ) : (
                        <button
                          className="primary full"
                          disabled={disabled || !state.preferences.destination}
                          onClick={() =>
                            perform(() => window.assistant.prepareBackup())
                          }
                        >
                          Подготовить план
                          <ArrowRight size={16} />
                        </button>
                      )}
                      <div className="review-footnote">
                        <LockKeyhole size={13} />
                        <span>Файлы не отправляются в облако</span>
                      </div>
                    </section>
                  </aside>
                </div>
              </>
            )}
            {tab === "restore" && (
              <>
                <div className="page-heading">
                  <div>
                    <div className="eyebrow">ПОСЛЕ ПЕРЕУСТАНОВКИ</div>
                    <h1>Верните своё рабочее место.</h1>
                    <p>
                      Откройте копию, проверьте её и выберите нужные действия.
                    </p>
                  </div>
                  <div className="heading-symbol">
                    <RotateCcw size={37} strokeWidth={1.35} />
                  </div>
                </div>
                <section className="panel">
                  <div className="section-top">
                    <div>
                      <span className="section-number">01</span>
                      <h2>Резервная копия</h2>
                    </div>
                    <div className="button-group">
                      <button
                        className="secondary"
                        disabled={disabled}
                        onClick={() =>
                          perform(async () => {
                            const result =
                              await window.assistant.pick("restore");
                            if (result) {
                              setRestore(restoreDefaults);
                              setTrust(false);
                              return result;
                            }
                          })
                        }
                      >
                        <FolderOpen size={16} />
                        Выбрать папку
                      </button>
                      <button
                        className="primary"
                        disabled={disabled || !state.preferences.restore}
                        onClick={() =>
                          perform(() => {
                            setRestore(restoreDefaults);
                            setTrust(false);
                            return window.assistant.inspect();
                          })
                        }
                      >
                        Открыть копию
                        <ArrowRight size={16} />
                      </button>
                    </div>
                  </div>
                  <div className="path-card">
                    <Folder size={20} />
                    <div>
                      <strong>
                        {state.preferences.restore ||
                          "Выберите папку, в которой находится manifest.json"}
                      </strong>
                      <p>
                        Просмотр копии не запускает программы и не меняет
                        Windows.
                      </p>
                    </div>
                  </div>
                </section>
                {manifest ? (
                  <>
                    <div className="restore-grid">
                      <section className="panel">
                        <div className="section-top">
                          <div>
                            <span className="section-number">02</span>
                            <h2>Выберите, что вернуть</h2>
                          </div>
                          <span
                            className={`badge ${state.inspected?.verified ? "safe" : ""}`}
                          >
                            {state.inspected?.verified
                              ? "Проверено на момент просмотра"
                              : "Проверка перед восстановлением"}
                          </span>
                        </div>
                        <div className="backup-meta">
                          <span>{date(manifest.created_at)}</span>
                          <span>{manifest.hostname}</span>
                          <span>Формат {manifest.schema_version}</span>
                        </div>
                        {manifest.status === "incomplete" && (
                          <Notice tone="error">
                            Эта копия не завершена. Восстановление из неё
                            запрещено.
                          </Notice>
                        )}
                        {manifest.schema_version === 1 && (
                          <Notice tone="caution">
                            Старая копия: контрольных сумм системных файлов нет.
                            Можно проверить сохранённые установщики. Для
                            системного восстановления нужно подтвердить
                            происхождение копии.
                          </Notice>
                        )}
                        <div className="component-list restore-options">
                          {categories
                            .filter(
                              (c) =>
                                c.key !== "registry" && c.key !== "installers",
                            )
                            .map((c) => {
                              const present = available(c.key, manifest),
                                elevated = c.key === "drivers" && !state.admin;
                              return (
                                <div
                                  className={`component ${restore[c.key as keyof typeof restore] ? "selected" : ""}`}
                                  key={c.key}
                                >
                                  <label>
                                    <input
                                      type="checkbox"
                                      checked={
                                        restore[c.key as keyof typeof restore]
                                      }
                                      disabled={
                                        disabled ||
                                        !present ||
                                        elevated ||
                                        (c.key === "winget" && !state.winget)
                                      }
                                      onChange={(e) =>
                                        setRestore({
                                          ...restore,
                                          [c.key]: e.target.checked,
                                        })
                                      }
                                    />
                                    <span className="component-icon">
                                      <c.icon size={19} />
                                    </span>
                                    <span>
                                      <strong>{c.label}</strong>
                                      <small>
                                        {!present
                                          ? "Нет в этой копии"
                                          : elevated
                                            ? "Нужны права администратора"
                                            : c.key === "winget"
                                              ? "Будут установлены доступные текущие версии пакетов"
                                              : c.key === "wifi" &&
                                                  manifest.wifi_passwords
                                                ? "Профили содержат пароли. Не публикуйте их."
                                                : c.description}
                                      </small>
                                    </span>
                                  </label>
                                </div>
                              );
                            })}
                        </div>
                        {manifest.schema_version === 1 && (
                          <label className="legacy-trust">
                            <input
                              type="checkbox"
                              checked={trust}
                              onChange={(e) => setTrust(e.target.checked)}
                              disabled={disabled}
                            />
                            <span>
                              Я знаю происхождение этой старой копии и доверяю
                              её системным файлам.
                            </span>
                          </label>
                        )}
                      </section>
                      <aside className="panel review-card">
                        <div className="eyebrow">ОСОЗНАННОЕ ВОССТАНОВЛЕНИЕ</div>
                        <h2>
                          {plan
                            ? "Проверка пройдена"
                            : "Сначала проверим файлы"}
                        </h2>
                        <p>
                          Перед выполнением приложение заново проверит состав и
                          контрольные суммы.
                        </p>
                        <div className="review-items">
                          {Object.entries(restore)
                            .filter(([, enabled]) => enabled)
                            .map(([key]) => (
                              <div key={key}>
                                <Check size={14} />
                                <span>{title(key)}</span>
                              </div>
                            ))}
                        </div>
                        {plan ? (
                          <>
                            <p className="helper">
                              Проверено файлов: {plan.file_count}
                            </p>
                            {plan.warnings.map((w, i) => (
                              <p className="review-warning" key={i}>
                                {w}
                              </p>
                            ))}
                            <button
                              className="primary full"
                              disabled={disabled}
                              onClick={() =>
                                perform(() => window.assistant.execute(plan.id))
                              }
                            >
                              <RotateCcw size={16} />
                              Выполнить план
                            </button>
                          </>
                        ) : (
                          <button
                            className="primary full"
                            disabled={
                              disabled ||
                              !Object.values(restore).some(Boolean) ||
                              manifest.status === "incomplete"
                            }
                            onClick={() =>
                              perform(() =>
                                window.assistant.prepareRestore({
                                  selected: restore,
                                  trust_legacy: trust,
                                }),
                              )
                            }
                          >
                            <ShieldCheck size={16} />
                            Проверить и подготовить план
                          </button>
                        )}
                        <button
                          className="secondary full"
                          disabled={disabled}
                          onClick={() =>
                            perform(() => window.assistant.verify())
                          }
                        >
                          <FileCheck2 size={16} />
                          Только проверить копию
                        </button>
                        <p className="helper">
                          Windows не переустанавливается и диски не
                          форматируются. Выполненные системные изменения не
                          откатываются автоматически.
                        </p>
                      </aside>
                    </div>
                    <section className="panel">
                      <div className="section-top">
                        <div>
                          <span className="section-number">03</span>
                          <h2>Установочные файлы</h2>
                        </div>
                        <label className="search">
                          <Search size={16} />
                          <input
                            aria-label="Поиск установщика"
                            value={query}
                            placeholder="Найти установщик"
                            onChange={(e) => {
                              setQuery(e.target.value);
                              setPage(0);
                            }}
                          />
                        </label>
                      </div>
                      {manifest.installers.length ? (
                        <>
                          <div className="installer-list">
                            {installers
                              .slice(currentPage * 25, (currentPage + 1) * 25)
                              .map((item) => (
                                <div key={item.index}>
                                  <span className="file-icon">
                                    <FileCode2 size={20} />
                                  </span>
                                  <div>
                                    <strong>
                                      {item.backup_path.split(/[\\/]/).pop()}
                                    </strong>
                                    <small>
                                      {bytes(item.size_bytes)} · SHA-256
                                      проверяется перед запуском
                                    </small>
                                  </div>
                                  <button
                                    className="secondary"
                                    disabled={disabled}
                                    onClick={() =>
                                      perform(() =>
                                        window.assistant.launch(item.index),
                                      )
                                    }
                                  >
                                    <Play size={14} />
                                    Запустить
                                  </button>
                                </div>
                              ))}
                          </div>
                          <div className="pagination">
                            <span>Найдено {installers.length}</span>
                            <button
                              aria-label="Предыдущие установщики"
                              disabled={!currentPage}
                              onClick={() => setPage(currentPage - 1)}
                            >
                              <ChevronLeft size={17} />
                            </button>
                            <span>
                              {currentPage + 1} / {pageCount}
                            </span>
                            <button
                              aria-label="Следующие установщики"
                              disabled={currentPage >= pageCount - 1}
                              onClick={() => setPage(currentPage + 1)}
                            >
                              <ChevronRight size={17} />
                            </button>
                          </div>
                        </>
                      ) : (
                        <Empty
                          icon={<Package />}
                          heading="Установщиков в копии нет"
                        >
                          Программы из winget устанавливаются отдельным шагом.
                          Список реестра ниже поможет найти остальные вручную.
                        </Empty>
                      )}
                    </section>
                    <section className="panel">
                      <div className="section-top">
                        <div>
                          <h2>Программы из реестра</h2>
                          <p>
                            Справочный список на момент копирования ·{" "}
                            {manifest.registry_programs.length}. Установщики и
                            настройки этих программ сюда автоматически не
                            входят.
                          </p>
                        </div>
                        <label className="search">
                          <Search size={16} />
                          <input
                            aria-label="Поиск программы"
                            value={programQuery}
                            placeholder="Название или издатель"
                            onChange={(e) => {
                              setProgramQuery(e.target.value);
                              setProgramPage(0);
                            }}
                          />
                        </label>
                      </div>
                      {programs.length ? (
                        <>
                          <div className="table-wrap">
                            <table>
                              <thead>
                                <tr>
                                  <th>Программа</th>
                                  <th>Версия</th>
                                  <th>Издатель</th>
                                </tr>
                              </thead>
                              <tbody>
                                {programs
                                  .slice(
                                    currentProgramPage * 50,
                                    (currentProgramPage + 1) * 50,
                                  )
                                  .map((p, i) => (
                                    <tr key={i}>
                                      <td>{p.name}</td>
                                      <td>{p.version}</td>
                                      <td>{p.publisher}</td>
                                    </tr>
                                  ))}
                              </tbody>
                            </table>
                          </div>
                          <div className="pagination">
                            <span>Найдено {programs.length}</span>
                            <button
                              aria-label="Предыдущие программы"
                              disabled={!currentProgramPage}
                              onClick={() =>
                                setProgramPage(currentProgramPage - 1)
                              }
                            >
                              <ChevronLeft size={17} />
                            </button>
                            <span>
                              {currentProgramPage + 1} / {programPages}
                            </span>
                            <button
                              aria-label="Следующие программы"
                              disabled={currentProgramPage >= programPages - 1}
                              onClick={() =>
                                setProgramPage(currentProgramPage + 1)
                              }
                            >
                              <ChevronRight size={17} />
                            </button>
                          </div>
                        </>
                      ) : (
                        <p className="helper">
                          Нет записей, соответствующих поиску.
                        </p>
                      )}
                    </section>
                  </>
                ) : (
                  <section className="panel">
                    <Empty
                      icon={<RotateCcw />}
                      heading="Здесь появится содержимое копии"
                    >
                      Выберите папку и откройте manifest.json. Можно посмотреть
                      программы и установщики до любых изменений системы.
                    </Empty>
                  </section>
                )}
              </>
            )}
            {tab === "history" && (
              <>
                <div className="page-heading">
                  <div>
                    <div className="eyebrow">ИСТОРИЯ ДЕЙСТВИЙ</div>
                    <h1>Что уже сделано.</h1>
                    <p>Последние 20 завершённых операций на этом компьютере.</p>
                  </div>
                  <div className="heading-symbol">
                    <History size={37} strokeWidth={1.35} />
                  </div>
                </div>
                <section className="panel">
                  {state.history.length ? (
                    <div className="history-list">
                      {[...state.history].reverse().map((item, index) => (
                        <div key={`${item.time}-${index}`}>
                          <span
                            className={`history-icon ${item.status === "partial" ? "warning" : ""}`}
                          >
                            {item.kind === "backup" ? (
                              <Archive size={22} />
                            ) : (
                              <RotateCcw size={22} />
                            )}
                          </span>
                          <div>
                            <h3>
                              {item.kind === "backup"
                                ? "Резервная копия"
                                : "Восстановление"}
                              <span
                                className={`badge ${item.status === "partial" ? "warning" : "safe"}`}
                              >
                                {item.status === "partial"
                                  ? "Есть замечания"
                                  : "Завершено"}
                              </span>
                            </h3>
                            <p>{date(item.time)}</p>
                            <small>{item.path}</small>
                            {item.warnings.length > 0 && (
                              <details>
                                <summary>
                                  Замечания ({item.warnings.length})
                                </summary>
                                {item.warnings.map((w, i) => (
                                  <p key={i}>{w}</p>
                                ))}
                              </details>
                            )}
                          </div>
                          <button
                            className="secondary"
                            onClick={() =>
                              perform(() =>
                                window.assistant.open({
                                  which: "history",
                                  index: state.history.length - 1 - index,
                                }),
                              )
                            }
                          >
                            <FolderOpen size={16} />
                            Открыть папку
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <Empty icon={<Clock3 />} heading="История начинается здесь">
                      После создания копии или восстановления здесь появятся
                      время, путь и результат операции.
                    </Empty>
                  )}
                </section>
              </>
            )}
            {state.job.log.length > 0 && (
              <details className="panel log-panel">
                <summary>
                  Подробности операции <span>{state.job.log.length} строк</span>
                </summary>
                <pre>{state.job.log.join("\n")}</pre>
              </details>
            )}
          </>
        )}
        <footer>
          <ShieldCheck size={15} />
          <span>Сначала план. Затем проверка. И только потом изменения.</span>
          <span>WinReinstallAssistant 2.0</span>
        </footer>
      </main>
    </div>
  );
}
