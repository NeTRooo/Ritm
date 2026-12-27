"""Явно запускаемая проверка на выделенном тестовом каталоге."""

import os

import httpx


def main():
    login = os.getenv("RITM_LDAP_TEST_LOGIN") or os.environ["RITM_LDAP_TEST_EMAIL"]
    password = os.environ["RITM_LDAP_TEST_PASSWORD"]
    url = os.getenv("RITM_URL", "http://127.0.0.1:8088")
    if httpx.URL(url).scheme != "https" and httpx.URL(url).host not in {"localhost", "127.0.0.1"}:
        raise ValueError("Для удалённого стенда требуется HTTPS")
    with httpx.Client(base_url=url + "/api", timeout=20, trust_env=False) as client:
        assert client.get("/auth/options").raise_for_status().json()["ldap"]
        user_id = None
        for _ in range(2):
            data = {"login": login, "password": password}
            response = client.post("/login/ldap", json=data).raise_for_status()
            user = response.json()
            assert set(user) == {"id", "email", "name"}
            assert user_id is None or user_id == user["id"]
            user_id = user["id"]
            assert client.get("/me").json() == user
            client.post("/logout").raise_for_status()
            assert client.get("/me").status_code == 401
    print("LDAP: вход, повторная идентификация и выход проверены")


if __name__ == "__main__":
    main()
