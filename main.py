"""CRUD API for records, plus a local Llama endpoint served by Ollama."""
import logging
import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

DB_PATH = os.getenv("DB_PATH", str(Path(__file__).parent / "data.db"))
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

# Anything logged here shows up in journalctl when run under systemd
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ai-crud")


@contextmanager
def db():
    """Open a connection, commit on success, and always close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    with db() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS records (
                   id         INTEGER PRIMARY KEY AUTOINCREMENT,
                   title      TEXT NOT NULL,
                   content    TEXT NOT NULL,
                   created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               )"""
        )
    yield


app = FastAPI(title="Local AI CRUD API", lifespan=lifespan)


class RecordIn(BaseModel):
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)


class Record(RecordIn):
    id: int
    created_at: str


class Question(BaseModel):
    question: str = Field(min_length=1)


def fetch(conn: sqlite3.Connection, record_id: int) -> dict:
    row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Record not found")
    return dict(row)


def insert(title: str, content: str) -> dict:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO records (title, content) VALUES (?, ?)", (title, content)
        )
        return fetch(conn, cur.lastrowid)


@app.get("/records", response_model=list[Record])
def list_records():
    with db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM records ORDER BY id")]


@app.get("/records/{record_id}", response_model=Record)
def get_record(record_id: int):
    with db() as conn:
        return fetch(conn, record_id)


@app.post("/records", response_model=Record, status_code=201)
def create_record(record: RecordIn):
    return insert(record.title, record.content)


@app.put("/records/{record_id}", response_model=Record)
def update_record(record_id: int, record: RecordIn):
    with db() as conn:
        conn.execute(
            "UPDATE records SET title = ?, content = ? WHERE id = ?",
            (record.title, record.content, record_id),
        )
        return fetch(conn, record_id)


@app.delete("/records/{record_id}", status_code=204)
def delete_record(record_id: int):
    with db() as conn:
        fetch(conn, record_id)
        conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
    return Response(status_code=204)


@app.post("/ai/ask", response_model=Record, status_code=201)
def ask(body: Question):
    """Send the question to Llama, then save question and answer as a record."""
    try:
        r = httpx.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": body.question, "stream": False},
            timeout=300,  # CPU-only inference can be slow
        )
        r.raise_for_status()
        answer = r.json()["response"].strip()
    except httpx.TimeoutException:
        log.error("Ollama timed out")
        raise HTTPException(504, "The model took too long to answer")
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        log.error("Ollama request failed: %s", exc)
        raise HTTPException(502, "Could not get an answer from Ollama")
    return insert(body.question, answer)
