"""Проверка политик LDAP без сетевого доступа и настоящих паролей."""

import pytest
from fastapi import HTTPException, Response
from sqlmodel import SQLModel, Session, create_engine, select

from backend import auth, directory
from backend.models import Account, DirectoryIdentity
from backend.schemas import Credentials, DirectoryCredentials, Registration


@pytest.fixture()
def db(monkeypatch):
    monkeypatch.delenv("LDAP_URL", raising=False)
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setenv("LDAP_HOST", "directory.example.org")
    monkeypatch.setenv("ALLOW_REGISTRATION", "1")
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


def local_data():
    return dict(email="employee@example.org", password="test-pass")


def credentials():
    return DirectoryCredentials(**local_data())


def test_options(db, monkeypatch):
    monkeypatch.delenv("LDAP_HOST")
    monkeypatch.setenv("ALLOW_REGISTRATION", "0")
    assert auth.options() == {"ldap": False, "registration": False}
    with pytest.raises(HTTPException) as error:
        auth.ldap_login(credentials(), Response(), db)
    assert error.value.status_code == 404
    with pytest.raises(HTTPException) as error:
        auth.register(Registration(name="Local", **local_data()), Response(), db)
    assert error.value.status_code == 403


@pytest.mark.parametrize("reason,code", [(directory.Denied, 401), (directory.Unavailable, 503)])
def test_failed_bind(db, monkeypatch, reason, code):
    def fail(*args):
        raise reason

    monkeypatch.setattr(directory, "authenticate", fail)
    response = Response()
    with pytest.raises(HTTPException) as error:
        auth.ldap_login(credentials(), response, db)
    assert error.value.status_code == code
    assert "set-cookie" not in response.headers
    assert not db.exec(select(Account)).all()


def test_directory_session(db, monkeypatch):
    profile = directory.Identity("id-1", "Анна", "employee@example.org", "Дизайн")
    monkeypatch.setattr(directory, "authenticate", lambda *args: profile)
    data = DirectoryCredentials(login="anna", password="test-pass")
    response = Response()
    account = auth.ldap_login(data, response, db)
    assert "httponly" in response.headers["set-cookie"].lower()
    assert account.password_hash == "!"
    assert account.email == "employee@example.org"
    assert db.get(DirectoryIdentity, account.id).department == "Дизайн"
    assert db.get(DirectoryIdentity, account.id).subject == "id-1"
    assert auth.ldap_login(data, Response(), db).id == account.id
    with pytest.raises(HTTPException) as error:
        auth.login(Credentials(**local_data()), Response(), db)
    assert error.value.status_code == 401
    profile = directory.Identity("id-2", "Другой сотрудник", "employee@example.org")
    with pytest.raises(HTTPException) as error:
        auth.ldap_login(data, Response(), db)
    assert error.value.status_code == 409


def test_local_conflict(db, monkeypatch):
    data = local_data()
    local = auth.register(Registration(name="Local", **data), Response(), db)
    monkeypatch.setattr(directory, "authenticate", lambda *a: directory.Identity("1", "Test", "employee@example.org"))
    with pytest.raises(HTTPException) as error:
        auth.ldap_login(credentials(), Response(), db)
    assert error.value.status_code == 409
    assert auth.login(Credentials(**data), Response(), db).id == local.id
