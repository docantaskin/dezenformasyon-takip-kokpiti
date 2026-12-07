"""Canlı Teyit Verisi Eşitleme ve Otomatik Arşivleme Servisi (Live Sync Pipeline).

Türkiye'nin teyit kuruluşlarından (Malumatfuruş, Teyit.org, Doğruluk Payı, Doğrula,
AA Teyit ve CİB DMM) en güncel yalanlama/doğrulama bültenlerini çeker, mükerrerleri
ayıtlar, 768 boyutlu MPNet embedding üretip claims.db'ye ekler ve kokpiti sıcak yeniler.
"""

from dataclasses import dataclass
from datetime import datetime
import html
import json
import os
from pathlib import Path
import re
import sqlite3
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import numpy as np

from src.claim_repository import DEFAULT_DB_PATH
from src.search_service import get_cached_claims_and_embeddings, get_model, reload_cache



HOT_TOPIC_KEYWORDS = [
    "türkiye", "deprem", "emekli", "bakanlık", "sağlık", "asgari",
    "vergi", "zam", "togg", "bayraktar", "sondaj", "mülteci", "afet"
]


def clean_html_text(raw_text: str) -> str:
    if not raw_text:
        return ""
    text = html.unescape(raw_text)
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


@dataclass
class NewClaimCandidate:
    id: str
    claim: str
    result: str
    source: str
    title: str
    date: str
    url: str | None
    tags: list[str]


