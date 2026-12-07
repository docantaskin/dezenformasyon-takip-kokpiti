"""Döngüsel dezenformasyon ve iddia mutasyonu analiz motoru.

Yeni bir iddia ile arşivdeki geçmiş kayıt arasındaki parametrik,
zamansal ve anlamsal farkları (mutasyonları) tespit eder.
"""

from dataclasses import dataclass
import difflib
import re
from typing import Any


NUMBER_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*(?:bin|milyon|milyar|trilyon|tl|lira|dolar|euro|%))?\b", re.IGNORECASE)
DATE_YEAR_PATTERN = re.compile(r"\b(20\d\d|19\d\d)\b")
MONTHS_PATTERN = re.compile(r"\b(ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\b", re.IGNORECASE)


@dataclass
class MutationReport:
    similarity_score: float
    mutation_type: str
    mutation_type_label: str
    mutation_severity: str
    common_narrative: str
    differences: list[str]
    detected_tactics: list[str]
    parameter_changes: list[dict[str, str]]
    bulletin_summary: str
    official_action_recommendation: str


def extract_numbers_and_amounts(text: str) -> list[str]:
    """Metindeki sayı, para birimi ve oran ifadelerini ayıklar."""
    return [match.group(0).strip() for match in NUMBER_PATTERN.finditer(text)]


def extract_years(text: str) -> list[str]:
    """Metindeki yıl ifadelerini bulur."""
    return [match.group(0).strip() for match in DATE_YEAR_PATTERN.finditer(text)]


