from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlmodel import SQLModel, select

from . import auth, events, projects, inbox
from .models import DB, engine


@asynccontextmanager
async def lifespan(app):
    SQLModel.metadata.create_all(engine)
    # Обновляем существующие доски без пересоздания тома PostgreSQL.
    with engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE membership ADD COLUMN IF NOT EXISTS "
            "is_admin BOOLEAN NOT NULL DEFAULT false"
        ))
        conn.execute(text(
            "ALTER TABLE directory_identity ADD COLUMN IF NOT EXISTS department VARCHAR(128)"
        ))
    yield
    engine.dispose()


app = FastAPI(title="Ритм", lifespan=lifespan)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in {"GET", "HEAD"} and not events.same_origin(request.headers):
        return JSONResponse({"detail": "Недопустимый источник запроса"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "Проверьте значения и длину полей формы"}, status_code=422)


@app.get("/api/health")
def health(db: DB):
    db.exec(select(1)).one()
    return {"ok": True}


for router in (auth.router, projects.router, events.router, inbox.router):
    app.include_router(router, prefix="/api")

dist = Path(__file__).resolve().parents[1] / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
