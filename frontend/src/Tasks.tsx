import { useEffect, useRef, useState } from "react";
import {
  Columns3,
  List,
  Search,
  Funnel,
  Plus,
  Calendar,
  MessageCircle,
  UserRound,
  X,
} from "lucide-react";
import {
  api,
  statuses,
  priorities,
  type User,
  type Board,
  type Task,
  type Status,
} from "./api";
import { Avatar, Modal } from "./shared";
import { TaskEditor } from "./Editors";

const columns = Object.keys(statuses) as Status[];
const palette = ["Дизайн", "Аналитика", "Разработка", "Маркетинг"];
const shortDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
});
const defaults = { assignee: "", priority: "", label: "" };

type Props = {
  user: User;
  board: Board;
  mine: boolean;
  create: number;
  refresh: () => void;
  report: (s: string) => void;
};

export default function Tasks({
  user,
  board,
  mine,
  create,
  refresh,
  report,
}: Props) {
  const [list, setList] = useState(false);
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState(defaults);
  const [filters, setFilters] = useState(false);
  const [editor, setEditor] = useState<{ status: Status; task?: Task }>();
  const [target, setTarget] = useState<Status>();
  const dragging = useRef<Task | null>(null);
  const prev = useRef(create);
  useEffect(() => {
    if (prev.current !== create) {
      prev.current = create;
      setEditor({ status: "todo" });
    }
  }, [create]);

  const counts = new Map<number, number>();
  for (const c of board.comments)
    counts.set(c.task_id, (counts.get(c.task_id) ?? 0) + 1);
  const members = new Map(board.members.map((m) => [m.id, m]));
  const search = query.trim().toLowerCase();
  const items = board.tasks.filter(
    (t) =>
      (!mine || t.assignee_id === user.id) &&
      (!options.assignee || String(t.assignee_id) === options.assignee) &&
      (!options.label || t.label === options.label) &&
      (!options.priority || t.priority === options.priority) &&
      (!search ||
        (t.title + " " + t.description).toLowerCase().includes(search)),
  );
  const count = Object.values(options).filter(Boolean).length;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  async function drop(status: Status) {
    const task = dragging.current;
    dragging.current = null;
    setTarget(undefined);
    if (!task || task.status === status) return;
    try {
      await api("/tasks/" + task.id, "PATCH", {
        version: task.version,
        status,
      });
    } catch (e) {
      report((e as Error).message);
    } finally {
      refresh();
    }
  }
  function render(t: Task) {
    const person = t.assignee_id ? members.get(t.assignee_id) : null;
    const date = t.due_date ? new Date(t.due_date + "T00:00:00") : null;
    return (
      <button
        key={t.id}
        className="card"
        draggable={!list}
        onDragStart={(e) => {
          dragging.current = t;
          e.dataTransfer.setData("text/plain", String(t.id));
          e.dataTransfer.effectAllowed = "move";
        }}
        onDragEnd={() => {
          dragging.current = null;
          setTarget(undefined);
        }}
        onClick={() => setEditor({ task: t, status: t.status })}
      >
        <span className="card-top">
          {t.label && (
            <span className={"tag tag" + palette.indexOf(t.label)}>
              {t.label}
            </span>
          )}
          <span
            className={"priority " + t.priority}
            aria-label={"Приоритет — " + priorities[t.priority]}
            title={"Приоритет — " + priorities[t.priority]}
          >
            <i />
            <i />
            <i />
          </span>
        </span>
        <strong>{t.title}</strong>
        {!list && t.description && (
          <span className="description">{t.description}</span>
        )}
        {list && (
          <span className="status">
            <i className={t.status} />
            {statuses[t.status]}
          </span>
        )}
        <span className="meta">
          {date && (
            <span
              title={date.toLocaleDateString("ru-RU")}
              className={date < today && t.status !== "done" ? "overdue" : ""}
            >
              <Calendar />
              {shortDate.format(date).replace(".", "")}
            </span>
          )}
          {counts.has(t.id) && (
            <span>
              <MessageCircle />
              {counts.get(t.id)}
            </span>
          )}
          {person ? (
            <Avatar user={person} />
          ) : (
            <span title="Не назначен" className="avatar">
              <UserRound />
            </span>
          )}
        </span>
      </button>
    );
  }
  return (
    <>
      <div className="toolbar">
        <div className="tabs">
          <button
            className={!list ? "chosen" : ""}
            onClick={() => setList(false)}
          >
            <Columns3 />
            Доска
          </button>
          <button
            className={list ? "chosen" : ""}
            onClick={() => setList(true)}
          >
            <List />
            Список
          </button>
        </div>
        <div className="tools">
          <label className="search">
            <Search />
            <input
              type="search"
              aria-label="Поиск задач"
              placeholder="Поиск задач"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <button
            className={"outline" + (count ? " active" : "")}
            onClick={() => setFilters(true)}
          >
            <Funnel />
            Фильтры{count ? " · " + count : ""}
          </button>
        </div>
      </div>
      {!items.length && (
        <div className="notice">
          {search || count ? (
            <>
              <span>Задач не найдено</span>
              <button
                className="link"
                onClick={() => {
                  setOptions(defaults);
                  setQuery("");
                }}
              >
                <X />
                Сбросить
              </button>
            </>
          ) : mine ? (
            "В этом проекте у вас пока нет задач."
          ) : (
            "Добавьте первую задачу в проект."
          )}
        </div>
      )}
      {list ? (
        <div className="list">{items.map(render)}</div>
      ) : (
        <div className="kanban">
          {columns.map((status) => {
            const tasks = items.filter((t) => t.status === status);
            return (
              <section
                key={status}
                className={"lane" + (target === status ? " target" : "")}
                onDragOver={(e) => {
                  if (dragging.current) {
                    e.preventDefault();
                    setTarget(status);
                  }
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  drop(status);
                }}
              >
                <header>
                  <span className="status">
                    <i className={status} />
                    {statuses[status]}
                  </span>
                  <span className="count">{tasks.length}</span>
                  <button
                    className="icon"
                    aria-label={"Добавить — " + statuses[status]}
                    onClick={() => setEditor({ status })}
                  >
                    <Plus />
                  </button>
                </header>
                {tasks.map(render)}
              </section>
            );
          })}
        </div>
      )}
      {editor && (
        <TaskEditor
          board={board}
          user={user}
          mine={mine}
          initial={editor.task}
          status={editor.status}
          close={() => setEditor(undefined)}
          refresh={refresh}
        />
      )}
      {filters && (
        <Modal title="Фильтры" close={() => setFilters(false)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              setOptions({
                assignee: String(data.get("assignee") || ""),
                priority: String(data.get("priority")),
                label: String(data.get("label")),
              });
              setFilters(false);
            }}
          >
            {!mine && (
              <label>
                Исполнитель
                <select name="assignee" defaultValue={options.assignee}>
                  <option value="">Все</option>
                  <option value="null">Не назначен</option>
                  {board.members.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              Приоритет
              <select name="priority" defaultValue={options.priority}>
                <option value="">Любой</option>
                {Object.entries(priorities).map(([v, n]) => (
                  <option key={v} value={v}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Метка
              <select name="label" defaultValue={options.label}>
                <option value="">Любая</option>
                {[
                  ...new Set(board.tasks.map((t) => t.label).filter(Boolean)),
                ].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
            </label>
            <footer>
              <button
                type="button"
                className="link"
                onClick={() => {
                  setOptions(defaults);
                  setFilters(false);
                }}
              >
                Сбросить
              </button>
              <button className="primary">Применить</button>
            </footer>
          </form>
        </Modal>
      )}
    </>
  );
}
