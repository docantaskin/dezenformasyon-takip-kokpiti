# Dezenformasyon Takip Kokpiti

Daha önce doğrulanmış yalanlamalar (18 bin+ kayıt) arasında **anlamsal arama** yapan, yeni bir iddianın eski bir iddianın **mutasyonu** (rakamı/kurgusu değiştirilmiş hâli) olup olmadığını analiz eden ve isteğe bağlı olarak bir **LLM hakemi** ile karar veren açık kaynak bir araştırma prototipi.

> **Bağımsız proje.** Hiçbir kamu kurumu veya doğrulama kuruluşuyla resmî bağlantısı yoktur. Çıktılar otomatik üretilen **taslaklardır**; yayımlanmadan önce insan incelemesi gerekir.

## Özellikler

- **Anlamsal arşiv araması:** `paraphrase-multilingual-mpnet-base-v2` (768 boyutlu) ile Türkçe iddialarda benzerlik araması.
- **Mutasyon analizi:** Aynı kurgunun rakam, kişi veya bağlam değiştirilerek yeniden dolaşıma sokulup sokulmadığını tespit eder.
- **LLM mantık hakemi (isteğe bağlı):** OpenAI, Google Gemini, yerel LM Studio veya OpenAI uyumlu kendi sunucunuz. API anahtarı yoksa kural tabanlı yedek çalışır.
- **Erken uyarı radarı:** Gündem başlıklarını arşivle çapraz sorgular; spor/magazin gürültüsünü ayıklar.
- **Tekzip taslağı:** Analiz sonucundan düzenlenebilir bir taslak metin üretir.
- **Vaka arşivi:** Analist notlarını yerel SQLite'ta saklar.

## Hızlı başlangıç

```bash
git clone https://github.com/docantaskin/dezenformasyon-takip-kokpiti.git
cd dezenformasyon-takip-kokpiti

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # LLM kullanmak istemezseniz boş bırakabilirsiniz

python -m uvicorn src.app:app --port 8000 --reload
```

Tarayıcıda `http://127.0.0.1:8000` adresini açın. İlk çalıştırmada embedding modeli Hugging Face'ten indirilir.

**Docker ile:** `docker compose up -d --build`

macOS'ta çift tıkla başlatmak için: `./baslat.command`

## Yapılandırma (`.env`)

`.env.example` dosyasında dört seçenek vardır: OpenAI, Google Gemini, kendi OpenAI uyumlu sunucunuz ve yerel LM Studio. Anahtarlarınızı **asla** repoya eklemeyin; `.env` dosyası `.gitignore` içindedir.

## Dizin yapısı

```text
├── src/
│   ├── app.py                       # FastAPI REST API
│   ├── claim_repository.py          # SQLite erişim katmanı
│   ├── search_service.py            # Vektör arama
│   ├── mutation_analyzer.py         # Mutasyon analiz motoru
│   ├── disinformation_evaluator.py  # Skorlama ve gürültü filtresi
│   ├── llm_arbiter.py               # LLM hakem entegrasyonu
│   ├── social_listening_service.py  # Erken uyarı radarı
│   ├── live_sync_service.py         # Herkese açık akışlardan arşiv güncelleme
│   └── research_repository.py       # Vaka kayıtları
├── static/                          # Web arayüzü
├── scripts/                         # Veri tabanı inceleme ve embedding araçları
├── tests/                           # Birim testleri (pytest)
└── data/                            # Arşiv veri tabanı (aşağıya bakın)
```

## Testler

```bash
pip install pytest
python -m pytest tests -q
```

## Veri ve Kaynaklar

`data/` klasöründeki arşiv, kamuya açık doğrulama yayınlarından derlenmiş **iddia özetleri ve bağlantılarından** oluşur (Teyit, Malumatfuruş, Doğruluk Payı, AA Teyit Hattı, Doğrula ve İletişim Başkanlığı Dezenformasyonla Mücadele Merkezi bültenleri). Her kayıtta özgün kaynağın adı ve bağlantısı yer alır.

- Bu içeriğin hakları **ilgili kuruluşlara aittir**; MIT lisansı yalnızca kaynak kodu kapsar.
- Veri yalnızca araştırma ve eğitim amacıyla paylaşılmıştır.
- Hak sahibiyseniz ve bir kaydın kaldırılmasını istiyorsanız, lütfen bir **issue** açın; ilgili kayıtlar kaldırılır.

## Gizlilik

Yerel model (LM Studio) ve yerel embedding ile hiçbir veri dış bir servise gönderilmeden çalışabilir. Harici LLM seçerseniz analiz edilen metinler o sağlayıcıya gönderilir.

## Lisans

Kaynak kod: [MIT](LICENSE). Veri: yukarıdaki notlara bakın.
