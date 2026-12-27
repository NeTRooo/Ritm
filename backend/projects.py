"""Операции с доской, её участниками и задачами."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlmodel import Session, select, update

from .activity import describe, record
from .auth import Actor
from .events import commit_change
from .models import DB, Account, Activity, Comment, DirectoryIdentity, Membership, Project, Task
from .schemas import (
    Board,
    CommentInput,
    Member,
    MemberInvite,
    RoleChange,
    ProjectInput,
    PublicComment,
    TaskInput,
    TaskPatch,
)

router = APIRouter()


def project_role(project: Project, link: Membership) -> str:
    if project.owner_id == link.user_id:
        return "owner"
    return "admin" if link.is_admin else "member"


def public_member(project: Project, person: Account, link: Membership,
                  department: str | None = None) -> Member:
    return Member(id=person.id, email=person.email, name=person.name,
                  role=project_role(project, link), department=department)


def access(db: Session, pid: int, user: Account, *, owner=False, manage=False, read=False) -> Project:
    # Изменения одного проекта выполняются последовательно. Чтения совместимы.
    project = db.exec(
        select(Project).where(Project.id == pid).with_for_update(read=read)
    ).first()
    link = db.get(Membership, (pid, user.id))
    if not project or not link:
        raise HTTPException(404, "Проект недоступен")
    if owner and project.owner_id != user.id:
        raise HTTPException(403, "Требуются права владельца")
    if manage and project_role(project, link) == "member":
        raise HTTPException(403, "Требуются права администратора проекта")
    return project


def task_access(db: Session, tid: int, user: Account, version: int | None = None, *, manage=False) -> Task:
    pid = db.exec(select(Task.project_id).where(Task.id == tid)).first()
    if pid is None:
        raise HTTPException(404, "Задача не найдена")
    access(db, pid, user, manage=manage)
    task = db.get(Task, tid)
    if not task:
        raise HTTPException(404, "Задача не найдена")
    if version is not None and version != task.version:
        raise HTTPException(409, "Задача уже изменена. Откройте её заново.")
    return task


def check_assignee(db: Session, pid: int, uid: int | None):
    if uid is not None and not db.get(Membership, (pid, uid)):
        raise HTTPException(422, "Исполнитель не входит в проект")


@router.get("/projects")
def projects(db: DB, user: Actor) -> list[Project]:
    return db.exec(
        select(Project)
        .join(Membership)
        .where(Membership.user_id == user.id)
        .order_by(Project.id)
    ).all()


@router.post("/projects")
def create_project(data: ProjectInput, db: DB, user: Actor) -> Project:
    project = Project(name=data.name, owner_id=user.id)
    db.add(project)
    db.flush()
    db.add(Membership(project_id=project.id, user_id=user.id))
    db.flush()
    record(db, project.id, user, "project", "Создан проект", project.name)
    commit_change(db, project.id)
    return project


@router.patch("/projects/{pid}")
def rename_project(pid: int, data: ProjectInput, db: DB, user: Actor) -> Project:
    project = access(db, pid, user, owner=True)
    if project.name != data.name:
        record(db, pid, user, "project", "Проект переименован", f"{project.name} → {data.name}")
    project.name = data.name
    commit_change(db, pid)
    return project


@router.delete("/projects/{pid}")
def delete_project(pid: int, db: DB, user: Actor):
    db.delete(access(db, pid, user, owner=True))
    commit_change(db, pid)
    return {"ok": True}


@router.get("/projects/{pid}", response_model=Board)
def board(pid: int, db: DB, user: Actor):
    project = access(db, pid, user, read=True)
    members = db.exec(
        select(Account, Membership, DirectoryIdentity.department)
        .select_from(Account)
        .join(Membership, Membership.user_id == Account.id)
        .outerjoin(DirectoryIdentity, DirectoryIdentity.user_id == Account.id)
        .where(Membership.project_id == pid)
        .order_by(Account.id)
    ).all()
    tasks = db.exec(select(Task).where(Task.project_id == pid).order_by(Task.id)).all()
    rows = db.exec(
        select(Comment, Account.name)
        .select_from(Comment)
        .join(Account, Account.id == Comment.author_id)
        .join(Task, Task.id == Comment.task_id)
        .where(Task.project_id == pid)
        .order_by(Comment.id)
    ).all()
    return {
        "project": project,
        "members": [public_member(project, person, link, dept) for person, link, dept in members],
        "tasks": tasks,
        "comments": [dict(**c.model_dump(), author_name=name) for c, name in rows],
    }


@router.post("/projects/{pid}/members", response_model=Member)
def add_member(pid: int, data: MemberInvite, db: DB, user: Actor):
    project = access(db, pid, user, manage=True, owner=data.role == "admin")
    member = db.exec(select(Account).where(Account.email == data.email)).first()
    if not member:
        raise HTTPException(404, "Сначала участнику нужно зарегистрироваться")
    if db.get(Membership, (pid, member.id)):
        raise HTTPException(409, "Участник уже в проекте")
    link = Membership(project_id=pid, user_id=member.id, is_admin=data.role == "admin")
    db.add(link)
    db.flush()
    role = "Администратор" if link.is_admin else "Участник"
    record(db, pid, user, "team", "Добавление в команду", f"{member.name} · {role}", target=member.id)
    commit_change(db, pid)
    identity = db.get(DirectoryIdentity, member.id)
    return public_member(project, member, link, identity.department if identity else None)


@router.patch("/projects/{pid}/members/{uid}")
def change_role(pid: int, uid: int, data: RoleChange, db: DB, user: Actor):
    project = access(db, pid, user, owner=True)
    if uid == project.owner_id:
        raise HTTPException(403, "Нельзя изменить роль владельца")
    link = db.get(Membership, (pid, uid))
    if not link:
        raise HTTPException(404, "Участник не найден")
    if link.is_admin != (data.role == "admin"):
        role = "Администратор" if data.role == "admin" else "Участник"
        record(db, pid, user, "team", "Изменение роли", f"{db.get(Account, uid).name} → {role}", target=uid)
    link.is_admin = data.role == "admin"
    commit_change(db, pid)
    return {"role": data.role}


@router.delete("/projects/{pid}/members/{uid}")
def remove_member(pid: int, uid: int, db: DB, user: Actor):
    project = access(db, pid, user, owner=True)
    if uid == project.owner_id:
        raise HTTPException(403, "Нельзя исключить владельца")
    link = db.get(Membership, (pid, uid))
    if not link:
        raise HTTPException(404, "Участник не найден")
    db.exec(
        update(Task)
        .where(Task.project_id == pid, Task.assignee_id == uid)
        .values(assignee_id=None, version=Task.version + 1)
    )
    record(db, pid, user, "team", "Исключение из команды", db.get(Account, uid).name)
    db.delete(link)
    commit_change(db, pid, removed=uid)
    return {"ok": True}


@router.post("/projects/{pid}/tasks")
def create_task(pid: int, data: TaskInput, db: DB, user: Actor) -> Task:
    access(db, pid, user)
    check_assignee(db, pid, data.assignee_id)
    task = Task(project_id=pid, **data.model_dump())
    db.add(task)
    db.flush()
    detail = f"Исполнитель: {db.get(Account, task.assignee_id).name}" if task.assignee_id else ""
    record(db, pid, user, "task", f"Создана задача «{task.title}»", detail, task)
    commit_change(db, pid)
    return task


@router.patch("/tasks/{tid}")
def patch_task(tid: int, data: TaskPatch, db: DB, user: Actor) -> Task:
    task = task_access(db, tid, user, data.version)
    check_assignee(db, task.project_id, data.assignee_id)
    changes = data.model_dump(exclude_unset=True, exclude={"version"})
    detail = describe(db, task, changes)
    previous = task.assignee_id
    task.sqlmodel_update(changes)
    if detail:
        record(db, task.project_id, user, "task", f"Изменена задача «{task.title}»", detail, task, target=previous)
    task.version += 1
    commit_change(db, task.project_id)
    return task


@router.delete("/tasks/{tid}")
def delete_task(tid: int, version: int, db: DB, user: Actor):
    task = task_access(db, tid, user, version, manage=True)
    record(db, task.project_id, user, "task", f"Удалена задача «{task.title}»", target=task.assignee_id)
    db.delete(task)
    commit_change(db, task.project_id)
    return {"ok": True}


@router.post("/tasks/{tid}/comments", response_model=PublicComment)
def comment(tid: int, data: CommentInput, db: DB, user: Actor):
    task = task_access(db, tid, user)
    entry = Comment(task_id=tid, author_id=user.id, text=data.text)
    db.add(entry)
    record(db, task.project_id, user, "comment", f"Комментарий к задаче «{task.title}»", task=task)
    commit_change(db, task.project_id)
    return dict(**entry.model_dump(), author_name=user.name)


@router.get("/projects/{pid}/activity")
def activity(pid: int, db: DB, user: Actor,
             kind: Literal["project", "team", "task", "comment"] | None = None,
             before: int | None = None, limit: int = Query(30, ge=1, le=100)):
    access(db, pid, user, read=True)
    query = select(Activity).where(Activity.project_id == pid)
    if kind:
        query = query.where(Activity.kind == kind)
    if before is not None:
        query = query.where(Activity.id < before)
    rows = db.exec(query.order_by(Activity.id.desc()).limit(limit + 1)).all()
    return {"items": rows[:limit], "before": rows[limit - 1].id if len(rows) > limit else None}
