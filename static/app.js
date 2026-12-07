// Dezenformasyon & Mutasyon Takip Kokpiti v0.3.0

let currentSearchQuery = "";
let currentSelectedClaim = null;
let currentMutationReport = null;
let allRawResults = [];
let activeSourceFilter = "all";

document.addEventListener("DOMContentLoaded", () => {
  setupEventListeners();
  loadRecentCases();
  loadDatabaseStats();
  initEarlyWarningRadar();
  checkLLMStatus();
  setInterval(checkLLMStatus, 30000);
});

let totalClaimsCount = 18448;

async function checkLLMStatus() {
  const badgeEl = document.getElementById("llm-status-badge");
  const textEl = document.getElementById("llm-status-text");
  if (!badgeEl || !textEl) return;

  try {
    const res = await fetch("/api/llm/status");
    if (!res.ok) throw new Error("Status failed");
    const data = await res.json();
    if (data.status === "online") {
      badgeEl.className = "status-indicator online";
      const modelShort = (data.model || "LLM").split("/").pop().replace(".gguf", "");
      const prov = data.provider || "Merkezi LLM";
      textEl.textContent = `${prov} (${modelShort})`;
      badgeEl.title = `Bağlı Model: ${data.model} - ${data.endpoint || ""}`;
    } else {
      badgeEl.className = "status-indicator warning";
      textEl.textContent = "Yerel Kural Modu";
      badgeEl.title = "Merkezi/Yerel LLM bağlı değil, yerel hızlı kural hakemi aktif.";
    }
  } catch (err) {
    badgeEl.className = "status-indicator warning";
    textEl.textContent = "Yerel Kural Modu";
  }
}

async function loadDatabaseStats() {
  try {
    const res = await fetch("/api/stats");
    if (!res.ok) return;
    const data = await res.json();
    if (data && data.total_claims) {
      totalClaimsCount = data.total_claims;
      const formatted = Number(data.total_claims).toLocaleString("tr-TR");
      const dbCountEl = document.getElementById("db-total-count");
      const filterCountEl = document.getElementById("filter-total-count");
      const footerCountEl = document.getElementById("footer-db-count");
      if (dbCountEl) dbCountEl.textContent = formatted;
      if (filterCountEl) filterCountEl.textContent = formatted;
      if (footerCountEl) footerCountEl.textContent = formatted;
    }
  } catch (err) {
    console.warn("Veritabanı istatistikleri alınamadı:", err);
  }
}

function setupEventListeners() {
  const searchForm = document.getElementById("search-form");
  const queryInput = document.getElementById("query");
  const exampleSelect = document.getElementById("example-select");
  const copyBulletinBtn = document.getElementById("copy-bulletin-btn");
  const saveCaseBtn = document.getElementById("save-case-btn");
  const analystNoteInput = document.getElementById("analyst-note-input");
  const toggleArchiveBtn = document.getElementById("toggle-archive-btn");
  const closeDrawerBtn = document.getElementById("close-drawer-btn");
  const themeToggleBtn = document.getElementById("theme-toggle-btn");

  // Tema Yönetimi (Varsayılan Açık/Beyaz Tema)
  if (themeToggleBtn) {
    const savedTheme = localStorage.getItem("dmm_theme") || "light";
    applyTheme(savedTheme);

    themeToggleBtn.addEventListener("click", () => {
      const currentTheme = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      const newTheme = currentTheme === "dark" ? "light" : "dark";
      applyTheme(newTheme);
      localStorage.setItem("dmm_theme", newTheme);
    });
  }

  function applyTheme(theme) {
    if (theme === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
      if (themeToggleBtn) themeToggleBtn.innerHTML = "☀️ Açık Tema";
    } else {
      document.documentElement.removeAttribute("data-theme");
      if (themeToggleBtn) themeToggleBtn.innerHTML = "🌙 Koyu Tema";
    }
  }

  // Arama formu gönderimi
  searchForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const query = queryInput.value.trim();
    if (query.length < 3) return;
    await executeSearch(query);
  });

  // Hızlı örnek açılır menüsü
  exampleSelect.addEventListener("change", () => {
    if (exampleSelect.value) {
      queryInput.value = exampleSelect.value;
      executeSearch(exampleSelect.value);
    }
  });

  // Kaynak Filtre Hapları
  document.querySelectorAll(".filter-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-chip").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      activeSourceFilter = btn.getAttribute("data-source");
      renderFilteredResults();
    });
  });

  // Sekmeler (Tabs)
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach((tc) => tc.classList.remove("active"));

      btn.classList.add("active");
      const targetId = btn.getAttribute("data-tab");
      const targetContent = document.getElementById(targetId);
      if (targetContent) targetContent.classList.add("active");
    });
  });

  // Arşiv Çekmecesi Aç/Kapat
  toggleArchiveBtn.addEventListener("click", () => {
    const drawer = document.getElementById("archive-drawer");
    const isHidden = drawer.style.display === "none" || !drawer.style.display;
    drawer.style.display = isHidden ? "flex" : "none";
    if (isHidden) {
      drawer.scrollIntoView({ behavior: "smooth" });
    }
  });

  closeDrawerBtn.addEventListener("click", () => {
    document.getElementById("archive-drawer").style.display = "none";
  });


  // Bülteni Panoya Kopyalama
  copyBulletinBtn.addEventListener("click", () => {
    const text = document.getElementById("bulletin-preview-text").innerText;
    if (!text) return;
    navigator.clipboard.writeText(text).then(() => {
      const originalText = copyBulletinBtn.innerText;
      copyBulletinBtn.innerText = "✅ Kopyalandı!";
      setTimeout(() => {
        copyBulletinBtn.innerText = originalText;
      }, 2000);
    });
  });

  // Analist notu değiştikçe bülteni canlı güncelleme
  analystNoteInput.addEventListener("input", () => {
    if (currentMutationReport && currentSelectedClaim) {
      updateBulletinPreview(analystNoteInput.value);
    }
  });

  // İncelemeyi Veritabanına Kaydetme
  saveCaseBtn.addEventListener("click", async () => {
    if (!currentSelectedClaim) return;
    const analystNote = analystNoteInput.value.trim();
    const saveStatus = document.getElementById("case-save-status");
    saveStatus.innerText = "Kaydediliyor...";

    try {
      const response = await fetch("/api/research-cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          claim_id: currentSelectedClaim.id,
          query: currentSearchQuery,
          student_name: "Analist",
          relationship_type: currentMutationReport?.mutation_type || "parametric_mutation",
          research_note: analystNote || "Mutasyon ve döngüsel dezenformasyon analizi yapıldı.",
          evidence: currentSelectedClaim.url ? [{ url: currentSelectedClaim.url, note: "Resmi arşiv kaydı" }] : [],
          status: "submitted",
        }),
      });

      if (response.ok) {
        saveStatus.innerText = "✅ Kaydedildi.";
        loadRecentCases();
        setTimeout(() => { saveStatus.innerText = ""; }, 3000);
      } else {
        saveStatus.innerText = "❌ Kayıt başarısız.";
      }
    } catch (err) {
      saveStatus.innerText = "❌ Bağlantı hatası.";
    }
  });

  // Canlı Teyit Verisi Eşitleme Butonu
  const liveSyncBtn = document.getElementById("live-sync-btn");
  if (liveSyncBtn) {
    liveSyncBtn.addEventListener("click", () => triggerManualLiveSync());
  }

  // URL parametresi ile arama desteği (örn: ?q=...)
  const urlParams = new URLSearchParams(window.location.search);
  const initialQuery = urlParams.get("q");
  if (initialQuery) {
    queryInput.value = initialQuery;
    executeSearch(initialQuery);
  }
}

