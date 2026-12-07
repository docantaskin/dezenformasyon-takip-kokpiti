#!/bin/bash
# Dezenformasyon Takip Kokpiti Başlatıcı

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

echo "================================================================="
echo "  DEZENFORMASYON TAKİP KOKPİTİ"
echo "  Döngüsel Dezenformasyon ve Mutasyon Takip Kokpiti Başlatılıyor..."
echo "================================================================="
echo ""
echo "  Tarayıcı açılıyor: http://127.0.0.1:8000"
echo "  Kapatmak için bu pencerede CTRL + C tuşlarına basabilirsiniz."
echo "================================================================="
echo ""

# Yapay zekâ hakemi kontrolü
echo "  [Kontrol] Yapay Zekâ Hakemi sunucusu kontrol ediliyor..."
if [ -f "$DIR/.env" ] && grep -qE "^LLM_BASE_URL=" "$DIR/.env"; then
    echo "  [OK] Harici LLM (.env içindeki LLM_BASE_URL) tanımlı - Yapay Zekâ Hakemi hazır."
elif curl -s http://127.0.0.1:1234/v1/models >/dev/null 2>&1; then
    echo "  [OK] LM Studio (Yerel) AKTİF - Yapay Zekâ Hakemi hazır."
else
    echo "  [BİLGİ] Harici LLM bağlı değil. Sistem yerel hızlı kural hakemiyle çalışacaktır."
fi
echo "================================================================="
echo ""

# Eğer 8000 portunu tutan eski bir sunucu süreci varsa temizle
if lsof -ti:8000 >/dev/null 2>&1; then
    echo "  [Bilgi] 8000 portundaki eski oturum temizleniyor..."
    lsof -ti:8000 | xargs kill -9 >/dev/null 2>&1
    sleep 0.5
fi

# Tarayıcıda sayfayı 1.5 saniye sonra otomatik aç
(sleep 1.5 && open "http://127.0.0.1:8000") &

# FastAPI / Uvicorn sunucusunu başlat
"$DIR/.venv/bin/python" -m uvicorn src.app:app --port 8000 --reload --reload-dir "$DIR/src"

