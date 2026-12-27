"""Журнал проекта. Записи фиксируются в транзакции основного действия."""

from sqlmodel import Session

from .models import Account, Activity, Task

STATUSES = {"todo": "К выполнению", "progress": "В работе", "review": "На проверке", "done": "Готово"}
PRIORITIES = {"high": "Высокий", "medium": "Средний", "low": "Низкий"}
LABELS = {
    "title": "Название", "assignee_id": "Исполнитель", "due_date": "Срок",
    "status": "Статус", "priority": "Приоритет", "label": "Метка",
}


def record(db: Session, pid: int, actor: Account, kind: str, summary: str,
           detail: str = "", task: Task | None = None):
    db.add(Activity(project_id=pid, actor_id=actor.id, actor_name=actor.name,
                    kind=kind, summary=summary, detail=detail,
                    task_id=task.id if task else None))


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
