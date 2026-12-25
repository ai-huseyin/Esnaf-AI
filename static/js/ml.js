const TOKEN_STORAGE_KEY = "esnaf_ai_token";

function getToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

function redirectToLogin() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  window.location.href = "/";
}

function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast toast--${type}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.remove();
  }, 4000);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatCurrency(value) {
  const num = Number(value || 0);
  return `${num.toLocaleString("tr-TR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ₺`;
}

function translateRole(role) {
  return role === "owner" ? "İşletme Sahibi" : "Personel";
}

async function apiFetch(url, options = {}) {
  const token = getToken();
  if (!token) {
    redirectToLogin();
    return null;
  }

  const headers = {
    Authorization: `Bearer ${token}`,
    ...(options.headers || {}),
  };
  const response = await fetch(url, { ...options, headers });
  if (response.status === 401) {
    redirectToLogin();
    return null;
  }
  return response;
}

async function loadUserHeader() {
  const response = await apiFetch("/api/auth/me");
  if (!response || !response.ok) return;
  const data = await response.json();

  document.getElementById("nav-business-name").textContent = data.business.name;
  document.getElementById("nav-user-name").textContent = data.user.full_name;
  document.getElementById("nav-user-role").textContent = translateRole(data.user.role);
}

function renderForecast(data) {
  document.getElementById("kpi-daily-forecast").textContent = formatCurrency(data.daily_forecast);
  document.getElementById("kpi-weekly-forecast").textContent = formatCurrency(data.weekly_forecast);
  document.getElementById("kpi-monthly-forecast").textContent = formatCurrency(data.monthly_forecast);

  const modelSourceEl = document.getElementById("kpi-model-source");
  if (data.is_fallback) {
    modelSourceEl.textContent = "Mod: İstatistiksel Yedek";
  } else {
    modelSourceEl.textContent = data.model_cached
      ? "Mod: Önbellekli Ridge Regresyon"
      : "Mod: Yeni Eğitilen Ridge Modeli";
  }

  document.getElementById("kpi-training-days").textContent = `Eğitim verisi: ${data.training_days} gün`;

  const maeEl = document.getElementById("kpi-metrics-mae");
  const rmseEl = document.getElementById("kpi-metrics-rmse");
  if (data.mae !== null && data.rmse !== null) {
    maeEl.textContent = `MAE: ${formatCurrency(data.mae)}`;
    rmseEl.textContent = `RMSE: ${formatCurrency(data.rmse)}`;
  } else {
    maeEl.textContent = "MAE: Bekleniyor";
    rmseEl.textContent = "RMSE: En az 7 günlük veri gerekir";
  }

  const trendEl = document.getElementById("kpi-trend-summary");
  const trendBadge = document.getElementById("trend-badge");
  const sign = data.trend_percentage > 0 ? "+" : "";
  trendEl.textContent = `Trend: ${sign}%${data.trend_percentage.toFixed(1)}`;
  trendBadge.className =
    data.trend_direction === "up"
      ? "badge-success"
      : data.trend_direction === "down"
        ? "badge-warning"
        : "badge-muted";
  trendBadge.textContent =
    data.trend_direction === "up"
      ? "Yükseliş"
      : data.trend_direction === "down"
        ? "Düşüş"
        : "Dengeli";

  const banner = document.getElementById("ml-info-banner");
  const bannerTitle = document.getElementById("ml-info-title");
  const bannerMsg = document.getElementById("ml-info-message");
  if (data.is_fallback) {
    bannerTitle.textContent = "Yetersiz Geçmiş Veri — Güvenli Tahmin Modu";
    bannerMsg.textContent = data.message;
    banner.classList.remove("hidden");
  } else {
    banner.classList.add("hidden");
  }

  document.getElementById("seasonal-trend-text").textContent = data.trend_summary;
  document.getElementById("seasonal-peak-day").textContent = data.seasonal_insights.peak_day || "-";
  document.getElementById("seasonal-lowest-day").textContent = data.seasonal_insights.lowest_day || "-";
  document.getElementById("seasonal-weekend-share").textContent = `%${data.seasonal_insights.weekend_share_percent.toFixed(1)}`;
  document.getElementById("seasonal-summary-text").textContent = data.seasonal_insights.summary;

  const seriesContainer = document.getElementById("forecast-series-list");
  if (!data.daily_series || data.daily_series.length === 0) {
    seriesContainer.innerHTML = '<div class="empty-state">Günlük tahmin serisi oluşturulamadı.</div>';
    return;
  }

  const maxAmount = Math.max(...data.daily_series.map((p) => p.predicted_amount), 1);
  seriesContainer.innerHTML = data.daily_series
    .map((point) => {
      const widthPct = Math.max(4, Math.round((point.predicted_amount / maxAmount) * 100));
      return `
        <div class="forecast-row">
          <div class="forecast-row-meta">
            <strong>${escapeHtml(point.day_name)}</strong>
            <span>${escapeHtml(point.date)}</span>
          </div>
          <div class="forecast-bar-track">
            <div class="forecast-bar-fill" style="width: ${widthPct}%"></div>
          </div>
          <div class="forecast-row-value">${formatCurrency(point.predicted_amount)}</div>
        </div>
      `;
    })
    .join("");
}

