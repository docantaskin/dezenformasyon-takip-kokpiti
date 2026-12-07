import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from src.claim_repository import StoredClaim, load_claims

MODEL_NAME = "paraphrase-multilingual-mpnet-base-v2"
RELATED_SCORE_THRESHOLD = 0.45

# Çevrimdışı (Air-Gapped) sunucular için yerel model arama yolları
LOCAL_MODEL_DIRS = [
    os.getenv("MODEL_PATH"),
    "/app/models/paraphrase-multilingual-mpnet-base-v2",
    str(Path(__file__).resolve().parent.parent / "models" / "paraphrase-multilingual-mpnet-base-v2"),
]

_model: SentenceTransformer | None = None
_cached_claims: list[StoredClaim] | None = None
_cached_embeddings: np.ndarray | None = None


@dataclass(frozen=True)
class SearchResult:
    claim: StoredClaim
    score: float


def get_model() -> SentenceTransformer:
    """Modeli süreç başına yalnızca bir kez yükler. Öncelikli olarak yerel çevrimdışı model dizinini okur."""
    global _model
    if _model is None:
        # 1. Yerel / Çevrimdışı (Air-Gapped) model yolunu kontrol et (modules.json varsa)
        for local_dir in LOCAL_MODEL_DIRS:
            if local_dir and os.path.exists(local_dir):
                if (Path(local_dir) / "modules.json").exists() or (Path(local_dir) / "config.json").exists():
                    try:
                        _model = SentenceTransformer(local_dir, local_files_only=True)
                        return _model
                    except Exception:
                        pass

        # 2. Yerelde bulunamazsa Hugging Face önbelleğini veya internetten indirmeyi dene
        try:
            _model = SentenceTransformer(MODEL_NAME, local_files_only=True)
        except Exception:
            _model = SentenceTransformer(MODEL_NAME)
    return _model


def get_cached_claims_and_embeddings() -> tuple[list[StoredClaim], np.ndarray]:
    """İddiaları ve normalize edilmiş embedding'leri bellekte önbelleğe alır."""
    global _cached_claims, _cached_embeddings
    if _cached_claims is None or _cached_embeddings is None:
        _cached_claims = load_claims()
        if _cached_claims:
            raw_embeddings = np.vstack([claim.embedding for claim in _cached_claims])
            norms = np.linalg.norm(raw_embeddings, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            _cached_embeddings = raw_embeddings / norms
        else:
            _cached_embeddings = np.empty((0, 768), dtype=np.float32)
    return _cached_claims, _cached_embeddings


def reload_cache() -> None:
    """Veritabanı güncellendiğinde önbelleği sıfırlar."""
    global _cached_claims, _cached_embeddings
    _cached_claims = None
    _cached_embeddings = None


def search(query: str, limit: int = 5) -> list[SearchResult]:
    """Yeni iddiaya anlamsal olarak en yakın geçmiş kayıtları anında getirir."""
    query = query.strip()
    if not query:
        raise ValueError("İddia metni boş olamaz.")
    if limit < 1:
        raise ValueError("Sonuç sayısı en az 1 olmalıdır.")

    claims, normalized_embeddings = get_cached_claims_and_embeddings()
    if not claims or len(normalized_embeddings) == 0:
        return []

    query_embedding = get_model().encode(query, normalize_embeddings=True)
    scores = normalized_embeddings @ query_embedding

    if len(scores) <= limit:
        top_indices = np.argsort(scores)[::-1]
    else:
        # Hızlı numpy argpartition ile O(N) sürede en yüksek skorları seç
        candidate_indices = np.argpartition(scores, -limit)[-limit:]
        top_indices = candidate_indices[np.argsort(scores[candidate_indices])[::-1]]

    return [
        SearchResult(claim=claims[idx], score=float(scores[idx]))
        for idx in top_indices
    ]


def batch_search(queries: list[str], limit: int = 1) -> list[list[SearchResult]]:
    """Birden fazla sorguyu tek bir ileri geçişte (batch inference) paralel ve yüksek hızda arar."""
    if not queries:
        return []

    claims, normalized_embeddings = get_cached_claims_and_embeddings()
    if not claims or len(normalized_embeddings) == 0:
        return [[] for _ in queries]

    clean_queries = [q.strip() or "haber" for q in queries]
    query_embeddings = get_model().encode(clean_queries, batch_size=len(clean_queries), normalize_embeddings=True)
    scores_matrix = normalized_embeddings @ query_embeddings.T  # (N, Q)

    results: list[list[SearchResult]] = []
    num_claims = len(claims)
    k = min(limit, num_claims)

    for q_idx in range(len(clean_queries)):
        col_scores = scores_matrix[:, q_idx]
        if num_claims <= k:
            top_idx = np.argsort(col_scores)[::-1]
        else:
            cand = np.argpartition(col_scores, -k)[-k:]
            top_idx = cand[np.argsort(col_scores[cand])[::-1]]
        results.append([
            SearchResult(claim=claims[i], score=float(col_scores[i]))
            for i in top_idx
        ])

    return results

