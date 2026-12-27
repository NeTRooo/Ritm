"""Хранилище проектов и сессий."""

import os
from collections.abc import Iterator
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import Depends
from sqlalchemy import URL, CheckConstraint, DateTime, ForeignKeyConstraint, Index
from sqlmodel import Field, Session, SQLModel, create_engine


def now() -> datetime:
    return datetime.now(timezone.utc)


class Account(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=64)
    email: str = Field(max_length=254, unique=True)
    password_hash: str


class DirectoryIdentity(SQLModel, table=True):
    __tablename__ = "directory_identity"
    user_id: int = Field(primary_key=True, foreign_key="account.id", ondelete="CASCADE")
    subject: str = Field(unique=True)
    department: str | None = Field(default=None, max_length=128)


class Login(SQLModel, table=True):
    digest: str = Field(primary_key=True, max_length=64)
    user_id: int = Field(foreign_key="account.id", ondelete="CASCADE")
    expires_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)


class Project(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=80)
    owner_id: int = Field(foreign_key="account.id")


class Membership(SQLModel, table=True):
    is_admin: bool = Field(default=False, sa_column_kwargs={"server_default": "false"})
    project_id: int = Field(foreign_key="project.id", ondelete="CASCADE", primary_key=True)
    user_id: int = Field(foreign_key="account.id", primary_key=True, index=True)


class Task(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("status IN ('todo','progress','review','done')"),
        CheckConstraint("priority IN ('low','medium','high')"),
        CheckConstraint("version > 0"),
    )
    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", ondelete="CASCADE", index=True)
    title: str = Field(max_length=160)
    description: str = ""
    status: str = "todo"
    priority: str = "medium"
    assignee_id: int | None = Field(default=None, foreign_key="account.id")
    due_date: date | None = None
    label: str = Field(default="", max_length=30)
    version: int = 1
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class Comment(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", ondelete="CASCADE", index=True)
    author_id: int = Field(foreign_key="account.id")
    text: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


engine = create_engine(
    os.getenv("DATABASE_URL")
    or URL.create(
        "postgresql+psycopg",
        username="ritm",
        password=os.getenv("DB_PASSWORD"),
        host="db",
        database="ritm",
    ),
    pool_pre_ping=True,
)


def session() -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(session)]


class Activity(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", ondelete="CASCADE", index=True)
    actor_id: int = Field(foreign_key="account.id")
    actor_name: str
    kind: str
    summary: str
    detail: str = ""
    task_id: int | None = Field(default=None, foreign_key="task.id", ondelete="SET NULL")
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class Notification(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "user_id"],
                             ["membership.project_id", "membership.user_id"], ondelete="CASCADE"),
        Index("ix_notification_inbox", "user_id", "id"),
    )
    id: int | None = Field(default=None, primary_key=True)
    project_id: int
    user_id: int
    activity_id: int = Field(foreign_key="activity.id", ondelete="CASCADE")
    is_read: bool = False
