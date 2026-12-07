import sqlite3


connection = sqlite3.connect("data/claims.db")

cursor = connection.cursor()


cursor.execute("""
SELECT id, claim, result
FROM claims
""")


rows = cursor.fetchall()


print(f"Veritabanındaki toplam kayıt: {len(rows)}\n")


for row in rows:
    print(f"{row[0]} - {row[2]}")
    print(f"  {row[1]}")
    print()


connection.close()
