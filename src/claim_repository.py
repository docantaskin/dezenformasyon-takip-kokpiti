"""SQLite'daki doğrulama kayıtlarına erişim katmanı."""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data/claims.db"


@dataclass(frozen=True)
class StoredClaim:
    id: str
    claim: str
    result: str
    source: str | None
    title: str | None
    date: str | None
    url: str | None
    tags: list[str]
    embedding: np.ndarray


def load_claims(db_path: Path = DEFAULT_DB_PATH) -> list[StoredClaim]:
    """Tüm kayıtları embedding'leriyle birlikte döndürür."""
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, claim, result, source, title, date, url, tags, embedding
            FROM claims
            """
        ).fetchall()

    return [
        StoredClaim(
            id=row[0],
            claim=row[1],
            result=row[2],
            source=row[3],
            title=row[4],
            date=row[5],
            url=row[6],
            tags=json.loads(row[7] or "[]"),
            embedding=np.frombuffer(row[8], dtype=np.float32),
        )
        for row in rows
    ]


def get_claim_by_id(claim_id: str, db_path: Path = DEFAULT_DB_PATH) -> StoredClaim | None:
    """Belirli bir ID'ye sahip iddia kaydını döndürür."""
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT id, claim, result, source, title, date, url, tags, embedding
            FROM claims
            WHERE id = ?
            """,
            (claim_id,),
        ).fetchone()

    if not row:
        return None

    return StoredClaim(
        id=row[0],
        claim=row[1],
        result=row[2],
        source=row[3],
        title=row[4],
        date=row[5],
        url=row[6],
        tags=json.loads(row[7] or "[]"),
        embedding=np.frombuffer(row[8], dtype=np.float32),
    )

