"""Düzeltme Takibi'nin ilk web API'si."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from src.claim_repository import get_claim_by_id
from src.mutation_analyzer import analyze_claim_mutation
from src.research_repository import create_research_case, initialize_research_cases, list_research_cases
from src.search_service import RELATED_SCORE_THRESHOLD, get_cached_claims_and_embeddings, get_model, reload_cache, search


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "static"

app = FastAPI(title="Dezenformasyon Takip ve Mutasyon Analizi", version="0.2.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
initialize_research_cases()




import threading
import time

@app.on_event("startup")
def prewarm_and_start_scheduler():
    """Uygulama açılırken modeli ve vektörleri belleğe alır, arka plan otomatik Twitter dinleyicisini başlatır."""
    get_model()
    get_cached_claims_and_embeddings()

    # Arka planda 10 dakikada bir otomatik Twitter Trend tarayıcısı (Otomatize Canlı Dinleme)
    def auto_scan_worker():
        time.sleep(15)  # Sunucu tam ayağa kalktıktan sonra ilk taramayı yap
        while True:
            try:
                from src.social_listening_service import social_listening_service
                social_listening_service.scan_live_sources()
            except Exception as e:
                print(f"Otomatik arka plan tarama hatası: {e}")
            time.sleep(600)  # Her 10 dakikada bir tekrarla

    thread = threading.Thread(target=auto_scan_worker, daemon=True)
    thread.start()

    # Arka planda 30 dakikada bir otomatik teyit kaynakları eşitleme (Canlı Veri Hattı)
    def auto_sync_worker():
        time.sleep(30)
        while True:
            try:
                from src.live_sync_service import live_sync_service
                res = live_sync_service.sync_latest_claims()
                if res.get("new_added_count", 0) > 0:
                    print(f"[LiveSync] Otomatik eşitlemede {res['new_added_count']} yeni doğrulama hafızaya eklendi.")
            except Exception as e:
                print(f"Otomatik teyit eşitleme hatası: {e}")
            time.sleep(1800)  # 30 dakikada bir kontrol et

    sync_thread = threading.Thread(target=auto_sync_worker, daemon=True)
    sync_thread.start()




class SearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2_000)
    limit: int = Field(default=5, ge=1, le=10)
    source_filter: str | None = None


class MutationAnalysisRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2_000)
    claim_id: str = Field(min_length=1, max_length=50)
    score: float = Field(default=0.5, ge=0.0, le=1.0)


class BulletinGenerateRequest(BaseModel):
    claim_id: str
    query: str
    analyst_name: str = "Analist"
    relationship_type: str = "recycled_identical"
    analyst_note: str = ""
    evidence_urls: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    url: str = Field(min_length=8, max_length=2_000)
    note: str = Field(min_length=3, max_length=1_000)


class LLMEvaluateRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2_000)
    claim_id: str = Field(min_length=1, max_length=50)


class ResearchCaseRequest(BaseModel):
    claim_id: str = Field(min_length=1, max_length=50)
    query: str = Field(min_length=3, max_length=2_000)
    student_name: str = Field(min_length=2, max_length=120)
    relationship_type: str = Field(min_length=2, max_length=50)
    research_note: str = Field(default="", max_length=5_000)
    evidence: list[Evidence] = Field(default_factory=list, max_length=10)
    status: Literal["draft", "submitted"]

    @model_validator(mode="after")
    def validate_submission(self) -> "ResearchCaseRequest":
        if self.status == "submitted" and not self.research_note.strip():
            raise ValueError("Teslim edilen çalışma için araştırma notu zorunludur.")
        if self.status == "submitted" and not self.evidence:
            raise ValueError("Teslim edilen çalışma için en az bir kaynak zorunludur.")
        return self


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/llm/status")
def get_llm_status() -> dict[str, object]:
    """Aktif LLM sunucusunun (OpenAI / Google Gemini / LM Studio / özel sunucu) durumunu ve yüklü modeli döndürür."""
    from src.llm_arbiter import check_lm_studio_status, get_llm_config
    cfg = get_llm_config()
    is_online, model_name = check_lm_studio_status()
    base_url = cfg.get("base_url", "")
    if "openai.com" in base_url:
        provider = "OpenAI"
    elif "googleapis.com" in base_url or "google" in base_url:
        provider = "Google Gemini"
    elif "127.0.0.1" in base_url or "localhost" in base_url:
        provider = "LM Studio"
    else:
        provider = "Harici LLM"
    return {
        "status": "online" if is_online else "offline",
        "provider": provider,
        "model": model_name or cfg.get("model_name") or "Bağlantı Bekleniyor",
        "endpoint": base_url,
    }


@app.post("/api/llm/evaluate-match")
def api_llm_evaluate_match(req: LLMEvaluateRequest) -> dict[str, object]:
    """Gelen iddia ile arşiv kaydını Gemma 12B mantık hakemine değerlendirtir."""
    claim = get_claim_by_id(req.claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Arşiv kaydı bulunamadı.")

    from src.llm_arbiter import ask_llm_disinformation_arbiter
    result = ask_llm_disinformation_arbiter(
        incoming_text=req.query,
        archived_title=claim.title or "",
        archived_claim=claim.claim,
    )

    if result.is_available:
        return {
            "is_available": True,
            "is_same_hoax": result.is_same_hoax,
            "confidence": result.confidence,
            "reasoning": result.reasoning,
            "model_name": result.model_name or "Google Gemma 12B",
            "source_type": "llm",
        }

    # LM Studio kapalıysa morfolojik kural hakemiyle akıllı değerlendirme dön
    from src.disinformation_evaluator import evaluate_claim_match
    eval_res = evaluate_claim_match(
        post_text=req.query,
        archived_title=claim.title or "",
        archived_claim=claim.claim,
        raw_similarity=0.80,
        use_llm=False,
    )
    is_valid = eval_res.is_valid_candidate and eval_res.calibrated_score >= 0.62
    return {
        "is_available": False,
        "is_same_hoax": is_valid,
        "confidence": int(eval_res.calibrated_score * 100) if is_valid else max(int(eval_res.calibrated_score * 100), 25),
        "reasoning": eval_res.ai_reasoning or (
            "Özneler ve temel kurgu örtüşüyor." if is_valid else "Özneler ve olay örgüleri bağımsızdır."
        ),
        "model_name": "Yerel Kural Hakemi",
        "source_type": "rules",
    }



@app.get("/api/stats")
def database_stats(refresh: bool = False) -> dict[str, object]:
    """Hafızadaki toplam kayıt ve kaynak dağılımını dinamik olarak döndürür."""
    if refresh:
        reload_cache()
    claims, _ = get_cached_claims_and_embeddings()
    from collections import Counter
    source_counts = Counter(c.source for c in claims if c.source)
    return {
        "total_claims": len(claims),
        "sources": dict(source_counts.most_common()),
    }


@app.post("/api/reload-cache")
def api_reload_cache() -> dict[str, object]:
    """Veritabanı güncellendiğinde hafızayı yeniden yükler."""
    reload_cache()
    claims, _ = get_cached_claims_and_embeddings()
    return {"status": "reloaded", "total_claims": len(claims)}


@app.post("/api/sync/trigger")
def trigger_live_sync() -> dict[str, object]:
    """Canlı teyit kaynaklarından (Malumatfuruş, Teyit.org, Doğruluk Payı vb.) en güncel verileri çeker."""
    from src.live_sync_service import live_sync_service
    return live_sync_service.sync_latest_claims()


@app.get("/api/sync/status")
def get_live_sync_status() -> dict[str, object]:
    """Canlı eşitleme durumunu ve son işlem verilerini döndürür."""
    from src.live_sync_service import live_sync_service
    claims, _ = get_cached_claims_and_embeddings()
    return {
        "status": "syncing" if live_sync_service.is_syncing else "idle",
        "last_sync_time": live_sync_service.last_sync_time,
        "last_added_count": live_sync_service.last_added_count,
        "total_claims": len(claims),
    }



@app.post("/api/search")
def semantic_search(request: SearchRequest) -> dict[str, object]:
    try:
        results = search(request.query, request.limit)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return {
        "query": request.query.strip(),
        "related_score_threshold": RELATED_SCORE_THRESHOLD,
        "strong_match_count": sum(
            result.score >= RELATED_SCORE_THRESHOLD for result in results
        ),
        "results": [
            {
                "id": result.claim.id,
                "title": result.claim.title,
                "claim": result.claim.claim,
                "result": result.claim.result,
                "source": result.claim.source,
                "date": result.claim.date,
                "url": result.claim.url,
                "tags": result.claim.tags,
                "score": round(result.score, 4),
                "is_strong_match": result.score >= RELATED_SCORE_THRESHOLD,
            }
            for result in results
        ],
    }


@app.post("/api/research-cases", status_code=201)
def save_research_case(request: ResearchCaseRequest) -> dict[str, object]:
    return create_research_case(
        claim_id=request.claim_id,
        query=request.query.strip(),
        student_name=request.student_name.strip(),
        relationship_type=request.relationship_type,
        research_note=request.research_note.strip(),
        evidence=[item.model_dump() for item in request.evidence],
        status=request.status,
    )


@app.get("/api/research-cases")
def recent_research_cases(limit: int = Query(default=10, ge=1, le=30)) -> list[dict[str, object]]:
    return list_research_cases(limit=limit)


@app.post("/api/analyze-mutation")
def analyze_mutation(request: MutationAnalysisRequest) -> dict[str, object]:
    claim = get_claim_by_id(request.claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Karşılaştırılacak arşiv kaydı bulunamadı.")

    report = analyze_claim_mutation(
        new_claim=request.query,
        past_claim=claim.claim,
        similarity_score=request.score,
        past_record={
            "id": claim.id,
            "title": claim.title,
            "source": claim.source,
            "date": claim.date,
            "result": claim.result,
            "url": claim.url,
        },
    )

    return {
        "claim_id": claim.id,
        "past_claim": {
            "id": claim.id,
            "title": claim.title,
            "claim": claim.claim,
            "result": claim.result,
            "source": claim.source,
            "date": claim.date,
            "url": claim.url,
        },
        "new_query": request.query.strip(),
        "similarity_score": report.similarity_score,
        "mutation_type": report.mutation_type,
        "mutation_type_label": report.mutation_type_label,
        "mutation_severity": report.mutation_severity,
        "common_narrative": report.common_narrative,
        "differences": report.differences,
        "detected_tactics": report.detected_tactics,
        "parameter_changes": report.parameter_changes,
        "bulletin_summary": report.bulletin_summary,
        "official_action_recommendation": report.official_action_recommendation,
    }


@app.post("/api/generate-bulletin")
def generate_bulletin(request: BulletinGenerateRequest) -> dict[str, object]:
    claim = get_claim_by_id(request.claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Arşiv kaydı bulunamadı.")

    report = analyze_claim_mutation(
        new_claim=request.query,
        past_claim=claim.claim,
        similarity_score=0.85,
        past_record={"source": claim.source, "date": claim.date},
    )

    bulletin_text = f"""DEZENFORMASYON TEKZİP TASLAĞI
