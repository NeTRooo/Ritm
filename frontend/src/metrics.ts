import { statuses, type Board, type Status, type Task } from "./api";

export function metrics({ tasks, members }: Board, today: string) {
  const active = tasks.filter((t) => t.status !== "done");
  const overdue = active.filter((t) => t.due_date && t.due_date < today);
  const current = active.filter((t) => t.due_date === today);
  const done = tasks.length - active.length;
  const completed = tasks.length ? Math.round((done / tasks.length) * 100) : 0;
  const stages = (Object.keys(statuses) as Status[]).map((status) => ({
    key: status,
    title: statuses[status],
    items: tasks.filter((t) => t.status === status),
  }));
  const byUser = new Map<number | null, Task[]>();
  for (const task of active) {
    if (!byUser.has(task.assignee_id)) byUser.set(task.assignee_id, []);
    byUser.get(task.assignee_id)!.push(task);
  }
  const team = members
    .map((member) => ({
      key: "person-" + member.id,
      title: member.name,
      member,
      items: byUser.get(member.id) ?? [],
    }))
    .sort((a, b) => b.items.length - a.items.length);
  const load = [
    ...team,
    {
      key: "none",
      title: "Без исполнителя",
      member: null,
      items: byUser.get(null) ?? [],
    },
  ];
  const max = Math.max(1, ...load.map((row) => row.items.length));
  return { active, overdue, current, completed, done, stages, load, max };
}
