import { useState, useEffect } from "react";
import type { State } from "./types";
export default function Transfer({
  state,
  disabled,
  perform,
}: {
  state: State;
  disabled: boolean;
  perform: (a: () => Promise<State | null | boolean>) => Promise<void>;
}) {
  const [password, setPassword] = useState(""),
    [selected, setSelected] = useState<string[]>([]);
  useEffect(() => setSelected([]), [state.preferences.restore]);
  const result = state.job.kind.startsWith("suite_") ? state.job.result : null;
  const packages = (result?.details?.packages || []) as {
    id: string;
    source: string;
  }[];
  const folders = (result?.details?.folders || []) as {
    label: string;
    path: string;
  }[];
  const report = result?.details as
    | {
        activation?: boolean | null;
        devices?: { name: string; code: number }[] | null;
        preparation?: { risks: { message: string }[] };
      }
    | undefined;
  const run = (action: string) =>
    perform(() => window.assistant.suite({ action, selected, password }));
  return (
    <div className="preparation">
      <div className="page-heading">
        <div>
          <h1>Вернитесь к работе.</h1>
          <p>
            Комплект, программы и проверка результата после установки Windows.
          </p>
        </div>
      </div>
      <section className="panel">
        <h2>Источник и назначение</h2>
        <p>Копия: {state.preferences.restore || "не выбрана"}</p>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => perform(() => window.assistant.pick("restore"))}
        >
          Выбрать исходную копию
        </button>
        <p>
          Назначение: {state.preferences.personal_destination || "не выбрано"}
        </p>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() =>
            perform(() => window.assistant.personalPick("destination"))
          }
        >
          Выбрать папку для комплекта или архива
        </button>
      </section>
      <section className="panel">
        <h2>Папки и продолжение</h2>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("hydrate")}
        >
          Запросить локальное хранение выбранных облачных папок
        </button>
        <p>
          Может потребоваться загрузка всего выбранного объёма из облака. После
          завершения синхронизации повторите план личной копии. Незагруженные
          файлы не считаются сохранёнными.
        </p>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("known")}
        >
          Показать стандартные папки Windows
        </button>
        {folders.map((f, index) => (
          <p key={f.path}>
            <strong>{f.label}</strong>: {f.path} — добавьте этот путь через
            выбор личной папки.
          </p>
        ))}
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("resume")}
        >
          Загрузить последний план личной копии
        </button>
        <p>
          Затем подтвердите план в разделе «Личные файлы». Уже записанные файлы
          сверяются, а не копируются заново. Изменённые источники требуют нового
          набора.
        </p>
      </section>
      <section className="panel">
        <h2>Самостоятельный комплект</h2>
        <p>
          Создаёт новую папку с полной сборкой приложения, выбранной копией,
          START.cmd и инструкцией README.txt. Доступен запуск без установленных
          Python/Node.js. Сначала проверьте запуск с носителя.
        </p>
        <button
          disabled={
            disabled ||
            !state.preferences.restore ||
            !state.preferences.personal_destination
          }
          className="primary"
          onClick={() => run("kit")}
        >
          Собрать комплект восстановления
        </button>
      </section>
      <section className="panel">
        <h2>Программы</h2>
        <p>
          Источник — проверенный экспорт winget из копии программ. Список
          реестра остаётся справочным: совпадение названий не доказывает наличие
          пакета или лицензии. Локальные EXE запускаются вручную в разделе
          восстановления.
        </p>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => {
            setSelected([]);
            run("packages");
          }}
        >
          Показать доступные пакеты из копии
        </button>
        {packages.map((p, i) => (
          <label key={p.source + p.id}>
            <input
              type="checkbox"
              checked={selected.includes(p.source + ":" + p.id)}
              onChange={(e) =>
                setSelected(
                  e.target.checked
                    ? [...selected, p.source + ":" + p.id]
                    : selected.filter((v) => v !== p.source + ":" + p.id),
                )
              }
            />
            {p.id} · {p.source}
          </label>
        ))}
        <button
          disabled={disabled || !selected.length}
          className="primary"
          onClick={() => run("install")}
        >
          Установить выбранные программы
        </button>
        <p>
          Успешные элементы сохраняются между запусками и пропускаются. Ошибки
          можно повторить выбором пакетов. Прерванные установки требуют ручной
          проверки. Версии могут отличаться от прежних.
        </p>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("reset_queue")}
        >
          Сбросить отметки очереди после ручной проверки
        </button>
      </section>
      <section className="panel">
        <h2>Защищённая копия</h2>
        <p>
          AES-256 7z с паролем минимум 12 символов. Пароль не сохраняется. Имена
          файлов шифруются; исходная открытая копия остаётся на месте. Храните
          пароль отдельно.
        </p>
        <label>
          Пароль архива
          <input
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <button
          disabled={disabled || password.length < 12}
          className="primary"
          onClick={async () => {
            await run("protect");
            setPassword("");
          }}
        >
          Создать защищённый архив
        </button>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => perform(() => window.assistant.archive())}
        >
          Выбрать защищённый 7z
        </button>
        <button
          disabled={disabled || !password}
          className="secondary"
          onClick={async () => {
            await run("unlock");
            setPassword("");
          }}
        >
          Открыть архив в новой папке
        </button>
      </section>
      <section className="panel">
        <h2>Настройки и завершение</h2>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("network")}
        >
          Подготовить сетевые драйверы из проверенной копии
        </button>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("settings")}
        >
          Сохранить закладки Chrome/Edge и настройки VSCode
        </button>
        <p>
          Восстановите файлы в новую папку; установите сетевой драйвер
          производителя, если сети нет. Импорт старых драйверов допустим только
          для совместимого оборудования. Проверьте активацию в «Параметры →
          Система», Windows Update и Диспетчер устройств. Откройте важные
          документы и проверьте вход в аккаунты.
        </p>
        <p>
          Закладки браузера экспортируйте штатно в HTML; после установки
          импортируйте через менеджер закладок. Пароли и сессии проверяйте через
          синхронизацию. Настройки приложений и лицензии требуют отдельного
          экспорта; переносить весь AppData нельзя.
        </p>
        <button
          disabled={disabled}
          className="secondary"
          onClick={() => run("report")}
        >
          Повторить проверку компьютера
        </button>
      </section>
      {result && (
        <section className="panel" role="status">
          <h2>Результат шага</h2>
          <p>{result.path}</p>
          {result.warnings?.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
          {result.items && (
            <ul>
              {Object.entries(result.items).map(([id, status]) => (
                <li key={id}>
                  {id}:{" "}
                  {status === "done"
                    ? "установка выполнена"
                    : status.startsWith("error")
                      ? "ошибка установки — можно повторить"
                      : "нужна ручная проверка"}
                </li>
              ))}
            </ul>
          )}
          {report?.preparation && (
            <>
              <p>
                Активация:{" "}
                {report.activation === true
                  ? "Windows сообщает об активированной лицензии"
                  : report.activation === false
                    ? "активированная лицензия не найдена"
                    : "сведения недоступны"}
              </p>
              <p>
                Устройства с ошибками:{" "}
                {report.devices === null
                  ? "сведения недоступны"
                  : report.devices?.length || 0}
              </p>
              <ul>
                {report.devices?.map((d, i) => (
                  <li key={i}>
                    {d.name}: код {d.code}
                  </li>
                ))}
                {report.preparation.risks.map((risk, i) => (
                  <li key={i}>{risk.message}</li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}
    </div>
  );
}
