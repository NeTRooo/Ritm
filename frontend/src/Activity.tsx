import { useEffect, useState } from "react";
import { ChevronRight, History } from "lucide-react";
import { api, type Board } from "./api";
import { Avatar } from "./shared";
import "./reports.css";

const categories = {
  all: "Все события",
  task: "Задачи",
  comment: "Комментарии",
  team: "Команда",
  project: "Проект",
};
type EventRow = {
  id: number;
  actor_name: string;
  actor_id: number;
  kind: keyof typeof categories;
  summary: string;
  detail: string;
  created_at: string;
  task_id: number | null;
};
type Page = { items: EventRow[]; before: number | null };
const day = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric",
});
const time = new Intl.DateTimeFormat("ru-RU", {
  hour: "2-digit",
  minute: "2-digit",
});

export default function Activity({
  board,
  openTask,
}: {
  board: Board;
  openTask: (id: number) => void;
}) {
  const [kind, setKind] = useState("all");
  const [pages, setPages] = useState(1);
  const [rows, setRows] = useState<Page>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    async function load() {
      setBusy(true);
      setError("");
      try {
        const items: EventRow[] = [];
        let before: number | null = null;
        for (let i = 0; i < pages; i++) {
          const query = new URLSearchParams();
          if (kind !== "all") query.set("kind", kind);
          if (before) query.set("before", String(before));
          const page: Page = await api(
            "/projects/" + board.project.id + "/activity?" + query,
          );
          if (!active) return;
          items.push(...page.items);
          before = page.before;
          if (!before) break;
        }
        setRows({ items, before });
      } catch (e) {
        if (active) setError((e as Error).message);
      } finally {
        if (active) setBusy(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [board, kind, pages]);
  return (
    <section className="history" aria-label="Журнал активности">
      <div className="report-title">
        <h2>Журнал активности</h2>
        <select
          aria-label="Тип события"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setPages(1);
            setRows(undefined);
          }}
        >
          {Object.entries(categories).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!rows && !error && <p>Загрузка…</p>}
      {rows?.items.length === 0 && (
        <div className="report-empty">
          <History />{" "}
          {kind === "all"
            ? "Здесь появятся изменения задач и команды"
            : "Событий этого типа пока нет"}
        </div>
      )}
      {rows?.items.map((row, i) => {
        const date = new Date(row.created_at);
        const label = day.format(date);
        const content = (
          <>
            <Avatar user={{ id: row.actor_id, name: row.actor_name }} />
            <span className="event-copy">
              <strong>{row.actor_name}</strong>{" "}
              <time dateTime={row.created_at}>{time.format(date)}</time>
              <span>{row.summary}</span>
              {row.detail && <small>{row.detail}</small>}
            </span>
            <span className="kind">{categories[row.kind]}</span>
            {row.task_id && <ChevronRight />}
          </>
        );
        return (
          <div key={row.id}>
            {(!i ||
              label !== day.format(new Date(rows.items[i - 1].created_at))) && (
              <h3>{label}</h3>
            )}
            {row.task_id ? (
              <button
                className="event-row"
                onClick={() => openTask(row.task_id!)}
              >
                {content}
              </button>
            ) : (
              <div className="event-row">{content}</div>
            )}
          </div>
        );
      })}
      {rows?.before && (
        <button
          className="outline more"
          disabled={busy}
          onClick={() => setPages((n) => n + 1)}
        >
          Показать ещё
        </button>
      )}
    </section>
  );
}