def analyze_claim_mutation(new_claim: str, past_claim: str, similarity_score: float, past_record: dict[str, Any] | None = None) -> MutationReport:
    """İki iddia arasındaki mutasyonları ve dezenformasyon tekniğini analiz eder."""
    new_norm = " ".join(new_claim.strip().lower().split())
    past_norm = " ".join(past_claim.strip().lower().split())

    new_numbers = extract_numbers_and_amounts(new_claim)
    past_numbers = extract_numbers_and_amounts(past_claim)

    new_years = extract_years(new_claim)
    past_years = extract_years(past_claim)

    differences: list[str] = []
    parameter_changes: list[dict[str, str]] = []
    detected_tactics: list[str] = []

    # 1. Rakam / Tutar Mutasyonu Analizi
    if set(new_numbers) != set(past_numbers) and (new_numbers or past_numbers):
        diff_desc = f"Sayısal Değer/Miktar Değişimi: Geçmiş iddiada '{', '.join(past_numbers) or 'Belirtilmemiş'}' iken, yeni iddiada '{', '.join(new_numbers) or 'Belirtilmemiş'}' olarak güncellenmiş."
        differences.append(diff_desc)
        parameter_changes.append({
            "parameter": "Miktar / Rakam",
            "past": ", ".join(past_numbers) or "-",
            "current": ", ".join(new_numbers) or "-",
        })
        detected_tactics.append("Rakam Enflasyonu / Cazibe Artırıcı Parametre Mutasyonu")

    # 2. Tarihsel / Dönemsel Mutasyon
    if set(new_years) != set(past_years) and (new_years or past_years):
        diff_desc = f"Zaman Güncellemesi: Geçmiş kayıt {', '.join(past_years) or 'eski dönem'} odaklıyken, yeni iddia {', '.join(new_years)} yılına uyarlanmış."
        differences.append(diff_desc)
        parameter_changes.append({
            "parameter": "Yıl / Dönem",
            "past": ", ".join(past_years) or "-",
            "current": ", ".join(new_years) or "-",
        })
        detected_tactics.append("Zaman Kaydırma (Eski Vakayı Güncele Mal Etme)")

    # 3. Ortak Kurgu / Anlatı Tespiti
    matcher = difflib.SequenceMatcher(None, past_norm, new_norm)
    matching_blocks = matcher.get_matching_blocks()
    longest_match = max(matching_blocks, key=lambda b: b.size) if matching_blocks else None
    
    if longest_match and longest_match.size > 15:
        common_snippet = past_norm[longest_match.a : longest_match.a + longest_match.size].strip()
        common_narrative = f"Temel kurgu ve dil kalıbı korunmuş ('{common_snippet}...' kurgusu)."
    else:
        common_narrative = "Konu ve algı hedefi aynı temele dayanıyor; anahtar kelimeler ve iddia iskeleti örtüşüyor."

    # 4. Mutasyon Türü ve Seviyesi Belirleme
    if new_norm == past_norm or (similarity_score >= 0.88 and not parameter_changes):
        mutation_type = "recycled_identical"
        mutation_type_label = "Birebir Döngüsel Dezenformasyon (Hortlatılan İddia)"
        mutation_severity = "Düşük Mutasyon (Birebir Kopyalama)"
        detected_tactics.append("Geri Dönüşüm: Arşivlenmiş asılsız içeriğin değiştirilmeden tekrar yayılması")
        bulletin_summary = (
            f"Söz konusu iddia yeni bir gelişme olmayıp, geçmişte incelenmiş ve yalanlanmış bir iddianın "
            f"hiçbir değişiklik yapılmaksızın yeniden dolaşıma sokulmuş halidir."
        )
        rec = "Daha önce yayımlanan resmi yalanlama metni ve bülten kaydı doğrudan referans verilerek hızlı tekzip geçilmelidir."

    elif parameter_changes or (similarity_score >= 0.65):
        mutation_type = "parametric_mutation"
        mutation_type_label = "Parametrik Mutasyon (Kurgu Aynı, Değişkenler Farklı)"
        mutation_severity = "Orta Mutasyon (Isıtılıp Güncellenen İddia)"
        detected_tactics.append("Şekil Değiştirme: Eski kurgunun yeni rakamlar veya aktörlerle canlandırılması")
        bulletin_summary = (
            f"İddianın kurgusu ve şablonu geçmişte yalanlanan iddiayla örtüşmektedir. "
            f"Yalnızca belirli parametreler ({', '.join(p['parameter'] for p in parameter_changes) if parameter_changes else 'ifade tonlamaları'}) "
            f"değiştirilerek güncel bir gelişmeymiş gibi sunulmuştur."
        )
        rec = "Önceki tekzip hatırlatılmalı; aradaki rakam/tarih farkının kurgusal bir manipülasyon olduğu kamuoyuyla paylaşılmalıdır."

    else:
        mutation_type = "context_shift"
        mutation_type_label = "Bağlamsal Evrilme / Benzer Kalıp"
        mutation_severity = "Yüksek Mutasyon (Kalıbın Yeni Olaylara Uyarlanması)"
        detected_tactics.append("Tema Transferi: Geçmiş kriz reflekslerinin yeni olaylara tatbik edilmesi")
        bulletin_summary = (
            f"İddia geçmiş kayıtlarla benzer dezenformasyon mekanizmalarını ve korku/panik öğelerini taşımakta, "
            f"fakat farklı bir olay örgüsü üzerinden servis edilmektedir."
        )
        rec = "İlgili kurumla (Bakanlık/Valilik) derhal teyit edilerek yeni olaya özgü müstakil açıklama yapılmalıdır."

    if not differences:
        differences.append("Metin yapısı ve aktarılan ana argüman neredeyse tamamen aynıdır.")

    past_date = past_record.get("date", "Bilinmiyor") if past_record else "Bilinmiyor"
    past_source = past_record.get("source", "Arşiv") if past_record else "Arşiv"

    official_action_recommendation = (
        f"{rec} (Referans: {past_source} - {past_date})"
    )

    return MutationReport(
        similarity_score=round(similarity_score, 4),
        mutation_type=mutation_type,
        mutation_type_label=mutation_type_label,
        mutation_severity=mutation_severity,
        common_narrative=common_narrative,
        differences=differences,
        detected_tactics=list(dict.fromkeys(detected_tactics)),
        parameter_changes=parameter_changes,
        bulletin_summary=bulletin_summary,
        official_action_recommendation=official_action_recommendation,
    )
