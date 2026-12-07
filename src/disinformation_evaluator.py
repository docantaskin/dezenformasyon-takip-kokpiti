"""Yapay Zeka Destekli Konu Anlama ve Dezenformasyon Hakemi (AI Disinformation Evaluator).

Bu modül:
1. Gelen metnin konusunu ve alanını (Spor, Magazin, Afet, Ekonomi, Siyaset vb.) anlar.
2. Sıradan maç sonuçları, transfer dedikoduları ve magazinel gürültüyü tespit edip eler.
3. Arşivdeki iddia ile gelen metin arasındaki özne (entity) ve temel yargı (predicate)
   uyumunu çapraz denetleyerek (cross-checking) yanlış eşleşmeleri (false-positives) engeller.
4. Analist için şeffaf, açıklanabilir yapay zeka değerlendirme gerekçesi üretir.
"""

from dataclasses import dataclass
import re
from typing import Any


# Spor ve Maç Sonucu Anahtar Kalıpları
SPORTS_PATTERNS = [
    r"\bmaç(?:ı|ta|ın|lar)?\b",
    r"\bskor(?:u)?\b",
    r"\bmağlup\b",
    r"\bgalibiyet\b",
    r"\byenilgi\b",
    r"\bözet(?:i)?\b",
    r"\bşampiyonlar ligi\b",
    r"\bavrupa ligi\b",
    r"\bsüper lig\b",
    r"\bkonferans ligi\b",
    r"\bfikstür\b",
    r"\bpuan durumu\b",
    r"\btransfer(?:i)?\b",
    r"\bderbi\b",
    r"\bgol(?:ü|ler)?\b",
    r"\basist\b",
    r"\bteknik direktör\b",
    r"\bhakem\b",
    r"\bkadro(?:su)?\b",
    r"\bcanlı anlatım\b",
    r"\bilk 11\b",
    r"\bfutbol(?:cu)?\b",
    r"\bbasketbol\b",
    r"\bvoleybol\b",
    r"\bkulüp\b",
]

# Belirli spor kulüpleri / terimleri (Maç veya skor bağlamında kontrol edilir)
SPORTS_TEAMS = [
    "galatasaray", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas",
    "trabzonspor", "real madrid", "barcelona", "sporting", "liverpool",
    "arsenal", "bayern", "juventus", "inter", "milan", "ajax", "benfica"
]

# Magazin ve Popüler Kültür Gürültü Kalıpları
ENTERTAINMENT_PATTERNS = [
    r"\byeni bölüm fragman\b",
    r"\bdizi izle\b",
    r"\bbölüm özeti\b",
    r"\bayrıldı mı\b",
    r"\bevlendi mi\b",
    r"\bsevgilisi kim\b",
    r"\bbikini(?:li)?\b",
    r"\byürek hoplattı\b",
    r"\bboy gösterdi\b",
    r"\btarzı olay oldu\b",
    r"\byeni aşkı\b",
    r"\bşaşırttı\b",
]

# İstisnai dezenformasyon tetikleyicileri (Sporda dahi olsa asılsız kurgu / şike / sahte belge iddiaları)
DISINFO_OVERRIDE_TOKENS = {
    "şike", "sike", "sahte belge", "maç iptal", "kupa geri", "ceza yağdı",
    "tff sahte", "yalanlandı", "iddiası asılsız", "kurgu"
}

# Afet, Kriz ve Güvenlik Odaklı Yüksek Öncelikli Kelimeler
CRISIS_KEYWORDS = {
    "deprem", "baraj", "patlama", "tsunami", "enkaz", "şehit", "sehit",
    "terör", "teror", "tahliye", "zehirlenme", "afet", "salgın", "virüs",
    "nükleer", "kimyasal", "yangın", "facia", "çökme", "göçük"
}

