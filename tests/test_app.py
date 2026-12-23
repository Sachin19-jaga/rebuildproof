import os
import tempfile

tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/test.db".replace("\\", "/")
os.environ["LOCAL_STORAGE_DIR"] = tmp
os.environ.pop("STORAGE_ACCOUNT_URL", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from drill.smoke import run_checks  # noqa: E402


def test_smoke_checks_pass_on_a_healthy_app():
    with TestClient(app) as client:
        assert run_checks(client) == {"health": True, "database": True, "files": True}


def test_bad_input_is_rejected():
    with TestClient(app) as client:
        assert client.post("/notes", json={"body": ""}).status_code == 422
        assert client.put("/files/.env", content=b"x").status_code == 422
        assert client.put("/files/big", content=b"x" * 1_000_001).status_code == 413
        assert client.get("/files/missing").status_code == 404


def test_old_backup_is_reported(tmp_path, monkeypatch):
    from app import backup

    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "store"))
    folder = tmp_path / "backup"
    with TestClient(app):
        backup.create(folder)
        assert backup.verify(folder) == []
        monkeypatch.setenv("MAX_BACKUP_AGE_HOURS", "-1")
        assert backup.verify(folder)[0].startswith("backup is too old")