function renderReorderSuggestions(data) {
  document.getElementById("reorder-subtitle").textContent = data.message;
  document.getElementById("count-critical").textContent = String(data.critical_count);
  document.getElementById("count-warning").textContent = String(data.warning_count);
  document.getElementById("count-normal").textContent = String(data.normal_count);

  const grid = document.getElementById("reorder-cards-grid");
  if (!data.items || data.items.length === 0) {
    grid.innerHTML = '<div class="empty-state">Henüz aktif ürün bulunmuyor. Ürünler &amp; Stok sayfasından ürün ekleyebilirsiniz.</div>';
    return;
  }

  grid.innerHTML = data.items
    .map((item) => {
      const badgeClass =
        item.urgency === "critical"
          ? "stock-badge--critical"
          : item.urgency === "warning"
            ? "stock-badge--warning"
            : "stock-badge--normal";

      const stockoutText =
        item.days_until_stockout !== null
          ? `${item.days_until_stockout.toFixed(1)} gün`
          : "Satış yok";

      const orderText =
        item.recommended_order_quantity > 0
          ? `${item.recommended_order_quantity} ${item.unit}`
          : "Sipariş gerekmiyor";

      return `
        <article class="reorder-card reorder-card--${escapeHtml(item.urgency)}">
          <div class="reorder-card-header">
            <div>
              <h3>${escapeHtml(item.product_name)}</h3>
              <span class="reorder-sku">${item.sku ? `SKU: ${escapeHtml(item.sku)}` : "SKU yok"}</span>
            </div>
            <span class="stock-badge ${badgeClass}">${escapeHtml(item.urgency_label)}</span>
          </div>

          <div class="reorder-metrics">
            <div>
              <span>Mevcut Stok</span>
              <strong>${escapeHtml(item.current_stock)} ${escapeHtml(item.unit)}</strong>
            </div>
            <div>
              <span>Günlük Hız</span>
              <strong>${item.daily_sales_velocity.toFixed(2)} ${escapeHtml(item.unit)}/gün</strong>
            </div>
            <div>
              <span>Tükenme Süresi</span>
              <strong>${escapeHtml(stockoutText)}</strong>
            </div>
            <div>
              <span>Önerilen Sipariş</span>
              <strong class="reorder-qty">${escapeHtml(orderText)}</strong>
            </div>
          </div>

          <p class="reorder-reason">${escapeHtml(item.reason)}</p>
        </article>
      `;
    })
    .join("");
}

function renderCustomerSegments(data) {
  document.getElementById("segments-subtitle").textContent = data.message;
  document.getElementById("seg-count-loyal").textContent = String(data.summary.loyal_count);
  document.getElementById("seg-count-potential").textContent = String(data.summary.potential_count);
  document.getElementById("seg-count-at-risk").textContent = String(data.summary.at_risk_count);

  const listEl = document.getElementById("customer-segments-list");
  if (!data.customers || data.customers.length === 0) {
    listEl.innerHTML = '<div class="empty-state">Henüz aktif müşteri kaydı bulunmuyor.</div>';
    return;
  }

  listEl.innerHTML = data.customers
    .map((c) => {
      const badgeClass =
        c.segment === "loyal"
          ? "stock-badge--normal"
          : c.segment === "potential"
            ? "stock-badge--warning"
            : "stock-badge--critical";
      return `
        <article class="customer-ml-card">
          <div class="customer-ml-card-top">
            <div>
              <strong>${escapeHtml(c.full_name)}</strong>
              <div class="customer-ml-meta">${escapeHtml(c.phone || "Telefon yok")}</div>
            </div>
            <span class="stock-badge ${badgeClass}">${escapeHtml(c.segment_label)}</span>
          </div>
          <div class="customer-ml-meta">${escapeHtml(c.rfm_summary)}</div>
        </article>
      `;
    })
    .join("");
}

