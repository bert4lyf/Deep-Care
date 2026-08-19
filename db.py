import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS encounters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    patient_reference TEXT,
    patient_name TEXT NOT NULL,
    facility_name TEXT,
    recorded_by TEXT,
    age INTEGER,
    pregnant INTEGER NOT NULL DEFAULT 0,
    temperature TEXT, pulse TEXT, systolic TEXT, oxygen TEXT,
    height_cm TEXT, weight_kg TEXT,
    symptoms TEXT NOT NULL,
    symptoms_text TEXT NOT NULL DEFAULT '',
    likely_condition TEXT,
    diagnosis_description TEXT,
    care_measures TEXT,
    matched_terms TEXT NOT NULL DEFAULT '',
    triage_level TEXT NOT NULL,
    action TEXT NOT NULL,
    reasons TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);
"""

MIGRATION_COLUMNS = {
    "patient_reference": "TEXT",
    "patient_name": "TEXT NOT NULL DEFAULT 'Anonymous'",
    "facility_name": "TEXT",
    "recorded_by": "TEXT",
    "height_cm": "TEXT",
    "weight_kg": "TEXT",
    "symptoms_text": "TEXT NOT NULL DEFAULT ''",
    "likely_condition": "TEXT",
    "diagnosis_description": "TEXT",
    "care_measures": "TEXT",
    "matched_terms": "TEXT NOT NULL DEFAULT ''",
}


def connect(database_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize(database_path: Path) -> None:
    connection = connect(database_path)
    try:
        connection.executescript(SCHEMA)
        cursor = connection.execute("PRAGMA table_info(encounters)")
        columns = {row[1] for row in cursor.fetchall()}
        cursor.close()
        for col, typedef in MIGRATION_COLUMNS.items():
            if col not in columns:
                try:
                    connection.execute(f"ALTER TABLE encounters ADD COLUMN {col} {typedef}")
                except Exception:
                    pass
        if "patient_reference" in columns:
            update_cursor = connection.execute(
                "UPDATE encounters SET patient_name = COALESCE(NULLIF(patient_name, ''), patient_reference, 'Anonymous') "
                "WHERE patient_name IS NULL OR patient_name = ''"
            )
            update_cursor.close()
    finally:
        connection.close()


def save_encounter(database_path: Path, record: dict) -> int:
    connection = connect(database_path)
    try:
        cursor = connection.execute("PRAGMA table_info(encounters)")
        columns = {row[1] for row in cursor.fetchall()}
        cursor.close()
        record_to_save = dict(record)
        if "patient_reference" in columns and "patient_reference" not in record_to_save:
            record_to_save["patient_reference"] = record_to_save.get("patient_name") or "Anonymous"
        fields = list(record_to_save)
        placeholders = ", ".join("?" for _ in fields)
        insert_cursor = connection.execute(
            f"INSERT INTO encounters ({', '.join(fields)}) VALUES ({placeholders})",
            [record_to_save[field] for field in fields],
        )
        connection.commit()
        lastrowid = insert_cursor.lastrowid
        insert_cursor.close()
        return lastrowid
    finally:
        connection.close()


def recent_encounters(database_path: Path, limit: int = 20) -> list[dict]:
    connection = connect(database_path)
    try:
        cursor = connection.execute("SELECT * FROM encounters ORDER BY id DESC LIMIT ?", (limit,))
        rows = [dict(row) for row in cursor.fetchall()]
        cursor.close()
        return rows
    finally:
        connection.close()


def get_encounter_by_id(database_path: Path, encounter_id: int) -> dict | None:
    connection = connect(database_path)
    try:
        cursor = connection.execute("SELECT * FROM encounters WHERE id = ?", (encounter_id,))
        row = cursor.fetchone()
        cursor.close()
        return dict(row) if row else None
    finally:
        connection.close()


def encounter_stats(database_path: Path) -> dict[str, int]:
    """Return summary counts for the dashboard."""
    connection = connect(database_path)
    try:
        total = connection.execute("SELECT COUNT(*) FROM encounters").fetchone()[0]
        emergency = connection.execute(
            "SELECT COUNT(*) FROM encounters WHERE triage_level = 'EMERGENCY'"
        ).fetchone()[0]
        priority = connection.execute(
            "SELECT COUNT(*) FROM encounters WHERE triage_level = 'PRIORITY'"
        ).fetchone()[0]
        routine = connection.execute(
            "SELECT COUNT(*) FROM encounters WHERE triage_level = 'ROUTINE'"
        ).fetchone()[0]
        today = connection.execute(
            "SELECT COUNT(*) FROM encounters WHERE date(created_at) = date('now', 'localtime')"
        ).fetchone()[0]
        return {
            "total": total,
            "emergency": emergency,
            "priority": priority,
            "routine": routine,
            "today": today,
        }
    finally:
        connection.close()


def search_encounters(database_path: Path, query: str, limit: int = 50) -> list[sqlite3.Row]:
    """Search encounters by patient name or symptoms text."""
    pattern = f"%{query}%"
    connection = connect(database_path)
    try:
        cursor = connection.execute(
            "SELECT * FROM encounters WHERE patient_name LIKE ? OR symptoms_text LIKE ? OR symptoms LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (pattern, pattern, pattern, limit),
        )
        rows = cursor.fetchall()
        cursor.close()
        return rows
    finally:
        connection.close()
