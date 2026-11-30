import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "atlas.db"


def initialize_database():
    with sqlite3.connect(DB_PATH) as conn:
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


def save_memory(key, value):
    """Saves information explicitly requested by the user."""
    if not isinstance(key, str) or not isinstance(value, str):
        return {"error": "Invalid memory format."}

    key = key.strip().lower()
    value = value.strip()

    if not key or not value:
        return {"error": "Empty memory."}

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO memory (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))

    return {"status": "saved", "key": key, "value": value}


def recall_memory():
    """Retrieves the information stored in persistent memory."""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT key, value FROM memory"
        ).fetchall()

    return {"memories": dict(rows)}


def create_note(content):
    """Creates and saves a new personal note."""
    if not isinstance(content, str) or not content.strip():
        return {"error": "Invalid note."}

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            "INSERT INTO notes (content) VALUES (?)",
            (content.strip(),)
        )

        note_id = cursor.lastrowid

    return {
        "status": "saved",
        "note_id": note_id,
        "content": content.strip()
    }


def list_notes():
    """Retrieves all saved personal notes."""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT id, content, created_at
            FROM notes
            ORDER BY id DESC
        """).fetchall()

    return {
        "notes": [
            {
                "id": row[0],
                "content": row[1],
                "created_at": row[2]
            }
            for row in rows
        ]
    }


initialize_database()