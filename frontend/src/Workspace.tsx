import { useState, useEffect, useCallback, useRef } from "react";
import {
  Menu,
  History,
  ChartColumn,
  Users,
  SquareCheck,
  LayoutGrid,
  LogOut,
  Plus,
  Layers,
  Smartphone,
  UserRound,
  Folder,
  Ellipsis,
  X,
} from "lucide-react";
import { Brand, Avatar } from "./shared";
import { api, useConnection, type Board, type Project, type User } from "./api";
import Analytics from "./Analytics";
import Inbox from "./Inbox";
import Activity from "./Activity";
import { Team, ProjectEditor, TaskEditor } from "./Editors";
import Tasks from "./Tasks";

export default function Workspace({
  user,
  end,
}: {
  user: User;
  end: () => void;
}) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [board, setBoard] = useState<Board | null>();
  const [error, setError] = useState("");
  const [view, setView] = useState<"board" | "mine" | "activity" | "analytics">(
    "board",
  );
  const mine = view === "mine";
  const [opened, setOpened] = useState<Board["tasks"][number]>();
  function openTask(id: number) {
    const task = board?.tasks.find((t) => t.id === id);
    if (task) setOpened(task);
    else setError("Задача больше недоступна");
  }
  const [panel, setPanel] = useState<"team" | "settings" | "new" | null>(null);
  const [toggle, setToggle] = useState(false);
  const [create, setCreate] = useState(0);
  const selected = useRef<number | undefined>(undefined);
  const jump = useRef<number | null>(null);
  const revision = useRef(0);
  const refresh = useCallback(async () => {
    // A slower request from a previous project must never replace a newer snapshot.
    const seq = ++revision.current;
    try {
      const list = await api<Project[]>("/projects");
      if (seq !== revision.current) return;
      const id = list.find((p) => p.id === selected.current)?.id ?? list[0]?.id;
      const next = id ? await api<Board>("/projects/" + id) : null;
      if (seq !== revision.current) return;
      if (selected.current !== id) {
        setView("board");
        setPanel((p) => (p === "new" ? p : null));
        setOpened(undefined);
        selected.current = id;
      }
      if (jump.current !== null) {
        const target = next?.tasks.find((t) => t.id === jump.current);
        if (target) setOpened(target);
        else setError("Задача больше недоступна");
        jump.current = null;
      }
      setProjects(list);
      setBoard(next);
    } catch (e) {
      if (seq === revision.current) setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    refresh();
  }, [refresh]);
  const online = useConnection(refresh);
  function close() {
    setPanel(null);
  }
  function open(which: typeof panel) {
    setToggle(false);
    setPanel(which);
  }
  function choose(id?: number, taskId: number | null = null) {
    jump.current = taskId;
    selected.current = id;
    setView("board");
    setOpened(undefined);
    open(null);
    setBoard(undefined);
    refresh();
  }
  const owner = board?.project.owner_id === user.id;
  const team = (
    <button
      className="outline team"
      onClick={() => open("team")}
      aria-label="Участники проекта"
    >
      <Users />
      <span>Участники</span>
    </button>
  );
  return (
    <div className={"workspace" + (toggle ? " toggled" : "")}>
      <button
        className="overlay"
        onClick={() => setToggle(false)}
        aria-label="Закрыть меню"
      />
      <aside>
        <Brand />
        {board && (
          <nav>
            <button
              className={view === "board" ? "active" : ""}
              onClick={() => {
                setView("board");
                setToggle(false);
              }}
            >
              <LayoutGrid />
              Доска
            </button>
            <button
              className={mine ? "active" : ""}
              onClick={() => {
                setView("mine");
                setToggle(false);
              }}
            >
              <SquareCheck />
              Мои задачи
            </button>
            <button
              className={view === "activity" ? "active" : ""}
              onClick={() => {
                setView("activity");
                setToggle(false);
              }}
            >
              <History />
              Активность
            </button>
            <button
              className={view === "analytics" ? "active" : ""}
              onClick={() => {
                setView("analytics");
                setToggle(false);
              }}
            >
              <ChartColumn />
              Аналитика
            </button>
            <button onClick={() => open("team")}>
              <Users />
              Участники
            </button>
          </nav>
        )}
        <div className="projects">
          <h3>Проекты</h3>
          <button
            className="icon"
            title="Новый проект"
            aria-label="Новый проект"
            onClick={() => open("new")}
          >
            <Plus />
          </button>
        </div>
        <div className="project-list">
          {projects.map((p, i) => {
            const Icon = [Smartphone, UserRound, Layers][i] ?? Folder;
            return (
              <button
                key={p.id}
                aria-current={p.id === board?.project.id}
                onClick={() => choose(p.id)}
              >
                <span className={"tile tone" + ((i + 1) % 5)}>
                  <Icon />
                </span>
                {p.name}
              </button>
            );
          })}
        </div>
        <div className="account">
          <Avatar user={user} />
          <span title={user.email}>{user.name}</span>
          <button
            className="icon"
            title="Выйти"
            aria-label="Выйти"
            onClick={() =>
              api("/logout", "POST")
                .then(end)
                .catch((e) => setError(e.message))
            }
          >
            <LogOut />
          </button>
        </div>
      </aside>
      <main>
        <div className="top">
          <button
            className="icon"
            aria-label="Меню"
            onClick={() => setToggle(!toggle)}
          >
            <Menu />
          </button>
          <span className="crumb">
            <Folder />
            Проекты <span>/</span>
          </span>
          <strong>
            {view === "analytics"
              ? "Аналитика"
              : view === "activity"
                ? "Активность"
                : mine
                  ? "Мои задачи"
                  : board
                    ? "Доска"
                    : "Проекты"}
          </strong>
          <span
            className={"signal" + (online ? " live" : "")}
            title={
              online
                ? "Обновления в реальном времени"
                : "Восстанавливаем соединение"
            }
          >
            {online ? "В сети" : "Нет связи"}
          </span>
          <Inbox projects={projects} go={choose} refresh={refresh} />
          {board && team}
        </div>
        {error && (
          <div className="error inline" role="alert">
            {error}
            <button
              className="link"
              onClick={() => {
                setError("");
                refresh();
              }}
            >
              Обновить
            </button>
            <button
              className="icon"
              aria-label="Скрыть ошибку"
              onClick={() => setError("")}
            >
              <X />
            </button>
          </div>
        )}
        {board ? (
          <div className="page">
            <header className="heading">
              <h1>{board.project.name}</h1>
              {owner && (
                <button
                  className="icon"
                  aria-label="Настройки проекта"
                  onClick={() => open("settings")}
                >
                  <Ellipsis />
                </button>
              )}
              <button
                className="stack"
                onClick={() => open("team")}
                aria-label="Состав команды"
              >
                {board.members.slice(0, 4).map((u) => (
                  <Avatar key={u.id} user={u} />
                ))}
                {board.members.length > 4 && (
                  <span className="avatar">+{board.members.length - 4}</span>
                )}
              </button>
              {(view === "board" || mine) && (
                <button
                  className="primary"
                  onClick={() => setCreate((n) => n + 1)}
                >
                  <Plus />
                  Задача
                </button>
              )}
            </header>
            {view === "analytics" ? (
              <Analytics board={board} openTask={openTask} />
            ) : view === "activity" ? (
              <Activity
                key={board.project.id}
                board={board}
                openTask={openTask}
              />
            ) : (
              <Tasks
                key={board.project.id + "-" + mine}
                board={board}
                user={user}
                mine={mine}
                create={create}
                refresh={refresh}
                report={setError}
              />
            )}
          </div>
        ) : (
          <div className="empty">
            {board === undefined ? (
              "Загрузка…"
            ) : (
              <>
                <Layers />
                <h2>Пока нет проектов</h2>
                <p>
                  Создайте первый проект или попросите коллегу добавить вас по
                  адресу {user.email}.
                </p>
                <button className="primary" onClick={() => open("new")}>
                  <Plus />
                  Создать проект
                </button>
              </>
            )}
          </div>
        )}
      </main>
      {opened && board && opened.project_id === board.project.id && (
        <TaskEditor
          board={board}
          user={user}
          initial={opened}
          mine={false}
          status={opened.status}
          close={() => setOpened(undefined)}
          refresh={refresh}
        />
      )}
      {panel === "team" && board && (
        <Team board={board} user={user} close={close} refresh={refresh} />
      )}
      {(panel === "new" || (panel === "settings" && board)) && (
        <ProjectEditor
          project={panel === "settings" ? board?.project : undefined}
          close={close}
          finish={choose}
        />
      )}
    </div>
  );
}
