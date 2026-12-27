"""Контракт API. Запрещены неизвестные поля и пустые названия."""

from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .models import Project, Task


def trimmed(length: int, minimum: int = 1):
    return StringConstraints(strip_whitespace=True, min_length=minimum, max_length=length)


Title = Annotated[str, trimmed(160)]
Label = Annotated[str, trimmed(30, 0)]
Description = Annotated[str, trimmed(5000, 0)]
Status = Literal["todo", "progress", "review", "done"]
Priority = Literal["low", "medium", "high"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def reject_nul(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Недопустимый символ")
        return value


class Invitation(Input):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.lower()


class DirectoryCredentials(Input):
    login: Annotated[str, trimmed(254)] = Field(validation_alias=AliasChoices("login", "email"))
    password: str = Field(min_length=1, max_length=512)


class Credentials(Invitation):
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    name: Annotated[str, trimmed(64)]


class User(BaseModel):
    id: int
    name: str
    email: str


class Member(User):
    department: str | None = None
    role: Literal["owner", "admin", "member"]


class RoleChange(Input):
    role: Literal["member", "admin"]


class MemberInvite(Invitation):
    role: Literal["member", "admin"] = "member"


class ProjectInput(Input):
    name: Annotated[str, trimmed(80)]


class TaskInput(Input):
    title: Title
    description: Description = ""
    status: Status = "todo"
    priority: Priority = "medium"
    assignee_id: int | None = None
    due_date: date | None = None
    label: Label = ""


class TaskPatch(Input):
    version: int = Field(gt=0)
    title: Title | None = None
    description: Description | None = None
    status: Status | None = None
    priority: Priority | None = None
    assignee_id: int | None = None
    due_date: date | None = None
    label: Label | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        fields = self.model_fields_set - {"version"}
        if not fields or any(
            getattr(self, f) is None for f in fields - {"assignee_id", "due_date"}
        ):
            raise ValueError("Укажите изменяемые поля")
        return self


class CommentInput(Input):
    text: Annotated[str, trimmed(2000)]


class PublicComment(BaseModel):
    id: int
    task_id: int
    author_id: int
    text: str
    created_at: datetime
    author_name: str


class Board(BaseModel):
    project: Project
    members: list[Member]
    tasks: list[Task]
    comments: list[PublicComment]
