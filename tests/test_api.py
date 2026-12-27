"""Проверки на запущенном локальном экземпляре с настоящей PostgreSQL."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from secrets import token_urlsafe
from uuid import uuid4

import httpx
import pytest
from websockets.sync.client import connect

BASE = os.getenv("RITM_URL", "http://127.0.0.1:8088") + "/api"
WS = BASE.replace("http", "ws", 1) + "/ws"


def subscribe(client):
    return connect(
        WS, additional_headers={"Cookie": "sid=" + client.cookies["sid"]}, proxy=None
    )


def receive(ws):
    return json.loads(ws.recv(timeout=3))


def register(client):
    credentials = {"email": uuid4().hex + "@example.com", "password": token_urlsafe()}
    response = client.post("/register", json=dict(credentials, name="Тест"))
    assert response.status_code == 200 and "httponly" in response.headers["set-cookie"].lower()
    assert set(response.json()) == {"id", "email", "name"}
    return credentials


@pytest.fixture(scope="module")
def clients():
    with ExitStack() as stack:
        team = [
            stack.enter_context(httpx.Client(base_url=BASE, trust_env=False)) for _ in range(3)
        ]
        for client in team:
            register(client)
        yield team
        for client in team:
            client.post("/logout")


@pytest.fixture
def project(clients):
    owner, teammate, _ = clients
    result = owner.post("/projects", json={"name": "План"}).raise_for_status().json()
    path = "/projects/" + str(result["id"])
    try:
        email = teammate.get("/me").json()["email"]
        owner.post(path + "/members", json={"email": email}).raise_for_status()
        yield path
    finally:
        owner.delete(path)


def test_sessions():
    with httpx.Client(base_url=BASE, trust_env=False) as client:
        assert client.get("/me").status_code == 401
        credentials = register(client)
        assert client.post("/register", json=dict(credentials, name="Тест")).status_code == 409
        old = client.cookies["sid"]
        assert client.post("/logout").is_success
        assert client.get("/me", headers={"Cookie": f"sid={old}"}).status_code == 401
        assert (
            client.post("/login", json=dict(credentials, password="wrongpass")).status_code
            == 401
        )
        assert client.post("/login", json=credentials).is_success
        assert client.cookies["sid"] != old
        client.post("/logout")


def test_access(clients, project):
    owner, member, outsider = clients
    assert outsider.get(project).status_code == 404
    assert member.delete(project).status_code == 403
    assert member.patch(project, json={"name": "X"}).status_code == 403
    assert owner.patch(project, json={"name": "Итоги"}).json()["name"] == "Итоги"
    uid = outsider.get("/me").json()["id"]
    assert (
        owner.post(project + "/tasks", json={"title": "A", "assignee_id": uid}).status_code
        == 422
    )
    assert owner.post(project + "/tasks", json={"title": "  "}).status_code == 422


def test_realtime(clients, project):
    owner, member, outsider = clients
    with subscribe(member) as ws, subscribe(outsider) as other:
        assert receive(ws) == receive(other) == {"type": "ready"}
        task = owner.post(project + "/tasks", json={"title": "A"}).json()
        changed = {"type": "changed", "project_id": task["project_id"]}
        assert receive(ws) == changed
        assert member.get(project).json()["tasks"] == [task]
        path = "/tasks/" + str(task["id"])
        assert outsider.patch(path, json={"version": 1, "status": "done"}).status_code == 404
        assert owner.post(path + "/comments", json={"text": "OK"}).is_success
        assert receive(ws) == changed
        assert member.get(project).json()["comments"][0]["text"] == "OK"
        assert owner.delete(path + "?version=1").is_success
        assert receive(ws) == changed
        assert member.get(project).json()["comments"] == []
        with pytest.raises(TimeoutError):
            other.recv(timeout=0.2)


def test_exclusion(clients, project):
    owner, member, _ = clients
    uid = member.get("/me").json()["id"]
    member.post(project + "/tasks", json={"title": "А", "assignee_id": uid}).raise_for_status()
    owner.delete(f"{project}/members/{uid}").raise_for_status()
    assert member.get(project).status_code == 404
    task = owner.get(project).json()["tasks"][0]
    assert task["version"] == 2 and task["assignee_id"] is None


def test_concurrent_edits(clients, project):
    owner, member, _ = clients
    tid = owner.post(project + "/tasks", json={"title": "A"}).json()["id"]
    path = f"/tasks/{tid}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(client.patch, path, json={"version": 1, "status": status})
            for client, status in [(owner, "done"), (member, "review")]
        ]
        ok, conflict = sorted([f.result() for f in futures], key=lambda r: r.status_code)
    assert (ok.status_code, conflict.status_code) == (200, 409)
    assert member.get(project).json()["tasks"] == [ok.json()]
    assert ok.json()["version"] == 2
    assert owner.delete(path + "?version=1").status_code == 409
