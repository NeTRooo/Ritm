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


def test_delegation(clients, project):
    owner, admin, user = clients
    uid = admin.get("/me").json()["id"]
    members = project + "/members"
    role = f"{members}/{uid}"
    invite = {"email": user.get("/me").json()["email"]}
    assert admin.post(members, json=invite).status_code == 403
    assert admin.patch(role, json={"role": "admin"}).status_code == 403
    with subscribe(admin) as ws:
        assert receive(ws)["type"] == "ready"
        owner.patch(role, json={"role": "admin"}).raise_for_status()
        assert receive(ws)["type"] == "changed"
    assert admin.post(members, json=dict(invite, role="admin")).status_code == 403
    assert admin.post(members, json=invite).json()["role"] == "member"
    assert admin.delete(project).status_code == 403
    board = admin.get(project).json()
    assert {m["role"] for m in board["members"]} == {"owner", "admin", "member"}
    for person in board["members"]:
        assert admin.delete(f"{members}/{person['id']}").status_code == 403
    owner_path = f"{members}/{board['project']['owner_id']}"
    assert owner.patch(owner_path, json={"role": "member"}).status_code == 403
    assert owner.patch(role, json={"role": "owner"}).status_code == 422


def test_task_permissions_per_project(clients, project):
    owner, member, admin = clients
    profile = admin.get("/me").json()
    path = project + "/members"
    data = {"email": profile["email"], "role": "admin"}
    assert owner.post(path, json=data).json()["role"] == "admin"
    tid = member.post(project + "/tasks", json={"title": "План"}).json()["id"]
    url = f"/tasks/{tid}?version=1"
    assert member.delete(url).status_code == 403
    admin.delete(url).raise_for_status()
    other = owner.post("/projects", json={"name": "Второй"}).json()["id"]
    try:
        owner.post(f"/projects/{other}/members", json={"email": data["email"]}).raise_for_status()
        task = owner.post(f"/projects/{other}/tasks", json={"title": "Другая"}).json()
        assert admin.delete(f"/tasks/{task['id']}?version=1").status_code == 403
    finally:
        owner.delete(f"/projects/{other}")
    owner.patch(f"{path}/{profile['id']}", json={"role": "member"}).raise_for_status()
    tid = owner.post(project + "/tasks", json={"title": "Проверка"}).json()["id"]
    assert admin.delete(f"/tasks/{tid}?version=1").status_code == 403


def test_activity_history(clients, project):
    owner, member, outsider = clients
    log = project + "/activity"
    assert outsider.get(log).status_code == 404
    task = owner.post(project + "/tasks", json={"title": "Черновик"}).json()
    path = f"/tasks/{task['id']}"
    member.patch(path, json={"status": "review", "version": 1}).raise_for_status()
    assert owner.patch(path, json={"version": 1, "title": "Сбой"}).status_code == 409
    member.post(path + "/comments", json={"text": "Внутренний текст"}).raise_for_status()
    first = member.get(log, params={"limit": 2}).json()
    assert [r["kind"] for r in first["items"]] == ["comment", "task"]
    assert first["items"][0]["actor_id"] == member.get("/me").json()["id"]
    assert "К выполнению → На проверке" in first["items"][1]["detail"]
    assert first["items"][0]["task_id"] == task["id"]
    second = owner.get(log, params={"before": first["before"]}).json()
    assert [r["kind"] for r in second["items"]] == ["task", "team", "project"]
    assert second["before"] is None
    owner.delete(path + "?version=2").raise_for_status()
    rows = member.get(log, params={"kind": "task"}).json()["items"]
    assert len(rows) == 3 and all(r["task_id"] is None for r in rows)
    assert "Черновик" in rows[0]["summary"]
    assert "Внутренний текст" not in owner.get(log).text


def test_private_inbox(clients, project):
    owner, member, outsider = clients
    uid = member.get("/me").json()["id"]
    task = owner.post(project + "/tasks", json={
        "title": "Срок", "assignee_id": uid, "due_date": "2027-01-02",
    }).json()
    path = f"/tasks/{task['id']}"
    inbox = "/notifications"
    result = member.get(inbox, params={"limit": 1}).json()
    assert result["unread"] == 2 and result["before"]
    nid = result["items"][0]["id"]
    assert owner.get(inbox).json()["items"] == []
    assert outsider.post(inbox + f"/read?id={nid}").status_code == 404
    assert member.post(inbox + "/read").status_code == 422
    with subscribe(member) as ws:
        receive(ws)
        member.post(inbox + f"/read?id={nid}").raise_for_status()
        assert receive(ws) == {"type": "inbox"}
    assert member.get(inbox).json()["unread"] == 1
    member.post(path + "/comments", json={"text": "Вопрос"}).raise_for_status()
    owner.post(path + "/comments", json={"text": "Ответ"}).raise_for_status()
    member.post(inbox + f"/read?through={nid}").raise_for_status()
    fresh = member.get(inbox + "?unread_only=true").json()
    assert fresh["unread"] == len(fresh["items"]) == 1
    assert fresh["items"][0]["event"]["kind"] == "comment"
    due = inbox + "/deadlines?today=2027-01-01"
    assert member.get(due).json()[0]["id"] == task["id"]
    assert owner.get(due).json() == []
    member.patch(path, json={"status": "done", "version": 1}).raise_for_status()
    assert member.get(due).json() == []
    owner.delete(project + f"/members/{uid}").raise_for_status()
    assert member.get(inbox).json()["items"] == []
