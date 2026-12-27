"""Проверка корпоративной учётной записи через LDAPS."""

import os
import ssl
from contextlib import contextmanager
from dataclasses import dataclass

from ldap3 import NONE, SUBTREE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars


class Unavailable(Exception):
    """Каталог не настроен, недоступен или вернул неполные данные."""


class Denied(Exception):
    """Пользователь не найден однозначно или пароль неверен."""


@dataclass(frozen=True)
class Identity:
    subject: str
    name: str


def enabled() -> bool:
    return bool(os.getenv("LDAP_HOST"))


@contextmanager
def bound(server: Server, dn: str, password: str, *, service=False):
    if not dn or not password:
        raise Unavailable if service else Denied
    conn = Connection(server, user=dn, password=password, auto_referrals=False,
                      receive_timeout=5, read_only=True)
    try:
        if not conn.bind():
            if not service and conn.result and conn.result.get("result") == 49:
                raise Denied
            raise Unavailable
        yield conn
    finally:
        conn.unbind()


def authenticate(email: str, password: str) -> Identity:
    try:
        host = os.environ["LDAP_HOST"]
        base = os.environ["LDAP_BASE_DN"]
        attr = os.getenv("LDAP_ID_ATTRIBUTE", "entryUUID")
        if not host or "/" in host or not base or attr not in {"entryUUID", "objectGUID"}:
            raise Unavailable
        tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=os.getenv("LDAP_CA_FILE") or None)
        server = Server(host, port=int(os.getenv("LDAP_PORT", "636")), use_ssl=True,
                        tls=tls, get_info=NONE, connect_timeout=5)
        with bound(server, os.environ["LDAP_BIND_DN"], os.environ["LDAP_BIND_PASSWORD"],
                   service=True) as conn:
            conn.search(base, f"(mail={escape_filter_chars(email)})", SUBTREE,
                        attributes=["cn", attr], size_limit=2, time_limit=5)
            if conn.result["result"] == 4 or len(conn.entries) > 1:
                raise Denied
            if conn.result["result"] != 0:
                raise Unavailable
            if not conn.entries:
                raise Denied
            entry = conn.entries[0]
            ids = entry[attr].raw_values
            if len(ids) != 1 or not ids[0]:
                raise Unavailable
            subject = attr + ":" + ids[0].hex()
            name = str(entry["cn"].value or "").strip() or email
            dn = entry.entry_dn
        # Пароль проверяется отдельным bind от имени найденного пользователя.
        with bound(server, dn, password):
            return Identity(subject, name[:64])
    except (LDAPException, OSError, KeyError, ValueError, OverflowError) as error:
        raise Unavailable from error
