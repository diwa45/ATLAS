"""Shared, lazy SQLite storage for the local ATLAS assistant."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from collections.abc import Iterator

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "atlas.db"


def get_database_path() -> Path:
    """Use the existing local database unless an explicit path is provided."""
    return Path(os.environ.get("ATLAS_DB_PATH") or DEFAULT_DB_PATH).expanduser()


@contextmanager
def database_connection() -> Iterator[sqlite3.Connection]:
    """Initialize storage on demand, commit or roll back, then close it."""
    path = get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memory (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                due_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversation_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                image_name TEXT,
                sources_json TEXT NOT NULL DEFAULT '[]'
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS conversation_message_order "
                     "ON conversation_messages(conversation_id, id)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS managed_documents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                sha256 TEXT NOT NULL UNIQUE,
                size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL,
                chunk_count INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                model TEXT NOT NULL,
                pdf BLOB NOT NULL,
                passages TEXT NOT NULL,
                embeddings TEXT NOT NULL
            )
        """)
        conn.execute("""CREATE TABLE IF NOT EXISTS memory_metadata (
            key TEXT PRIMARY KEY REFERENCES memory(key) ON DELETE CASCADE,
            category TEXT NOT NULL CHECK(category IN ('preference','project','general'))
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_settings (
            name TEXT PRIMARY KEY, value INTEGER NOT NULL CHECK(value IN (0,1))
        )""")
        conn.execute("CREATE TABLE IF NOT EXISTS blocked_tools (tool TEXT PRIMARY KEY)")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            action TEXT NOT NULL, status TEXT NOT NULL
        )""")
        yield conn
