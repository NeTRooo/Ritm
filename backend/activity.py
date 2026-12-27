"""Журнал проекта. Записи фиксируются в транзакции основного действия."""

from sqlmodel import Session, select

from .models import Account, Activity, Task, Comment, Membership, Notification

STATUSES = {"todo": "К выполнению", "progress": "В работе", "review": "На проверке", "done": "Готово"}
PRIORITIES = {"high": "Высокий", "medium": "Средний", "low": "Низкий"}
LABELS = {
    "title": "Название", "assignee_id": "Исполнитель", "due_date": "Срок",
    "status": "Статус", "priority": "Приоритет", "label": "Метка",
}


def record(db: Session, pid: int, actor: Account, kind: str, summary: str,
           detail: str = "", task: Task | None = None, *, target: int | None = None):
    event = Activity(project_id=pid, actor_id=actor.id, actor_name=actor.name,
                    kind=kind, summary=summary, detail=detail,
                    task_id=task.id if task else None)
    db.add(event)
    recipients = {target, task.assignee_id if task else None} - {actor.id, None}
    if kind == "comment" and task:
        # Уведомляем собеседников только пока они остаются в команде.
        participants = select(Comment.author_id).where(Comment.task_id == task.id)
        recipients.update(db.exec(select(Membership.user_id).where(
            Membership.project_id == pid, Membership.user_id.in_(participants),
            Membership.user_id != actor.id
        )))
    if recipients:
        db.flush()
        for uid in recipients:
            db.add(Notification(project_id=pid, user_id=uid, activity_id=event.id))


def describe(db: Session, task: Task, changes: dict) -> str:
    def display(key, value):
        if not value:
            return "—"
        if key == "assignee_id":
            return db.get(Account, value).name
        if key == "due_date":
            return value.strftime("%d.%m.%Y")
        if key == "status":
            return STATUSES[value]
        if key == "priority":
            return PRIORITIES[value]
        return str(value)

    lines = []
    for key, value in changes.items():
        old = getattr(task, key)
        if old == value:
            continue
        if key == "description":
            lines.append("Изменено описание")
        else:
            lines.append(f"{LABELS[key]}: {display(key, old)} → {display(key, value)}")
    return "\n".join(lines)
