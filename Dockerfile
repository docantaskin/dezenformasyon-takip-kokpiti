FROM python:3.12-slim

# Sistem bağımlılıkları ve çalışma ortamı
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# Temel sistem araçları
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Bağımlılıkları yükle (Docker cache katmanından yararlanmak için önce requirements kopyalanır)
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir uvicorn -r requirements.txt

# Yerel model varsayılan arama yolu (çevrimdışı sunucularda .env ile HF_HUB_OFFLINE=1 verilebilir)
ENV MODEL_PATH=/app/models/paraphrase-multilingual-mpnet-base-v2

# Proje kaynak kodlarını, veritabanını ve yerel yapay zeka modelini kopyala
COPY src /app/src
COPY data /app/data
COPY static /app/static
COPY models /app/models
COPY pyproject.toml /app/pyproject.toml

# Dışa açılan port
EXPOSE 8000

# Sağlık kontrolü (Healthcheck)
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/api/llm/status || exit 1

# FastAPI / Uvicorn sunucusunu başlat
CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
