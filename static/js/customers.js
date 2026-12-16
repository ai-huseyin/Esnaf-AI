const TOKEN_STORAGE_KEY = "esnaf_ai_token";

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
  customers: [],
  search: "",
  limit: 12,
  offset: 0,
  total: 0,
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

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("is-open");
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("is-open");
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

async function loadCurrentUser() {
  const data = await apiFetch("/api/auth/me");
  state.user = data.user;
  state.business = data.business;
  document.getElementById("nav-business-name").textContent = data.business.name;
  document.getElementById("nav-user-name").textContent = data.user.full_name;
  document.getElementById("nav-user-role").textContent =
    data.user.role === "owner" ? "İşletme Sahibi" : "Personel";
}

async function loadCustomers() {
  const params = new URLSearchParams({
    limit: String(state.limit),
    offset: String(state.offset),
  });
  if (state.search) params.set("search", state.search);

  const data = await apiFetch(`/api/customers?${params.toString()}`);
  state.customers = data.items || [];
  state.total = data.total || 0;

  renderCustomers();
}

function renderCustomers() {
  const tbody = document.getElementById("customers-tbody");
  const empty = document.getElementById("customers-empty");
  const wrapper = document.getElementById("customers-table-wrapper");
  tbody.innerHTML = "";

  const totalOrders = state.customers.reduce((acc, c) => acc + c.purchase_count, 0);
  const totalRevenue = state.customers.reduce((acc, c) => acc + Number(c.total_spent || 0), 0);

  document.getElementById("kpi-customer-total").textContent = String(state.total);
  document.getElementById("kpi-customer-orders").textContent = String(totalOrders);
  document.getElementById("kpi-customer-revenue").textContent = formatCurrency(totalRevenue);

  if (!state.customers.length) {
    empty.classList.remove("hidden");
    wrapper.classList.add("hidden");
  } else {
    empty.classList.add("hidden");
    wrapper.classList.remove("hidden");

    const isOwner = state.user && state.user.role === "owner";

    state.customers.forEach((customer) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>
          <strong>${escapeHtml(customer.full_name)}</strong>
          ${customer.notes ? `<div class="text-muted">${escapeHtml(customer.notes)}</div>` : ""}
        </td>
        <td>
          <div>${escapeHtml(customer.phone || "-")}</div>
          ${customer.email ? `<div class="text-muted">${escapeHtml(customer.email)}</div>` : ""}
        </td>
        <td><span class="badge badge--normal">${customer.purchase_count} işlem</span></td>
        <td><strong>${formatCurrency(customer.total_spent)}</strong></td>
        <td>${formatDateTime(customer.last_purchase_at)}</td>
        <td>
          <div class="table-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-action="history">Geçmiş</button>
            <button type="button" class="btn btn-secondary btn-sm" data-action="edit">Düzenle</button>
            ${
              isOwner
                ? '<button type="button" class="btn btn-danger btn-sm" data-action="delete">Sil</button>'
                : ""
            }
          </div>
        </td>
      `;

      tr.querySelector('[data-action="history"]').addEventListener("click", () =>
        openHistoryModal(customer.id)
      );
      tr.querySelector('[data-action="edit"]').addEventListener("click", () =>
        openEditModal(customer)
      );
      const deleteBtn = tr.querySelector('[data-action="delete"]');
      if (deleteBtn) {
        deleteBtn.addEventListener("click", () => deleteCustomer(customer));
      }
      tbody.appendChild(tr);
    });
  }

  const start = state.total === 0 ? 0 : state.offset + 1;
  const end = Math.min(state.offset + state.limit, state.total);
  document.getElementById("customers-pagination-info").textContent = `${start}-${end} / ${state.total} müşteri`;
  document.getElementById("btn-cust-prev").disabled = state.offset === 0;
  document.getElementById("btn-cust-next").disabled = state.offset + state.limit >= state.total;
}

function openCreateModal() {
  document.getElementById("customer-modal-title").textContent = "Yeni Müşteri Ekle";
  document.getElementById("customer-form").reset();
  document.getElementById("customer-id").value = "";
  openModal("customer-modal");
}

function openEditModal(customer) {
  document.getElementById("customer-modal-title").textContent = "Müşteri Bilgilerini Düzenle";
  document.getElementById("customer-id").value = String(customer.id);
  document.getElementById("customer-full-name").value = customer.full_name || "";
  document.getElementById("customer-phone").value = customer.phone || "";
  document.getElementById("customer-email").value = customer.email || "";
  document.getElementById("customer-notes").value = customer.notes || "";
  openModal("customer-modal");
}

async function saveCustomer(e) {
  e.preventDefault();
  const btn = document.getElementById("customer-submit-btn");
  setLoading(btn, true);

  const customerId = document.getElementById("customer-id").value;
  const payload = {
    full_name: document.getElementById("customer-full-name").value.trim(),
    phone: document.getElementById("customer-phone").value.trim() || null,
    email: document.getElementById("customer-email").value.trim() || null,
    notes: document.getElementById("customer-notes").value.trim() || null,
  };

  try {
    if (customerId) {
      await apiFetch(`/api/customers/${customerId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showToast("Müşteri bilgileri güncellendi.", "success");
    } else {
      await apiFetch("/api/customers", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Yeni müşteri eklendi.", "success");
    }
    closeModal("customer-modal");
    await loadCustomers();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function deleteCustomer(customer) {
  if (!window.confirm(`'${customer.full_name}' müşterisini silmek istediğinize emin misiniz?`)) {
    return;
  }
  try {
    await apiFetch(`/api/customers/${customer.id}`, { method: "DELETE" });
    showToast("Müşteri kaydı silindi.", "success");
    await loadCustomers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openHistoryModal(customerId) {
  const body = document.getElementById("history-modal-body");
  body.innerHTML = '<p class="text-muted">Alışveriş geçmişi yükleniyor...</p>';
  openModal("history-modal");

  try {
    const data = await apiFetch(`/api/customers/${customerId}/history?limit=15&offset=0`);
    document.getElementById("history-modal-title").textContent = `${data.customer.full_name} — Alışveriş Geçmişi`;

    const favHtml = data.favorite_products.length
      ? data.favorite_products
          .map(
            (p) =>
              `<span class="favorite-chip">${escapeHtml(p.product_name)} (${p.total_quantity} adet • ${formatCurrency(p.total_spent)})</span>`
          )
          .join("")
      : '<span class="text-muted">Henüz tercih edilen ürün verisi yok.</span>';

    const salesHtml = data.sales.length
      ? data.sales
          .map((sale) => {
            const itemsSummary = sale.items
              .map((i) => `${escapeHtml(i.product_name)} ×${i.quantity}`)
              .join(", ");
            return `
              <tr>
                <td><strong>#${sale.id}</strong></td>
                <td>${formatDateTime(sale.sale_date)}</td>
                <td>${itemsSummary}</td>
                <td>${PAYMENT_LABELS[sale.payment_method] || sale.payment_method}</td>
                <td><strong>${formatCurrency(sale.final_amount)}</strong></td>
              </tr>`;
          })
          .join("")
      : '<tr><td colspan="5" class="text-muted">Bu müşteriye ait satış kaydı henüz yok.</td></tr>';

    body.innerHTML = `
      <div style="margin-bottom: 14px;">
        <strong>Toplam İşlem:</strong> ${data.customer.purchase_count} &nbsp;|&nbsp;
        <strong>Toplam Harcama:</strong> ${formatCurrency(data.customer.total_spent)}
      </div>
      <div style="margin-bottom: 16px;">
        <strong>En Çok Tercih Edilen Ürünler</strong>
        <div class="favorite-chips">${favHtml}</div>
      </div>
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr><th>Fiş</th><th>Tarih</th><th>Ürünler</th><th>Ödeme</th><th>Tutar</th></tr>
          </thead>
          <tbody>${salesHtml}</tbody>
        </table>
      </div>
    `;
  } catch (err) {
    body.innerHTML = `<p class="text-muted">${escapeHtml(err.message)}</p>`;
  }
}

function bindEvents() {
  document.getElementById("nav-logout-btn").addEventListener("click", () => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    window.location.href = "/login";
  });

  document.getElementById("btn-new-customer").addEventListener("click", openCreateModal);
  document.getElementById("btn-empty-new-customer").addEventListener("click", openCreateModal);
  document.getElementById("customer-form").addEventListener("submit", saveCustomer);

  document.getElementById("customer-search-input").addEventListener(
    "input",
    debounce((e) => {
      state.search = e.target.value.trim();
      state.offset = 0;
      loadCustomers();
    }, 300)
  );

  document.getElementById("btn-reset-customer-search").addEventListener("click", () => {
    document.getElementById("customer-search-input").value = "";
    state.search = "";
    state.offset = 0;
    loadCustomers();
  });

  document.getElementById("btn-cust-prev").addEventListener("click", () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadCustomers();
  });

  document.getElementById("btn-cust-next").addEventListener("click", () => {
    if (state.offset + state.limit < state.total) {
      state.offset += state.limit;
      loadCustomers();
    }
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });
}

async function init() {
  if (!state.token) {
    window.location.href = "/login";
    return;
  }
  bindEvents();
  try {
    await loadCurrentUser();
    await loadCustomers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

init();
