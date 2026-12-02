"""Offline storage regression tests. Never access the user's database."""

import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

import database
import memory
import productivity


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    path = tmp_path / "storage" / "atlas.db"
    monkeypatch.setenv("ATLAS_DB_PATH", str(path))
    return path


def test_imports_do_not_create_database(isolated_database):
    subprocess.run(
        [sys.executable, "-c", "import memory; import productivity"],
        cwd=Path(__file__).resolve().parents[1],
        env=os.environ.copy(),
        check=True,
        timeout=30,
    )
    assert not isolated_database.exists()


def test_default_database_path(monkeypatch):
    monkeypatch.delenv("ATLAS_DB_PATH", raising=False)
    assert database.get_database_path() == Path(database.__file__).resolve().parent / "atlas.db"


def test_memory_upsert(isolated_database):
    assert memory.save_memory(" Project ", "first")["status"] == "saved"
    memory.save_memory("PROJECT", "second")
    assert memory.recall_memory() == {"memories": {"project": "second"}}
    assert isolated_database.is_file()


def test_notes_persist():
    first = memory.create_note("First note")
    second = memory.create_note("Second note")
    notes = memory.list_notes()["notes"]
    assert [note["id"] for note in notes] == [second["note_id"], first["note_id"]]
    assert [note["content"] for note in notes] == ["Second note", "First note"]


def test_reminders_persist(monkeypatch):
    monkeypatch.setattr(productivity.time, "time", lambda: 1700000000)
    saved = productivity.create_reminder("Test reminder", 5)
    assert saved["status"] == "scheduled"
    reminders = productivity.list_reminders()["reminders"]
    assert reminders[0]["id"] == saved["id"]
    assert reminders[0]["status"] == "pending"
    monkeypatch.setattr(productivity.time, "time", lambda: 1700000301)
    assert productivity.list_reminders()["reminders"][0]["status"] == "due"


def test_invalid_inputs_do_not_create_database(isolated_database):
    assert "error" in memory.save_memory("", "value")
    assert "error" in memory.create_note(" ")
    assert "error" in productivity.create_reminder("test", 0)
    assert not isolated_database.exists()


def test_existing_database_is_preserved(isolated_database):
    isolated_database.parent.mkdir(parents=True)
    with sqlite3.connect(isolated_database) as conn:
        conn.execute("CREATE TABLE memory (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT INTO memory VALUES ('legacy', 'keep me')")
    assert memory.recall_memory()["memories"] == {"legacy": "keep me"}
    assert memory.list_notes() == {"notes": []}
    assert productivity.list_reminders() == {"reminders": []}


def test_failed_transaction_rolls_back():
    with pytest.raises(RuntimeError):
        with database.database_connection() as conn:
            conn.execute("INSERT INTO memory VALUES ('rollback', 'value')")
            raise RuntimeError("simulated failure")
    assert memory.recall_memory() == {"memories": {}}