(Taslaktır; yayımlanmadan önce insan editör incelemesinden geçmelidir.)

İDDİA:
"{request.query.strip()}"

DOĞRULAMA BİLGİSİ:
Geçmiş arşiv kayıtları ({claim.source or 'Arşiv Kaynakları'}, {claim.date or 'Arşiv'}) incelendiğinde iddianın asılsız olduğu ve daha önce doğrulama kuruluşlarınca yalanlandığı tespit edilmiştir.

DÖNGÜSEL DEZENFORMASYON VE MUTASYON ANALİZİ:
• Tespit Edilen Dezenformasyon Türü: {report.mutation_type_label}
• Mutasyon Derecesi: {report.mutation_severity}
• Ortak Kurgu / Algı Hedefi: {report.common_narrative}
• Değişen Unsurlar:
  - {chr(10).join("  - " + diff for diff in report.differences)}
• Uygulanan Manipülasyon Taktiği: {', '.join(report.detected_tactics)}

ANALİST DEĞERLENDİRMESİ ({request.analyst_name}):
{request.analyst_note.strip() or 'Kamuoyunda panik ve dezenformasyon üretmeyi amaçlayan döngüsel bir girişimdir.'}

KURUMSAL HAREKET VE İLETİŞİM TAVSİYESİ:
{report.official_action_recommendation}
"""

    return {
        "status": "success",
        "bulletin_markdown": bulletin_text.strip(),
        "claim_title": claim.title or claim.claim,
        "mutation_type": report.mutation_type,
    }


# ==============================================================================
# CANLI SOSYAL MEDYA ERKEN UYARI SİNYALİ (SOCIAL LISTENING RADAR) ENDPOINTS
# ==============================================================================

from src.social_listening_service import social_listening_service


@app.get("/api/early-warning/alerts")
def get_early_warning_alerts() -> dict[str, object]:
    """Aktif radar erken uyarı sinyallerini listeler."""
    alerts = social_listening_service.get_active_alerts()
    return {
        "status": "success",
        "total_alerts": len(alerts),
        "alerts": alerts,
    }


@app.get("/api/early-warning/trends")
def get_live_twitter_trends(force_refresh: bool = False) -> dict[str, object]:
    """Türkiye'nin anlık canlı Twitter Trend Topic'lerini ve 2'li (Riskli/Temiz) analizini döner."""
    return social_listening_service.get_live_trend_overview(force_refresh=force_refresh)


