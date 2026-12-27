import { useState } from "react";
import { Plus, Trash2, UserMinus, SendHorizontal } from "lucide-react";
import {
  api,
  statuses,
  canManage,
  roleNames,
  priorities,
  type Project,
  type Board,
  type Task,
  type User,
  type Status,
} from "./api";
import { Avatar, Modal, useSubmit } from "./shared";

type Actions = { close: () => void; refresh: () => void };

export function ProjectEditor({
  project,
  finish,
  close,
}: {
  project?: Project;
  finish: (id?: number) => void;
  close: () => void;
}) {
  const { submit, warning, pending } = useSubmit();
  return (
    <Modal title={project ? "Настройки проекта" : "Новый проект"} close={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const name = new FormData(e.currentTarget).get("name");
          submit(async () => {
            const result = await api<Project>(
              project ? "/projects/" + project.id : "/projects",
              project ? "PATCH" : "POST",
              { name },
            );
            finish(result.id);
          });
        }}
      >
        <label>
          Название проекта
          <input
            name="name"
            required
            maxLength={80}
            defaultValue={project?.name}
            placeholder="Например, запуск сайта"
          />
        </label>
        {warning}
        <footer>
          {project && (
            <button
              type="button"
              className="danger"
              disabled={pending}
              onClick={() => {
                if (
                  confirm(
                    "Удалить проект «" +
                      project.name +
                      "» вместе со всеми задачами и комментариями? Отменить удаление нельзя.",
                  )
                )
                  submit(async () => {
                    await api("/projects/" + project.id, "DELETE");
                    finish();
                  });
              }}
            >
              <Trash2 />
              Удалить
            </button>
          )}
          <button className="primary" disabled={pending}>
            {project ? "Сохранить" : "Создать проект"}
          </button>
        </footer>
      </form>
    </Modal>
  );
}

export function Team({
  board,
  user,
  close,
  refresh,
}: Actions & { board: Board; user: User }) {
  const { submit, warning, pending } = useSubmit();
  const owner = board.project.owner_id === user.id;
  const path = "/projects/" + board.project.id + "/members";
  return (
    <Modal title="Участники проекта" close={close}>
      {canManage(board, user) && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            submit(async () => {
              await api(path, "POST", {
                email: new FormData(form).get("email"),
                role: owner ? new FormData(form).get("role") : "member",
              });
              form.reset();
              refresh();
            });
          }}
        >
          {owner && (
            <label>
              Роль нового участника
              <select name="role" defaultValue="member">
                <option value="member">Участник</option>
                <option value="admin">Администратор</option>
              </select>
            </label>
          )}
          <label>
            Почта зарегистрированного пользователя
            <span className="inline">
              <input
                name="email"
                placeholder="name@example.com"
                type="email"
                required
              />
              <button className="primary" disabled={pending}>
                <Plus />
                Добавить
              </button>
            </span>
          </label>
        </form>
      )}
      {warning}
      {board.members.map((person) => (
        <div key={person.id} className="person">
          <Avatar user={person} />
          <div>
            <strong>{person.name}</strong>
            <small>{person.email}</small>
            {person.department && <small>{person.department}</small>}
          </div>
          {owner && person.role !== "owner" ? (
            <>
              <select
                className="role-picker"
                aria-label={"Роль " + person.email}
                value={person.role}
                disabled={pending}
                onChange={(e) => {
                  const role = e.target.value;
                  if (
                    role === "admin" &&
                    !confirm(
                      "Назначить " +
                        person.email +
                        " администратором? Пользователь сможет добавлять участников и удалять задачи.",
                    )
                  )
                    return;
                  submit(async () => {
                    await api(path + "/" + person.id, "PATCH", { role });
                    refresh();
                  });
                }}
              >
                <option value="member">Участник</option>
                <option value="admin">Администратор</option>
              </select>
              <button
                className="icon danger"
                disabled={pending}
                aria-label={"Исключить " + person.name}
                onClick={() => {
                  if (
                    confirm(
                      "Исключить пользователя «" +
                        person.name +
                        "» из проекта? Его задачи останутся без исполнителя.",
                    )
                  )
                    submit(async () => {
                      await api(path + "/" + person.id, "DELETE");
                      refresh();
                    });
                }}
              >
                <UserMinus />
              </button>
            </>
          ) : (
            <small>{roleNames[person.role]}</small>
          )}
        </div>
      ))}
      <p className="role-help">
        Все участники могут создавать и редактировать задачи. Администраторы
        также добавляют участников и удаляют задачи. Только владелец меняет роли
        и исключает людей из проекта.
      </p>
    </Modal>
  );
}

