from sentence_transformers import SentenceTransformer

model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")

texts = [
    "Emeklilere 10 bin TL ödeme yapılacak.",
    "Emekli vatandaşlara on bin liralık yardım verilecek.",
    "İstanbul'da otobüs ücretlerine zam yapılacak."
]

embeddings = model.encode(texts)

for text, embedding in zip(texts, embeddings):
    print("\nMetin:")
    print(text)

    print("Vektör boyutu:")
    print(len(embedding))

    print("İlk 10 değer:")
    print(embedding[:10])
