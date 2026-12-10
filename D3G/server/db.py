"""SQLite 저장소 (AI-G 추론 결과). data/server.db (git 제외)"""
import json
import sqlite3
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "server.db"
DEFAULT_LIMIT = 50   # 결과 목록 기본 개수


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS results (
                   id         INTEGER PRIMARY KEY AUTOINCREMENT,
                   board      TEXT NOT NULL,
                   data       TEXT NOT NULL,
                   created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
               )"""
        )


def add_result(board: str, data: dict) -> int:
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO results (board, data) VALUES (?, ?)",
            (board, json.dumps(data, ensure_ascii=False)),
        )
        return cur.lastrowid


def list_results(board: Optional[str] = None, limit: int = DEFAULT_LIMIT) -> list[dict]:
    sql = "SELECT * FROM results"
    params: list = []
    if board:
        sql += " WHERE board = ?"
        params.append(board)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [{**dict(r), "data": json.loads(r["data"])} for r in rows]