async function triggerManualLiveSync() {
  const syncBtn = document.getElementById("live-sync-btn");
  const syncIcon = document.getElementById("sync-btn-icon");
  const syncText = document.getElementById("sync-btn-text");

  if (syncBtn) syncBtn.disabled = true;
  if (syncIcon) syncIcon.classList.add("spinning");
  if (syncText) syncText.textContent = "Eşitleniyor...";

  try {
    const res = await fetch("/api/sync/trigger", { method: "POST" });
    const data = await res.json();

    if (data.status === "success" && data.new_added_count > 0) {
      const added = data.new_added_count;
      totalClaimsCount = data.total_claims;
      const formatted = Number(data.total_claims).toLocaleString("tr-TR");

      const dbCountEl = document.getElementById("db-total-count");
      const filterCountEl = document.getElementById("filter-total-count");
      const footerCountEl = document.getElementById("footer-db-count");
      if (dbCountEl) dbCountEl.textContent = formatted;
      if (filterCountEl) filterCountEl.textContent = formatted;
      if (footerCountEl) footerCountEl.textContent = formatted;

      if (syncText) syncText.textContent = `+${added} Yeni Kayıt!`;
      setTimeout(() => {
        if (syncText) syncText.textContent = "Canlı Eşitle";
      }, 4000);
    } else {
      if (syncText) syncText.textContent = "Arşiv Güncel";
      setTimeout(() => {
        if (syncText) syncText.textContent = "Canlı Eşitle";
      }, 3000);
    }
  } catch (err) {
    console.error("Canlı eşitleme hatası:", err);
    if (syncText) syncText.textContent = "Hata Oluştu";
    setTimeout(() => {
      if (syncText) syncText.textContent = "Canlı Eşitle";
    }, 3000);
  } finally {
    if (syncIcon) syncIcon.classList.remove("spinning");
    if (syncBtn) syncBtn.disabled = false;
  }
}


async function executeSearch(query) {
  currentSearchQuery = query;
  const statusBar = document.getElementById("search-status-bar");
  const statusText = document.getElementById("search-status-text");
  const resultsContainer = document.getElementById("results-container");
  const countBadge = document.getElementById("results-count-badge");

  // Önceki aramadan kalan analist notunu temizle
  const analystNoteInput = document.getElementById("analyst-note-input");
  if (analystNoteInput) {
    analystNoteInput.value = "";
  }

  statusBar.style.display = "flex";
  statusText.innerText = `"${query.slice(0, 30)}..." için ${Number(totalClaimsCount).toLocaleString("tr-TR")} kayıt taranıyor...`;
  resultsContainer.innerHTML = '<p class="empty-hint">Hafıza taranıyor...</p>';


  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit: 8 }),
    });

    if (!response.ok) {
      throw new Error("Arama servisi yanıt vermedi.");
    }

    const data = await response.json();
    statusBar.style.display = "none";
    allRawResults = data.results;


    renderFilteredResults();

    // İlk sonucu otomatik analiz masasına al
    if (allRawResults.length > 0) {
      triggerMutationAnalysis(allRawResults[0]);
    }
  } catch (error) {
    statusBar.style.display = "flex";
    statusText.innerText = "Arama sırasında bir hata oluştu: " + error.message;
  }
}

