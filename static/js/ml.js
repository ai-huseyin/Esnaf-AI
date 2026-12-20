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
            <strong>${point.day_name}</strong>
            <span>${point.date}</span>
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
        <article class="reorder-card reorder-card--${item.urgency}">
          <div class="reorder-card-header">
            <div>
              <h3>${item.product_name}</h3>
              <span class="reorder-sku">${item.sku ? `SKU: ${item.sku}` : "SKU yok"}</span>
            </div>
            <span class="stock-badge ${badgeClass}">${item.urgency_label}</span>
          </div>

          <div class="reorder-metrics">
            <div>
              <span>Mevcut Stok</span>
              <strong>${item.current_stock} ${item.unit}</strong>
            </div>
            <div>
              <span>Günlük Hız</span>
              <strong>${item.daily_sales_velocity.toFixed(2)} ${item.unit}/gün</strong>
            </div>
            <div>
              <span>Tükenme Süresi</span>
              <strong>${stockoutText}</strong>
            </div>
            <div>
              <span>Önerilen Sipariş</span>
              <strong class="reorder-qty">${orderText}</strong>
            </div>
          </div>

          <p class="reorder-reason">${item.reason}</p>
        </article>
      `;
    })
    .join("");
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

  await loadUserHeader();
  await Promise.all([loadSalesForecast(false), loadReorderSuggestions()]);
});
