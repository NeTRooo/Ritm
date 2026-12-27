"""Учётные записи и отзывные серверные сессии."""

import os
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, select

from . import directory
from .models import DB, Account, DirectoryIdentity, Login, now
from .schemas import Credentials, DirectoryCredentials, Registration, User

router = APIRouter()
hasher = PasswordHasher()
dummy = hasher.hash(token_urlsafe())
lifetime = timedelta(days=7)


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def identify(db: Session, token: str) -> Account | None:
    return db.exec(
        select(Account)
        .join(Login)
        .where(Login.digest == digest(token), Login.expires_at > now())
    ).first()


def current_user(request: Request, db: DB) -> Account:
    account = identify(db, request.cookies.get("sid", ""))
    if not account:
        raise HTTPException(401, "Войдите в систему")
    return account


Actor = Annotated[Account, Depends(current_user)]


def sign_in(account: Account, response: Response, db: Session):
    token = token_urlsafe(32)
    db.exec(delete(Login).where(Login.expires_at <= now()))
    db.add(Login(user_id=account.id, digest=digest(token), expires_at=now() + lifetime))
    db.commit()
    response.set_cookie(
        "sid",
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=os.getenv("COOKIE_SECURE") == "1",
        samesite="strict",
    )
    return account


@router.post("/register", response_model=User)
def register(data: Registration, response: Response, db: DB):
    if not registration_allowed():
        raise HTTPException(403, "Регистрация отключена")
    account = Account(
        name=data.name, email=data.email, password_hash=hasher.hash(data.password)
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Этот адрес уже зарегистрирован") from None
    return sign_in(account, response, db)


@router.post("/login", response_model=User)
def login(data: Credentials, response: Response, db: DB):
    account = db.exec(select(Account).where(Account.email == data.email)).first()
    if account and db.get(DirectoryIdentity, account.id):
        account = None
    try:
        hasher.verify(account.password_hash if account else dummy, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Неверная почта или пароль") from None
    if not account:
        raise HTTPException(401, "Неверная почта или пароль")
    return sign_in(account, response, db)


@router.post("/logout")
def logout(request: Request, response: Response, db: DB):
    db.exec(delete(Login).where(Login.digest == digest(request.cookies.get("sid", ""))))
    db.commit()
    response.delete_cookie("sid")
    return {"ok": True}


@router.get("/me", response_model=User)
def me(user: Actor):
    return user


def registration_allowed() -> bool:
    return os.getenv("ALLOW_REGISTRATION", "1") == "1"


@router.get("/auth/options")
def options():
    return {"ldap": directory.enabled(), "registration": registration_allowed()}


@router.post("/login/ldap", response_model=User)
def ldap_login(data: DirectoryCredentials, response: Response, db: DB):
    if not directory.enabled():
        raise HTTPException(404, "Вход через LDAP отключён")
    try:
        identity = directory.authenticate(data.login, data.password)
    except directory.Denied:
        raise HTTPException(401, "Неверный логин или пароль") from None
    except directory.Unavailable:
        raise HTTPException(503, "Корпоративный каталог недоступен") from None

    conflict = HTTPException(409, "Адрес привязан к другой записи. Обратитесь к администратору.")
    account = db.exec(select(Account).where(Account.email == identity.email)).first()
    if account:
        link = db.get(DirectoryIdentity, account.id)
        if not link or link.subject != identity.subject:
            raise conflict
        account.name = identity.name
        link.department = identity.department
    else:
        # Пароль каталога не сохраняется. Локальный вход для этой записи запрещён.
        account = Account(name=identity.name, email=identity.email, password_hash="!")
        db.add(account)
        try:
            db.flush()
            db.add(DirectoryIdentity(user_id=account.id, subject=identity.subject,
                                     department=identity.department))
            db.flush()
        except IntegrityError:
            db.rollback()
            raise conflict from None
    return sign_in(account, response, db)