function renderFilteredResults() {
  const container = document.getElementById("results-container");
  const countBadge = document.getElementById("results-count-badge");

  let filtered = allRawResults;
  if (activeSourceFilter === "dmm") {
    filtered = allRawResults.filter((r) => r.source && r.source.toLowerCase().includes("dmm"));
  } else if (activeSourceFilter === "aa") {
    filtered = allRawResults.filter((r) => r.source && (r.source.toLowerCase().includes("aa") || r.source.toLowerCase().includes("anadolu")));
  } else if (activeSourceFilter === "dogruluk") {
    filtered = allRawResults.filter((r) => r.source && (r.source.toLowerCase().includes("doğruluk") || r.source.toLowerCase().includes("dogruluk")));
  } else if (activeSourceFilter === "teyit") {
    filtered = allRawResults.filter((r) => r.source && r.source.toLowerCase().includes("teyit"));
  } else if (activeSourceFilter === "malumatfurus") {
    filtered = allRawResults.filter((r) => r.source && r.source.toLowerCase().includes("malumatfuruş"));
  } else if (activeSourceFilter === "dogrula") {
    filtered = allRawResults.filter((r) => r.source && r.source.toLowerCase().includes("doğrula"));
  }

  countBadge.innerText = `${filtered.length} Eşleşme`;

  if (filtered.length === 0) {
    container.innerHTML = '<p class="empty-hint">Bu filtre kriterine uygun geçmiş kayıt bulunamadı.</p>';
    return;
  }

  container.innerHTML = "";
  filtered.forEach((result) => {
    container.appendChild(createClaimCard(result));
  });
}

function createClaimCard(result) {
  const card = document.createElement("div");
  card.className = `claim-card ${currentSelectedClaim?.id === result.id ? "selected" : ""}`;
  card.id = `card-${result.id}`;

  const isDmm = result.source && result.source.toLowerCase().includes("dmm");
  const simPercent = Math.round(result.score * 100);

  const isFalse = result.result.toLowerCase().includes("yanlış") || result.result.toLowerCase().includes("dezenformasyon") || result.result.toLowerCase().includes("asılsız");
  const isTrue = result.result.toLowerCase().includes("doğru");
  const resultClass = isFalse ? "false" : isTrue ? "true" : "part";

  card.innerHTML = `
    <div class="card-top-line">
      <span class="card-source-tag ${isDmm ? 'dmm' : ''}">${escapeHtml(result.source || 'Arşiv')}</span>
      <span class="card-score-pill ${result.is_strong_match ? 'high' : 'moderate'}">%${simPercent} Eşleşme</span>
    </div>
    <h4 class="card-title">${escapeHtml(result.title || result.claim)}</h4>
    <p class="card-snippet">${escapeHtml(result.claim)}</p>
    <div class="card-bottom-line">
      <span>Tarih: <strong>${result.date || "Arşiv"}</strong></span>
      <span class="card-result-badge ${resultClass}">${escapeHtml(result.result)}</span>
    </div>
  `;

  card.addEventListener("click", () => {
    triggerMutationAnalysis(result);
  });

  return card;
}

async function triggerMutationAnalysis(claim) {
  currentSelectedClaim = claim;

  // Seçili kartı vurgula
  document.querySelectorAll(".claim-card").forEach((c) => c.classList.remove("selected"));
  const activeCard = document.getElementById(`card-${claim.id}`);
  if (activeCard) activeCard.classList.add("selected");

  // Panel durumunu aç
  document.getElementById("selected-claim-badge").innerText = `Kayıt: ${claim.id}`;
  document.getElementById("empty-workbench").style.display = "none";
  document.getElementById("active-analysis-panel").style.display = "flex";

  document.getElementById("mutation-type-label").innerText = "Analiz ediliyor...";
  document.getElementById("mutation-summary-text").innerText = "İddialar arasındaki parametre ve kurgu farkları hesaplanıyor...";

  // Önceki vakadan kalan analist notunu temizle (radardan yeni aktarılmadıysa)
  const analystNoteInput = document.getElementById("analyst-note-input");
  if (analystNoteInput && !analystNoteInput.value.startsWith("[ERKEN UYARI RADARI]")) {
    analystNoteInput.value = "";
  }

  // 1. AŞAMA: Yapay Zekâ Mantık Hakemi Karar Kutusunu Hazırla (Loading State)

  const aiBox = document.getElementById("workbench-ai-box");
  const aiTitle = document.getElementById("workbench-ai-title");
  const aiPill = document.getElementById("workbench-ai-status-pill");
  const aiReasoning = document.getElementById("workbench-ai-reasoning");
  const aiIcon = document.getElementById("workbench-ai-icon");
  if (aiBox) {
    aiBox.style.display = "flex";
    aiBox.className = "workbench-ai-box";
    if (aiIcon) aiIcon.textContent = "🧠";
    if (aiTitle) aiTitle.textContent = "Yapay Zekâ Mantık Hakemi";
    if (aiPill) {
      aiPill.className = "ai-box-verdict-pill pill-analyzing";
      aiPill.textContent = "Mantık Denetimi Yapılıyor...";
    }
    if (aiReasoning) aiReasoning.textContent = "İddianın kurgusal mantığı, özneleri ve olay örgüsü merkezi LLM hakemiyle denetleniyor...";
  }

  // 2. AŞAMA: Hızlı Parametrik Mutasyon Analizini Yükle (0 ms bekleme)
  try {
    const response = await fetch("/api/analyze-mutation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: currentSearchQuery,
        claim_id: claim.id,
        score: claim.score || 0.8,
      }),
    });

    if (!response.ok) throw new Error("Mutasyon analizi başarısız oldu.");

    const data = await response.json();
    currentMutationReport = data;
    renderMutationAnalysis(data, claim);
  } catch (err) {
    document.getElementById("mutation-summary-text").innerText = "Analiz yüklenemedi: " + err.message;
  }

  // 3. AŞAMA: İkinci Aşama Reranker / Gemma 12B Derin Muhakeme Çağrısı (Asenkron)
  fetch("/api/llm/evaluate-match", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query: currentSearchQuery,
      claim_id: claim.id,
    }),
  })
    .then((res) => {
      if (!res.ok) throw new Error("LLM hakemi yanıt vermedi");
      return res.json();
    })
    .then((evalData) => {
      if (currentSelectedClaim?.id !== claim.id) return;
      applyLLMEvaluationVerdict(evalData, claim);
    })
    .catch((err) => {
      console.warn("Yapay zeka mantık hakemi değerlendirme uyarısı:", err);
      if (aiPill) {
        aiPill.className = "ai-box-verdict-pill pill-analyzing";
        aiPill.textContent = "Yerel Kural Hakemi Aktif";
      }
    });
}

