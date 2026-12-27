import { useState } from "react";
import {
  ListChecks,
  Timer,
  CalendarDays,
  AlarmClock,
  UserRound,
  ChevronRight,
  ChartNoAxesCombined,
} from "lucide-react";
import { type Board, statuses } from "./api";
import { Avatar, Modal } from "./shared";
import { metrics } from "./metrics";
import { useDay } from "./day";

const colors = ["#9baac5", "#3865fe", "#9663e8", "#18ad81"];
export default function Analytics({
  board,
  openTask,
}: {
  board: Board;
  openTask: (id: number) => void;
}) {
  const today = useDay();
  const [selected, select] = useState("");
  const { active, current, overdue, stages, done, completed, load, max } =
    metrics(board, today);
  const tiles = [
    { key: "all", title: "Всего задач", items: board.tasks, icon: ListChecks },
    { key: "active", title: "Открыто", items: active, icon: Timer },
    { key: "today", title: "Срок сегодня", items: current, icon: CalendarDays },
    { key: "late", title: "Просрочено", items: overdue, icon: AlarmClock },
  ];
  const group = [...tiles, ...stages, ...load].find((g) => g.key === selected);
  let end = 0;
  const segments = stages.map((s, i) => {
    const start = end;
    end += (s.items.length / Math.max(1, board.tasks.length)) * 100;
    return colors[i] + " " + start + "% " + end + "%";
  });
  return (
    <section className="report" aria-label="Аналитика проекта">
      <div className="report-title">
        <h2>Аналитика проекта</h2>
        <small>
          На{" "}
          {new Date(today + "T12:00").toLocaleDateString("ru-RU", {
            day: "numeric",
            month: "long",
            year: "numeric",
          })}
        </small>
      </div>
      {!board.tasks.length ? (
        <div className="report-empty">
          <ChartNoAxesCombined />
          Создайте первую задачу на доске, чтобы увидеть статистику
        </div>
      ) : (
        <>
          <div className="stats">
            {tiles.map(({ key, title, icon: Icon, items }) => (
              <button
                key={key}
                className={"stat stat-" + key}
                onClick={() => select(key)}
              >
                <span>
                  <Icon />
                </span>
                <div>
                  {title}
                  <strong>{items.length}</strong>
                </div>
              </button>
            ))}
          </div>
          <div className="figures">
            <section>
              <h2>Прогресс проекта</h2>
              <small>
                Завершено {done} из {board.tasks.length}
              </small>
              <div className="chart-area">
                <div
                  className="donut"
                  style={{
                    background: "conic-gradient(" + segments.join(",") + ")",
                  }}
                >
                  <div>
                    <strong>{completed}%</strong>
                    <small>готово</small>
                  </div>
                </div>
                <div className="legend">
                  {stages.map((s, i) => (
                    <button key={s.key} onClick={() => select(s.key)}>
                      <i style={{ background: colors[i] }} />
                      {s.title}
                      <b>{s.items.length}</b>
                    </button>
                  ))}
                </div>
              </div>
            </section>
            <section>
              <h2>Загрузка команды</h2>
              <small>Открытые задачи по исполнителям</small>
              <div className="workload">
                {load.map(({ key, member, title, items }) => (
                  <button key={key} onClick={() => select(key)}>
                    {member ? (
                      <Avatar user={member} />
                    ) : (
                      <span className="avatar">
                        <UserRound />
                      </span>
                    )}
                    <span className="load-name">{title}</span>
                    <span className="bar">
                      <i style={{ width: (100 * items.length) / max + "%" }} />
                    </span>
                    <b>{items.length}</b>
                  </button>
                ))}
              </div>
            </section>
          </div>
          <p className="report-help">
            Нажмите на показатель, этап или имя участника, чтобы открыть список
            задач.
          </p>
          {group && (
            <Modal
              title={group.title + " · " + group.items.length}
              close={() => select("")}
              wide
            >
              {!group.items.length && (
                <div className="report-empty">В этой группе нет задач</div>
              )}
              {group.items.map((t) => (
                <button
                  className="event-row"
                  key={t.id}
                  onClick={() => {
                    select("");
                    openTask(t.id);
                  }}
                >
                  <span className="event-copy">
                    <strong>{t.title}</strong>
                    <small>
                      {statuses[t.status]} ·{" "}
                      {board.members.find((m) => m.id === t.assignee_id)
                        ?.name ?? "Без исполнителя"}
                    </small>
                  </span>
                  {t.due_date && (
                    <small
                      className={
                        t.due_date < today && t.status !== "done" ? "late" : ""
                      }
                    >
                      {t.due_date.split("-").reverse().join(".")}
                    </small>
                  )}
                  <ChevronRight />
                </button>
              ))}
            </Modal>
          )}
        </>
      )}
    </section>
  );
}
