import json

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# 1. Veri setini oku
with open("data/claims.json", "r", encoding="utf-8") as file:
    claims = json.load(file)


# 2. Arşivdeki iddiaları al
documents = [claim["claim"] for claim in claims]


# 3. TF-IDF modelini oluştur
vectorizer = TfidfVectorizer()

tfidf_matrix = vectorizer.fit_transform(documents)


# 4. Kullanıcıdan yeni iddia al
query = input("Yeni iddiayı girin: ")


# 5. Yeni iddiayı TF-IDF vektörüne dönüştür
query_vector = vectorizer.transform([query])


# 6. Yeni iddia ile bütün eski iddiaların benzerliğini hesapla
similarities = cosine_similarity(query_vector, tfidf_matrix)[0]


# 7. En yüksek benzerlikleri sırala
results = sorted(
    zip(claims, similarities),
    key=lambda x: x[1],
    reverse=True
)


# 8. İlk 5 sonucu göster
print("\nEn benzer iddialar:\n")

for claim, score in results[:5]:
    print(f"{claim['id']} - Benzerlik: {score:.3f}")
    print(f"  {claim['claim']}")
    print(f"  Sonuç: {claim['result']}")
    print()
