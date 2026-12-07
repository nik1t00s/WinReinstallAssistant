import type { State } from "./types";

export default function Personal({
  state,
  disabled,
  perform,
}: {
  state: State;
  disabled: boolean;
  perform: (action: () => Promise<State | null | boolean>) => Promise<void>;
}) {
  const plan = state.plan?.kind.startsWith("personal_") ? state.plan : null;
  const result =
    state.job.kind.startsWith("personal_") &&
    state.job.kind !== "personal_plan" &&
    state.job.status === "done"
      ? state.job.result
      : null;
  return (
    <div className="preparation">
      <div className="page-heading">
        <div>
          <div className="eyebrow">ВАШИ ДАННЫЕ</div>
          <h1>Сохраните личные файлы.</h1>
          <p>
            Только явно выбранные папки. Восстановление — в новую папку без
            замены существующих файлов.
          </p>
        </div>
      </div>
      <section className="panel">
        <h2>Что сохранить</h2>
        <p>
          Добавьте реальные папки Документов, Рабочего стола, проектов или
          другие каталоги. Облачные файлы сначала загрузите локально. Открытые
          приложения закройте самостоятельно для согласованной копии.
        </p>
        <ul>
          {state.preferences.personal_sources.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() => perform(() => window.assistant.personalPick("source"))}
        >
          Добавить личную папку
        </button>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() => perform(() => window.assistant.personalClear())}
        >
          Очистить выбор папок
        </button>
        <p>Хранилище: {state.preferences.destination || "не выбрано"}</p>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() => perform(() => window.assistant.pick("destination"))}
        >
          Выбрать хранилище файлов
        </button>
        <button
          className="primary"
          disabled={
            disabled ||
            !state.preferences.destination ||
            !state.preferences.personal_sources.length
          }
          onClick={() => perform(() => window.assistant.personalPlan(false))}
        >
          Рассчитать копию личных файлов
        </button>
      </section>
      <section className="panel">
        <h2>Восстановление личных файлов</h2>
        <label>
          Если файлы уже существуют
          <select
            disabled={disabled}
            value={state.preferences.personal_conflict}
            onChange={(e) =>
              perform(() => window.assistant.personalPolicy(e.target.value))
            }
          >
            <option value="new">Создать новую отдельную папку</option>
            <option value="skip">
              В выбранную папку, существующие пропустить
            </option>
            <option value="keep_both">
              В выбранную папку, сохранить оба файла
            </option>
          </select>
        </label>
        <p>Источник: {state.preferences.restore || "не выбран"}</p>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() => perform(() => window.assistant.pick("restore"))}
        >
          Выбрать копию личных файлов
        </button>
        <p>
          Назначение: {state.preferences.personal_destination || "не выбрано"}
        </p>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() =>
            perform(() => window.assistant.personalPick("destination"))
          }
        >
          Куда восстановить файлы
        </button>
        <button
          className="primary"
          disabled={
            disabled ||
            !state.preferences.restore ||
            !state.preferences.personal_destination
          }
          onClick={() => perform(() => window.assistant.personalPlan(true))}
        >
          Проверить и рассчитать восстановление файлов
        </button>
        <p>
          Внутри новой папки Restored… будут каталоги Personal/Folder-1,
          Folder-2… Исходные абсолютные пути не применяются: файлы можно вернуть
          под другим пользователем и с другими буквами дисков.
        </p>
      </section>
      {plan && (
        <section className="panel">
          <h2>План личных файлов</h2>
          <p>
            Файлов: {plan.file_count} · Объём:{" "}
            {((plan.bytes || 0) / 1024 ** 2).toFixed(1)} МБ
          </p>
          <p>Новая папка: {plan.target}</p>
          {plan.warnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
          <button
            className="primary"
            disabled={disabled}
            onClick={() => perform(() => window.assistant.execute(plan.id))}
          >
            Подтвердить план файлов
          </button>
        </section>
      )}
      {result && (
        <section className="panel" role="status">
          <h2>
            {result.warnings?.length
              ? "Файлы сохранены частично"
              : "Файловая операция завершена"}
          </h2>
          <p>{result.path}</p>
          {result.warnings?.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </section>
      )}
      <section className="panel">
        <p>
          Пустые папки и времена файлов переносятся. Права ACL и альтернативные
          потоки не переносятся. Ссылки и junction отклоняются. Облачные файлы
          должны быть полностью доступны локально. До 10 000 файлов на набор.
          Обычная копия не шифруется; защищённый архив создаётся в разделе
          «Перенос». секреты выбирайте осознанно. После копирования проверьте
          документы вручную.
        </p>
      </section>
    </div>
  );
}