function renderChurnRisk(data) {
  document.getElementById("churn-subtitle").textContent = data.message;
  document.getElementById("churn-count-high").textContent = String(data.high_risk_count);
  document.getElementById("churn-count-medium").textContent = String(data.medium_risk_count);
  document.getElementById("churn-count-low").textContent = String(data.low_risk_count);

  const listEl = document.getElementById("churn-risk-list");
  if (!data.items || data.items.length === 0) {
    listEl.innerHTML = '<div class="empty-state">Churn analizi için aktif müşteri bulunmuyor.</div>';
    return;
  }

  listEl.innerHTML = data.items
    .map((item) => {
      const badgeClass =
        item.risk_level === "high"
          ? "stock-badge--critical"
          : item.risk_level === "medium"
            ? "stock-badge--warning"
            : "stock-badge--normal";
      const pct = Math.round(item.churn_score * 100);
      return `
        <article class="customer-ml-card">
          <div class="customer-ml-card-top">
            <div>
              <strong>${escapeHtml(item.full_name)}</strong>
              <div class="customer-ml-meta">Son alışveriş: ${escapeHtml(item.recency_days)} gün önce • ${escapeHtml(item.frequency)} işlem</div>
            </div>
            <span class="stock-badge ${badgeClass}">${escapeHtml(item.risk_label)} (%${pct})</span>
          </div>
          <div class="churn-bar-track">
            <div class="churn-bar-fill churn-bar-fill--${escapeHtml(item.risk_level)}" style="width: ${Math.max(4, pct)}%"></div>
          </div>
          <div class="customer-ml-meta"><strong>Öneri:</strong> ${escapeHtml(item.recommended_action)}</div>
          <div class="campaign-box">
            <span>${escapeHtml(item.campaign_message)}</span>
            <button
              type="button"
              class="btn btn-secondary btn-sm copy-campaign-btn"
              data-message="${escapeHtml(item.campaign_message)}"
              style="align-self: flex-start;"
            >
              Mesajı Kopyala
            </button>
          </div>
        </article>
      `;
    })
    .join("");

  listEl.querySelectorAll(".copy-campaign-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.getAttribute("data-message") || "";
      try {
        await navigator.clipboard.writeText(text);
        showToast("Kampanya mesajı panoya kopyalandı.", "success");
      } catch {
        showToast("Panoya kopyalama başarısız oldu.", "error");
      }
    });
  });
}

async function loadCustomerSegments(retrain = false) {
  const response = await apiFetch(`/api/ml/customer-segments?retrain=${retrain ? "true" : "false"}`);
  if (!response) return;
  const data = await response.json();
  if (!response.ok) {
    showToast(data.detail || "Müşteri segmentasyonu yüklenemedi.", "error");
    return;
  }
  renderCustomerSegments(data);
  if (retrain) {
    showToast("Müşteri segmentasyonu güncellendi.", "success");
  }
}

async function loadChurnRisk(retrain = false) {
  const response = await apiFetch(`/api/ml/churn-risk?retrain=${retrain ? "true" : "false"}`);
  if (!response) return;
  const data = await response.json();
  if (!response.ok) {
    showToast(data.detail || "Churn risk analizi yüklenemedi.", "error");
    return;
  }
  renderChurnRisk(data);
  if (retrain) {
    showToast("Churn risk skorları güncellendi.", "success");
  }
}

function renderPriceSimulation(data) {
  document.getElementById("sim-res-price").textContent =
    `${formatCurrency(data.current_price)} → ${formatCurrency(data.simulated_price)}`;
  document.getElementById("sim-res-cost").textContent =
    `Maliyet: ${formatCurrency(data.cost_price)} | Marj: %${data.simulated_margin_percent.toFixed(1)}`;

  document.getElementById("sim-res-units").textContent =
    `${data.estimated_monthly_units} ${data.unit}/ay`;
  const unitSign = data.unit_change_percent > 0 ? "+" : "";
  document.getElementById("sim-res-units-delta").textContent =
    `Mevcut: ${data.current_monthly_units} (${unitSign}%${data.unit_change_percent.toFixed(1)})`;

  document.getElementById("sim-res-revenue").textContent = formatCurrency(data.estimated_monthly_revenue);
  document.getElementById("sim-res-revenue-prev").textContent =
    `Mevcut: ${formatCurrency(data.current_monthly_revenue)}`;

  document.getElementById("sim-res-profit").textContent = formatCurrency(data.estimated_monthly_profit);
  const profitSign = data.profit_change_amount > 0 ? "+" : "";
  document.getElementById("sim-res-profit-delta").textContent =
    `Fark: ${profitSign}${formatCurrency(data.profit_change_amount)} (${profitSign}%${data.profit_change_percent.toFixed(1)})`;

  const alertBox = document.getElementById("sim-below-cost-alert");
  if (data.is_below_cost) {
    document.getElementById("sim-below-cost-text").textContent = data.recommendation;
    alertBox.classList.remove("hidden");
  } else {
    alertBox.classList.add("hidden");
  }

  document.getElementById("sim-recommendation").textContent = data.recommendation;
}