@app.post("/api/early-warning/scan")
def trigger_social_media_scan() -> dict[str, object]:
    """𝕏 (Twitter) canlı gündemini ve sosyal medya akışlarını tarar."""
    new_alerts = social_listening_service.scan_live_sources()
    all_alerts = social_listening_service.get_active_alerts()
    return {
        "status": "success",
        "new_detected_count": len(new_alerts),
        "total_active_alerts": len(all_alerts),
        "alerts": all_alerts,
    }


@app.post("/api/early-warning/simulate-spike")
def simulate_viral_spike(scenario_index: int = Query(default=0, ge=0, le=4)) -> dict[str, object]:
    """Sunum ve canlı demo için hortlatılmış viral dezenformasyon alarmı simüle eder."""
    alert = social_listening_service.trigger_simulation(scenario_index=scenario_index)
    all_alerts = social_listening_service.get_active_alerts()
    return {
        "status": "success",
        "simulated_alert": alert.to_dict(),
        "total_active_alerts": len(all_alerts),
        "alerts": all_alerts,
    }


@app.post("/api/early-warning/clear")
def clear_early_warning_alerts() -> dict[str, object]:
    """Tüm aktif radar erken uyarı alarmlarını temizler."""
    social_listening_service.clear_alerts()
    return {
        "status": "success",
        "total_active_alerts": 0,
        "alerts": [],
    }



