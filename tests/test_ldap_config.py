"""Настройки LDAP, совместимость и порядок подключения без сетевого доступа."""

import os
import ssl
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend import directory
from backend.ldap_config import DirectoryConfig


@pytest.fixture(autouse=True)
def config(monkeypatch):
    for key in list(os.environ):
        if key.startswith("LDAP_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("LDAP_BASE_DN", "dc=example,dc=org")
    monkeypatch.setenv("LDAP_BIND_DN", "cn=reader,dc=example,dc=org")
    monkeypatch.setenv("LDAP_BIND_PASSWORD", "test-only")


@pytest.mark.parametrize("url,start,secure,upgrade,port", [
    ("ldap://directory.example.org", "true", False, True, 389),
    ("ldap://directory.example.org:1389", "false", False, False, 1389),
    ("ldaps://directory.example.org", "true", True, False, 636),
    ("ldaps://directory.example.org:1636", "false", True, False, 1636),
])
def test_transport(monkeypatch, url, start, secure, upgrade, port):
    monkeypatch.setenv("LDAP_URL", url)
    monkeypatch.setenv("LDAP_START_TLS", start)
    monkeypatch.setenv("LDAP_TIMEOUT", "8")
    cfg = DirectoryConfig.load()
    server = directory.make_server(cfg)
    assert (server.ssl, cfg.start_tls, server.port) == (secure, upgrade, port)
    assert server.connect_timeout == 8
    if secure or upgrade:
        assert server.tls.validate == ssl.CERT_REQUIRED
        monkeypatch.setenv("LDAP_TLS_VERIFY", "false")
        assert directory.make_server(DirectoryConfig.load()).tls.validate == ssl.CERT_NONE


def test_legacy_config(monkeypatch):
    monkeypatch.setenv("LDAP_HOST", "ldap.example.org")
    monkeypatch.setenv("LDAP_PORT", "1636")
    monkeypatch.setenv("LDAP_ID_ATTRIBUTE", "objectGUID")
    cfg = DirectoryConfig.load()
    assert cfg.ssl and cfg.port == 1636 and cfg.verify
    assert cfg.identifier == "objectGUID"
    assert cfg.search_filter("employee@example.org") == "(mail=employee@example.org)"


@pytest.mark.parametrize("key,value", [
    ("URL", "http://example.org"), ("URL", "ldap://name:password@directory"),
    ("START_TLS", "invalid"), ("TLS_VERIFY", "invalid"), ("TIMEOUT", "0"),
    ("LOGIN_ATTR", "not valid"), ("USER_FILTER", "(objectClass=user)"),
])
def test_config_errors(monkeypatch, key, value):
    monkeypatch.setenv("LDAP_URL", "ldap://directory.example.org")
    monkeypatch.setenv("LDAP_" + key, value)
    with pytest.raises(directory.Unavailable):
        directory.authenticate("alice", "example")


def test_active_directory_fields(monkeypatch):
    monkeypatch.setenv("LDAP_URL", "ldap://directory.example.org:389")
    monkeypatch.setenv("LDAP_LOGIN_ATTR", "sAMAccountName")
    monkeypatch.setenv("LDAP_ID_ATTR", "objectGUID")
    monkeypatch.setenv("LDAP_NAME_ATTR", "displayName")
    monkeypatch.setenv("LDAP_ATTR_DEPARTMENT", "department")
    assert DirectoryConfig.load().search_filter("ann") == "(sAMAccountName=ann)"
    monkeypatch.setenv("LDAP_FILTER", "(&(objectClass=user)(sAMAccountName={login}))")
    cfg = DirectoryConfig.load()
    assert cfg.search_filter("ann*") == r"(&(objectClass=user)(sAMAccountName=ann\2a))"
    entry = SimpleNamespace(entry_raw_attributes={
        "objectGUID": [bytes(range(16))], "mail": [b"ANN@example.org"],
        "displayName": ["Анна".encode()], "department": ["Дизайн".encode()],
    })
    profile = directory.profile(entry, cfg)
    assert profile.subject == "objectGUID:" + bytes(range(16)).hex()
    assert (profile.name, profile.email, profile.department) == ("Анна", "ann@example.org", "Дизайн")
    monkeypatch.setenv("LDAP_USER_FILTER", "(uid={login})")
    monkeypatch.setenv("LDAP_ATTR_NAME", "cn")
    assert DirectoryConfig.load().search_filter("ann") == "(uid=ann)"
    assert DirectoryConfig.load().name == "cn"
    entry.entry_raw_attributes.pop("mail")
    with pytest.raises(directory.Unavailable):
        directory.profile(entry, cfg)


@pytest.mark.parametrize("service", [True, False])
def test_starttls_refusal_prevents_bind(monkeypatch, service):
    monkeypatch.setenv("LDAP_URL", "ldap://directory.example.org")
    cfg = DirectoryConfig.load()
    assert cfg.start_tls
    conn = Mock()
    conn.start_tls.return_value = False
    monkeypatch.setattr(directory, "Connection", Mock(return_value=conn))
    with pytest.raises(directory.Unavailable):
        with directory.bound(directory.make_server(cfg), cfg, "cn=example", "test", service=service):
            pytest.fail("StartTLS failed")
    conn.bind.assert_not_called()
    conn.unbind.assert_called_once()
