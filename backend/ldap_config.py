"""Настройки транспорта и поиска LDAP из переменных окружения."""

import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from ldap3.utils.conv import escape_filter_chars


def setting(*keys: str, default: str = "") -> str:
    for key in keys:
        value = os.getenv(key, "").strip()
        if value:
            return value
    return default


def flag(key: str) -> bool:
    value = setting(key, default="true").lower()
    if value in ("true", "1", "yes", "on"):
        return True
    if value in ("false", "0", "no", "off"):
        return False
    raise ValueError(key)


def enabled() -> bool:
    return bool(setting("LDAP_URL", "LDAP_HOST"))


def attribute(*keys: str, default: str = "") -> str:
    value = setting(*keys, default=default)
    if value and not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9-]*", value):
        raise ValueError(keys[0])
    return value


@dataclass(frozen=True)
class DirectoryConfig:
    host: str
    port: int
    ssl: bool
    start_tls: bool
    verify: bool
    timeout: int
    base: str
    template: str
    identifier: str
    name: str
    email: str
    department: str

    def search_filter(self, login: str) -> str:
        return self.template.replace("{login}", escape_filter_chars(login))

    @classmethod
    def load(cls):
        url = setting("LDAP_URL")
        if url:
            parts = urlsplit(url)
            if (parts.scheme not in {"ldap", "ldaps"} or not parts.hostname
                    or parts.username is not None or parts.path not in ("", "/")
                    or parts.query or parts.fragment or parts.netloc.endswith(":")):
                raise ValueError("LDAP_URL")
            host = parts.hostname
            secure = parts.scheme == "ldaps"
            port = parts.port if parts.port is not None else (636 if secure else 389)
        else:
            host = setting("LDAP_HOST")
            secure = True
            port = int(setting("LDAP_PORT", default="636"))
        timeout = int(setting("LDAP_TIMEOUT", default="5"))
        base = setting("LDAP_BASE_DN")
        if not host or "/" in host or not base or not 1 <= port <= 65535 or not 1 <= timeout <= 300:
            raise ValueError("LDAP endpoint")
        login = attribute("LDAP_LOGIN_ATTR", default="mail")
        template = setting("LDAP_USER_FILTER", "LDAP_FILTER", default=f"({login}={{login}})")
        if "{login}" not in template:
            raise ValueError("LDAP_USER_FILTER")
        return cls(
            host=host, port=port, ssl=secure, start_tls=not secure and flag("LDAP_START_TLS"),
            verify=flag("LDAP_TLS_VERIFY"), timeout=timeout, base=base, template=template,
            identifier=attribute("LDAP_ID_ATTR", "LDAP_ID_ATTRIBUTE", default="entryUUID"),
            name=attribute("LDAP_ATTR_NAME", "LDAP_NAME_ATTR", default="cn"),
            email=attribute("LDAP_ATTR_EMAIL", default="mail"),
            department=attribute("LDAP_ATTR_DEPARTMENT"),
        )
