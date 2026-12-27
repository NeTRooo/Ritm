"""Поиск и проверка корпоративной учётной записи через LDAP."""

import os
import ssl
from contextlib import contextmanager
from dataclasses import dataclass

from ldap3 import NONE, SUBTREE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPException
from pydantic import EmailStr, TypeAdapter

from .ldap_config import DirectoryConfig, enabled as enabled


class Unavailable(Exception):
    """Каталог не настроен, недоступен или вернул неполные данные."""


class Denied(Exception):
    """Пользователь не найден однозначно или пароль неверен."""


@dataclass(frozen=True)
class Identity:
    subject: str
    name: str
    email: str
    department: str | None = None


def make_server(config: DirectoryConfig) -> Server:
    tls = None
    if config.ssl or config.start_tls:
        tls = Tls(
            validate=ssl.CERT_REQUIRED if config.verify else ssl.CERT_NONE,
            ca_certs_file=(os.getenv("LDAP_CA_FILE") or None) if config.verify else None,
        )
    return Server(config.host, port=config.port, use_ssl=config.ssl,
                  tls=tls, get_info=NONE, connect_timeout=config.timeout)


@contextmanager
def bound(server: Server, config: DirectoryConfig, dn: str, password: str, *, service=False):
    if not dn or not password:
        raise Unavailable if service else Denied
    conn = Connection(server, user=dn, password=password, auto_referrals=False,
                      receive_timeout=config.timeout, read_only=True)
    try:
        # Не отправляем учётные данные, пока сервер не подтвердил StartTLS.
        if config.start_tls and not conn.start_tls():
            raise Unavailable
        if not conn.bind():
            if not service and conn.result and conn.result.get("result") == 49:
                raise Denied
            raise Unavailable
        yield conn
    finally:
        conn.unbind()


def profile(entry, config: DirectoryConfig) -> Identity:
    raw = {k.lower(): values for k, values in entry.entry_raw_attributes.items()}

    def field(key: str, required=False):
        values = raw.get(key.lower(), [])
        if required and (len(values) != 1 or not values[0]):
            raise Unavailable
        return values[0] if values else b""

    subject = config.identifier + ":" + field(config.identifier, True).hex()
    email = TypeAdapter(EmailStr).validate_python(field(config.email, True).decode()).lower()
    name = field(config.name).decode().strip() or email
    department = field(config.department).decode().strip()
    if any("\x00" in value for value in (name, department)) or len(email) > 254:
        raise Unavailable
    return Identity(subject, name[:64], email, department[:128] or None)


def authenticate(login: str, password: str) -> Identity:
    try:
        config = DirectoryConfig.load()
        server = make_server(config)
        attributes = {config.name, config.email, config.identifier, config.department} - {""}
        with bound(server, config, os.environ["LDAP_BIND_DN"], os.environ["LDAP_BIND_PASSWORD"],
                   service=True) as conn:
            conn.search(config.base, config.search_filter(login), SUBTREE,
                        attributes=sorted(attributes), size_limit=2, time_limit=config.timeout)
            if conn.result["result"] == 4 or len(conn.entries) > 1:
                raise Denied
            if conn.result["result"] != 0:
                raise Unavailable
            if not conn.entries:
                raise Denied
            entry = conn.entries[0]
            dn = entry.entry_dn
        with bound(server, config, dn, password):
            return profile(entry, config)
    except (LDAPException, OSError, KeyError, ValueError, OverflowError) as error:
        raise Unavailable from error
