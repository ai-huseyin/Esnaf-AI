const TOKEN_STORAGE_KEY = "esnaf_ai_token";

const CATEGORY_LABELS = {
  rent: "Kira",
  utilities: "Fatura",
  supplies: "Tedarik / Mal Alımı",
  salary: "Personel / Maaş",
  tax: "Vergi / SGK",
  marketing: "Pazarlama",
  maintenance: "Bakım / Onarım",
  other: "Diğer",
};

const PAYMENT_LABELS = {
  cash: "Nakit",
  card: "Kart",
  transfer: "Havale / EFT",
  credit: "Veresiye",
};

const state = {
  token: localStorage.getItem(TOKEN_STORAGE_KEY),
  user: null,
  business: null,
  isOwner: false,
  period: "monthly",
  expenseCategory: "",
  expenseSearch: "",
  expenseLimit: 10,
  expenseOffset: 0,
  expenseTotal: 0,
  marginSearch: "",
};

function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast toast--${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 4000);
}

function setLoading(button, isLoading) {
  if (!button) return;
  button.disabled = isLoading;
  button.classList.toggle("is-loading", isLoading);
}

function debounce(fn, delay = 300) {
  let timerId;
  return (...args) => {
    clearTimeout(timerId);
    timerId = setTimeout(() => fn(...args), delay);
  };
}

function formatCurrency(value) {
  return new Intl.NumberFormat("tr-TR", {
    style: "currency",
    currency: "TRY",
    minimumFractionDigits: 2,
  }).format(Number(value || 0));
}

