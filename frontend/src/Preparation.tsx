import { HardDrive, RefreshCw, ShieldCheck } from "lucide-react";
import type { Preparation as PreparationSettings, State } from "./types";

const checks = [
  [
    "personal_files",
    "Личные файлы",
    "Документы, рабочий стол, проекты и другие важные файлы сохранены отдельно. Несколько файлов открыты из копии. Личные папки можно сохранить в разделе «Личные файлы».",
  ],
  [
    "accounts",
    "Вход в аккаунты",
    "Есть доступ к почте, паролям и двухфакторному входу без старой Windows.",
  ],
  [
    "licenses",
    "Windows и лицензии",
    "Редакция Windows записана, способ активации понятен, лицензии нужных программ сохранены.",
  ],
  [
    "recovery_key",
    "BitLocker и доступ к дискам",
    "Ключи восстановления проверены и доступны отдельно от стираемого диска, либо шифрование проверено и не используется. Не вводите ключи в приложение.",
  ],
  [
    "installation_media",
    "Установочный носитель",
    "Носитель подготовлен. При создании загрузочной флешки единственная резервная копия не будет уничтожена.",
  ],
  [
    "network_driver",
    "Связь после установки",
    "Есть способ подключиться к интернету или подходящий сетевой драйвер на отдельном носителе.",
  ],
] as const;

const bytes = (value: number | null) =>
  value === null
    ? "неизвестно"
    : `${(value / 1024 ** 3).toLocaleString("ru-RU", { maximumFractionDigits: 1 })} ГБ`;