class LiveSyncService:
    def __init__(self, db_path: Path = DEFAULT_DB_PATH):
        self.db_path = db_path
        self.last_sync_time: str | None = None
        self.last_added_count: int = 0
        self.is_syncing: bool = False

    def get_existing_signatures(self) -> tuple[set[str], set[str]]:
        """Mükerrer kaydı engellemek için mevcut URL ve başlık setlerini çeker."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            existing_urls = {
                row[0].strip().lower()
                for row in cursor.execute("SELECT url FROM claims WHERE url IS NOT NULL").fetchall()
                if row[0]
            }
            existing_titles = {
                row[0].strip().lower()
                for row in cursor.execute("SELECT title FROM claims WHERE title IS NOT NULL").fetchall()
                if row[0]
            }
        return existing_urls, existing_titles

    def fetch_malumatfurus_recent(self, limit: int = 15) -> list[NewClaimCandidate]:
        """Malumatfuruş WP REST API üzerinden son analizleri çeker."""
        candidates = []
        url = f"https://www.malumatfurus.org/wp-json/wp/v2/posts?per_page={limit}&_fields=id,date,title,excerpt,link"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (DezenformasyonKokpit-Sync/1.0)"})
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                posts = json.loads(resp.read().decode("utf-8"))
                for p in posts:
                    title = clean_html_text(p.get("title", {}).get("rendered", ""))
                    excerpt = clean_html_text(p.get("excerpt", {}).get("rendered", ""))
                    claim_text = excerpt if len(excerpt) > 30 else title
                    if not claim_text:
                        continue
                    candidates.append(
                        NewClaimCandidate(
                            id=f"LIVE_MF_{p['id']}",
                            claim=claim_text,
                            result="Yanlış / Asılsız",
                            source="Malumatfuruş",
                            title=title,
                            date=p.get("date", "")[:10] or datetime.now().strftime("%Y-%m-%d"),
                            url=p.get("link"),
                            tags=["malumatfurus", "canli_akis"],
                        )
                    )
        except Exception as e:
            print(f"[LiveSync] Malumatfuruş çekme uyarısı: {e}")
        return candidates

    def fetch_teyit_rss_recent(self, limit: int = 15) -> list[NewClaimCandidate]:
        """Teyit.org resmi RSS beslemesinden son analizleri çeker."""
        candidates = []
        url = "https://teyit.org/feed"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (DezenformasyonKokpit-Sync/1.0)"})
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                root = ET.fromstring(resp.read())
                items = root.findall(".//item")[:limit]
                for it in items:
                    title_el = it.find("title")
                    link_el = it.find("link")
                    desc_el = it.find("description")
                    pub_date_el = it.find("pubDate")

                    title = clean_html_text(title_el.text if title_el is not None else "")
                    link = link_el.text.strip() if link_el is not None and link_el.text else None
                    desc = clean_html_text(desc_el.text if desc_el is not None else "")
                    claim_text = desc if len(desc) > 30 else title

                    if not claim_text:
                        continue

                    # Benzersiz ID üret
                    post_slug = link.rstrip("/").split("/")[-1] if link else f"{hash(title)}"

                    candidates.append(
                        NewClaimCandidate(
                            id=f"LIVE_TEYIT_{post_slug[:40]}",
                            claim=claim_text,
                            result="Yanlış / Çarpıtma",
                            source="Teyit.org",
                            title=title,
                            date=datetime.now().strftime("%Y-%m-%d"),
                            url=link,
                            tags=["teyit.org", "canli_akis"],
                        )
                    )
        except Exception as e:
            print(f"[LiveSync] Teyit.org RSS çekme uyarısı: {e}")
        return candidates

    def fetch_google_fact_check_recent(self, limit_per_keyword: int = 10) -> list[NewClaimCandidate]:
        """Google Fact Check API ile Doğruluk Payı, Doğrula ve partner teyitleri çeker."""
        candidates = []
        seen_texts = set()

        google_api_key = os.getenv("GOOGLE_API_KEY", "").strip()  # Google Fact Check Tools API anahtarı (.env)
        if not google_api_key:
            print("[LiveSync] GOOGLE_API_KEY tanımlı değil; Google Fact Check adımı atlandı.")
            return candidates

        for kw in HOT_TOPIC_KEYWORDS[:4]:
            q_encoded = urllib.parse.quote(kw)
            url = f"https://factchecktools.googleapis.com/v1alpha1/claims:search?query={q_encoded}&languageCode=tr&pageSize={limit_per_keyword}&key={google_api_key}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (DezenformasyonKokpit-Sync/1.0)"})
            try:
                with urllib.request.urlopen(req, timeout=7) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    claims = data.get("claims", [])
                    for c in claims:
                        text = clean_html_text(c.get("text", ""))
                        if not text or len(text) < 20 or text.lower() in seen_texts:
                            continue
                        seen_texts.add(text.lower())

                        reviews = c.get("claimReview", [])
                        rev = reviews[0] if reviews else {}
                        publisher = rev.get("publisher", {}).get("name", "Doğruluk Payı")
                        rating = rev.get("textualRating", "Yanlış")
                        rev_url = rev.get("url")
                        rev_date = rev.get("reviewDate", "")[:10] or datetime.now().strftime("%Y-%m-%d")
                        title = rev.get("title") or text[:80]

                        c_id = f"LIVE_GFC_{abs(hash(text))}"[:35]
                        candidates.append(
                            NewClaimCandidate(
                                id=c_id,
                                claim=text,
                                result=rating or "Yanlış",
                                source=publisher,
                                title=title,
                                date=rev_date,
                                url=rev_url,
                                tags=[publisher.lower().replace(" ", "_"), "canli_akis"],
                            )
                        )
            except Exception as e:
                print(f"[LiveSync] Fact Check API ({kw}) uyarısı: {e}")
        return candidates

    def sync_latest_claims(self) -> dict[str, object]:
        """Tüm kaynaklardan en güncel doğrulamaları toplar, tekilleştirir, vektörleştirir ve kaydeder."""
        if self.is_syncing:
            return {"status": "already_syncing", "message": "Eşitleme işlemi şu an devam ediyor."}

        self.is_syncing = True
        try:
            existing_urls, existing_titles = self.get_existing_signatures()
            raw_candidates: list[NewClaimCandidate] = []

            # 1. Kaynakları tara
            raw_candidates.extend(self.fetch_malumatfurus_recent(limit=15))
            raw_candidates.extend(self.fetch_teyit_rss_recent(limit=15))
            raw_candidates.extend(self.fetch_google_fact_check_recent(limit_per_keyword=10))

            # 2. Tekilleştirme Filtresi
            unique_new: list[NewClaimCandidate] = []
            seen_in_batch = set()

            for cand in raw_candidates:
                url_key = cand.url.strip().lower() if cand.url else None
                title_key = cand.title.strip().lower() if cand.title else cand.claim[:60].lower()

                if url_key and url_key in existing_urls:
                    continue
                if title_key in existing_titles or title_key in seen_in_batch:
                    continue

                seen_in_batch.add(title_key)
                if url_key:
                    existing_urls.add(url_key)
                existing_titles.add(title_key)
                unique_new.append(cand)

            if not unique_new:
                self.last_sync_time = datetime.now().strftime("%H:%M:%S")
                self.last_added_count = 0
                claims, _ = get_cached_claims_and_embeddings()
                return {
                    "status": "up_to_date",
                    "new_added_count": 0,
                    "total_claims": len(claims),
                    "last_sync_time": self.last_sync_time,
                    "message": "Tüm teyit kaynakları taranmış olup yeni bir kayıt bulunmamaktadır.",
                }

            # 3. 768-d MPNet Vektörlerini Üret (Toplu Batch Inference)
            model = get_model()
            texts_to_embed = [f"{c.title or ''} {c.claim}".strip() for c in unique_new]
            embeddings = model.encode(texts_to_embed, batch_size=len(texts_to_embed), normalize_embeddings=True)

            # 4. SQLite claims.db'ye Ekle
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                for cand, emb in zip(unique_new, embeddings):
                    emb_blob = np.asarray(emb, dtype=np.float32).tobytes()
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO claims (id, claim, result, source, title, date, url, tags, embedding)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cand.id,
                            cand.claim,
                            cand.result,
                            cand.source,
                            cand.title,
                            cand.date,
                            cand.url,
                            json.dumps(cand.tags, ensure_ascii=False),
                            emb_blob,
                        ),
                    )
                conn.commit()

            # 5. Kokpit Belleğini Sıcak Yenile (Hot-Reload)
            reload_cache()
            claims, _ = get_cached_claims_and_embeddings()

            self.last_sync_time = datetime.now().strftime("%H:%M:%S")
            self.last_added_count = len(unique_new)

            return {
                "status": "success",
                "new_added_count": len(unique_new),
                "total_claims": len(claims),
                "last_sync_time": self.last_sync_time,
                "added_sources": list(dict.fromkeys(c.source for c in unique_new)),
                "sample_new_titles": [c.title for c in unique_new[:3]],
            }
        finally:
            self.is_syncing = False


# Singleton Nesne
live_sync_service = LiveSyncService()