# Ekonomi ve Resmi Mevzuat Kelimeleri
ECONOMY_KEYWORDS = {
    "emekli", "ikramiye", "maaş", "maas", "vergi", "zam", "enflasyon",
    "merkez bankası", "döviz", "dolar", "mevduat", "banka", "limit",
    "seyyanen", "tbmm", "kararname", "resmi gazete"
}

# Savunma ve Dış Politika Kelimeleri
DEFENSE_KEYWORDS = {
    "bayraktar", "tb2", "siha", "iha", "kağan", "kızılelma", "aselsan",
    "savunma", "ambargo", "nato", "harekat", "mühimmat"
}

STOP_WORDS = {
    "ve", "ile", "bir", "bu", "şu", "o", "için", "olan", "olarak", "gibi",
    "en", "çok", "daha", "kadar", "diye", "veya", "ise", "da", "de", "ki",
    "etti", "edildi", "iddiası", "iddia", "hakkında", "ilgili", "tarafından",
    "son", "yeni", "önce", "sonra", "tüm", "her", "kendi"
}


@dataclass
class AIClaimEvaluation:
    is_valid_candidate: bool
    filtered_reason: str | None
    topic_category: str
    topic_label: str
    ai_reasoning: str
    calibrated_score: float
    entity_overlap: list[str]


def extract_keywords(text: str) -> set[str]:
    """Stop-word'lerden arındırılmış anlamlı kök kelimeleri ayıklar."""
    words = re.findall(r"\b[a-zA-ZçÇğĞıİöÖşŞüÜ]{3,}\b", text.lower())
    return {w for w in words if w not in STOP_WORDS}


def is_sports_or_entertainment_noise(text: str) -> tuple[bool, str]:
    """Metnin sıradan bir maç skoru, transfer veya magazin haberi olup olmadığını belirler.
    
    Eğer metin sıradan bir maç sonucu veya magazin haberi ise radardan elenmelidir.
    Ancak açık bir dezenformasyon/şike iddiası taşıyorsa izin verilir.
    """
    lower = text.lower()

    # Eğer açık bir manipülasyon / dezenformasyon anahtarı varsa gürültü sayma
    if any(token in lower for token in DISINFO_OVERRIDE_TOKENS):
        return False, ""

    # Skor paterni (örn: "3-1", "0-0", "2 - 1")
    has_score_pattern = bool(re.search(r"\b\d+\s*-\s*\d+\b", lower))
    has_sports_terms = any(re.search(pat, lower) for pat in SPORTS_PATTERNS)
    has_sports_team = any(team in lower for team in SPORTS_TEAMS)

    # 1. Maç Skoru, Hakem Ataması, Kadro & Maç Özeti Tespiti
    if has_score_pattern and (has_sports_terms or has_sports_team):
        return True, "Rutin spor karşılaşması skoru / maç özeti (Dezenformasyon niteliği taşımıyor)"

    if (has_sports_terms or has_sports_team) and any(w in lower for w in [
        "hakemi belli oldu", "hakem ataması", "maçı yönetecek", "kadrosu belli oldu", 
        "ilk 11", "mağlup", "galip", "yenilgi", "özet", "biletleri satış", "sakatlandı", "antrenman"
    ]):
        if not any(kw in lower for kw in ["şike", "bahis", "rüşvet", "skandal", "sahte", "kurgu", "iddia", "yalan"]):
            return True, "Rutin spor müsabakası / hakem veya kadro bildirimi"

    # 2. Magazin Tespiti
    if any(re.search(pat, lower) for pat in ENTERTAINMENT_PATTERNS):
        return True, "Magazin / Dizi / Popüler kültür içeriği"

    return False, ""


