import sqlite3
from contextlib import closing

from fastapi import Request

def initialize(path: str):
    with closing(sqlite3.connect(path)) as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
            )
        """)

        db.commit()

def connection(request: Request):
    with closing(
        sqlite3.connect(
            request.app.state.path,
            check_same_thread=False
        )
    ) as db:

        db.row_factory = sqlite3.Row

        yield db