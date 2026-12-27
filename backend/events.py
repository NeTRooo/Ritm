"""Уведомления для браузеров, подключённых к одному процессу Uvicorn."""

import asyncio
from urllib.parse import urlsplit

from anyio import from_thread
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from .auth import digest, identify
from .models import Login, Membership, engine, now

router = APIRouter()
connections: dict[WebSocket, str] = {}


def same_origin(headers) -> bool:
    origin = headers.get("origin")
    if not origin:
        return True
    try:
        parts = urlsplit(origin)
        return parts.scheme in ("http", "https") and parts.netloc == headers.get("host")
    except ValueError:
        return False


def active(token: str) -> bool:
    with Session(engine) as db:
        return identify(db, token) is not None


@router.websocket("/ws")
async def subscribe(socket: WebSocket):
    token = socket.cookies.get("sid", "")
    if not same_origin(socket.headers) or not await run_in_threadpool(active, token):
        await socket.close(code=1008)
        return
    await socket.accept()
    connections[socket] = digest(token)
    try:
        await socket.send_json({"type": "ready"})
        while True:
            try:
                if (await asyncio.wait_for(socket.receive(), 60))[
                    "type"
                ] == "websocket.disconnect":
                    break
            except TimeoutError:
                if not await run_in_threadpool(active, token):
                    await socket.close(code=1008)
                    break
    except WebSocketDisconnect:
        pass
    finally:
        connections.pop(socket, None)


async def broadcast(recipients: set[str], project_id: int | None):
    message = ({"type": "changed", "project_id": project_id} if project_id is not None
               else {"type": "inbox"})
    async def send(socket):
        try:
            await asyncio.wait_for(
                socket.send_json(message), 2
            )
        except (OSError, RuntimeError, TimeoutError, WebSocketDisconnect):
            connections.pop(socket, None)
            try:
                await socket.close()
            except (OSError, RuntimeError, WebSocketDisconnect):
                pass

    await asyncio.gather(*(send(ws) for ws, key in connections.items() if key in recipients))


def commit_change(db: Session, project_id: int, removed: int | None = None):
    # При удалении проекта выбираем адресатов до удаления связей.
    members = select(Membership.user_id).where(Membership.project_id == project_id)
    condition = Login.user_id.in_(members)
    if removed is not None:
        condition = condition | (Login.user_id == removed)
    with db.no_autoflush:
        recipients = set(
            db.exec(select(Login.digest).where(condition, Login.expires_at > now()))
        )
    db.commit()
    # Отправка начинается только после фиксации данных.
    from_thread.run(broadcast, recipients, project_id)
