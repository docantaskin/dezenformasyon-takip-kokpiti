"""Haricî doğrulama kayıtlarını güvenli biçimde claims.json dosyasına aktarır.

Varsayılan çalışma modu yalnızca doğrulama yapar. Dosyayı değiştirmek için
bilinçli olarak ``--apply`` seçeneği gerekir.
"""

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLAIMS_PATH = PROJECT_ROOT / "data/claims.json"
REQUIRED_FIELDS = {"source", "title", "claim", "result", "date", "url", "tags"}


def validate_claim(record: dict[str, Any]) -> list[str]:
    """Bir kaynak kaydının MVP şemasına uygunluğunu denetler."""
    errors: list[str] = []
    missing = REQUIRED_FIELDS - record.keys()
    if missing:
        errors.append(f"Eksik alanlar: {', '.join(sorted(missing))}")

    if "result" in record and not isinstance(record["result"], str):
        errors.append("result kaynak kuruluşun metin etiketi olmalı")
    elif "result" in record and not record["result"].strip():
        errors.append("result boş olamaz")
    if "date" in record:
        try:
            date.fromisoformat(record["date"])
        except (TypeError, ValueError):
            errors.append("date ISO biçiminde olmalı (YYYY-MM-DD)")
    if "url" in record and not str(record["url"]).startswith(("https://", "http://")):
        errors.append("url http:// veya https:// ile başlamalı")
    if "tags" in record and (
        not isinstance(record["tags"], list)
        or not all(isinstance(tag, str) for tag in record["tags"])
    ):
        errors.append("tags metinlerden oluşan bir liste olmalı")
    return errors


def import_claims(input_path: Path, apply: bool = False) -> tuple[int, list[str]]:
    """Yeni kayıtları kontrol eder, istenirse JSON arşiviyle birleştirir."""
    imported = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(imported, list):
        raise ValueError("İçe aktarma dosyası bir JSON listesi olmalı.")

    errors = [
        f"Kayıt {index + 1}: {error}"
        for index, record in enumerate(imported)
        if not isinstance(record, dict)
        for error in (["JSON nesnesi olmalı"] if not isinstance(record, dict) else validate_claim(record))
    ]
    if errors:
        return 0, errors

    existing = json.loads(CLAIMS_PATH.read_text(encoding="utf-8"))
    urls = {claim.get("url") for claim in existing if claim.get("url")}
    new_records = [record for record in imported if record["url"] not in urls]

    if apply and new_records:
        next_number = max(
            (int(claim["id"][1:]) for claim in existing if claim["id"].startswith("C") and claim["id"][1:].isdigit()),
            default=0,
        )
        for offset, record in enumerate(new_records, start=1):
            record["id"] = f"C{next_number + offset:03d}"
        CLAIMS_PATH.write_text(
            json.dumps(existing + new_records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return len(new_records), []


def main() -> None:
    parser = argparse.ArgumentParser(description="Doğrulama kaydı içe aktarır.")
    parser.add_argument("input", type=Path, help="Kaynak kayıtları içeren JSON dosyası")
    parser.add_argument("--apply", action="store_true", help="Doğrulanan kayıtları claims.json'a yaz")
    args = parser.parse_args()

    count, errors = import_claims(args.input, apply=args.apply)
    if errors:
        raise SystemExit("\n".join(errors))
    action = "içe aktarıldı" if args.apply else "içe aktarılmaya hazır"
    print(f"{count} kayıt {action}.")
    if not args.apply:
        print("Yazmak için komutu --apply seçeneğiyle yeniden çalıştırın.")


if __name__ == "__main__":
    main()