export default function Preparation({
  state,
  disabled,
  perform,
  next,
}: {
  state: State;
  disabled: boolean;
  perform: (action: () => Promise<State | null>) => Promise<void>;
  next: () => void;
}) {
  const settings = state.preferences.preparation;
  const inventory = state.readiness;
  const assessment = state.assessment;
  const update = (value: Partial<PreparationSettings>) =>
    perform(() => window.assistant.configurePreparation(value));
  return (
    <div className="preparation">
      <div className="page-heading">
        <div>
          <div className="eyebrow">ПЕРЕД ПЕРЕУСТАНОВКОЙ</div>
          <h1>Проверьте самое важное.</h1>
          <p>Где останется копия и что ещё нужно подготовить.</p>
        </div>
        <div className="heading-symbol">
          <ShieldCheck size={37} strokeWidth={1.35} />
        </div>
      </div>
      <section className="panel prep-controls">
        <h2>Ваш сценарий</h2>
        <label>
          Что планируете сделать
          <select
            value={settings.scenario}
            disabled={disabled}
            onChange={(e) =>
              update({
                scenario: e.target.value as PreparationSettings["scenario"],
              })
            }
          >
            <option value="clean">Чистая установка на этом ПК</option>
            <option value="replace">Заменить системный диск</option>
            <option value="other">Перенести данные на другой ПК</option>
            <option value="repair">Восстановительная установка Windows</option>
          </select>
        </label>
        <p>
          {settings.scenario === "repair"
            ? "Возможность сохранить приложения и файлы зависит от выбранного способа установки. Отдельная копия всё равно нужна."
            : settings.scenario === "other"
              ? "Драйверы и настройки могут не подойти другому компьютеру. Не применяйте старый набор целиком."
              : "При чистой установке или очистке диска данные могут быть удалены. Укажите ниже планируемое действие с дисками."}
        </p>
        <div className="prep-destination">
          <div>
            <strong>Папка резервной копии</strong>
            <p className="path">
              {state.preferences.destination || "Папка ещё не выбрана"}
            </p>
          </div>
          <button
            className="secondary"
            disabled={disabled}
            onClick={() => perform(() => window.assistant.pick("destination"))}
          >
            Выбрать хранилище
          </button>
        </div>
        <p>
          Проверка читает сведения о Windows, дисках, сети и состоянии
          BitLocker. В выбранной папке создаётся и сразу удаляется небольшой
          файл для проверки записи. Документы, пароли и ключи не читаются.
        </p>
        <button
          className="primary"
          disabled={disabled}
          onClick={() => perform(() => window.assistant.scanReadiness())}
        >
          <RefreshCw size={16} />
          {inventory ? "Обновить проверку" : "Проверить компьютер и хранилище"}
        </button>
      </section>
      {inventory && (
        <>
          <section className="panel prep-passport">
            <div className="section-top">
              <h2>Этот компьютер</h2>
              <span>
                Проверено:{" "}
                {new Date(inventory.checked_at).toLocaleString("ru-RU")}
              </span>
            </div>
            <dl className="prep-facts">
              <div>
                <dt>Windows</dt>
                <dd>
                  {inventory.os.Caption} · {inventory.os.OSArchitecture}
                </dd>
              </div>
              <div>
                <dt>Версия и сборка</dt>
                <dd>
                  {inventory.os.Version} · {inventory.os.BuildNumber}
                </dd>
              </div>
              <div>
                <dt>Компьютер</dt>
                <dd>{inventory.computer}</dd>
              </div>
              <div>
                <dt>Загрузка</dt>
                <dd>{inventory.firmware}</dd>
              </div>
              <div>
                <dt>Права / winget</dt>
                <dd>
                  {state.admin ? "Администратор" : "Обычный запуск"} · winget{" "}
                  {state.winget ? "доступен" : "недоступен"}
                </dd>
              </div>
              <div>
                <dt>Сетевой адаптер</dt>
                <dd>
                  {inventory.network_up === null
                    ? "Состояние неизвестно"
                    : inventory.network_up
                      ? "Есть активное соединение; доступ в интернет не проверялся"
                      : "Активное физическое соединение не найдено"}
                </dd>
              </div>
              <div>
                <dt>BitLocker</dt>
                <dd>
                  {inventory.encryption.length
                    ? inventory.encryption
                        .map(
                          (e) =>
                            `${e.mount}: ${e.status}, защита ${e.protection}`,
                        )
                        .join("; ")
                    : "Неизвестно — проверьте вручную"}
                </dd>
              </div>
              <div>
                <dt>Хранилище</dt>
                <dd>
                  {inventory.destination.path !== state.preferences.destination
                    ? "Папка изменилась — повторите проверку"
                    : inventory.destination.writable
                      ? `Запись проверена · свободно ${bytes(inventory.destination.free)}`
                      : inventory.destination.error}
                </dd>
              </div>
            </dl>
            <p>
              Свободное место показано на момент проверки. Объём будущей копии
              здесь ещё не рассчитан.
            </p>
          </section>
          <section className="panel prep-disks">
            <h2>Диски и разделы</h2>
            <p>
              Проверьте модель и объём. Номера дисков и буквы в установщике
              Windows могут отличаться. Виртуальные и составные хранилища
              требуют ручной проверки.
            </p>
            <label>
              Что собираетесь очистить
              <select
                aria-label="Что собираетесь очистить"
                value={settings.erase_target}
                disabled={disabled}
                onChange={(e) => update({ erase_target: e.target.value })}
              >
                <option value="">Не выбрано / ничего не очищаю</option>
                {settings.erase_target &&
                  !inventory.disks.some(
                    (d) => `disk:${d.id}` === settings.erase_target,
                  ) &&
                  !inventory.volumes.some(
                    (v) => `volume:${v.id}` === settings.erase_target,
                  ) && (
                    <option value={settings.erase_target}>
                      Ранее выбранный носитель не найден
                    </option>
                  )}
                {inventory.disks.map((d) => (
                  <optgroup
                    key={d.id}
                    label={`Диск ${d.number} · ${d.model} · ${bytes(d.size)}`}
                  >
                    <option value={`disk:${d.id}`}>
                      Весь диск {d.number} — все разделы
                    </option>
                    {inventory.volumes
                      .filter((v) => v.disk_id === d.id)
                      .map((v) => (
                        <option key={v.id} value={`volume:${v.id}`}>
                          Только раздел {v.partition}:{" "}
                          {v.mounts.join(", ") || "без буквы"} {v.label} ·{" "}
                          {bytes(v.size)}
                        </option>
                      ))}
                  </optgroup>
                ))}
              </select>
            </label>
            {inventory.disks.length === 0 && (
              <p>
                Карта дисков недоступна. Отсутствие данных не означает
                отсутствие риска.
              </p>
            )}
            <div className="prep-disk-list">
              {inventory.disks.map((d) => (
                <article key={d.id}>
                  <h3>
                    <HardDrive size={17} />
                    Диск {d.number} · {d.model}
                  </h3>
                  <p>
                    {bytes(d.size)} · {d.bus} · {d.style}
                  </p>
                  {inventory.volumes
                    .filter((v) => v.disk_id === d.id)
                    .map((v) => (
                      <div
                        key={v.id}
                        className={
                          assessment.destination_volume === v.id
                            ? "prep-volume selected"
                            : "prep-volume"
                        }
                      >
                        <strong>
                          {v.mounts.join(", ") ||
                            `Раздел ${v.partition} без буквы`}{" "}
                          {v.label}
                        </strong>
                        <span>
                          {bytes(v.size)} · {v.filesystem} · свободно{" "}
                          {bytes(v.free)}
                          {assessment.destination_volume === v.id
                            ? " · здесь копия"
                            : ""}
                        </span>
                      </div>
                    ))}
                </article>
              ))}
            </div>
          </section>
        </>
      )}
      <section className="panel prep-checklist">
        <h2>Подтвердите вручную</h2>
        <p>
          Отметки сохраняются. Приложение не проверяет доступ к аккаунтам,
          лицензии и содержимое ваших отдельных копий.
        </p>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() =>
            update({
              checks: Object.fromEntries(checks.map(([key]) => [key, false])),
            })
          }
        >
          Сбросить отметки
        </button>
        {checks.map(([key, label, description]) => (
          <label className="prep-check" key={key}>
            <input
              type="checkbox"
              checked={!!settings.checks[key]}
              disabled={disabled}
              onChange={(e) => update({ checks: { [key]: e.target.checked } })}
            />
            <span>
              <strong>{label}</strong>
              <small>{description}</small>
            </span>
          </label>
        ))}
      </section>
      <section
        className={`panel prep-assessment ${assessment.status}`}
        aria-live="polite"
      >
        <h2>
          {assessment.status === "blocked"
            ? "Есть риск потери резервной копии"
            : assessment.status === "attention"
              ? "Подготовка требует внимания"
              : "Пункты подготовки отмечены"}
        </h2>
        {assessment.risks.length > 0 && (
          <ul>
            {assessment.risks.map((risk, index) => (
              <li
                key={`${risk.code}-${index}`}
                className={risk.level === "blocked" ? "prep-blocked" : ""}
              >
                {risk.message}
              </li>
            ))}
          </ul>
        )}
        <p>
          Это не разрешение стирать диск. Копию ещё нужно создать и проверить.
          После подключения другого носителя, изменения папки или перед
          установкой обновите проверку.
        </p>
        <button className="secondary" disabled={disabled} onClick={next}>
          Перейти к созданию копии
        </button>
      </section>
    </div>
  );
}