def classify_topic(text: str) -> tuple[str, str]:
    """Metnin konusunu ve kategori etiketini belirler."""
    lower = text.lower()

    if any(kw in lower for kw in CRISIS_KEYWORDS):
        return "AFET_KRIZ", "🚨 Afet, Kaza & Kamu Güvenliği"
    if any(kw in lower for kw in ECONOMY_KEYWORDS):
        return "EKONOMI_MEVZUAT", "💰 Ekonomi, Emeklilik & Mevzuat"
    if any(kw in lower for kw in DEFENSE_KEYWORDS):
        return "SAVUNMA_GUVENLIK", "🛡️ Savunma Sanayii & Güvenlik"
    if any(team in lower for team in SPORTS_TEAMS) or any(re.search(pat, lower) for pat in SPORTS_PATTERNS):
        return "SPOR", "⚽ Spor & Müsabaka"
    
    return "KAMU_DUZENI", "🏛️ Kamu Düzeni & Genel İddia"


def find_semantic_overlap(tokens1: set[str], tokens2: set[str]) -> set[str]:
    """Türkçe ek yapısına duyarlı semantik kök ve kelime örtüşmesini bulur."""
    overlap = set()
    for t1 in tokens1:
        for t2 in tokens2:
            if t1 == t2:
                overlap.add(t1)
            elif len(t1) >= 5 and len(t2) >= 5:
                # Türkçe sondan eklemeli dil yapısı: Biri diğerinin köküyse eşleşir (örn: deprem - depreminde, baraj - barajının)
                if t1.startswith(t2) or t2.startswith(t1):
                    overlap.add(min(t1, t2, key=len))
    return overlap


