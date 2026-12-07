"""Canlı Sosyal Medya Erken Uyarı ve Dinleme Servisi (Social Listening Radar).

𝕏 (Twitter) canlı gündem akışları, trendler ve sunum simülatöründen gelen
içerikleri anlamsal vektör araması ile hafızadaki 18.448 doğrulanmış iddia ile
eşleştirir. Eski bir yalanın yeniden dolaşıma sokulduğunu erkenden tespit edip alarm üretir.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from src.disinformation_evaluator import evaluate_claim_match, is_sports_or_entertainment_noise
from src.search_service import search


# Yüksek riskli aciliyet ve hassasiyet anahtar kelimeleri
CRITICAL_KEYWORDS = {
    "deprem", "baraj", "patlama", "tsunami", "enkaz", "şehit", "sehit",
    "terör", "teror", "tahliye", "zehirlenme", "afet", "salgın", "virüs",
    "banka", "kur", "dolar", "iflas", "istifa", "suikast", "nükleer"
}

# Canlı sunumlar ve video tanıtımları için garantili çalışan gerçekçi simülasyon senaryoları
DEMO_VIRAL_SCENARIOS = [
    {
        "source": "X (Twitter)",
        "channel": "Gündem (#DepremBaraj)",
        "text": "SON DAKİKA: Deprem bölgesindeki hidroelektrik barajının gövdesinde derin çatlaklar oluştuğu, suyun şehre doğru kontrolsüz şekilde aktığı bildiriliyor! Çevre köyler acil tahliye edilsin!",
        "simulated_trend": "Trend Topic #1 (68.4K Tweet)",
        "twitter_query": "deprem baraj çatlak",
        "ai_reasoning": "🧠 Yapay Zekâ Hakemi: Her iki metin de afet sonrası baraj hasarı kurgusuyla kamuoyunda tahliye paniği yaratmayı amaçlayan aynı döngüsel dezenformasyon şablonudur.",
    },
    {
        "source": "X (Twitter)",
        "channel": "Gündem (#EmekliyeEkOdeme)",
        "text": "Bayram öncesi müjde: TBMM genel kurulunda alınan kararla tüm emeklilere 25 bin TL tek seferlik seyyanen ikramiye yatırılacağı açıklandı!",
        "simulated_trend": "Trend Topic #2 (42.5K Tweet)",
        "twitter_query": "emekli bayram ikramiye",
        "ai_reasoning": "🧠 Yapay Zekâ Hakemi: İddia, bayram öncesi emeklilere tek seferlik yüksek ek ödeme vaadi üzerinden kurgulanmış, geçmişte çürütülen asılsız müjde şablonunun güncel versiyonudur.",
    },
    {
        "source": "X (Twitter)",
        "channel": "Gündem (#MerkezBankasi)",
        "text": "SON DAKİKA: Sosyal medyada döviz kurlarındaki hareketlilik sonrası Merkez Bankası Başkanı'nın görevinden istifa ettiği öne sürülüyor!",
        "simulated_trend": "Trend Topic #3 (34.2K Tweet)",
        "twitter_query": "merkez bankası başkanı istifa",
        "ai_reasoning": "🧠 Yapay Zekâ Hakemi: Piyasa hassasiyetini istismar ederek ekonomi yönetimi ve Merkez Bankası başkanının istifa ettiği söylentisini yayan koordineli spekülasyon kurgusu saptandı.",
    },
    {
        "source": "X (Twitter)",
        "channel": "Gündem (#CadirElektrik)",
        "text": "Deprem bölgesinde afetzedelerin kaldığı çadırlara haziran ayından itibaren elektrik faturası kesileceği ve sayaç takıldığı iddia ediliyor!",
        "simulated_trend": "Trend Topic #4 (21.8K Tweet)",
        "twitter_query": "deprem çadır fatura elektrik",
        "ai_reasoning": "🧠 Yapay Zekâ Hakemi: Afet bölgesinde çadır ve konteynerlere fatura kesildiği iddiası, geçmişte doğrulama kuruluşlarınca çürütülmüş manipülatif dezenformasyon döngüsüdür.",
    },
    {
        "source": "X (Twitter)",
        "channel": "Gündem (#YatirimFirsati)",
        "text": "Sosyal medyada dolaşan videolarda Selçuk Bayraktar'ın vatandaşlara yüksek kazançlı yatırım fırsatı duyurduğu öne sürülüyor.",
        "simulated_trend": "+320% Paylaşım Hızı",
        "twitter_query": "Selçuk Bayraktar yatırım fırsatı",
        "ai_reasoning": "🧠 Yapay Zekâ Hakemi: Yapay zeka ses ve video klonlama (deepfake) teknikleriyle Selçuk Bayraktar adına sahte yatırım fırsatı duyurulan organize dolandırıcılık vakasıdır.",
    },
]


@dataclass
class EarlyWarningAlert:
    id: str
    timestamp: str
    relative_time: str
    source: str
    channel: str
    post_text: str
    search_topic: str
    twitter_url: str
    matched_claim_id: str
    matched_claim_title: str
    matched_claim_date: str
    matched_institution: str
    matched_truth: str
    similarity_score: float
    threat_level: str  # KRİTİK, YÜKSEK, ORTA
    alert_badge: str
    trend_velocity: str
    diagnostic_summary: str
    recommended_action: str
    ai_category: str
    ai_reasoning: str
    is_simulation: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

class SocialListeningService:
    def __init__(self):
        self._alerts: list[EarlyWarningAlert] = []
        self._trends_cache: dict | None = None
        self._trends_cache_time: float = 0.0
        self._trends_cache_ttl: float = 90.0  # 90 saniye boyunca önbellekten ultra-hızlı sun


    def get_active_alerts(self) -> list[dict]:
        """Mevcut aktif uyarıları döner."""
        return [alert.to_dict() for alert in self._alerts]

    def clear_alerts(self) -> None:
        self._alerts.clear()

    def analyze_incoming_post(
        self,
        post_text: str,
        source: str = "X (Twitter)",
        channel: str = "Gündem",
        trend_velocity: str = "Hızlı Yayılım",
        minutes_ago: int = 2,
        search_query: str | None = None,
        twitter_query: str | None = None,
        is_simulation: bool = False,
        use_llm: bool | None = None,
    ) -> EarlyWarningAlert | None:
        """Sosyal medya paylaşımını arşivle anlamsal olarak kıyaslar ve alarm üretir."""
        clean_text = post_text.strip()
        if len(clean_text) < 4:
            return None

        # ----------------------------------------------------------------------
        # 1. KATMAN: SPOR VE MAGAZİN GÜRÜLTÜ FİLTRESİ
        # ----------------------------------------------------------------------
        is_noise, _ = is_sports_or_entertainment_noise(clean_text)
        if is_noise:
            return None

        # ----------------------------------------------------------------------
        # 2. KATMAN: VEKTÖR HAVUZUNDAN EN İYİ ADAYLARI ÇEK (TOP-3)
        # ----------------------------------------------------------------------
        results = search(clean_text, limit=3)
        if not results:
            return None

        # ----------------------------------------------------------------------
        # 3. KATMAN: YAPAY ZEKA İDDİA ÖZÜ & ANLAMSAL HAKEM DENETİMİ
        # ----------------------------------------------------------------------
        best_candidate = None
        best_eval = None

        if use_llm is None:
            from src.llm_arbiter import check_lm_studio_status
            is_llm_online, _ = check_lm_studio_status()
            should_use_llm = is_llm_online
        else:
            should_use_llm = use_llm

        for cand in results[:2]:
            eval_res = evaluate_claim_match(
                post_text=clean_text,
                archived_title=cand.claim.title or "",
                archived_claim=cand.claim.claim,
                raw_similarity=float(cand.score),
                use_llm=should_use_llm,
            )
            if eval_res.is_valid_candidate and eval_res.calibrated_score >= 0.62:
                if best_eval is None or eval_res.calibrated_score > best_eval.calibrated_score:
                    best_candidate = cand
                    best_eval = eval_res
                # İlk aday zaten güçlü bir eşleşmeyse (>= 0.70), gereksiz yere LLM'i ikinci kez bekletme
                if eval_res.calibrated_score >= 0.70:
                    break

        # Eğer yapay zeka hakeminden geçen geçerli hiçbir aday yoksa alarm üretme
        if not best_candidate or not best_eval:
            return None

        claim = best_candidate.claim
        score = best_eval.calibrated_score
        has_critical_keyword = any(kw in clean_text.lower() for kw in CRITICAL_KEYWORDS)

        # Tehdit seviyesi belirleme
        if (score >= 0.78 and len(best_eval.entity_overlap) >= 1) or (score >= 0.66 and has_critical_keyword):
            threat_level = "KRİTİK"
            alert_badge = "🚨 DÖNGÜSEL YALAN TESPİT EDİLDİ (HORTLATILAN İDDİA)"
            action = "Derhal Tekzip Taslağı Hazırlanmalı"
        elif score >= 0.65:
            threat_level = "YÜKSEK"
            alert_badge = "⚠️ GEÇMİŞTE YALANLANMIŞ BENZER İDDİA"
            action = "İncelemeye Alınmalı ve Kaynak Teyidi İstenmeli"
        else:
            threat_level = "ORTA"
            alert_badge = "ℹ️ ŞÜPHELİ BENZERLİK SİNYALİ"
            action = "İzleme Listesine Alındı"

        # Yıl tespiti ve erken teşhis özeti oluşturma
        claim_year = claim.date[:4] if claim.date and len(claim.date) >= 4 else "geçmiş dönem"
        institution_name = claim.source or "Doğrulama Kuruluşları"

        diagnostic_summary = (
            f"Dikkat: {claim_year} yılında {institution_name} tarafından çürütülen "
            f"'{claim.title or claim.claim[:60]}' konulu dezenformasyon, %{int(score * 100)} anlamsal benzerlikle "
            f"şu an {source} ({channel}) kanallarında yeniden dolaşıma sokuluyor."
        )

        # Yerel Türkiye Saati ve yayılma anı hesabı
        now_local = datetime.now()
        event_time = now_local - timedelta(minutes=minutes_ago)
        timestamp_str = event_time.strftime("%H:%M")
        relative_time_str = f"{minutes_ago} dk önce" if minutes_ago > 0 else "Az önce"

        alert_id = f"alert_{int(datetime.now().timestamp() * 1000)}_{len(self._alerts) + 1}"

        # Canlı Twitter Arama URL'si üret (Doğal ve garantili sonuç için temiz kelimeler)
        if twitter_query:
            query_for_twitter = twitter_query
        elif search_query:
            clean_q = re.sub(r"[#()\"']", "", search_query).strip()
            query_for_twitter = clean_q or " ".join(clean_text.split()[:4])
        else:
            clean_q = re.sub(r"[#()\"']", "", clean_text).strip()
            query_for_twitter = " ".join(clean_q.split()[:4])

        twitter_search_url = f"https://twitter.com/search?q={urllib.parse.quote(query_for_twitter)}&f=live"

        alert = EarlyWarningAlert(
            id=alert_id,
            timestamp=timestamp_str,
            relative_time=relative_time_str,
            source=source,
            channel=channel,
            post_text=clean_text,
            search_topic=clean_text,
            twitter_url=twitter_search_url,
            matched_claim_id=claim.id,
            matched_claim_title=claim.title or claim.claim[:80],
            matched_claim_date=claim.date,
            matched_institution=institution_name,
            matched_truth=claim.result or "",
            similarity_score=round(score, 3),
            threat_level=threat_level,
            alert_badge=alert_badge,
            trend_velocity=trend_velocity,
            diagnostic_summary=diagnostic_summary,
            recommended_action=action,
            ai_category=best_eval.topic_label,
            ai_reasoning=best_eval.ai_reasoning,
            is_simulation=is_simulation,
        )
        return alert

    def trigger_simulation(self, scenario_index: int | None = None) -> EarlyWarningAlert:
        """Sunum veya test için anlık bir viral dezenformasyon patlaması simüle eder (Gecikmesiz / Anında)."""
        if scenario_index is not None and 0 <= scenario_index < len(DEMO_VIRAL_SCENARIOS):
            sc = DEMO_VIRAL_SCENARIOS[scenario_index]
        else:
            # Döngüsel olarak sıradakini seç
            idx = len(self._alerts) % len(DEMO_VIRAL_SCENARIOS)
            sc = DEMO_VIRAL_SCENARIOS[idx]

        # Canlı sunum/video deneyimi için anında (~20ms) üret
        alert = self.analyze_incoming_post(
            post_text=sc["text"],
            source=sc["source"],
            channel=sc["channel"],
            trend_velocity=sc["simulated_trend"],
            minutes_ago=1,
            twitter_query=sc.get("twitter_query"),
            is_simulation=True,
            use_llm=False,
        )
        if alert:
            if sc.get("ai_reasoning"):
                alert.ai_reasoning = sc["ai_reasoning"]
            # En başa ekle (LIFO)
            self._alerts.insert(0, alert)
            # En fazla 20 alarm tut
            if len(self._alerts) > 20:
                self._alerts.pop()
            return alert
        raise RuntimeError("Simülasyon eşleşmesi oluşturulamadı.")

    def fetch_live_twitter_trends(self) -> list[dict]:
        """Canlı Türkiye X ve arama gündemini çeker.
        Önce Trends24'ü dener (hızlı 2.5s zaman aşımıyla).
        Bağlantı engeli/hatası durumunda otomatik olarak Google Trends TR RSS servisine geçer.
        """
        trends = []
        # 1. Kaynak: Trends24
        try:
            url = "https://trends24.in/turkey/"
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            }
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=2.5) as response:
                page_html = response.read().decode("utf-8", errors="ignore")
                first_card = page_html.split('class="trend-card"')[1] if 'class="trend-card"' in page_html else page_html
                raw_matches = re.findall(r'<a href="[^"]*twitter\.com/search\?q=([^"]+)"[^>]*>(.*?)</a>', first_card)
                
                seen_titles = set()
                rank = 1
                for q_encoded, raw_name in raw_matches:
                    clean_name = re.sub(r"<[^>]+>", "", raw_name).strip()
                    clean_name = html.unescape(clean_name)
                    if clean_name and clean_name.lower() not in seen_titles:
                        seen_titles.add(clean_name.lower())
                        trends.append({
                            "rank": rank,
                            "topic": clean_name,
                            "query": urllib.parse.unquote(q_encoded),
                            "context": None,
                        })
                        rank += 1
                        if len(trends) >= 15:
                            break
        except Exception:
            pass

        # 2. Kaynak: Google Trends Türkiye RSS (Trends24 erişilemez veya engellenmişse ultra-hızlı ve haber bağlamlı alternatif)
        if not trends:
            try:
                g_url = "https://trends.google.com/trending/rss?geo=TR"
                g_req = urllib.request.Request(g_url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
                with urllib.request.urlopen(g_req, timeout=3.5) as g_resp:
                    root = ET.fromstring(g_resp.read())
                    seen_titles = set()
                    rank = 1
                    for it in root.findall(".//item")[:20]:
                        title = (it.find("title").text or "").strip()
                        news_el = it.find(".//{https://trends.google.com/trending/rss}news_item_title")
                        news_title = (news_el.text if news_el is not None else None) or ""
                        clean_news = re.sub(r"\s*-[^-]+$", "", html.unescape(news_title)).strip()
                        
                        if title and title.lower() not in seen_titles:
                            seen_titles.add(title.lower())
                            trends.append({
                                "rank": rank,
                                "topic": title,
                                "query": title,
                                "context": clean_news if len(clean_news) >= 15 else None,
                            })
                            rank += 1
                            if len(trends) >= 15:
                                break
            except Exception as e:
                print(f"Google Trends RSS alınırken hata: {e}")

        # 3. Kaynak: Acil Durum Sabit Gündem Listesi
        if not trends:
            fallback_topics = [
                ("Merkez Bankası", "Merkez Bankası faiz kararı ve para politikası"),
                ("#faiz", "Merkez Bankası faiz açıklaması ve piyasa beklentileri"),
                ("İSKİ su kesintisi", "İstanbul baraj doluluk oranları ve su kesintisi"),
                ("Emekli İkramiyesi", "Emeklilere bayram ikramiyesi ve ek ödeme düzenlemesi"),
                ("Atilla Karaoğlan", "Süper Lig haftanın maçının hakemi belli oldu"),
                ("Sedat Şahin", "Sedat Şahin hakkında son dakika haberleri"),
                ("Mehmet Akif Ersoy", "Sosyal medyada dolaşan şiir paylaşımları"),
                ("Borsa İstanbul", "BIST 100 endeksi gün ortası verileri"),
                ("Müge Anlı", "Müge Anlı ile Tatlı Sert canlı yayın konusu"),
                ("Maltepe", "İstanbul Maltepe'de yaşanan son gelişmeler"),
                ("Meteoroloji", "Meteoroloji Genel Müdürlüğü hava durumu uyarısı"),
                ("Elektrik Kesintisi", "BEDAŞ planlı elektrik kesintisi duyurusu"),
                ("ÖSYM", "ÖSYM sınav takvimi ve sonuç açıklama duyurusu"),
                ("Sağlık Bakanlığı", "Sağlık Bakanlığı personel alımı ve MHRS randevu"),
                ("Akaryakıt", "Benzin ve motorin fiyatlarına indirim veya zam beklentisi"),
            ]
            for rank, (t, c) in enumerate(fallback_topics, start=1):
                trends.append({
                    "rank": rank,
                    "topic": t,
                    "query": t,
                    "context": c,
                })

        return trends

    def enrich_trend_context(self, topic: str) -> str | None:
        """Kısa trend konusunun (örn: 'Batı Karadeniz'de') arkasındaki gerçek iddia/haber bağlamını çeker."""
        clean_topic = topic.replace("#", "").strip()
        # Eğer konu zaten uzun ve iddia formatındaysa doğrudan kullan
        if len(clean_topic.split()) >= 4 and any(k in clean_topic.lower() for k in ["iddia", "yalan", "sahte", "açıkla", "karar", "patla", "kaza"]):
            return clean_topic

        # Google News RSS üzerinden bu konuyla ilgili son haber başlıklarını ve bağlamı çek
        query = urllib.parse.quote(clean_topic)
        url = f"https://news.google.com/rss/search?q={query}&hl=tr&gl=TR&ceid=TR:tr"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                root = ET.fromstring(resp.read())
                items = root.findall(".//item")
                for it in items[:3]:
                    title = it.find("title").text or ""
                    clean_t = re.sub(r"\s*-[^-]+$", "", html.unescape(title)).strip()
                    if clean_t and len(clean_t) >= 15:
                        return clean_t
        except Exception:
            pass
        return None

    def scan_live_sources(self) -> list[dict]:
        """Canlı X gündemini (Trends24) bağlam zenginleştirici (Context Enrichment) ile tara."""
        new_alerts = []
        live_trends = self.fetch_live_twitter_trends()

        for t in live_trends:
            topic = t["topic"]
            # 1. Konunun arkasındaki gerçek iddia/olay bağlamını çöz
            enriched_context = t.get("context") or self.enrich_trend_context(topic)

            if not enriched_context:
                if len(topic.split()) <= 2 and not any(kw in topic.lower() for kw in CRITICAL_KEYWORDS):
                    continue
                post_to_analyze = topic
            else:
                post_to_analyze = enriched_context

            alert = self.analyze_incoming_post(
                post_text=post_to_analyze,
                source="X (Twitter)",
                channel=f"Trend Topic #{t['rank']} ({topic})",
                trend_velocity=f"TT #{t['rank']} Sırasında",
                minutes_ago=2,
                search_query=post_to_analyze,
            )
            # Yüksek doğruluk filtresi: Benzerlik skoru en az %60 olmalı
            if alert and alert.similarity_score >= 0.60:
                self._alerts.insert(0, alert)
                new_alerts.append(alert.to_dict())

        if len(self._alerts) > 20:
            self._alerts = self._alerts[:20]

        return new_alerts

    def get_live_trend_overview(self, force_refresh: bool = False) -> dict:
        """Türkiye'nin canlı 15 Twitter/Gündem başlığını çeker ve 2'li sınıflandırma yapar:
        1. 🚨 Arşivde Eşleşme Var (Geçmiş İddia / Riskli)
        2. 🟢 Arşivde İddia Yok (Rutin / Temiz Gündem)
        """
        import time
        now = time.time()
        if not force_refresh and self._trends_cache and (now - self._trends_cache_time) < self._trends_cache_ttl:
            return self._trends_cache

        trends = self.fetch_live_twitter_trends()
        if not trends and self._trends_cache:
            return self._trends_cache

        from src.llm_arbiter import check_lm_studio_status
        from src.search_service import batch_search
        is_llm_online, _ = check_lm_studio_status()

        # Eksik bağlamları paralel havuzda zenginleştir
        topics_needing_enrich = [t["topic"] for t in trends if not t.get("context")]
        enriched_map = {}
        if topics_needing_enrich:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=8) as executor:
                results = list(executor.map(self.enrich_trend_context, topics_needing_enrich))
                for top, ctx in zip(topics_needing_enrich, results):
                    enriched_map[top] = ctx

        # Hazırlık: Her bir trend için nihai arama metnini ve spor filtresini belirle
        prepared = []
        queries_to_batch = []
        query_to_trend_idx = []

        for idx, t in enumerate(trends):
            topic = t["topic"]
            clean_search_query = topic.replace("#", "").strip()
            enriched = t.get("context") or enriched_map.get(topic) or topic
            twitter_url = f"https://twitter.com/search?q={urllib.parse.quote(clean_search_query)}&f=live"

            is_noise, _ = is_sports_or_entertainment_noise(enriched)
            prep_item = {
                "rank": t["rank"],
                "topic": topic,
                "clean_topic": clean_search_query,
                "enriched_context": enriched if enriched != topic else None,
                "twitter_url": twitter_url,
                "is_noise": is_noise,
                "enriched": enriched,
            }
            prepared.append(prep_item)
            if not is_noise:
                queries_to_batch.append(enriched)
                query_to_trend_idx.append(idx)

        # Tüm aktif sorguları TEK BİR numpy batch matris çarpımıyla ~100ms içinde tara
        batch_results = batch_search(queries_to_batch, limit=1) if queries_to_batch else []
        trend_candidates = {}
        for q_idx, t_idx in enumerate(query_to_trend_idx):
            res_list = batch_results[q_idx] if q_idx < len(batch_results) else []
            trend_candidates[t_idx] = res_list[0] if res_list else None

        trend_items = []
        matched_count = 0
        clean_count = 0

        for idx, prep in enumerate(prepared):
            if prep["is_noise"]:
                clean_count += 1
                trend_items.append({
                    "rank": prep["rank"],
                    "topic": prep["topic"],
                    "clean_topic": prep["clean_topic"],
                    "enriched_context": prep["enriched_context"],
                    "twitter_url": prep["twitter_url"],
                    "is_matched": False,
                    "status": "clean",
                    "badge": "🟢 TEMİZ GÜNDEM",
                    "matched_info": None,
                })
                continue

            top_match = trend_candidates.get(idx)
            is_matched = False
            matched_info = None

            # Sadece güçlü anlamsal adaylarda (>= 0.73) LM Studio'yu devreye sok
            if top_match and top_match.score >= 0.73:
                eval_res = evaluate_claim_match(
                    post_text=prep["enriched"],
                    archived_title=top_match.claim.title or "",
                    archived_claim=top_match.claim.claim,
                    raw_similarity=float(top_match.score),
                    use_llm=is_llm_online,
                )
                if eval_res.is_valid_candidate and eval_res.calibrated_score >= 0.70:
                    is_matched = True
                    matched_count += 1
                    matched_info = {
                        "claim_id": top_match.claim.id,
                        "claim_title": top_match.claim.title or top_match.claim.claim[:80],
                        "source": top_match.claim.source,
                        "date": top_match.claim.date,
                        "score": round(eval_res.calibrated_score, 3),
                        "reasoning": eval_res.ai_reasoning,
                    }

            if not is_matched:
                clean_count += 1

            trend_items.append({
                "rank": prep["rank"],
                "topic": prep["topic"],
                "clean_topic": prep["clean_topic"],
                "enriched_context": prep["enriched_context"],
                "twitter_url": prep["twitter_url"],
                "is_matched": is_matched,
                "status": "matched" if is_matched else "clean",
                "badge": "🚨 ARŞİVDE EŞLEŞME VAR" if is_matched else "🟢 TEMİZ GÜNDEM",
                "matched_info": matched_info,
            })

        result = {
            "total_trends": len(trend_items),
            "matched_count": matched_count,
            "clean_count": clean_count,
            "trends": trend_items,
        }
        if trend_items:
            self._trends_cache = result
            self._trends_cache_time = now
        return result


# Global Singleton Servis
social_listening_service = SocialListeningService()
