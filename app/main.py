"""Small sample app that RebuildProof practises recovering: a database plus file storage."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi import Path as PathParam
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, insert, select, text

from app import storage

engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///local.db"), pool_pre_ping=True)
metadata = MetaData()
notes = Table("notes", metadata, Column("id", Integer, primary_key=True), Column("body", String(500), nullable=False))

FILE_NAME = PathParam(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}$")
MAX_FILE_BYTES = 1_000_000


class Note(BaseModel):
    body: str = Field(min_length=1, max_length=500)


@asynccontextmanager
async def lifespan(_: FastAPI):
    metadata.create_all(engine)
    yield


app = FastAPI(title="RebuildProof sample app", lifespan=lifespan)


@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/notes", status_code=201)
def add_note(note: Note):
    with engine.begin() as conn:
        note_id = conn.execute(insert(notes).values(body=note.body)).inserted_primary_key[0]
    return {"id": note_id, "body": note.body}


@app.get("/notes/{note_id}")
def get_note(note_id: int):
    with engine.connect() as conn:
        row = conn.execute(select(notes).where(notes.c.id == note_id)).mappings().first()
    if row is None:
        raise HTTPException(404, "note not found")
    return dict(row)


@app.put("/files/{name}", status_code=204)
async def put_file(request: Request, name: str = FILE_NAME):
    data = await request.body()
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "file too large")
    storage.save(name, data)


@app.get("/files/{name}")
def get_file(name: str = FILE_NAME):
    data = storage.load(name)
    if data is None:
        raise HTTPException(404, "file not found")
    return Response(data, media_type="application/octet-stream")
