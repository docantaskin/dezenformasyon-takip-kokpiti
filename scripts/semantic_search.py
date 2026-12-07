"""Komut satırından semantic search çalıştırmak için ince arayüz."""

from src.search_service import search


def main() -> None:
    query = input("Yeni iddiayı girin: ")
    results = search(query)

    print("\nEn benzer iddialar:\n")
    for result in results:
        claim = result.claim
        print(f"{claim.id} - Benzerlik: {result.score:.3f}")
        print(f"  {claim.claim}")
        print(f"  Sonuç: {claim.result}")
        print(f"  Kaynak: {claim.source or 'Belirtilmemiş'}")
        print(f"  Tarih: {claim.date or 'Belirtilmemiş'}")
        if claim.url:
            print(f"  Bağlantı: {claim.url}")
        print()


if __name__ == "__main__":
    main()
