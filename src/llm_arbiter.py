"""Büyük Dil Modeli (LLM) Mantık Hakemi Modülü.

OpenAI uyumlu sunuculardaki modelleri veya
kullanıcının bilgisayarında LM Studio üzerinde çalışan yerel modelleri
(örn. Google Gemma 12B, Llama 3) kullanarak gelen haber ile arşivdeki iddia
arasındaki anlamsal ve mantıksal uyumu derinlemesine analiz eder.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import ssl
import urllib.error
import urllib.request
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_env_file():
    """Varsa kök dizindeki .env dosyasındaki ortam değişkenlerini yükler."""
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if k not in os.environ:
                            os.environ[k] = v
        except Exception:
            pass


_load_env_file()


def get_llm_config() -> dict[str, Any]:
    """Aktif LLM yapılandırmasını döndürür."""
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().strip('"').strip("'").rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "").strip().strip('"').strip("'")
    model_name = os.getenv("LLM_MODEL_NAME", "gpt-4o-mini").strip().strip('"').strip("'")
    timeout = int(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
    return {
        "base_url": base_url,
        "api_key": api_key,
        "model_name": model_name,
        "timeout": timeout,
    }


def _get_ssl_context() -> ssl.SSLContext:
    """Kurum içi self-signed / intranet SSL sertifikalarını destekleyen SSL context üretir."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


@dataclass
class LLMArbiterResult:
    is_available: bool
    is_same_hoax: bool
    confidence: int
    reasoning: str
    model_name: str | None = None


