"""Личные уведомления и сроки задач текущего пользователя."""

from datetime import date, timedelta

from anyio import from_thread
from fastapi import APIRouter, HTTPException, Query
from sqlmodel import func, select, update

from .auth import Actor
from .events import broadcast
from .models import DB, Activity, Login, Membership, Notification, Project, Task, now

router = APIRouter(prefix="/notifications")


@router.get("")
def inbox(db: DB, user: Actor, before: int | None = None,
          limit: int = Query(30, ge=1, le=100), unread_only: bool = False):
    mine = Notification.user_id == user.id
    count = db.exec(select(func.count(Notification.id)).where(mine, ~Notification.is_read)).one()
    query = (select(Notification, Activity, Project.name)
             .join(Activity, Activity.id == Notification.activity_id)
             .join(Project, Project.id == Notification.project_id)
             .where(mine))
    if before is not None:
        query = query.where(Notification.id < before)
    if unread_only:
        query = query.where(~Notification.is_read)
    rows = db.exec(query.order_by(Notification.id.desc()).limit(limit + 1)).all()
    return {
        "unread": count,
        "before": rows[limit - 1][0].id if len(rows) > limit else None,
        "items": [
            {"id": item.id, "is_read": item.is_read, "project": name, "event": event}
            for item, event, name in rows[:limit]
        ],
    }


@router.get("/deadlines")
def deadlines(today: date, db: DB, user: Actor):
    # Клиент сообщает локальный день, чтобы срок совпадал с датой на карточке.
    projects = select(Membership.project_id).where(Membership.user_id == user.id)
    rows = db.exec(select(Task, Project.name).join(Project).where(
        Task.assignee_id == user.id, Task.project_id.in_(projects),
        Task.status != "done", Task.due_date <= today + timedelta(days=1)
    ).order_by(Task.due_date, Task.id)).all()
    return [dict(id=t.id, title=t.title, project_id=t.project_id, project=name, due_date=t.due_date)
            for t, name in rows]


@router.post("/read")
def mark_read(db: DB, user: Actor, id: int | None = None, through: int | None = None):
    if (id is None) == (through is None):
        raise HTTPException(422, "Передайте id или through")
    scope = Notification.id == id if id is not None else Notification.id <= through
    result = db.exec(update(Notification).where(
        Notification.user_id == user.id, scope
    ).values(is_read=True))
    if id is not None and not result.rowcount:
        raise HTTPException(404, "Уведомление не найдено")
    sessions = set(db.exec(select(Login.digest).where(Login.user_id == user.id, Login.expires_at > now())))
    db.commit()
    from_thread.run(broadcast, sessions, None)
    return {"ok": True}
