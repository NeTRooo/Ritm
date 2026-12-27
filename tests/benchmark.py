"""Замер на локальном стенде. Параметр RITM_URL задаёт адрес приложения."""

import math
import statistics
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import httpx
from test_api import BASE, receive, register, subscribe


def board(client, path):
    start = perf_counter()
    client.get(path).raise_for_status()
    return (perf_counter() - start) * 1000


def report(label, values):
    print(
        f"{label} (n={len(values)}), мс: медиана {statistics.median(values):.2f}, "
        f"p95 {sorted(values)[math.ceil(len(values) * 0.95) - 1]:.2f}, максимум {max(values):.2f}"
    )


def run(writer, reader, path):
    for i in range(10):
        task = (
            writer.post(path + "/tasks", json={"title": f"Карточка {i}"})
            .raise_for_status()
            .json()
        )
    with ThreadPoolExecutor(max_workers=5) as pool:
        report(
            "GET доски, 5 потоков", list(pool.map(lambda _: board(reader, path), range(100)))
        )
    events, full = [], []
    with subscribe(reader) as ws:
        assert receive(ws)["type"] == "ready"
        for i in range(50):
            start = perf_counter()
            result = writer.patch(
                f"/tasks/{task['id']}",
                json={
                    "version": task["version"],
                    "status": "todo" if i % 2 else "progress",
                },
            ).raise_for_status()
            task = result.json()
            assert receive(ws)["type"] == "changed"
            events.append((perf_counter() - start) * 1000)
            assert reader.get(path).json()["tasks"][-1] == task
            full.append((perf_counter() - start) * 1000)
    report("PATCH и получение уведомления WS", events)
    report("PATCH, уведомление WS и чтение актуальной доски", full)


if __name__ == "__main__":
    with (
        httpx.Client(base_url=BASE, trust_env=False) as a,
        httpx.Client(base_url=BASE, trust_env=False) as b,
    ):
        register(a)
        email = register(b)["email"]
        pid = a.post("/projects", json={"name": "Замеры"}).raise_for_status().json()["id"]
        path = f"/projects/{pid}"
        try:
            a.post(path + "/members", json={"email": email}).raise_for_status()
            run(a, b, path)
        finally:
            a.delete(path)
            a.post("/logout")
            b.post("/logout")
