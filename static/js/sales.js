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
  products: [],
  customers: [],
  cart: [], // { product_id, name, unit, unit_price, max_stock, quantity }
  search: "",
  salesOffset: 0,
  salesLimit: 10,
  salesTotal: 0,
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
  const roleBadge = document.getElementById("nav-user-role");
  roleBadge.textContent = data.user.role === "owner" ? "İşletme Sahibi" : "Personel";
}

async function loadProducts() {
  const params = new URLSearchParams({ limit: "60", offset: "0" });
  if (state.search) params.set("search", state.search);
  const data = await apiFetch(`/api/products?${params.toString()}`);
  state.products = data.items || [];
  renderProductGrid();
}

async function loadCustomers() {
  const data = await apiFetch("/api/customers?limit=100&offset=0");
  state.customers = data.items || [];
  const select = document.getElementById("cart-customer");
  const currentVal = select.value;
  select.innerHTML = '<option value="">Perakende / Kayıtsız Müşteri</option>';
  state.customers.forEach((c) => {
    const opt = document.createElement("option");
    opt.value = String(c.id);
    opt.textContent = c.phone ? `${c.full_name} (${c.phone})` : c.full_name;
    select.appendChild(opt);
  });
  if (currentVal) select.value = currentVal;
}

function renderProductGrid() {
  const grid = document.getElementById("pos-product-grid");
  const empty = document.getElementById("pos-products-empty");
  grid.innerHTML = "";

  if (!state.products.length) {
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");

  state.products.forEach((product) => {
    const card = document.createElement("div");
    const isOut = product.stock_quantity <= 0;
    card.className = `pos-product-card${isOut ? " is-out" : ""}`;

    const badgeClass =
      product.stock_status === "critical"
        ? "badge--critical"
        : product.stock_status === "warning"
        ? "badge--warning"
        : "badge--normal";

    card.innerHTML = `
      <div>
        <div class="pos-product-title">${escapeHtml(product.name)}</div>
        <div class="cart-item-sub">${escapeHtml(product.category_name || "Genel")}</div>
      </div>
      <div class="pos-product-meta">
        <span class="pos-product-price">${formatCurrency(product.sale_price)}</span>
        <span class="badge ${badgeClass}">${product.stock_quantity} ${escapeHtml(product.unit)}</span>
      </div>
      <button type="button" class="btn btn-primary btn-sm" ${isOut ? "disabled" : ""}>
        ${isOut ? "Stok Tükendi" : "+ Sepete Ekle"}
      </button>
    `;

    const btn = card.querySelector("button");
    btn.addEventListener("click", () => addToCart(product));
    grid.appendChild(card);
  });
}

function addToCart(product) {
  if (product.stock_quantity <= 0) {
    showToast(`'${product.name}' ürününün stoğu tükenmiş.`, "warning");
    return;
  }
  const existing = state.cart.find((item) => item.product_id === product.id);
  if (existing) {
    if (existing.quantity >= product.stock_quantity) {
      showToast(
        `Yetersiz stok: '${product.name}' ürününden yalnızca ${product.stock_quantity} ${product.unit} mevcut.`,
        "warning"
      );
      return;
    }
    existing.quantity += 1;
  } else {
    state.cart.push({
      product_id: product.id,
      name: product.name,
      unit: product.unit,
      unit_price: Number(product.sale_price),
      max_stock: product.stock_quantity,
      quantity: 1,
    });
  }
  renderCart();
}

function updateCartQty(productId, delta) {
  const item = state.cart.find((c) => c.product_id === productId);
  if (!item) return;

  const nextQty = item.quantity + delta;
  if (nextQty <= 0) {
    state.cart = state.cart.filter((c) => c.product_id !== productId);
  } else if (nextQty > item.max_stock) {
    showToast(
      `Yetersiz stok: '${item.name}' ürününden yalnızca ${item.max_stock} ${item.unit} kaldı.`,
      "warning"
    );
    return;
  } else {
    item.quantity = nextQty;
  }
  renderCart();
}

function renderCart() {
  const emptyEl = document.getElementById("cart-empty");
  const listEl = document.getElementById("cart-items");
  const completeBtn = document.getElementById("btn-complete-sale");

  listEl.innerHTML = "";
  if (!state.cart.length) {
    emptyEl.classList.remove("hidden");
    listEl.classList.add("hidden");
    completeBtn.disabled = true;
  } else {
    emptyEl.classList.add("hidden");
    listEl.classList.remove("hidden");
    completeBtn.disabled = false;

    state.cart.forEach((item) => {
      const row = document.createElement("div");
      row.className = "cart-item";
      const lineTotal = item.unit_price * item.quantity;
      row.innerHTML = `
        <div class="cart-item-info">
          <div class="cart-item-name">${escapeHtml(item.name)}</div>
          <div class="cart-item-sub">${formatCurrency(item.unit_price)} × ${item.quantity} = ${formatCurrency(lineTotal)}</div>
        </div>
        <div class="cart-qty-controls">
          <button type="button" class="qty-btn" data-action="dec">-</button>
          <strong>${item.quantity}</strong>
          <button type="button" class="qty-btn" data-action="inc">+</button>
        </div>
      `;
      row.querySelector('[data-action="dec"]').addEventListener("click", () => updateCartQty(item.product_id, -1));
      row.querySelector('[data-action="inc"]').addEventListener("click", () => updateCartQty(item.product_id, 1));
      listEl.appendChild(row);
    });
  }

  recalculateSummary();
}

function recalculateSummary() {
  const subtotal = state.cart.reduce((sum, item) => sum + item.unit_price * item.quantity, 0);
  const discountInput = document.getElementById("cart-discount");
  const discount = Math.max(0, Number(discountInput.value || 0));
  const finalTotal = Math.max(0, subtotal - discount);

  document.getElementById("cart-subtotal").textContent = formatCurrency(subtotal);
  document.getElementById("cart-discount-display").textContent = formatCurrency(discount);
  document.getElementById("cart-total").textContent = formatCurrency(finalTotal);
}

async function completeSale() {
  if (!state.cart.length) return;
  const btn = document.getElementById("btn-complete-sale");
  setLoading(btn, true);

  try {
    const customerVal = document.getElementById("cart-customer").value;
    const payload = {
      customer_id: customerVal ? Number(customerVal) : null,
      payment_method: document.getElementById("cart-payment-method").value,
      discount_amount: Number(document.getElementById("cart-discount").value || 0),
      note: document.getElementById("cart-note").value.trim() || null,
      items: state.cart.map((item) => ({
        product_id: item.product_id,
        quantity: item.quantity,
      })),
    };

    const created = await apiFetch("/api/sales", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    showToast(`Satış #${created.id} tamamlandı (${formatCurrency(created.final_amount)}).`, "success");
    state.cart = [];
    document.getElementById("cart-discount").value = "0";
    document.getElementById("cart-note").value = "";
    renderCart();
    await Promise.all([loadProducts(), loadSales()]);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function loadSales() {
  const params = new URLSearchParams({
    limit: String(state.salesLimit),
    offset: String(state.salesOffset),
  });
  const data = await apiFetch(`/api/sales?${params.toString()}`);
  state.salesTotal = data.total;
  document.getElementById("sales-revenue-badge").textContent = `Toplam Ciro: ${formatCurrency(data.total_revenue)}`;

  const tbody = document.getElementById("sales-tbody");
  const empty = document.getElementById("sales-empty");
  const wrapper = document.getElementById("sales-table-wrapper");
  tbody.innerHTML = "";

  if (!data.items.length) {
    empty.classList.remove("hidden");
    wrapper.classList.add("hidden");
  } else {
    empty.classList.add("hidden");
    wrapper.classList.remove("hidden");

    data.items.forEach((sale) => {
      const tr = document.createElement("tr");
      const itemCount = sale.items.reduce((acc, i) => acc + i.quantity, 0);
      tr.innerHTML = `
        <td><strong>#${sale.id}</strong></td>
        <td>${formatDateTime(sale.sale_date)}</td>
        <td>${escapeHtml(sale.customer_name || "Perakende")}</td>
        <td><span class="badge badge--normal">${PAYMENT_LABELS[sale.payment_method] || sale.payment_method}</span></td>
        <td>${itemCount} adet</td>
        <td><strong>${formatCurrency(sale.final_amount)}</strong></td>
        <td><button type="button" class="btn btn-secondary btn-sm">Detay</button></td>
      `;
      tr.querySelector("button").addEventListener("click", () => openSaleDetail(sale));
      tbody.appendChild(tr);
    });
  }

  const start = data.total === 0 ? 0 : state.salesOffset + 1;
  const end = Math.min(state.salesOffset + state.salesLimit, data.total);
  document.getElementById("sales-pagination-info").textContent = `${start}-${end} / ${data.total} satış`;
  document.getElementById("btn-sales-prev").disabled = state.salesOffset === 0;
  document.getElementById("btn-sales-next").disabled = state.salesOffset + state.salesLimit >= data.total;
}

function openSaleDetail(sale) {
  document.getElementById("sale-detail-title").textContent = `Satış Fişi #${sale.id}`;
  const body = document.getElementById("sale-detail-body");
  const rowsHtml = sale.items
    .map(
      (item) => `
      <tr>
        <td>${escapeHtml(item.product_name)}</td>
        <td>${item.quantity}</td>
        <td>${formatCurrency(item.unit_price)}</td>
        <td><strong>${formatCurrency(item.line_total)}</strong></td>
      </tr>`
    )
    .join("");

  body.innerHTML = `
    <p class="text-muted" style="margin-bottom: 12px;">
      Tarih: ${formatDateTime(sale.sale_date)} • Müşteri: ${escapeHtml(sale.customer_name || "Perakende")} •
      Ödeme: ${PAYMENT_LABELS[sale.payment_method] || sale.payment_method}
    </p>
    <div class="table-responsive">
      <table class="data-table">
        <thead>
          <tr><th>Ürün</th><th>Adet</th><th>Birim Fiyat</th><th>Toplam</th></tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
    <div class="cart-summary" style="margin-top: 14px;">
      <div class="cart-summary-row"><span>Ara Toplam</span><strong>${formatCurrency(sale.total_amount)}</strong></div>
      <div class="cart-summary-row"><span>İndirim</span><strong>${formatCurrency(sale.discount_amount)}</strong></div>
      <div class="cart-summary-row cart-summary-row--total"><span>Ödenen Tutar</span><strong>${formatCurrency(sale.final_amount)}</strong></div>
    </div>
  `;
  openModal("sale-detail-modal");
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

function bindEvents() {
  document.getElementById("nav-logout-btn").addEventListener("click", () => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    window.location.href = "/login";
  });

  document.getElementById("pos-search-input").addEventListener(
    "input",
    debounce((e) => {
      state.search = e.target.value.trim();
      loadProducts();
    }, 300)
  );

  document.getElementById("btn-clear-cart").addEventListener("click", () => {
    state.cart = [];
    renderCart();
  });

  document.getElementById("cart-discount").addEventListener("input", recalculateSummary);
  document.getElementById("btn-complete-sale").addEventListener("click", completeSale);

  document.getElementById("btn-sales-prev").addEventListener("click", () => {
    state.salesOffset = Math.max(0, state.salesOffset - state.salesLimit);
    loadSales();
  });

  document.getElementById("btn-sales-next").addEventListener("click", () => {
    if (state.salesOffset + state.salesLimit < state.salesTotal) {
      state.salesOffset += state.salesLimit;
      loadSales();
    }
  });

  document.getElementById("btn-quick-customer").addEventListener("click", () => {
    document.getElementById("quick-customer-form").reset();
    openModal("quick-customer-modal");
  });

  document.getElementById("quick-customer-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("qc-submit-btn");
    setLoading(btn, true);
    try {
      const created = await apiFetch("/api/customers", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("qc-name").value.trim(),
          phone: document.getElementById("qc-phone").value.trim() || null,
        }),
      });
      await loadCustomers();
      document.getElementById("cart-customer").value = String(created.id);
      closeModal("quick-customer-modal");
      showToast(`'${created.full_name}' müşteri listesine eklendi.`, "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setLoading(btn, false);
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
    await Promise.all([loadProducts(), loadCustomers(), loadSales()]);
    renderCart();
  } catch (err) {
    showToast(err.message, "error");
  }
}

init();