export function TaskEditor({
  board,
  initial,
  status,
  user,
  mine,
  close,
  refresh,
}: Actions & {
  board: Board;
  initial?: Task;
  status: Status;
  user: User;
  mine: boolean;
}) {
  const [task, setTask] = useState(initial);
  const { submit, warning, pending } = useSubmit();
  const current = board.tasks.find((t) => t.id === task?.id);
  const stale = !!task && task.version !== current?.version;
  const comments = board.comments.filter((c) => c.task_id === task?.id);
  const labels = Array.from(
    new Set(board.tasks.map((t) => t.label).filter(Boolean)),
  );
  const comment = useSubmit();
  return (
    <Modal
      title={task ? "Задача № " + task.id : "Новая задача"}
      close={close}
      wide
    >
      <form
        key={task?.version}
        onSubmit={(e) => {
          e.preventDefault();
          const fields = Object.fromEntries(new FormData(e.currentTarget));
          const body = {
            ...fields,
            assignee_id: Number(fields.assignee_id) || null,
            due_date: fields.due_date || null,
            version: task?.version,
          };
          submit(async () => {
            try {
              await api(
                task
                  ? "/tasks/" + task.id
                  : "/projects/" + board.project.id + "/tasks",
                task ? "PATCH" : "POST",
                body,
              );
              close();
            } finally {
              refresh();
            }
          });
        }}
      >
        <label>
          Название
          <input
            name="title"
            defaultValue={task?.title}
            placeholder="Что нужно сделать?"
            required
            maxLength={160}
          />
        </label>
        <label>
          Описание
          <textarea
            name="description"
            rows={3}
            defaultValue={task?.description}
            maxLength={5000}
            placeholder="Добавьте подробности"
          />
        </label>
        <div className="fields">
          <label>
            Статус
            <select name="status" defaultValue={task?.status ?? status}>
              {Object.entries(statuses).map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Приоритет
            <select name="priority" defaultValue={task?.priority ?? "medium"}>
              {Object.entries(priorities).map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Исполнитель
            <select
              name="assignee_id"
              defaultValue={
                task ? (task.assignee_id ?? "") : mine ? user.id : ""
              }
            >
              <option value="">Не назначен</option>
              {board.members.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Срок
            <input
              type="date"
              name="due_date"
              defaultValue={task?.due_date ?? ""}
              max="9999-12-31"
            />
          </label>
        </div>
        <label>
          Метка
          <input
            list="labels"
            placeholder="Например, Дизайн"
            name="label"
            defaultValue={task?.label}
            maxLength={30}
          />
        </label>
        <datalist id="labels">
          {labels.map((l) => (
            <option key={l}>{l}</option>
          ))}
        </datalist>
        {stale ? (
          <div className="error" role="alert">
            {current ? (
              <>
                Задачу уже изменили. Скопируйте нужные правки перед обновлением.{" "}
                <button
                  className="link"
                  type="button"
                  onClick={() => setTask(current)}
                >
                  Загрузить новую версию
                </button>
              </>
            ) : (
              "Задача удалена."
            )}
          </div>
        ) : (
          warning
        )}
        <footer>
          {task && canManage(board, user) && (
            <button
              disabled={pending || stale}
              type="button"
              className="danger"
              onClick={() => {
                if (confirm("Удалить задачу и все комментарии?"))
                  submit(async () => {
                    try {
                      await api(
                        "/tasks/" + task.id + "?version=" + task.version,
                        "DELETE",
                      );
                      close();
                    } finally {
                      refresh();
                    }
                  });
              }}
            >
              <Trash2 />
              Удалить
            </button>
          )}
          <button disabled={pending || stale} className="primary">
            {task ? "Сохранить" : "Создать задачу"}
          </button>
        </footer>
      </form>
      {task && current && (
        <section className="comments">
          <h3>Комментарии · {comments.length}</h3>
          {comments.map((c) => (
            <article key={c.id}>
              <Avatar user={{ name: c.author_name, id: c.author_id }} />
              <div>
                <strong>{c.author_name}</strong>{" "}
                <small>
                  {new Date(c.created_at).toLocaleString("ru-RU", {
                    dateStyle: "short",
                    timeStyle: "short",
                  })}
                </small>
                <p>{c.text}</p>
              </div>
            </article>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              comment.submit(async () => {
                await api("/tasks/" + task.id + "/comments", "POST", {
                  text: new FormData(form).get("text"),
                });
                form.reset();
                refresh();
              });
            }}
          >
            <div className="inline">
              <textarea
                aria-label="Комментарий"
                rows={2}
                placeholder="Напишите комментарий"
                name="text"
                required
                maxLength={2000}
              />
              <button
                className="primary"
                aria-label="Отправить"
                disabled={comment.pending}
              >
                <SendHorizontal />
              </button>
            </div>
            {comment.warning}
          </form>
        </section>
      )}
    </Modal>
  );
}