function applyLLMEvaluationVerdict(evalData, claim) {
  const aiBox = document.getElementById("workbench-ai-box");
  const aiTitle = document.getElementById("workbench-ai-title");
  const aiPill = document.getElementById("workbench-ai-status-pill");
  const aiReasoning = document.getElementById("workbench-ai-reasoning");
  const aiIcon = document.getElementById("workbench-ai-icon");
  const scoreEl = document.getElementById("mutation-sim-score");
  const modelLabel = evalData.model_name || "Gemma 12B";

  if (!aiBox) return;

  if (evalData.is_same_hoax) {
    // Aynı dezenformasyon kurgusu doğrulandı
    aiBox.className = "workbench-ai-box state-confirmed";
    if (aiIcon) aiIcon.textContent = "🎯";
    if (aiTitle) aiTitle.textContent = `${modelLabel} Doğruladı`;
    if (aiPill) {
      aiPill.className = "ai-box-verdict-pill pill-confirmed";
      aiPill.textContent = `Aynı Dezenformasyon Kurgusu (%${evalData.confidence})`;
    }
    if (aiReasoning) aiReasoning.textContent = evalData.reasoning;
    if (scoreEl) {
      scoreEl.innerText = `%${evalData.confidence}`;
      scoreEl.style.color = "#dc2626";
    }

    // Analist notuna Gemma gerekçesini otomatik ekle / güncelle
    const analystInput = document.getElementById("analyst-note-input");
    if (analystInput) {
      if (analystInput.value.startsWith("[ERKEN UYARI RADARI]")) {
        const radarPart = analystInput.value.split("\n[AI HAKEM")[0].trim();
        analystInput.value = `${radarPart}\n[AI HAKEM]: ${evalData.reasoning}`;
      } else {
        analystInput.value = `[AI HAKEM]: ${evalData.reasoning}`;
      }
      updateBulletinPreview(analystInput.value);
    }
  } else {

    // Bağımsız olaylar saptandı (Sahte Alarm Elendi)
    aiBox.className = "workbench-ai-box state-independent";
    if (aiIcon) aiIcon.textContent = "⚠️";
    if (aiTitle) aiTitle.textContent = `${modelLabel} Uyarısı:`;
    if (aiPill) {
      aiPill.className = "ai-box-verdict-pill pill-independent";
      aiPill.textContent = "Bağımsız Olaylar (Sahte Alarm Elendi)";
    }
    if (aiReasoning) aiReasoning.textContent = evalData.reasoning || "Metinlerde benzer kelimeler geçmekle birlikte özneler ve olay örgüleri tamamen bağımsızdır.";
    if (scoreEl) {
      scoreEl.innerText = `%${evalData.confidence}`;
      scoreEl.style.color = "#d97706";
    }

    const typeLabel = document.getElementById("mutation-type-label");
    if (typeLabel) {
      typeLabel.innerText = "Bağımsız Olay (Kurgusal Uyumsuzluk)";
    }
    const severityBadge = document.getElementById("mutation-severity-badge");
    if (severityBadge) {
      severityBadge.innerText = "Sahte Alarm / Alakasız";
      severityBadge.className = "severity-pill low";
    }

    // Bülten taslağını da güncelle
    const analystInput = document.getElementById("analyst-note-input");
    if (analystInput) {
      analystInput.value = `[AI HAKEM UYARISI]: ${evalData.reasoning} İki iddia bağımsız olup kamuoyuna tekzip bülteni geçilmesine gerek bulunmamaktadır.`;
      updateBulletinPreview(analystInput.value);
    }
  }
}


