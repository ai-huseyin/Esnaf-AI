const TOKEN_STORAGE_KEY = "esnaf_ai_token";

const chartInstances = {
  salesExpenses: null,
  salesForecast: null,
  categorySales: null,
  customerSegments: null,
};

let allNotifications = [];
let activeNotificationFilter = "all";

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

function translateRole(role) {
  return role === "owner" ? "İşletme Sahibi" : "Personel";
}

function formatCurrency(value) {
  const num = Number(value || 0);
  return `${num.toLocaleString("tr-TR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ₺`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function sanitizeUrl(url) {
  const value = String(url ?? "").trim();
  if ((value.startsWith("/") && !value.startsWith("//")) || /^https?:\/\//i.test(value)) {
    return value;
  }
  return "#";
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

async function loadCurrentUser() {
  const response = await apiFetch("/api/auth/me");
  if (!response || !response.ok) return false;
  const data = await response.json();

  document.getElementById("nav-business-name").textContent = data.business.name;
  document.getElementById("nav-user-name").textContent = data.user.full_name;
  document.getElementById("nav-user-role").textContent = translateRole(data.user.role);

  const isOwner = data.user.role === "owner";
  const reportCard = document.getElementById("report-export-card");
  if (reportCard && !isOwner) {
    reportCard.classList.add("hidden");
  }
  return true;
}

function applyChartDefaults() {
  if (typeof Chart === "undefined") return;
  Chart.defaults.color = "#94a3b8";
  Chart.defaults.borderColor = "rgba(38, 50, 77, 0.7)";
  Chart.defaults.font.family = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif';
}

function formatDeltaText(pct) {
  if (pct === null || pct === undefined) {
    return { text: "Önceki dönem verisi yok", cls: "kpi-delta kpi-delta--neutral" };
  }
  const sign = pct > 0 ? "+" : "";
  const cls =
    pct > 0
      ? "kpi-delta kpi-delta--up"
      : pct < 0
      ? "kpi-delta kpi-delta--down"
      : "kpi-delta kpi-delta--neutral";
  return { text: `Önceki döneme göre ${sign}%${pct.toFixed(1)}`, cls };
}

function renderKPIs(summary) {
  const { kpis, sales_forecast: forecast } = summary;
  document.getElementById("kpi-total-sales").textContent = formatCurrency(kpis.total_sales);
  document.getElementById("kpi-net-profit").textContent = formatCurrency(kpis.net_profit);
  document.getElementById("kpi-critical-stock").textContent = String(kpis.critical_stock_count);
  document.getElementById("kpi-active-customers").textContent = String(kpis.active_customer_count);

  const salesDelta = formatDeltaText(kpis.sales_change_pct);
  const salesChangeEl = document.getElementById("kpi-sales-change");
  salesChangeEl.textContent = salesDelta.text;
  salesChangeEl.className = salesDelta.cls;

  const profitDelta = formatDeltaText(kpis.net_profit_change_pct);
  const profitChangeEl = document.getElementById("kpi-profit-change");
  profitChangeEl.textContent = profitDelta.text;
  profitChangeEl.className = profitDelta.cls;

  document.getElementById("kpi-product-count").textContent =
    `Toplam aktif ürün: ${kpis.total_product_count}`;
  document.getElementById("kpi-forecast-monthly").textContent =
    `Gelecek ay tahmini: ${formatCurrency(forecast.monthly_forecast)}`;

  const emptyEl = document.getElementById("dashboard-empty-state");
  emptyEl.classList.toggle("hidden", !summary.is_empty);
}

function upsertChart(key, canvasId, config) {
  if (typeof Chart === "undefined") return;
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  const existing = chartInstances[key];
  if (existing && existing.config.type === config.type) {
    existing.data = config.data;
    existing.options = config.options;
    existing.update("none");
    return;
  }

  if (existing) {
    existing.destroy();
  }
  chartInstances[key] = new Chart(canvas, config);
}

function renderSalesVsExpensesChart(points) {
  const labels = points.map((p) => p.label);
  const salesData = points.map((p) => p.sales);
  const expensesData = points.map((p) => p.expenses);

  upsertChart("salesExpenses", "chart-sales-expenses", {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Satış (₺)",
          data: salesData,
          backgroundColor: "rgba(14, 165, 233, 0.78)",
          borderColor: "#38bdf8",
          borderWidth: 1,
          borderRadius: 6,
        },
        {
          label: "Gider (₺)",
          data: expensesData,
          backgroundColor: "rgba(239, 68, 68, 0.68)",
          borderColor: "#ef4444",
          borderWidth: 1,
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "top", labels: { boxWidth: 12, usePointStyle: true } },
      },
      scales: {
        y: {
          beginAtZero: true,
          grid: { color: "rgba(38, 50, 77, 0.5)" },
        },
        x: {
          grid: { display: false },
        },
      },
    },
  });
}

