"""Back up and restore the app's data, and prove the restored data matches.

    python -m app.backup create  <folder>
    python -m app.backup restore <folder>   # into an empty app only
    python -m app.backup verify  <folder> [trusted manifest.json]
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import insert, select, text

from app import storage
from app.main import engine, metadata, notes


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rows() -> list[dict]:
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(select(notes).order_by(notes.c.id)).mappings()]


def _encode(rows: list[dict]) -> bytes:
    return json.dumps(rows, sort_keys=True).encode()


def create(folder: Path) -> None:
    metadata.create_all(engine)
    (folder / "files").mkdir(parents=True, exist_ok=False)
    data = _encode(_rows())
    (folder / "notes.json").write_bytes(data)
    files = {}
    for name in storage.list_names():
        content = storage.load(name)
        (folder / "files" / name).write_bytes(content)
        files[name] = _digest(content)
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "notes": _digest(data), "files": files}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))


def restore(folder: Path) -> None:
    metadata.create_all(engine)
    if _rows() or storage.list_names():
        raise RuntimeError("target is not empty, refusing to restore over existing data")
    rows = json.loads((folder / "notes.json").read_bytes())
    with engine.begin() as conn:
        if rows:
            conn.execute(insert(notes), rows)
            if engine.dialect.name == "postgresql":
                # Without this, the next new note would reuse an old id and fail.
                conn.execute(text("SELECT setval(pg_get_serial_sequence('notes','id'), (SELECT max(id) FROM notes))"))
    for path in sorted((folder / "files").iterdir()):
        storage.save(path.name, path.read_bytes())


def verify(folder: Path, checklist: Path | None = None) -> list[str]:
    """Return every difference between the live data and what was backed up."""
    manifest = json.loads((checklist or folder / "manifest.json").read_text())
    problems = []
    # An old backup restores cleanly but silently loses everything added since.
    limit = float(os.getenv("MAX_BACKUP_AGE_HOURS", "24"))
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(manifest["created_at"])).total_seconds() / 3600
    if age > limit:
        problems.append(f"backup is too old: {age:.0f} hours (limit {limit:.0f})")
    if _digest(_encode(_rows())) != manifest["notes"]:
        problems.append("database rows differ from the backup")
    present = set(storage.list_names())
    for name, digest in manifest["files"].items():
        if name not in present:
            problems.append(f"file missing: {name}")
        elif _digest(storage.load(name)) != digest:
            problems.append(f"file changed: {name}")
    return problems


if __name__ == "__main__":
    action, target = sys.argv[1], Path(sys.argv[2])
    if action == "create":
        create(target)
    elif action == "restore":
        restore(target)
    elif action == "verify":
        found = verify(target, Path(sys.argv[3]) if len(sys.argv) > 3 else None)
        print(json.dumps(found))
        sys.exit(1 if found else 0)
    else:
        sys.exit(f"unknown action: {action}")
