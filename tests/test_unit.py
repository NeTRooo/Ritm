import pytest
from pydantic import ValidationError

from backend.events import same_origin
from backend.schemas import Invitation, TaskInput, TaskPatch


def test_invitation():
    assert Invitation(email="TEST@EXAMPLE.COM").email == "test@example.com"


def test_title_and_defaults():
    data = TaskInput(title="  Проверка ")
    assert (data.title, data.status, data.priority) == ("Проверка", "todo", "medium")


@pytest.mark.parametrize(
    "data",
    [
        {"title": " "},
        {"title": "x" * 161},
        {"title": "ok", "priority": "top"},
        {"title": "ok", "status": "delayed"},
        {"title": "ok", "owner_id": 1},
    ],
)
def test_bad_input(data):
    with pytest.raises(ValidationError):
        TaskInput(**data)


def test_partial_update():
    patch = TaskPatch(version=2, assignee_id=None)
    assert patch.model_dump(exclude_unset=True) == {"version": 2, "assignee_id": None}
    with pytest.raises(ValidationError):
        TaskPatch(version=1, title=None)


def test_origin():
    assert same_origin({"host": "localhost:8088", "origin": "http://localhost:8088"})
    assert not same_origin({"host": "localhost:8088", "origin": "https://example.com"})
