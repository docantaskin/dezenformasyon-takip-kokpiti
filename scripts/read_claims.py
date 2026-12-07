import json

with open("data/claims.json", "r", encoding="utf-8") as file:
    claims = json.load(file)

print(f"Toplam iddia sayısı: {len(claims)}")

for claim in claims:
    print(claim["id"], "-", claim["claim"])
