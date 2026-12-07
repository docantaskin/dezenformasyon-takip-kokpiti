import json
import sqlite3
from pathlib import Path

from sentence_transformers import SentenceTransformer


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data/claims.db"
CLAIMS_PATH = PROJECT_ROOT / "data/claims.json"


# Embedding modelini yükle
model = SentenceTransformer(
    "paraphrase-multilingual-MiniLM-L12-v2",
    local_files_only=True,
)


# JSON dosyasını oku
with open(CLAIMS_PATH, "r", encoding="utf-8") as file:
    claims = json.load(file)


# SQLite veritabanına bağlan
connection = sqlite3.connect(DB_PATH)

cursor = connection.cursor()


# Tabloyu oluştur
cursor.execute("""
CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY,
    claim TEXT NOT NULL,
    result TEXT NOT NULL,
    embedding BLOB NOT NULL,
    source TEXT,
    title TEXT,
    date TEXT,
    url TEXT,
    tags TEXT NOT NULL DEFAULT '[]'
)
""")


# Eski dört alanlı veritabanlarını, veri kaybetmeden yeni şemaya taşır.
existing_columns = {
    row[1] for row in cursor.execute("PRAGMA table_info(claims)")
}

for column, definition in {
    "source": "TEXT",
    "title": "TEXT",
    "date": "TEXT",
    "url": "TEXT",
    "tags": "TEXT NOT NULL DEFAULT '[]'",
}.items():
    if column not in existing_columns:
        cursor.execute(f"ALTER TABLE claims ADD COLUMN {column} {definition}")


# Eski kayıtları temizle (veritabanı senkronizasyonu)
cursor.execute("DELETE FROM claims")

# İddia metinlerini al
texts = [claim["claim"] for claim in claims]


# Embedding'leri oluştur
embeddings = model.encode(texts)


# Verileri database'e ekle
for claim, embedding in zip(claims, embeddings):

    embedding_bytes = embedding.tobytes()

    cursor.execute("""
    INSERT OR REPLACE INTO claims
    (id, claim, result, embedding, source, title, date, url, tags)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        claim["id"],
        claim["claim"],
        claim["result"],
        embedding_bytes,
        claim.get("source"),
        claim.get("title"),
        claim.get("date"),
        claim.get("url"),
        json.dumps(claim.get("tags", []), ensure_ascii=False),
    ))


# Değişiklikleri kaydet
connection.commit()

connection.close()


print(f"{len(claims)} iddia veritabanına kaydedildi.")
