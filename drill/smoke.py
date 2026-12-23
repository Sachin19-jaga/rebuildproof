"""Checks that real user actions work, not only that the server is running."""
import uuid


def _database(client) -> bool:
    body = f"drill-{uuid.uuid4()}"
    created = client.post("/notes", json={"body": body})
    return created.status_code == 201 and client.get(f"/notes/{created.json()['id']}").json()["body"] == body


def _files(client) -> bool:
    name, data = f"drill-{uuid.uuid4().hex}.txt", b"recovery check"
    return client.put(f"/files/{name}", content=data).status_code == 204 and client.get(f"/files/{name}").content == data


def run_checks(client) -> dict[str, bool]:
    checks = {"health": lambda c: c.get("/health").status_code == 200, "database": _database, "files": _files}
    results = {}
    for name, check in checks.items():
        try:
            results[name] = check(client)
        except Exception:
            results[name] = False
    return results