function renderSalesForecastChart(forecast) {
  const series = forecast.daily_series || [];
  const labels = series.map((pt) => pt.date.slice(5));
  const values = series.map((pt) => pt.predicted_amount);

  const badge = document.getElementById("forecast-trend-badge");
  const subtitle = document.getElementById("forecast-chart-subtitle");
  if (badge) {
    const dirLabel =
      forecast.trend_direction === "up"
        ? `Yükseliş (+%${Math.abs(forecast.trend_percentage).toFixed(1)})`
        : forecast.trend_direction === "down"
        ? `Düşüş (-%${Math.abs(forecast.trend_percentage).toFixed(1)})`
        : "Stabil";
    badge.textContent = dirLabel;
  }
  if (subtitle) {
    subtitle.textContent = forecast.trend_summary || "Yapay zekâ günlük ciro projeksiyonu";
  }

  upsertChart("salesForecast", "chart-sales-forecast", {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Tahmini Günlük Satış (₺)",
          data: values,
          borderColor: "#22c55e",
          backgroundColor: "rgba(34, 197, 94, 0.16)",
          borderWidth: 2.5,
          fill: true,
          tension: 0.32,
          pointRadius: series.length > 15 ? 2 : 3.5,
          pointBackgroundColor: "#22c55e",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "top", labels: { boxWidth: 12, usePointStyle: true } },
      },
      scales: {
        y: {
          beginAtZero: true,
          grid: { color: "rgba(38, 50, 77, 0.5)" },
        },
        x: {
          grid: { display: false },
          ticks: { maxTicksLimit: 10 },
        },
      },
    },
  });
}

function renderCategorySalesChart(categories) {
  const emptyNote = document.getElementById("category-empty-note");
  const hasData = Array.isArray(categories) && categories.length > 0;
  emptyNote.classList.toggle("hidden", hasData);

  const palette = ["#38bdf8", "#22c55e", "#f59e0b", "#a855f7", "#14b8a6", "#f43f5e", "#64748b"];
  const labels = hasData ? categories.map((c) => c.category_name) : ["Veri Yok"];
  const values = hasData ? categories.map((c) => c.total_amount) : [1];
  const colors = hasData
    ? categories.map((_, idx) => palette[idx % palette.length])
    : ["rgba(100, 116, 139, 0.25)"];

  upsertChart("categorySales", "chart-category-sales", {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          data: values,
          backgroundColor: colors,
          borderColor: "#161f33",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: { position: "right", labels: { boxWidth: 12, usePointStyle: true } },
      },
    },
  });
}

function renderCustomerSegmentsChart(segments) {
  const emptyNote = document.getElementById("segments-empty-note");
  const hasData = segments && segments.total_customers > 0;
  emptyNote.classList.toggle("hidden", hasData);

  const badge = document.getElementById("segments-model-badge");
  if (badge) {
    badge.textContent = segments.model_type === "kmeans" ? "K-Means" : "RFM Kural";
  }

  const summary = segments?.summary || { loyal_count: 0, potential_count: 0, at_risk_count: 0 };
  const values = hasData
    ? [summary.loyal_count, summary.potential_count, summary.at_risk_count]
    : [0, 0, 0];

  upsertChart("customerSegments", "chart-customer-segments", {
    type: "doughnut",
    data: {
      labels: ["Sadık", "Potansiyel", "Riskli"],
      datasets: [
        {
          data: hasData ? values : [1, 1, 1],
          backgroundColor: hasData
            ? ["#22c55e", "#38bdf8", "#ef4444"]
            : ["rgba(100, 116, 139, 0.2)", "rgba(100, 116, 139, 0.2)", "rgba(100, 116, 139, 0.2)"],
          borderColor: "#161f33",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: { position: "right", labels: { boxWidth: 12, usePointStyle: true } },
      },
    },
  });
}

function severityBadge(severity) {
  if (severity === "critical") return { label: "Kritik", cls: "badge-danger" };
  if (severity === "high") return { label: "Yüksek", cls: "badge-warning" };
  if (severity === "medium") return { label: "Orta", cls: "badge-info" };
  return { label: "Bilgi", cls: "badge-neutral" };
}

function typeLabel(type) {
  if (type === "critical_stock") return "Stok";
  if (type === "expense_anomaly") return "Finans";
  if (type === "churn_risk") return "Müşteri";
  return "Sistem";
}

function renderNotifications() {
  const listEl = document.getElementById("notifications-list");
  if (!listEl) return;

  const filtered =
    activeNotificationFilter === "all"
      ? allNotifications
      : allNotifications.filter((n) => n.type === activeNotificationFilter);

  if (filtered.length === 0) {
    listEl.innerHTML =
      '<p class="chart-empty-note">Seçili kategoride aktif uyarı bulunmuyor. İşletmeniz sağlıklı görünüyor.</p>';
    return;
  }

  listEl.innerHTML = filtered
    .map((item) => {
      const sev = severityBadge(item.severity);
      return `
        <article class="notif-item notif-item--${escapeHtml(item.severity)}">
          <div class="notif-item-body">
            <div class="notif-item-meta">
              <span class="${sev.cls}">${sev.label}</span>
              <span class="notif-type-tag">${typeLabel(item.type)}</span>
            </div>
            <strong class="notif-item-title">${escapeHtml(item.title)}</strong>
            <p class="notif-item-message">${escapeHtml(item.message)}</p>
          </div>
          <a href="${escapeHtml(sanitizeUrl(item.action_url))}" class="btn btn-secondary btn-sm notif-action-btn">
            ${escapeHtml(item.action_label)}
          </a>
        </article>
      `;
    })
    .join("");
}

async function loadDashboardData() {
  try {
    const [summaryRes, notifRes] = await Promise.all([
      apiFetch("/api/dashboard/summary"),
      apiFetch("/api/notifications"),
    ]);

    if (summaryRes && summaryRes.ok) {
      const summary = await summaryRes.json();
      renderKPIs(summary);
      renderSalesVsExpensesChart(summary.sales_vs_expenses || []);
      renderSalesForecastChart(summary.sales_forecast || {});
      renderCategorySalesChart(summary.category_sales || []);
      renderCustomerSegmentsChart(summary.customer_segments || {});
    } else if (summaryRes) {
      showToast("Dashboard özeti alınamadı.", "error");
    }

    if (notifRes && notifRes.ok) {
      const notifData = await notifRes.json();
      allNotifications = notifData.items || [];
      document.getElementById("nav-notif-badge").textContent = String(notifData.total_count || 0);
      document.getElementById("notif-pill-critical").textContent = `Kritik: ${notifData.critical_count || 0}`;
      document.getElementById("notif-pill-high").textContent = `Yüksek: ${notifData.high_count || 0}`;
      document.getElementById("notif-pill-medium").textContent = `Orta: ${notifData.medium_count || 0}`;
      renderNotifications();
    }
  } catch {
    showToast("Yönetim paneli verileri yüklenirken hata oluştu.", "error");
  }
}

function initNotificationFilters() {
  const buttons = document.querySelectorAll(".notif-filter-btn");
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      buttons.forEach((b) => b.classList.remove("is-active"));
      btn.classList.add("is-active");
      activeNotificationFilter = btn.dataset.filter || "all";
      renderNotifications();
    });
  });
}