function renderMutationAnalysis(report, claim) {
  // Teşhis Başlığı
  document.getElementById("mutation-type-label").innerText = report.mutation_type_label;
  document.getElementById("mutation-summary-text").innerText = report.bulletin_summary;
  document.getElementById("mutation-sim-score").innerText = `%${Math.round(report.similarity_score * 100)}`;

  const severityBadge = document.getElementById("mutation-severity-badge");
  severityBadge.innerText = report.mutation_severity;
  severityBadge.className = `severity-pill ${
    report.mutation_type === "recycled_identical" ? "low" : report.mutation_type === "parametric_mutation" ? "medium" : "high"
  }`;

  // 1. Sekme: Yan Yana Metinler
  document.getElementById("past-source-tag").innerText = `${claim.source || 'Arşiv'} · ${claim.date || ''}`;
  document.getElementById("past-claim-display").innerText = claim.claim;
  document.getElementById("past-result-tag").innerText = claim.result;

  document.getElementById("current-claim-display").innerText = currentSearchQuery;

  // Değişen Parametreler Tablosu
  const paramSection = document.getElementById("parameter-changes-section");
  const paramTableBody = document.getElementById("param-table-body");

  if (report.parameter_changes && report.parameter_changes.length > 0) {
    paramSection.style.display = "block";
    paramTableBody.innerHTML = "";
    report.parameter_changes.forEach((param) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${escapeHtml(param.parameter)}</strong></td>
        <td>${escapeHtml(param.past)}</td>
        <td>${escapeHtml(param.current)}</td>
      `;
      paramTableBody.appendChild(tr);
    });
  } else {
    paramSection.style.display = "none";
  }

  // Taktikler
  const tacticsContainer = document.getElementById("tactics-container");
  tacticsContainer.innerHTML = "";
  if (report.detected_tactics && report.detected_tactics.length > 0) {
    report.detected_tactics.forEach((tactic) => {
      const span = document.createElement("span");
      span.className = "chip-tag";
      span.innerText = tactic;
      tacticsContainer.appendChild(span);
    });
  }

  // 2. Sekme: Bülten Önizlemesi
  const analystNote = document.getElementById("analyst-note-input").value;
  updateBulletinPreview(analystNote);
}

function updateBulletinPreview(customAnalystNote) {
  if (!currentMutationReport || !currentSelectedClaim) return;

  const note = customAnalystNote.trim() || "Kamuoyunda panik ve algı üretmeyi hedefleyen döngüsel bir dezenformasyon girişimidir.";
  const diffs = currentMutationReport.differences.map((d) => `  - ${d}`).join("\n");
  const tactics = currentMutationReport.detected_tactics.join(", ");

  const text = `DEZENFORMASYON TEKZİP TASLAĞI
(Taslaktır; yayımlanmadan önce insan editör incelemesinden geçmelidir.)

İDDİA:
"${currentSearchQuery}"

DOĞRULAMA BİLGİSİ:
Geçmiş arşiv kayıtları (${currentSelectedClaim.source || "Arşiv Kaynakları"}, ${currentSelectedClaim.date || "Arşiv"}) incelendiğinde iddianın asılsız olduğu ve daha önce yalanlandığı tespit edilmiştir.

DÖNGÜSEL DEZENFORMASYON VE MUTASYON ANALİZİ:
• Tespit Edilen Tür: ${currentMutationReport.mutation_type_label}
• Mutasyon Derecesi: ${currentMutationReport.mutation_severity}
• Ortak Kurgu: ${currentMutationReport.common_narrative}
• Değişen Unsurlar:
${diffs}
• Uygulanan Taktik: ${tactics}

ANALİST DEĞERLENDİRMESİ:
${note}

KURUMSAL HAREKET VE İLETİŞİM TAVSİYESİ:
${currentMutationReport.official_action_recommendation}`;

  document.getElementById("bulletin-preview-text").innerText = text;
}

async function loadRecentCases() {
  const container = document.getElementById("recent-cases-table");
  const countBadge = document.getElementById("archive-count");
  try {
    const response = await fetch("/api/research-cases?limit=8");
    if (!response.ok) return;
    const cases = await response.json();

    if (countBadge) countBadge.innerText = cases.length;

    if (cases.length === 0) {
      container.innerHTML = '<p class="empty-hint">Henüz kaydedilmiş bir vaka incelemesi bulunmuyor.</p>';
      return;
    }

    container.innerHTML = "";
    cases.forEach((c) => {
      const card = document.createElement("div");
      card.className = "recent-case-card";
      card.innerHTML = `
        <div class="recent-case-header">
          <span>Kayıt #${c.id} · Ref: ${escapeHtml(c.claim_id)}</span>
          <span>${c.created_at ? c.created_at.slice(0, 10) : ''}</span>
        </div>
        <div class="recent-case-query">"${escapeHtml(c.query)}"</div>
        <div class="recent-case-meta">
          <strong>Tür:</strong> ${escapeHtml(c.relationship_type)}<br>
          <strong>Not:</strong> ${escapeHtml(c.research_note || '-')}
        </div>
      `;
      container.appendChild(card);
    });
  } catch (err) {
    container.innerHTML = '<p class="empty-hint">Kayıtlar yüklenemedi.</p>';
  }
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}


// ==============================================================================
// CANLI SOSYAL MEDYA ERKEN UYARI RADARI (SOCIAL LISTENING RADAR) MANTIĞI
// ==============================================================================

let cachedTrendsData = null;
let activeTrendsFilter = "all";

function initEarlyWarningRadar() {
  const scanBtn = document.getElementById("scan-now-btn");
  const clearBtn = document.getElementById("clear-alerts-btn");
  const tabAlerts = document.getElementById("radar-tab-alerts");
  const tabTrends = document.getElementById("radar-tab-trends");
  const alertsTrack = document.getElementById("radar-alerts-track");
  const trendsView = document.getElementById("radar-trends-view");
  const carouselControls = document.getElementById("radar-carousel-controls");
  const scrollLeftBtn = document.getElementById("radar-scroll-left");
  const scrollRightBtn = document.getElementById("radar-scroll-right");

  if (scanBtn) {
    scanBtn.addEventListener("click", () => triggerLiveScan());
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      try {
        clearBtn.disabled = true;
        const res = await fetch("/api/early-warning/clear", { method: "POST" });
        if (res.ok) {
          renderRadarAlerts([]);
        }
      } catch (err) {
        console.error("Alarmlar temizlenirken hata:", err);
      } finally {
        clearBtn.disabled = false;
      }
    });
  }

  // Yatay Kaydırma (Carousel) Ok Butonları
  if (scrollLeftBtn && alertsTrack) {
    scrollLeftBtn.addEventListener("click", () => {
      alertsTrack.scrollBy({ left: -440, behavior: "smooth" });
    });
  }

  if (scrollRightBtn && alertsTrack) {
    scrollRightBtn.addEventListener("click", () => {
      alertsTrack.scrollBy({ left: 440, behavior: "smooth" });
    });
  }

  // Mouse tekerleğiyle yatay kaydırma
  if (alertsTrack) {
    alertsTrack.addEventListener("wheel", (evt) => {
      if (evt.deltaY !== 0 && alertsTrack.scrollWidth > alertsTrack.clientWidth) {
        evt.preventDefault();
        alertsTrack.scrollLeft += evt.deltaY * 1.5;
      }
    }, { passive: false });
  }

  // Sekmeler Arası Geçiş
  if (tabAlerts && tabTrends) {
    tabAlerts.addEventListener("click", () => {
      tabAlerts.classList.add("active");
      tabTrends.classList.remove("active");
      if (alertsTrack) alertsTrack.style.display = "flex";
      if (trendsView) trendsView.style.display = "none";
      if (carouselControls) carouselControls.style.display = "flex";
    });

    tabTrends.addEventListener("click", () => {
      tabTrends.classList.add("active");
      tabAlerts.classList.remove("active");
      if (alertsTrack) alertsTrack.style.display = "none";
      if (trendsView) trendsView.style.display = "flex";
      if (carouselControls) carouselControls.style.display = "none";
      loadLiveTrendsOverview();
    });
  }

  // Sayfa açıldığında ilk uyarıları yükle
  loadEarlyWarningAlerts();

  // Canlı gündemi arka planda sessizce ön-yükle (Kullanıcı sekmeye bastığında 0 ms'de anında açılsın)
  loadLiveTrendsOverview();

  // Arka planda her 60 saniyede bir otomatik canlı radar kontrolü (Otomatize Dinleme)
  setInterval(() => {
    loadEarlyWarningAlerts();
  }, 60000);
}

async function loadEarlyWarningAlerts() {
  const track = document.getElementById("radar-alerts-track");
  const countBadge = document.getElementById("radar-alerts-count");
  if (!track) return;

  try {
    const res = await fetch("/api/early-warning/alerts");
    if (!res.ok) throw new Error("Uyarılar alınamadı");
    const data = await res.json();
    const alerts = data.alerts || [];
    if (countBadge) countBadge.textContent = alerts.length;
    renderRadarAlerts(alerts);
  } catch (err) {
    console.error("Radar uyarıları yüklenirken hata:", err);
    track.innerHTML = `
      <div class="radar-loading-hint">
        <span>⚠️ Radar sinyalleri bekleniyor...</span>
      </div>
    `;
  }
}

async function triggerLiveScan() {
  const scanBtn = document.getElementById("scan-now-btn");
  if (scanBtn) {
    scanBtn.disabled = true;
    scanBtn.innerHTML = '<span class="spinner-small"></span> Taranıyor...';
  }

  try {
    const res = await fetch("/api/early-warning/scan", { method: "POST" });
    if (!res.ok) throw new Error("Canlı tarama başarısız oldu");
    const data = await res.json();
    const alerts = data.alerts || [];
    const countBadge = document.getElementById("radar-alerts-count");
    if (countBadge) countBadge.textContent = alerts.length;
    renderRadarAlerts(alerts);
    // Trendleri de güncelle
    loadLiveTrendsOverview(true);
  } catch (err) {
    console.error("Tarama hatası:", err);
  } finally {
    if (scanBtn) {
      scanBtn.disabled = false;
      scanBtn.innerHTML = '<span class="btn-icon">📡</span> Canlı Tara';
    }
  }
}

function renderRadarAlerts(alerts) {
  const track = document.getElementById("radar-alerts-track");
  const countBadge = document.getElementById("radar-alerts-count");
  const carouselControls = document.getElementById("radar-carousel-controls");
  if (!track) return;

  const alertCount = alerts ? alerts.length : 0;
  if (countBadge) countBadge.textContent = alertCount;

  if (carouselControls) {
    carouselControls.style.display = alertCount > 0 ? "flex" : "none";
  }

  if (!alerts || alerts.length === 0) {
    track.innerHTML = `
      <div class="radar-loading-hint">
        <span>🟢 𝕏 (Twitter) gündemi temiz. Aktif viral dezenformasyon tespit edilmedi.</span>
      </div>
    `;
    return;
  }

  track.innerHTML = "";
  alerts.forEach((alert) => {
    const card = document.createElement("div");
    const threatClass = (alert.threat_level || "ORTA").toLowerCase();
    card.className = `radar-alert-card threat-${threatClass}`;

    const scorePercent = Math.round((alert.similarity_score || 0) * 100);

    const typeBadge = alert.is_simulation
      ? `<span class="alert-sim-pill" title="Test/Tatbikat amaçlı kurgusal simülasyon senaryosu">⚡ Simülasyon</span>`
      : `<span class="alert-live-pill" title="Canlı X/Twitter ve sosyal dinleme akışından tespit edildi">📡 Canlı 𝕏 Akışı</span>`;

    card.innerHTML = `
      <div class="alert-top-row">
        <span class="alert-source-tag">
          <span>𝕏</span>
          <strong>${escapeHtml(alert.channel || 'Türkiye Gündemi')}</strong>
        </span>
        <div class="alert-meta-badges">
          ${typeBadge}
          <span class="alert-ai-category-badge">${escapeHtml(alert.ai_category || '🏛️ Kamu Düzeni')}</span>
          <span class="alert-time-badge" title="İlk yayılma saati">⏱️ ${escapeHtml(alert.timestamp)} (${escapeHtml(alert.relative_time || 'Yeni')})</span>
          <span class="alert-threat-pill threat-pill-${threatClass}">
            ${escapeHtml(alert.threat_level)} RİSK
          </span>
        </div>
      </div>

      <div class="alert-post-snippet">
        "${escapeHtml(alert.post_text)}"
      </div>

      <div class="alert-match-box">
        <div class="match-header-line">
          <span>🎯 Arşiv Eşleşmesi: ${escapeHtml(alert.matched_institution || 'Arşiv')}</span>
          <span class="match-score-badge">%${scorePercent} Benzerlik</span>
        </div>
        <p class="alert-diagnostic-text">
          ${escapeHtml(alert.diagnostic_summary)}
        </p>
        ${alert.ai_reasoning ? `
        <div class="alert-ai-reasoning-box">
          <span class="ai-box-icon">🤖</span>
          <span class="ai-box-text">${escapeHtml(alert.ai_reasoning)}</span>
        </div>` : ''}
      </div>

      <div class="alert-footer-row">
        <span class="alert-velocity">📈 ${escapeHtml(alert.trend_velocity)}</span>
        <div class="alert-actions-group">
          <a href="${escapeHtml(alert.twitter_url || 'https://twitter.com')}" target="_blank" rel="noopener noreferrer" class="alert-link-btn" title="Twitter/X arama sonuçlarını yeni sekmede aç">
            🔗 𝕏'te Canlı Gör
          </a>
          <button type="button" class="alert-inspect-btn" data-post="${encodeURIComponent(alert.post_text)}" title="Bu iddiayı kokpite aktar ve bülten hazırla">
            ⚡ Kokpitte İncele
          </button>
        </div>
      </div>
    `;

    // Butona basıldığında tek tıkla kokpite aktarma
    const inspectBtn = card.querySelector(".alert-inspect-btn");
    if (inspectBtn) {
      inspectBtn.addEventListener("click", () => {
        const postText = decodeURIComponent(inspectBtn.getAttribute("data-post"));
        transferToCockpit(postText, alert);
      });
    }

    track.appendChild(card);
  });
}

// ==============================================================================
// Canlı Türkiye TT Listesi & İkili Takip (Arşivde Var / Rutin Temiz)
// ==============================================================================

async function loadLiveTrendsOverview(forceRefresh = false) {
  const trendsView = document.getElementById("radar-trends-view");
  const countBadge = document.getElementById("radar-trends-count");
  if (!trendsView) return;

  if (cachedTrendsData && !forceRefresh) {
    renderLiveTrendsOverview(cachedTrendsData);
    return;
  }

  const formattedCount = totalClaimsCount
    ? `${Number(totalClaimsCount).toLocaleString("tr-TR")}+`
    : "18.448+";

  trendsView.innerHTML = `
    <div class="radar-loading-hint">
      <div class="spinner-small"></div>
      <span>Türkiye 𝕏 gündemi çekiliyor ve ${formattedCount} teyit arşiviyle taranıyor...</span>
    </div>
  `;

  try {
    const res = await fetch(`/api/early-warning/trends${forceRefresh ? '?force_refresh=true' : ''}`);
    if (!res.ok) throw new Error("Gündem verisi alınamadı");
    const data = await res.json();
    cachedTrendsData = data;
    if (countBadge) countBadge.textContent = data.total_trends || 15;
    renderLiveTrendsOverview(data);
  } catch (err) {
    console.error("Gündem çekme hatası:", err);
    trendsView.innerHTML = `
      <div class="radar-loading-hint">
        <span>⚠️ Canlı gündem servisine bağlanılamadı. Lütfen tekrar deneyin.</span>
      </div>
    `;
  }
}

function renderLiveTrendsOverview(data) {
  const trendsView = document.getElementById("radar-trends-view");
  if (!trendsView || !data) return;

  const trends = data.trends || [];
  const matched = trends.filter((t) => t.is_matched);
  const clean = trends.filter((t) => !t.is_matched);

  let html = `
    <div class="trends-summary-bar">
      <div class="trends-stats-group">
        <span class="trends-stat-pill trends-stat-matched">🚨 Arşivde Eşleşme Var: ${data.matched_count}</span>
        <span class="trends-stat-pill trends-stat-clean">🟢 Rutin Gündem (Temiz): ${data.clean_count}</span>
      </div>
      <div class="trends-filters-group">
        <button type="button" class="trend-filter-btn ${activeTrendsFilter === 'all' ? 'active' : ''}" data-filter="all">
          Tümü (${data.total_trends})
        </button>
        <button type="button" class="trend-filter-btn ${activeTrendsFilter === 'matched' ? 'active' : ''}" data-filter="matched">
          🚨 İddia Var (${matched.length})
        </button>
        <button type="button" class="trend-filter-btn ${activeTrendsFilter === 'clean' ? 'active' : ''}" data-filter="clean">
          🟢 Rutin Temiz (${clean.length})
        </button>
      </div>
    </div>
  `;

  // 1. Kısım: Arşivde Eşleşen Gündem Başlıkları
  if ((activeTrendsFilter === "all" || activeTrendsFilter === "matched") && matched.length > 0) {
    html += `
      <div class="trends-section">
        <div class="trends-section-header">
          <h4 class="trends-section-title matched">🚨 Arşivde Eşleşen Gündem Başlıkları (${matched.length})</h4>
          <p class="trends-section-desc">Bu başlıklar altında dolaşıma sokulan haber veya iddialar geçmişte teyit kuruluşları tarafından incelenmiş ve arşive alınmıştır.</p>
        </div>
        <div class="trends-grid">
          ${matched.map(t => renderTrendCardHtml(t)).join("")}
        </div>
      </div>
    `;
  }

  // 2. Kısım: Rutin Gündem (Arşivde Kayıt Yok / Temiz)
  if ((activeTrendsFilter === "all" || activeTrendsFilter === "clean") && clean.length > 0) {
    html += `
      <div class="trends-section">
        <div class="trends-section-header">
          <h4 class="trends-section-title clean">🟢 Rutin Gündem Başlıkları (${clean.length})</h4>
          <p class="trends-section-desc">Bu başlıklar 𝕏 Türkiye gündeminde aktif yer almaktadır ancak teyit arşivinde bunlarla ilişkili kayıtlı dezenformasyon/iddia bulunmamaktadır.</p>
        </div>
        <div class="trends-grid">
          ${clean.map(t => renderTrendCardHtml(t)).join("")}
        </div>
      </div>
    `;
  }

  trendsView.innerHTML = html;

  // Filtreleme butonları dinleyicileri
  trendsView.querySelectorAll(".trend-filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeTrendsFilter = btn.getAttribute("data-filter");
      renderLiveTrendsOverview(cachedTrendsData);
    });
  });

  // Kokpitte İncele / Ara butonları dinleyicileri
  trendsView.querySelectorAll(".trend-inspect-action").forEach((btn) => {
    btn.addEventListener("click", () => {
      const queryStr = decodeURIComponent(btn.getAttribute("data-query") || "");
      const matchedDataRaw = btn.getAttribute("data-matched");
      let matchedObj = null;
      if (matchedDataRaw) {
        try {
          matchedObj = JSON.parse(decodeURIComponent(matchedDataRaw));
        } catch (e) {}
      }

      const alertPayload = matchedObj ? {
        post_text: queryStr,
        source: "X (Twitter)",
        channel: `Trend Topic (${btn.getAttribute("data-topic") || "Gündem"})`,
        similarity_score: matchedObj.score || 0.75,
        matched_institution: matchedObj.source || "Arşiv",
        matched_claim_title: matchedObj.claim_title || queryStr,
        ai_reasoning: matchedObj.reasoning || ""
      } : {
        post_text: queryStr,
        source: "X (Twitter)",
        channel: `Trend Topic (${btn.getAttribute("data-topic") || "Gündem"})`,
        similarity_score: 0,
        matched_institution: "Temiz Gündem",
        matched_claim_title: queryStr
      };

      transferToCockpit(queryStr, alertPayload);
    });
  });
}

function renderTrendCardHtml(trend) {
  const isMatched = trend.is_matched;
  const statusClass = isMatched ? "status-matched" : "status-clean";
  const badgeClass = isMatched ? "badge-matched" : "badge-clean";
  const mInfo = trend.matched_info;

  // Kokpite aktarılacak arama cümlesi:
  const searchTarget = trend.enriched_context || (mInfo ? mInfo.claim_title : trend.clean_topic);

  return `
    <div class="trend-card ${statusClass}">
      <div>
        <div class="trend-card-header">
          <span class="trend-rank-tag">#${trend.rank} Trend</span>
          <span class="trend-status-badge ${badgeClass}">${escapeHtml(trend.badge)}</span>
        </div>
        <div class="trend-topic-name">
          ${escapeHtml(trend.topic)}
        </div>
        ${trend.enriched_context ? `
          <div class="trend-context-text" title="Canlı gündem bağlamı">
            📰 ${escapeHtml(trend.enriched_context)}
          </div>
        ` : ''}

        ${isMatched && mInfo ? `
          <div class="trend-matched-box">
            <div style="display:flex; justify-content:space-between; margin-bottom: 2px;">
              <strong>🎯 ${escapeHtml(mInfo.source)} (${escapeHtml(mInfo.date || '')})</strong>
              <strong style="color: #dc2626;">%${Math.round(mInfo.score * 100)} Benzerlik</strong>
            </div>
            <div style="font-weight:600; margin-bottom:3px; color:var(--text-primary);">
              "${escapeHtml(mInfo.claim_title)}"
            </div>
            ${mInfo.reasoning ? `
              <div style="font-size:0.72rem; opacity: 0.9;">
                ${escapeHtml(mInfo.reasoning)}
              </div>
            ` : ''}
          </div>
        ` : `
          <div style="font-size:0.73rem; color:var(--text-muted); margin-bottom:0.4rem;">
            🟢 Arşivde bu başlıkla örtüşen şüpheli iddia/dezenformasyon saptanmadı.
          </div>
        `}
      </div>

      <div class="trend-card-footer">
        <a href="${escapeHtml(trend.twitter_url)}" target="_blank" rel="noopener noreferrer" class="alert-link-btn" title="𝕏 canlı tweet akışını yeni sekmede aç">
          🔗 𝕏'te Canlı Aç
        </a>
        <button type="button" class="alert-inspect-btn trend-inspect-action"
          data-topic="${escapeHtml(trend.topic)}"
          data-query="${encodeURIComponent(searchTarget)}"
          data-matched="${isMatched && mInfo ? encodeURIComponent(JSON.stringify(mInfo)) : ''}"
          title="Bu konuyu dezenformasyon kokpitinde ayrıntılı incele">
          ⚡ ${isMatched ? 'Kokpitte İncele' : 'Kokpitte Ara'}
        </button>
      </div>
    </div>
  `;
}

function transferToCockpit(postText, alert) {
  const queryInput = document.getElementById("query");
  if (!queryInput) return;

  // Haberin / iddianın gerçek tam metnini aktar (alert.post_text kesin önceliklidir)
  let cleanQuery = (alert && alert.post_text) ? alert.post_text : (postText || "");

  // Eğer metin içinde "X (Twitter) gündeminde ... başlığı altında" gibi dolgu şablon varsa ayıkla
  const matchPattern = cleanQuery.match(/gündeminde\s*['"‘“](.*?)['"’”]\s*başlığı/i);
  if (matchPattern && matchPattern[1]) {
    cleanQuery = matchPattern[1].trim();
  }

  // Tırnak işaretlerini temizle
  cleanQuery = cleanQuery.replace(/^["'“”‘]+|["'“”‘]+$/g, "").trim();

  queryInput.value = cleanQuery;
  
  // Arama formuna pürüzsüz kaydır
  queryInput.scrollIntoView({ behavior: "smooth", block: "center" });
  queryInput.focus();

  // Aramayı otomatik tetikle
  executeSearch(cleanQuery);

  // Analist notuna radar bulgusunu ve AI hakem teşhisini yerleştir
  const analystNoteInput = document.getElementById("analyst-note-input");
  if (analystNoteInput && alert) {
    const aiNote = alert.ai_reasoning ? `\n[AI HAKEM DEĞERLENDİRMESİ]: ${alert.ai_reasoning}` : '';
    analystNoteInput.value = `[ERKEN UYARI RADARI]: Bu iddia ${alert.source} (${alert.channel}) kanallarında tespit edilmiştir.${aiNote}\n[ARŞİV EŞLEŞMESİ]: %${Math.round(alert.similarity_score * 100)} benzerlikle ${alert.matched_institution} arşivindeki '${alert.matched_claim_title}' kaydıyla örtüşmektedir.`;
  }
}

