"""Practice recovery on your laptop: add data, back up, destroy, rebuild, restore, check.

    python -m drill.local
    python -m drill.local --break missing-file    # see DAMAGE below for all cases

Uses its own Docker project, so your normal running app and its data are not touched.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from drill.run import wait_until_up
from drill.smoke import run_checks

ROOT = Path(__file__).resolve().parent.parent
PORT = os.getenv("DRILL_PORT", "8011")
URL = f"http://127.0.0.1:{PORT}"


def compose(project: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "compose", "-p", project, *args],
        cwd=ROOT, env={**os.environ, "APP_PORT": PORT},
        check=check, text=True, capture_output=True,
    )


def seed() -> None:
    with httpx.Client(base_url=URL, timeout=30) as client:
        for i in range(5):
            client.post("/notes", json={"body": f"important record {i}"}).raise_for_status()
        for i in range(3):
            client.put(f"/files/document-{i}.txt", content=f"document {i}".encode()).raise_for_status()


def _edit_rows(backup: Path, change) -> None:
    rows = json.loads((backup / "notes.json").read_bytes())
    (backup / "notes.json").write_text(json.dumps(change(rows), sort_keys=True))


def _forge(backup: Path) -> None:
    """Alter a file AND update the checklist inside the backup to match."""
    (backup / "files" / "document-1.txt").write_bytes(b"forged")
    manifest = json.loads((backup / "manifest.json").read_text())
    manifest["files"]["document-1.txt"] = hashlib.sha256(b"forged").hexdigest()
    (backup / "manifest.json").write_text(json.dumps(manifest))


# name: (how to damage the backup, text the drill must report to count as caught)
DAMAGE = {
    "missing-file": (lambda b: (b / "files" / "document-1.txt").unlink(), "file missing: document-1.txt"),
    "changed-file": (lambda b: (b / "files" / "document-1.txt").write_bytes(b"corrupted"), "file changed: document-1.txt"),
    "empty-file": (lambda b: (b / "files" / "document-2.txt").write_bytes(b""), "file changed: document-2.txt"),
    "forged-checklist": (_forge, "file changed: document-1.txt"),
    "lost-rows": (lambda b: _edit_rows(b, lambda r: r[:-2]), "database rows differ"),
    "changed-row": (lambda b: _edit_rows(b, lambda r: [{**r[0], "body": "altered"}, *r[1:]]), "database rows differ"),
    "cut-off-database": (lambda b: (b / "notes.json").write_bytes((b / "notes.json").read_bytes()[:40]), "JSONDecodeError"),
    "old-backup": (lambda b: None, "backup is too old"),  # backdated when it is taken
    "missing-database": (lambda b: (b / "notes.json").unlink(), "FileNotFoundError"),
}


def drill(damage: str | None = None) -> dict:
    run_id = uuid.uuid4().hex[:6]
    project = f"rebuildproof-drill-{run_id}"
    work = Path(tempfile.mkdtemp())
    backup = work / "backup"
    report = {"run_id": run_id, "damage": damage, "passed": False, "problems": [], "checks": {}, "cleaned_up": False}
    try:
        print("1/4 starting a temporary app and adding data")
        compose(project, "up", "-d", "--build")
        wait_until_up(URL)
        seed()

        print("2/4 backing up, then destroying everything")
        compose(project, "exec", "-T", "app", "python", "-m", "app.backup", "create", "/tmp/backup")
        compose(project, "cp", "app:/tmp/backup", str(backup))
        compose(project, "down", "-v")
        if damage == "old-backup":
            backdate(backup)
        trusted = work / "trusted-manifest.json"
        shutil.copy(backup / "manifest.json", trusted)  # kept apart from the backup
        if damage:
            DAMAGE[damage][0](backup)

        print("3/4 rebuilding and restoring")
        started = time.time()
        compose(project, "up", "-d")
        wait_until_up(URL)
        compose(project, "cp", str(backup), "app:/tmp/backup")
        compose(project, "exec", "-T", "app", "python", "-m", "app.backup", "restore", "/tmp/backup")

        print("4/4 checking the restored data")
        compose(project, "cp", str(trusted), "app:/tmp/trusted.json")
        result = compose(project, "exec", "-T", "app", "python", "-m", "app.backup", "verify", "/tmp/backup", "/tmp/trusted.json", check=False)
        report["problems"] = json.loads(result.stdout)
        with httpx.Client(base_url=URL, timeout=30) as client:
            report["checks"] = run_checks(client)
        report["recovery_seconds"] = round(time.time() - started, 1)
        report["passed"] = not report["problems"] and all(report["checks"].values())
    except subprocess.CalledProcessError as exc:
        report["problems"].append(exc.stderr[-800:])
    except Exception as exc:
        report["problems"].append(str(exc))
    finally:
        report["cleaned_up"] = compose(project, "down", "-v", "--rmi", "local", check=False).returncode == 0
        shutil.rmtree(work, ignore_errors=True)
        out = ROOT / "reports"
        out.mkdir(exist_ok=True)
        (out / f"{run_id}.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
    return report


def backdate(backup: Path, days: int = 3) -> None:
    """Make the backup look like the backup job stopped running days ago."""
    manifest = json.loads((backup / "manifest.json").read_text())
    manifest["created_at"] = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    (backup / "manifest.json").write_text(json.dumps(manifest))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--break", dest="damage", choices=list(DAMAGE))
    report = drill(parser.parse_args().damage)
    return 0 if report["passed"] and report["cleaned_up"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