let simDebounceTimer = null;

function schedulePriceSimulation() {
  clearTimeout(simDebounceTimer);
  simDebounceTimer = setTimeout(runPriceSimulation, 150);
}

async function runPriceSimulation() {
  const productId = Number(document.getElementById("sim-product-select").value);
  if (!productId) return;

  const pct = Number(document.getElementById("sim-price-input").value || 0);
  const elasticity = Number(document.getElementById("sim-elasticity-select").value || -1.2);

  const response = await apiFetch("/api/ml/price-simulation", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      product_id: productId,
      price_change_percent: pct,
      elasticity,
      lookback_days: 30,
    }),
  });
  if (!response) return;
  const data = await response.json();
  if (!response.ok) {
    showToast(data.detail || "Fiyat simülasyonu hesaplanamadı.", "error");
    return;
  }
  renderPriceSimulation(data);
}

async function loadSimulationProducts() {
  const select = document.getElementById("sim-product-select");
  const response = await apiFetch("/api/products?limit=100");
  if (!response || !response.ok) {
    select.innerHTML = '<option value="">Ürünler yüklenemedi</option>';
    return;
  }
  const data = await response.json();
  const products = (data.items || []).filter((p) => p.is_active);
  if (products.length === 0) {
    select.innerHTML = '<option value="">Aktif ürün bulunmuyor</option>';
    document.getElementById("sim-recommendation").textContent =
      "Simülasyon için önce Ürünler & Stok sayfasından aktif ürün ekleyin.";
    return;
  }

  select.innerHTML = products
    .map(
      (p) =>
        `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)} (${escapeHtml(formatCurrency(p.sale_price))})</option>`
    )
    .join("");
  await runPriceSimulation();
}

async function loadSalesForecast(retrain = false) {
  const response = await apiFetch(`/api/ml/sales-forecast?retrain=${retrain ? "true" : "false"}`);
  if (!response) return;
  const data = await response.json();
  if (!response.ok) {
    showToast(data.detail || "Satış tahmini yüklenemedi.", "error");
    return;
  }
  renderForecast(data);
  if (retrain) {
    showToast("Satış tahmini modeli güncel verilerle yeniden eğitildi.", "success");
  }
}

async function loadReorderSuggestions() {
  const lookback = document.getElementById("lookback-select").value;
  const coverage = document.getElementById("coverage-select").value;
  const response = await apiFetch(
    `/api/ml/reorder-suggestions?lookback_days=${lookback}&target_coverage_days=${coverage}`
  );
  if (!response) return;
  const data = await response.json();
  if (!response.ok) {
    showToast(data.detail || "Sipariş önerileri yüklenemedi.", "error");
    return;
  }
  renderReorderSuggestions(data);
}

document.addEventListener("DOMContentLoaded", async () => {
  if (!getToken()) {
    redirectToLogin();
    return;
  }

  document.getElementById("nav-logout-btn").addEventListener("click", redirectToLogin);
  document.getElementById("retrain-btn").addEventListener("click", () => loadSalesForecast(true));
  document.getElementById("lookback-select").addEventListener("change", loadReorderSuggestions);
  document.getElementById("coverage-select").addEventListener("change", loadReorderSuggestions);

  document.getElementById("retrain-segments-btn").addEventListener("click", () => loadCustomerSegments(true));
  document.getElementById("retrain-churn-btn").addEventListener("click", () => loadChurnRisk(true));

  const rangeEl = document.getElementById("sim-price-range");
  const inputEl = document.getElementById("sim-price-input");
  rangeEl.addEventListener("input", () => {
    inputEl.value = rangeEl.value;
    schedulePriceSimulation();
  });
  inputEl.addEventListener("input", () => {
    const clamped = Math.max(-50, Math.min(100, Number(inputEl.value || 0)));
    rangeEl.value = String(clamped);
    schedulePriceSimulation();
  });
  document.getElementById("sim-product-select").addEventListener("change", runPriceSimulation);
  document.getElementById("sim-elasticity-select").addEventListener("change", runPriceSimulation);

  await loadUserHeader();
  await Promise.all([
    loadSalesForecast(false),
    loadReorderSuggestions(),
    loadCustomerSegments(false),
    loadChurnRisk(false),
    loadSimulationProducts(),
  ]);
});