function formatDateTime(isoString) {
  if (!isoString) return "-";
  return new Date(isoString).toLocaleString("tr-TR", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

function formatDateOnly(isoString) {
  if (!isoString) return "-";
  return new Date(isoString).toLocaleDateString("tr-TR");
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

async function apiFetch(url, options = {}) {
  const headers = {
    ...(options.headers || {}),
    Authorization: `Bearer ${state.token}`,
  };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(url, { ...options, headers });
  if (response.status === 401) {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    window.location.href = "/login";
    throw new Error("Oturum süresi doldu.");
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || "İşlem sırasında bir hata oluştu.");
  }
  return data;
}

async function loadSession() {
  if (!state.token) {
    window.location.href = "/login";
    return;
  }

  const me = await apiFetch("/api/auth/me");
  state.user = me.user;
  state.business = me.business;
  state.isOwner = me.user.role === "owner";

  document.getElementById("nav-business-name").textContent = me.business.name;
  document.getElementById("nav-user-name").textContent = me.user.full_name;
  document.getElementById("nav-user-role").textContent = state.isOwner
    ? "İşletme Sahibi"
    : "Personel";

  if (!state.isOwner) {
    document.getElementById("staff-restricted-banner").classList.remove("hidden");
    document.getElementById("finance-kpi-section").classList.add("hidden");
    document.getElementById("owner-insights-panel").classList.add("hidden");
    document.getElementById("owner-tables-section").classList.add("hidden");
  }
}

function renderDelta(elId, changePct, previousValue, invertColor = false) {
  const el = document.getElementById(elId);
  if (!el) return;

  el.classList.remove("kpi-delta--positive", "kpi-delta--negative", "kpi-delta--neutral");

  if (changePct === null || changePct === undefined) {
    el.textContent = `Önceki dönem: ${formatCurrency(previousValue)}`;
    el.classList.add("kpi-delta--neutral");
    return;
  }

  const sign = changePct > 0 ? "+" : "";
  el.textContent = `${sign}%${changePct.toFixed(1)} (Önceki: ${formatCurrency(previousValue)})`;

  if (changePct === 0) {
    el.classList.add("kpi-delta--neutral");
  } else {
    const isGood = invertColor ? changePct < 0 : changePct > 0;
    el.classList.add(isGood ? "kpi-delta--positive" : "kpi-delta--negative");
  }
}

function renderSummary(summary) {
  const p = summary.period_summary;
  document.getElementById("kpi-revenue-label").textContent = `Dönem Geliri (${p.period_label})`;
  document.getElementById("kpi-expense-label").textContent = `Dönem Gideri (${p.period_label})`;
  document.getElementById("kpi-profit-label").textContent = `Net Kâr / Zarar (${p.period_label})`;

  document.getElementById("kpi-revenue").textContent = formatCurrency(p.revenue);
  document.getElementById("kpi-expense").textContent = formatCurrency(p.expenses);
  document.getElementById("kpi-profit").textContent = formatCurrency(p.net_profit);

  renderDelta("kpi-revenue-delta", p.revenue_change_pct, p.previous_revenue, false);
  renderDelta("kpi-expense-delta", p.expense_change_pct, p.previous_expenses, true);
  renderDelta("kpi-profit-delta", p.net_profit_change_pct, p.previous_net_profit, false);

  const profitCard = document.getElementById("kpi-profit-card");
  profitCard.classList.remove("kpi-card--success", "kpi-card--danger");
  profitCard.classList.add(p.net_profit < 0 ? "kpi-card--danger" : "kpi-card--success");

  const anomalyCard = document.getElementById("kpi-anomaly-card");
  const anomalyCount = summary.anomalies.length;
  document.getElementById("kpi-anomaly-count").textContent =
    anomalyCount > 0 ? `${anomalyCount} Anomali` : "Sorun Yok";
  anomalyCard.classList.remove("kpi-card--danger", "kpi-card--success");
  anomalyCard.classList.add(anomalyCount > 0 ? "kpi-card--danger" : "kpi-card--success");

  const badge = document.getElementById("anomaly-status-badge");
  badge.classList.remove("badge--danger", "badge--success");
  if (anomalyCount > 0) {
    badge.classList.add("badge--danger");
    badge.textContent = `${anomalyCount} Uyarı`;
  } else {
    badge.classList.add("badge--success");
    badge.textContent = "Normal";
  }

  const anomalyList = document.getElementById("anomaly-list");
  if (anomalyCount === 0) {
    anomalyList.innerHTML = `
      <div class="empty-state" style="padding: 14px;">
        <p>Olağan dışı harcama artışı tespit edilmedi.</p>
      </div>`;
  } else {
    anomalyList.innerHTML = summary.anomalies
      .map(
        (item) => `
      <div class="anomaly-item ${item.severity === "medium" ? "anomaly-item--medium" : ""}">
        <div class="anomaly-item-head">
          <span>${escapeHtml(item.title)}</span>
          <span>${formatCurrency(item.amount)}</span>
        </div>
        <div class="anomaly-item-reason">${escapeHtml(item.reason)}</div>
      </div>`
      )
      .join("");
  }

  const breakdownList = document.getElementById("category-breakdown-list");
  if (!summary.category_breakdown.length) {
    breakdownList.innerHTML = `
      <div class="empty-state" style="padding: 14px;">
        <p>Bu dönemde henüz gider kaydı bulunmuyor.</p>
      </div>`;
  } else {
    breakdownList.innerHTML = summary.category_breakdown
      .map(
        (cat) => `
      <div class="breakdown-row">
        <div class="breakdown-row-head">
          <span>${escapeHtml(cat.category_label)} (${cat.count})</span>
          <strong>${formatCurrency(cat.total_amount)} (%${cat.percentage.toFixed(1)})</strong>
        </div>
        <div class="breakdown-track">
          <div class="breakdown-fill" style="width: ${Math.min(cat.percentage, 100)}%;"></div>
        </div>
      </div>`
      )
      .join("");
  }

  renderCashFlowLogs(summary.recent_cash_flows || []);
}

function renderCashFlowLogs(logs) {
  const tbody = document.getElementById("cashflow-table-body");
  const emptyEl = document.getElementById("cashflow-empty");
  if (!logs.length) {
    tbody.innerHTML = "";
    emptyEl.classList.remove("hidden");
    return;
  }

  emptyEl.classList.add("hidden");
  tbody.innerHTML = logs
    .map((log) => {
      const isInflow = log.direction === "inflow";
      const badgeClass = isInflow ? "badge--success" : "badge--danger";
      const sign = isInflow ? "+" : "-";
      const amountClass = isInflow ? "text-profit" : "text-loss";
      return `
      <tr>
        <td>${formatDateTime(log.occurred_at)}</td>
        <td>${escapeHtml(log.description)}</td>
        <td><span class="badge ${badgeClass}">${isInflow ? "Giriş" : "Çıkış"}</span></td>
        <td style="text-align: right;" class="${amountClass}">${sign}${formatCurrency(log.amount)}</td>
      </tr>`;
    })
    .join("");
}

function renderProductMargins(data) {
  document.getElementById("kpi-avg-margin").textContent =
    `Ort. ürün marjı: %${Number(data.average_margin_pct || 0).toFixed(1)}`;

  const tbody = document.getElementById("margins-table-body");
  const emptyEl = document.getElementById("margins-empty");

  if (!data.items.length) {
    tbody.innerHTML = "";
    emptyEl.classList.remove("hidden");
    return;
  }

  emptyEl.classList.add("hidden");
  tbody.innerHTML = data.items
    .map((item) => {
      const marginClass = item.margin_pct >= 20 ? "badge--success" : item.margin_pct > 0 ? "badge--warning" : "badge--danger";
      const profitClass = item.total_profit >= 0 ? "text-profit" : "text-loss";
      return `
      <tr>
        <td>
          <strong>${escapeHtml(item.product_name)}</strong>
          ${item.sold_quantity > 0 ? `<div style="font-size:0.78rem;color:var(--text-secondary);">${item.sold_quantity} adet satıldı</div>` : ""}
        </td>
        <td>${formatCurrency(item.cost_price)}</td>
        <td>${formatCurrency(item.sale_price)}</td>
        <td class="${item.unit_profit >= 0 ? "text-profit" : "text-loss"}">${formatCurrency(item.unit_profit)}</td>
        <td><span class="badge ${marginClass}">%${item.margin_pct.toFixed(1)}</span></td>
        <td class="${profitClass}">${formatCurrency(item.total_profit)}</td>
      </tr>`;
    })
    .join("");
}

function renderExpenses(data) {
  state.expenseTotal = data.total;
  const tbody = document.getElementById("expenses-table-body");
  const emptyEl = document.getElementById("expenses-empty");

  if (!data.items.length) {
    tbody.innerHTML = "";
    emptyEl.classList.remove("hidden");
  } else {
    emptyEl.classList.add("hidden");
    tbody.innerHTML = data.items
      .map(
        (exp) => `
      <tr>
        <td>${formatDateOnly(exp.expense_date)}</td>
        <td>
          <strong>${escapeHtml(exp.title)}</strong>
          ${exp.notes ? `<div style="font-size:0.78rem;color:var(--text-secondary);">${escapeHtml(exp.notes)}</div>` : ""}
        </td>
        <td><span class="badge">${escapeHtml(CATEGORY_LABELS[exp.category] || exp.category)}</span></td>
        <td>${escapeHtml(PAYMENT_LABELS[exp.payment_method] || exp.payment_method)}</td>
        <td class="text-loss">-${formatCurrency(exp.amount)}</td>
        <td>${escapeHtml(exp.user_name || "-")}</td>
        <td style="text-align: right;">
          ${
            state.isOwner
              ? `<button type="button" class="btn btn-danger btn-sm" data-delete-expense="${exp.id}">Sil</button>`
              : `<span style="color:var(--text-muted);font-size:0.8rem;">-</span>`
          }
        </td>
      </tr>`
      )
      .join("");
  }

  const start = data.total === 0 ? 0 : state.expenseOffset + 1;
  const end = Math.min(state.expenseOffset + data.items.length, data.total);
  document.getElementById("expenses-pagination-info").textContent =
    `${start}-${end} / ${data.total} kayıt`;

  document.getElementById("btn-exp-prev").disabled = state.expenseOffset === 0;
  document.getElementById("btn-exp-next").disabled =
    state.expenseOffset + state.expenseLimit >= data.total;
}

async function loadExpenses() {
  const params = new URLSearchParams({
    limit: String(state.expenseLimit),
    offset: String(state.expenseOffset),
  });
  if (state.expenseCategory) params.set("category", state.expenseCategory);
  if (state.expenseSearch) params.set("search", state.expenseSearch);

  const data = await apiFetch(`/api/expenses?${params.toString()}`);
  renderExpenses(data);
}

async function loadOwnerAnalytics() {
  if (!state.isOwner) return;

  const marginParams = new URLSearchParams({ limit: "25", offset: "0" });
  if (state.marginSearch) marginParams.set("search", state.marginSearch);

  const [summary, margins] = await Promise.all([
    apiFetch(`/api/finance/summary?period=${state.period}`),
    apiFetch(`/api/finance/margins?${marginParams.toString()}`),
  ]);

  renderSummary(summary);
  renderProductMargins(margins);
}

async function refreshAll() {
  await Promise.all([loadExpenses(), loadOwnerAnalytics()]);
}

function bindEvents() {
  document.getElementById("nav-logout-btn").addEventListener("click", () => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    window.location.href = "/login";
  });

  document.querySelectorAll(".period-tab").forEach((tab) => {
    tab.addEventListener("click", async () => {
      document.querySelectorAll(".period-tab").forEach((t) => t.classList.remove("is-active"));
      tab.classList.add("is-active");
      state.period = tab.dataset.period;
      try {
        await loadOwnerAnalytics();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  const dateInput = document.getElementById("expense-date");
  if (dateInput && !dateInput.value) {
    dateInput.value = new Date().toISOString().slice(0, 10);
  }

  document.getElementById("expense-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btn-save-expense");
    setLoading(btn, true);

    try {
      const title = document.getElementById("expense-title").value.trim();
      const category = document.getElementById("expense-category").value;
      const amount = parseFloat(document.getElementById("expense-amount").value);
      const paymentMethod = document.getElementById("expense-payment-method").value;
      const dateVal = document.getElementById("expense-date").value;
      const notes = document.getElementById("expense-notes").value.trim() || null;

      const payload = {
        title,
        category,
        amount,
        payment_method: paymentMethod,
        notes,
      };
      if (dateVal) {
        payload.expense_date = `${dateVal}T12:00:00Z`;
      }

      await apiFetch("/api/expenses", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      document.getElementById("expense-title").value = "";
      document.getElementById("expense-amount").value = "";
      document.getElementById("expense-notes").value = "";
      state.expenseOffset = 0;

      await refreshAll();
      showToast("Gider kaydı eklendi ve nakit akışı güncellendi.", "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setLoading(btn, false);
    }
  });

  document.getElementById("expenses-table-body").addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-delete-expense]");
    if (!btn) return;
    const expenseId = btn.dataset.deleteExpense;
    if (!confirm("Bu gider kaydını silmek istediğinize emin misiniz?")) return;

    setLoading(btn, true);
    try {
      await apiFetch(`/api/expenses/${expenseId}`, { method: "DELETE" });
      await refreshAll();
      showToast("Gider kaydı silindi.", "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setLoading(btn, false);
    }
  });

  document.getElementById("filter-expense-category").addEventListener("change", async (e) => {
    state.expenseCategory = e.target.value;
    state.expenseOffset = 0;
    try {
      await loadExpenses();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("expense-search-input").addEventListener(
    "input",
    debounce(async (e) => {
      state.expenseSearch = e.target.value.trim();
      state.expenseOffset = 0;
      try {
        await loadExpenses();
      } catch (err) {
        showToast(err.message, "error");
      }
    })
  );

  document.getElementById("margin-search-input").addEventListener(
    "input",
    debounce(async (e) => {
      state.marginSearch = e.target.value.trim();
      try {
        await loadOwnerAnalytics();
      } catch (err) {
        showToast(err.message, "error");
      }
    })
  );

  document.getElementById("btn-exp-prev").addEventListener("click", async () => {
    if (state.expenseOffset === 0) return;
    state.expenseOffset = Math.max(0, state.expenseOffset - state.expenseLimit);
    await loadExpenses();
  });

  document.getElementById("btn-exp-next").addEventListener("click", async () => {
    if (state.expenseOffset + state.expenseLimit >= state.expenseTotal) return;
    state.expenseOffset += state.expenseLimit;
    await loadExpenses();
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  try {
    await loadSession();
    bindEvents();
    await refreshAll();
  } catch (err) {
    showToast(err.message || "Finans verileri yüklenemedi.", "error");
  }
});