def evaluate_claim_match(
    post_text: str,
    archived_title: str,
    archived_claim: str,
    raw_similarity: float,
    use_llm: bool = False,
) -> AIClaimEvaluation:
    """Yapay Zeka Hakemi: Gelen sosyal medya paylaşımı ile arşivdeki iddia arasındaki uyumu tartar.
    
    Dense embedding'lerin (bi-encoder) sebep olduğu yanlış pozitifleri (örn: Sporting 3-1 GS vs 2022 FB iddiası
    veya Ahmet Baran Yazgan vs İsmail Kahraman) eler.
    """
    post_clean = post_text.strip()
    full_archived = f"{archived_title or ''} {archived_claim or ''}".strip()

    # 1. Aşama: Gürültü ve Spor Skoru Filtresi
    is_noise, noise_reason = is_sports_or_entertainment_noise(post_clean)
    topic_code, topic_label = classify_topic(post_clean)

    if is_noise:
        return AIClaimEvaluation(
            is_valid_candidate=False,
            filtered_reason=noise_reason,
            topic_category=topic_code,
            topic_label=topic_label,
            ai_reasoning="Yapay zeka gürültü filtresi: İçerik rutin bir spor/magazin gelişmesidir, dezenformasyon iddiası barındırmamaktadır.",
            calibrated_score=0.0,
            entity_overlap=[],
        )

    # 2. Aşama: Varlık (Entity) ve Kök Düzeyinde Anahtar Kelime Kesişimi
    post_tokens = extract_keywords(post_clean)
    archived_tokens = extract_keywords(full_archived)

    overlap = find_semantic_overlap(post_tokens, archived_tokens)
    overlap_ratio = len(overlap) / max(len(post_tokens), 1)

    has_crisis = any(kw in post_clean.lower() for kw in CRISIS_KEYWORDS)
    has_economy = any(kw in post_clean.lower() for kw in ECONOMY_KEYWORDS)

    # 3. Aşama: Özne ve Yargı Çapraz Denetimi (Cross-Check Arbiter)
    # Eğer ortak hiçbir anlamlı kelime yoksa kesinlikle alakasız bir genel eşleşmedir.
    if len(overlap) == 0:
        if not has_crisis and not has_economy:
            return AIClaimEvaluation(
                is_valid_candidate=False,
                filtered_reason="Özneler ve temel iddia aktörleri tamamen farklı (Ortak anahtar kelime yok)",
                topic_category=topic_code,
                topic_label=topic_label,
                ai_reasoning="Yapay zeka anlamsal hakemi: Arşivdeki vaka ile gelen haberin özneleri ve olay örgüleri birbiriyle uyuşmamaktadır.",
                calibrated_score=raw_similarity * 0.35,
                entity_overlap=[],
            )
        else:
            calibrated_score = raw_similarity * 0.75
    elif len(overlap) == 1 and not has_crisis and not has_economy:
        # Tek bir genel kelime veya kişi adı (örn: sadece 'Ahmet') ortaksa ve kriz yoksa
        # iki alakasız haberin rastlantısal isim benzerliğidir; skoru düşür.
        calibrated_score = raw_similarity * 0.60
    elif overlap_ratio < 0.12 and not has_crisis:
        calibrated_score = raw_similarity * 0.70
    else:
        # Güçlü bağlamsal ve anlamsal örtüşme
        calibrated_score = raw_similarity

    # 4. Aşama: Eşik Kontrolü
    # Kalibre edilmiş skor 0.62'nin altındaysa dezenformasyon alarmı üretme
    if calibrated_score < 0.62:
        return AIClaimEvaluation(
            is_valid_candidate=False,
            filtered_reason="Anlamsal uyum eşiğin altında (< %62)",
            topic_category=topic_code,
            topic_label=topic_label,
            ai_reasoning=f"Yapay zeka değerlendirmesi: Benzerlik skoru (%{int(calibrated_score*100)}) güvenilir bir döngüsel yalan tespiti için yetersizdir.",
            calibrated_score=round(calibrated_score, 3),
            entity_overlap=list(overlap),
        )

    # 5. Aşama: İsteğe Bağlı LM Studio / Yerel LLM Mantık Hakemi
    if use_llm:
        try:
            from src.llm_arbiter import ask_llm_disinformation_arbiter
            llm_res = ask_llm_disinformation_arbiter(post_clean, archived_title, archived_claim)
            if llm_res.is_available:
                if not llm_res.is_same_hoax:
                    return AIClaimEvaluation(
                        is_valid_candidate=False,
                        filtered_reason=f"LM Studio ({llm_res.model_name}) kararı: Metinler bağımsız olaylardır.",
                        topic_category=topic_code,
                        topic_label=topic_label,
                        ai_reasoning=f"🧠 LM Studio ({llm_res.model_name}): {llm_res.reasoning}",
                        calibrated_score=0.0,
                        entity_overlap=list(overlap),
                    )
                else:
                    calibrated_score = max(calibrated_score, 0.88)
                    return AIClaimEvaluation(
                        is_valid_candidate=True,
                        filtered_reason=None,
                        topic_category=topic_code,
                        topic_label=topic_label,
                        ai_reasoning=f"🧠 LM Studio ({llm_res.model_name}): {llm_res.reasoning}",
                        calibrated_score=round(calibrated_score, 3),
                        entity_overlap=list(overlap),
                    )
        except Exception:
            pass

    # 6. Aşama: Açıklanabilir Yapay Zeka Teşhis Metni Üretimi
    overlap_sample = ", ".join(list(overlap)[:3])
    if calibrated_score >= 0.80:
        reasoning = (
            f"🧠 AI Anlamsal Hakem: Yüksek riskli döngüsel dezenformasyon tespiti. "
            f"'{overlap_sample}' odaklı kurgu, geçmişte yalanlanan resmi kayıtla anlamsal olarak örtüşüyor."
        )
    elif has_crisis or has_economy:
        reasoning = (
            f"🧠 AI Hassas Kategori: {topic_label} alanında şüpheli hareketlilik. "
            f"Ortak iddia omurgası: '{overlap_sample}' kavramları etrafında manipülasyon şablonu."
        )
    else:
        reasoning = (
            f"🧠 AI Anlamsal Analiz: Arşivdeki dezenformasyon kurgusuyla %{int(calibrated_score*100)} anlamsal "
            f"ve argüman uyumluluğu saptandı."
        )

    return AIClaimEvaluation(
        is_valid_candidate=True,
        filtered_reason=None,
        topic_category=topic_code,
        topic_label=topic_label,
        ai_reasoning=reasoning,
        calibrated_score=round(calibrated_score, 3),
        entity_overlap=list(overlap),
    )
