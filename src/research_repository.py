"""Öğrencilerin vaka araştırması kayıtlarını saklar."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from src.claim_repository import DEFAULT_DB_PATH


def initialize_research_cases(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Vaka çalışması tablosunu var değilse oluşturur."""
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id TEXT NOT NULL,
                query TEXT NOT NULL,
                student_name TEXT NOT NULL,
                relationship_type TEXT NOT NULL,
                research_note TEXT NOT NULL,
                evidence_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL CHECK(status IN ('draft', 'submitted')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def create_research_case(
    *,
    claim_id: str,
    query: str,
    student_name: str,
    relationship_type: str,
    research_note: str,
    evidence: list[dict[str, str]],
    status: str,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Bir öğrenci vaka çalışmasını kaydeder."""
    initialize_research_cases(db_path)
    with sqlite3.connect(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO research_cases
            (claim_id, query, student_name, relationship_type, research_note, evidence_json, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                query,
                student_name,
                relationship_type,
                research_note,
                json.dumps(evidence, ensure_ascii=False),
                status,
            ),
        )
        case_id = cursor.lastrowid
        row = connection.execute(
            """
            SELECT id, claim_id, query, student_name, relationship_type, research_note,
                   evidence_json, status, created_at
            FROM research_cases WHERE id = ?
            """,
            (case_id,),
        ).fetchone()
    return _serialize_row(row)


def list_research_cases(limit: int = 10, db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """En son kaydedilen vaka çalışmalarını döndürür."""
    initialize_research_cases(db_path)
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, claim_id, query, student_name, relationship_type, research_note,
                   evidence_json, status, created_at
            FROM research_cases
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [_serialize_row(row) for row in rows]


def _serialize_row(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": row[0],
        "claim_id": row[1],
        "query": row[2],
        "student_name": row[3],
        "relationship_type": row[4],
        "research_note": row[5],
        "evidence": json.loads(row[6]),
        "status": row[7],
        "created_at": row[8],
    }
