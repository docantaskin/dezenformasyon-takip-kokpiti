from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity


# Embedding modelini yükle
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")


texts = [
    "Emeklilere 10 bin TL ödeme yapılacak.",
    "Emekli vatandaşlara on bin liralık yardım verilecek.",
    "İstanbul'da otobüs ücretlerine zam yapılacak."
]


# Cümleleri embedding'e dönüştür
embeddings = model.encode(texts)


# İlk cümle ile diğer cümleleri karşılaştır
similarities = cosine_similarity(
    [embeddings[0]],
    embeddings[1:]
)[0]


print("Yeni iddia:")
print(texts[0])

print("\nKarşılaştırmalar:\n")

for text, score in zip(texts[1:], similarities):
    print(f"Benzerlik: {score:.3f}")
    print(text)
    print()