function initReportDates() {
  const startInput = document.getElementById("report-start-date");
  const endInput = document.getElementById("report-end-date");
  if (!startInput || !endInput) return;

  const today = new Date();
  const thirtyDaysAgo = new Date();
  thirtyDaysAgo.setDate(today.getDate() - 29);

  endInput.value = today.toISOString().slice(0, 10);
  startInput.value = thirtyDaysAgo.toISOString().slice(0, 10);
}

async function downloadReport(format) {
  const startInput = document.getElementById("report-start-date");
  const endInput = document.getElementById("report-end-date");
  const btn = document.getElementById(format === "pdf" ? "export-pdf-btn" : "export-excel-btn");
  if (!btn) return;

  const startDate = startInput ? startInput.value : "";
  const endDate = endInput ? endInput.value : "";
  if (startDate && endDate && startDate > endDate) {
    showToast("Başlangıç tarihi bitiş tarihinden büyük olamaz.", "error");
    return;
  }

  const originalText = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Hazırlanıyor...";

  try {
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const endpoint = format === "pdf" ? "/api/reports/pdf" : "/api/reports/excel";
    const response = await apiFetch(`${endpoint}?${params.toString()}`);

    if (!response) return;
    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      showToast(err.detail || "Rapor indirilemedi.", "error");
      return;
    }

    const blob = await response.blob();
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const fallbackName = `esnaf_rapor_${(endDate || new Date().toISOString().slice(0, 10)).replaceAll("-", "")}.${
      format === "pdf" ? "pdf" : "xlsx"
    }`;
    const filename = match ? match[1] : fallbackName;

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);

    showToast(`${format === "pdf" ? "PDF" : "Excel"} raporu indirildi.`, "success");
  } catch {
    showToast("Rapor oluşturulurken bir bağlantı hatası oluştu.", "error");
  } finally {
    btn.disabled = false;
    btn.textContent = originalText;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  applyChartDefaults();
  initReportDates();

  const logoutBtn = document.getElementById("nav-logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", redirectToLogin);
  }

  const refreshBtn = document.getElementById("refresh-dashboard-btn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", async () => {
      await loadDashboardData();
      showToast("Dashboard verileri güncellendi.", "success");
    });
  }

  const pdfBtn = document.getElementById("export-pdf-btn");
  if (pdfBtn) {
    pdfBtn.addEventListener("click", () => downloadReport("pdf"));
  }

  const excelBtn = document.getElementById("export-excel-btn");
  if (excelBtn) {
    excelBtn.addEventListener("click", () => downloadReport("excel"));
  }

  initNotificationFilters();

  document.querySelectorAll(".kpi-card[data-href]").forEach((card) => {
    const navigate = () => {
      const target = sanitizeUrl(card.getAttribute("data-href"));
      if (target && target !== "#") {
        window.location.href = target;
      }
    };
    card.addEventListener("click", navigate);
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        navigate();
      }
    });
  });

  const ok = await loadCurrentUser();
  if (ok) {
    await loadDashboardData();
  }
});
