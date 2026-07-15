import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS encounters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    patient_reference TEXT NOT NULL,
    age INTEGER,
    pregnant INTEGER NOT NULL DEFAULT 0,
    temperature TEXT, pulse TEXT, systolic TEXT, oxygen TEXT,
    symptoms TEXT NOT NULL,
    triage_level TEXT NOT NULL,
    action TEXT NOT NULL,
    reasons TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);
"""


def connect(database_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize(database_path: Path) -> None:
    with connect(database_path) as connection:
        connection.executescript(SCHEMA)


def save_encounter(database_path: Path, record: dict) -> int:
    fields = list(record)
    placeholders = ", ".join("?" for _ in fields)
    with connect(database_path) as connection:
        cursor = connection.execute(
            f"INSERT INTO encounters ({', '.join(fields)}) VALUES ({placeholders})",
            [record[field] for field in fields],
        )
        return cursor.lastrowid


def recent_encounters(database_path: Path, limit: int = 20) -> list[sqlite3.Row]:
    with connect(database_path) as connection:
        return connection.execute("SELECT * FROM encounters ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
