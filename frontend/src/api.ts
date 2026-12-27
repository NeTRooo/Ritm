import { useEffect, useState } from "react";

export type User = { id: number; name: string; email: string };
export type Member = User & {
  department?: string | null;
  role: "owner" | "admin" | "member";
};
export const roleNames = {
  owner: "Владелец",
  admin: "Администратор",
  member: "Участник",
};
export function canManage(board: Board, user: User) {
  const role = board.members.find((m) => m.id === user.id)?.role;
  return role === "owner" || role === "admin";
}
export type Project = { id: number; name: string; owner_id: number };
export const statuses = {
  todo: "К выполнению",
  progress: "В работе",
  review: "На проверке",
  done: "Готово",
};
export const priorities = { high: "Высокий", medium: "Средний", low: "Низкий" };
export type Status = keyof typeof statuses;
export type TaskData = {
  title: string;
  description: string;
  status: Status;
  priority: keyof typeof priorities;
  assignee_id: number | null;
  due_date: string | null;
  label: string;
};
export type Task = TaskData & {
  id: number;
  version: number;
  project_id: number;
};
export type Reply = {
  id: number;
  task_id: number;
  author_name: string;
  author_id: number;
  created_at: string;
  text: string;
};
export type Board = {
  project: Project;
  members: Member[];
  tasks: Task[];
  comments: Reply[];
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T = unknown>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const res = await fetch("/api" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: JSON.stringify(body),
    cache: "no-store",
  }).catch(() => {
    throw new Error("Нет связи с сервером. Проверьте подключение.");
  });
  const value = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && path != "/login" && path != "/me")
      window.dispatchEvent(new Event("session-end"));
    throw new ApiError(
      res.status,
      typeof value.detail === "string"
        ? value.detail
        : "Не удалось выполнить запрос. Повторите попытку.",
    );
  }
  return value;
}
export function useConnection(refresh: () => void) {
  const [online, setOnline] = useState(false);
  useEffect(() => {
    let closed = false;
    let socket: WebSocket;
    let timer: number;
    function connect() {
      socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/ws",
      );
      socket.onmessage = ({ data }) => {
        if (closed) return;
        const { type } = JSON.parse(data);
        if (type === "ready") setOnline(true);
        if (type === "changed" || type === "inbox" || type === "ready")
          refresh();
      };
      socket.onclose = () => {
        if (closed) return;
        setOnline(false);
        refresh();
        timer = window.setTimeout(connect, 3000);
      };
    }
    connect();
    window.addEventListener("focus", refresh);
    return () => {
      closed = true;
      window.clearTimeout(timer);
      socket.close();
      window.removeEventListener("focus", refresh);
    };
  }, [refresh]);
  return online;
}
