import { useEffect, useState } from "react";
import { Bell, CalendarClock, CheckCheck } from "lucide-react";
import { api, type Project } from "./api";
import { Modal, Avatar, useSubmit } from "./shared";

type Notice = {
  id: number;
  is_read: boolean;
  project: string;
  event: {
    actor_name: string;
    actor_id: number;
    task_id: number | null;
    project_id: number;
    summary: string;
    detail: string;
    created_at: string;
  };
};
type Result = { unread: number; items: Notice[]; before: number | null };
type Deadline = {
  id: number;
  title: string;
  project_id: number;
  project: string;
  due_date: string;
};
const stamp = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});
export function localDay() {
  const now = new Date();
  return [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
  ].join("-");
}
export function useDay() {
  const [day, setDay] = useState(localDay);
  useEffect(() => {
    const timer = setInterval(() => setDay(localDay()), 30000);
    return () => clearInterval(timer);
  }, []);
  return day;
}
export default function Inbox({
  projects,
  go,
  refresh,
}: {
  projects: Project[];
  go: (pid: number, tid: number | null) => void;
  refresh: () => void;
}) {
  const [visible, show] = useState(false);
  const [filter, setFilter] = useState<"all" | "new" | "due">("all");
  const [result, setResult] = useState<Result>();
  const [due, setDue] = useState<Deadline[]>([]);
  const [pages, setPages] = useState(1);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { submit, warning, pending } = useSubmit();
  const today = useDay();
  const close = () => {
    show(false);
    setFilter("all");
    setPages(1);
  };
  useEffect(() => {
    let active = true;
    async function load() {
      setBusy(true);
      setError("");
      try {
        const query = new URLSearchParams({
          limit: visible ? "30" : "1",
          unread_only: String(filter === "new"),
        });
        const [page, deadlines] = await Promise.all([
          api<Result>("/notifications?" + query),
          visible
            ? api<Deadline[]>("/notifications/deadlines?today=" + today)
            : Promise.resolve([]),
        ]);
        for (let i = 1; i < pages && active && page.before; i++) {
          query.set("before", String(page.before));
          const next = await api<Result>("/notifications?" + query);
          page.items.push(...next.items);
          page.before = next.before;
        }
        if (active) {
          setResult(page);
          setDue(deadlines);
        }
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
  }, [projects, visible, filter, pages, today]);
  function read(item?: Notice) {
    if (!result?.items.length) return;
    const through = result.items[0].id;
    submit(async () => {
      if (!item?.is_read)
        await api(
          "/notifications/read?" +
            (item ? "id=" + item.id : "through=" + through),
          "POST",
        );
      if (item) {
        close();
        go(item.event.project_id, item.event.task_id);
      } else refresh();
    });
  }
  return (
    <>
      <button
        className="icon bell"
        aria-label="Уведомления"
        title="Уведомления"
        onClick={() => show(true)}
      >
        <Bell />
        {!!result?.unread && (
          <span>{result.unread > 99 ? "99+" : result.unread}</span>
        )}
      </button>
      {visible && (
        <Modal title="Уведомления" close={close} wide>
          <div className="tabs inbox-tabs">
            {(["all", "new", "due"] as const).map((key, i) => (
              <button
                key={key}
                className={filter === key ? "chosen" : ""}
                onClick={() => {
                  setFilter(key);
                  setPages(1);
                }}
              >
                {["Все", "Новые", "Сроки"][i]}{" "}
                {key === "new"
                  ? result?.unread
                  : key === "due"
                    ? due.length
                    : ""}
              </button>
            ))}
          </div>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {warning}
          {filter === "due" ? (
            <>
              <p className="inbox-explain">
                Ваши открытые задачи со сроком до завтра включительно
              </p>
              {due.map((d) => (
                <button
                  key={d.id}
                  className="event-row"
                  onClick={() => {
                    close();
                    go(d.project_id, d.id);
                  }}
                >
                  <CalendarClock />
                  <span className="event-copy">
                    <strong>{d.title}</strong>
                    <small>
                      {d.project} · {d.due_date.split("-").reverse().join(".")}
                    </small>
                  </span>
                  <small className={d.due_date < today ? "late" : ""}>
                    {d.due_date < today
                      ? "Просрочено"
                      : d.due_date === today
                        ? "Сегодня"
                        : "Завтра"}
                  </small>
                </button>
              ))}
              {!due.length && !busy && !error && (
                <div className="report-empty">Ближайших сроков нет</div>
              )}
            </>
          ) : (
            <>
              {!!result?.unread && (
                <button
                  className="link read-all"
                  disabled={pending || busy}
                  onClick={() => read()}
                >
                  <CheckCheck />
                  Прочитать все
                </button>
              )}
              {result?.items.map((n) => (
                <button
                  className={"event-row" + (n.is_read ? "" : " unread")}
                  disabled={pending}
                  key={n.id}
                  onClick={() => read(n)}
                >
                  <Avatar
                    user={{ name: n.event.actor_name, id: n.event.actor_id }}
                  />
                  <span className="event-copy">
                    <strong>{n.event.actor_name}</strong>{" "}
                    <time>{stamp.format(new Date(n.event.created_at))}</time>
                    <span>{n.event.summary}</span>
                    {n.event.detail && <small>{n.event.detail}</small>}
                    <small>{n.project}</small>
                  </span>
                </button>
              ))}
              {!result?.items.length && !busy && !error && (
                <div className="report-empty">
                  <Bell />
                  {filter === "new"
                    ? "Всё прочитано"
                    : "Здесь появятся назначения и ответы коллег"}
                </div>
              )}
              {result?.before && (
                <button
                  className="outline more"
                  onClick={() => setPages((n) => n + 1)}
                  disabled={busy}
                >
                  Показать ещё
                </button>
              )}
            </>
          )}
        </Modal>
      )}
    </>
  );
}