def check_lm_studio_status() -> tuple[bool, str | None]:
    """LLM sunucusunun açık olup olmadığını ve model adını sorgular."""
    cfg = get_llm_config()
    base_url = cfg["base_url"]
    api_key = cfg["api_key"]
    configured_model = cfg["model_name"]

    # Bulut API'si (OpenAI veya Google Gemini) kullanılıyorsa ve anahtar girilmemişse doğrudan çevrimdışı dön
    is_cloud_api = any(d in base_url for d in ["openai.com", "googleapis.com", "google"])
    if is_cloud_api and not api_key:
        return False, None

    headers = {"User-Agent": "DezenformasyonKokpit/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    url = f"{base_url}/models"
    req = urllib.request.Request(url, headers=headers)
    ctx = _get_ssl_context() if base_url.startswith("https://") else None

    try:
        with urllib.request.urlopen(req, timeout=5.0, context=ctx) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                models = data.get("data", [])
                if configured_model:
                    return True, configured_model
                if models:
                    for m in models:
                        model_id = m.get("id", "")
                        if "embed" not in model_id.lower():
                            return True, model_id
                    return True, models[0].get("id")
                return True, configured_model or "gpt-4o-mini"
    except Exception:
        # Sunucu kapalıysa veya ulaşılamıyorsa
        return False, None
    return False, None


def ask_llm_disinformation_arbiter(
    incoming_text: str,
    archived_title: str,
    archived_claim: str,
) -> LLMArbiterResult:
    """Gelen iddia ile arşivdeki kaydı LLM modeline gönderir ve mantıksal karar alır."""
    cfg = get_llm_config()
    base_url = cfg["base_url"]
    api_key = cfg["api_key"]
    timeout = cfg["timeout"]

    is_online, detected_model = check_lm_studio_status()
    if not is_online:
        return LLMArbiterResult(
            is_available=False,
            is_same_hoax=False,
            confidence=0,
            reasoning="Merkezi/Yerel LLM sunucusu aktif değil, kural tabanlı hibrit motor devrede.",
            model_name=None,
        )

    active_model = cfg["model_name"] or detected_model or "gpt-4o-mini"
    full_archived = f"{archived_title or ''} - {archived_claim or ''}".strip()

    system_prompt = (
        "Sen kıdemli bir dezenformasyon ve mantık hakemisin. Sana sunulan iki metnin aynı asılsız "
        "iddia, kurgu veya hortlatılan dezenformasyon olup olmadığını doğrudan değerlendir. "
        "Düşünce adımı üretme. YALNIZCA şu formatta geçerli tek satır JSON çıktısı ver:\n"
        '{"is_same_hoax": true/false, "confidence": 0-100, "reasoning": "Türkçe 1-2 cümlelik net gerekçe"}'
    )

    user_prompt = (
        f"Gelen Yeni İçerik / İddia:\n\"{incoming_text}\"\n\n"
        f"Arşivdeki Çürütülmüş Kayıt:\n\"{full_archived}\"\n\n"
        "Soru: Gelen yeni içerik, geçmişte yalanlanan bu iddia kurgusunun yeniden ısıtılmış hali midir? "
        "Özneler ve temel iddia aynı mıdır, yoksa tamamen alakasız/farklı bağımsız olaylar mıdır?"
    )

    payload: dict[str, Any] = {
        "model": active_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.0,
        "max_tokens": 500,
        "response_format": {"type": "json_object"},
    }

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "DezenformasyonKokpit/1.0",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req_data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=req_data,
        headers=headers,
    )
    ctx = _get_ssl_context() if base_url.startswith("https://") else None

    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as response:
            raw_response = response.read().decode("utf-8")
            res_json = json.loads(raw_response)
            choices = res_json.get("choices", [])
            if not choices:
                return LLMArbiterResult(
                    is_available=True,
                    is_same_hoax=False,
                    confidence=0,
                    reasoning="Modelden yanıt alınamadı.",
                    model_name=active_model,
                )

            msg = choices[0].get("message", {})
            content = msg.get("content", "").strip()
            reasoning_field = msg.get("reasoning_content", "").strip()

            def extract_json_block(text: str) -> dict | None:
                if not text:
                    return None
                # Eğer </think> varsa düşünce sürecinden sonraki asıl yanıtı al
                if "</think>" in text:
                    target_text = text.split("</think>")[-1].strip()
                else:
                    target_text = text

                # Markdown json bloğu ara
                m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", target_text, re.DOTALL)
                if m:
                    try:
                        return json.loads(m.group(1).strip())
                    except Exception:
                        pass
                # En son süslü parantezi ara
                matches = list(re.finditer(r"(\{.*?\})", target_text, re.DOTALL))
                if matches:
                    for match in reversed(matches):
                        try:
                            return json.loads(match.group(1).strip())
                        except Exception:
                            pass
                return None

            parsed = extract_json_block(content) or extract_json_block(reasoning_field)

            if not parsed:
                # Düşünce sürecini temizle
                clean_text = re.sub(r"(?i)thinking process:.*?\n\n", "", content, flags=re.DOTALL).strip()
                clean_text = re.sub(r"<think>.*?</think>", "", clean_text, flags=re.DOTALL).strip()
                
                text_to_check = (clean_text + " " + reasoning_field).lower()
                is_same = any(w in text_to_check for w in ["aynı dezenformasyon", "döngüsel", "aynı iddia", "true", "hortlatıl"])
                return LLMArbiterResult(
                    is_available=True,
                    is_same_hoax=is_same,
                    confidence=85 if is_same else 40,
                    reasoning=clean_text[:300] if clean_text else "Anlamsal değerlendirme tamamlandı.",
                    model_name=active_model,
                )

            is_same = bool(parsed.get("is_same_hoax", False))
            conf = int(parsed.get("confidence", 85 if is_same else 40))
            reasoning = parsed.get("reasoning", "").strip()

            return LLMArbiterResult(
                is_available=True,
                is_same_hoax=is_same,
                confidence=conf,
                reasoning=reasoning or ("Aynı dezenformasyon kurgusu doğrulandı." if is_same else "İki metin bağımsızdır."),
                model_name=active_model,
            )
    except Exception as err:
        return LLMArbiterResult(
            is_available=True,
            is_same_hoax=False,
            confidence=0,
            reasoning=f"LLM yanıtı çözümlenirken hata oluştu: {err}",
            model_name=active_model,
        )

