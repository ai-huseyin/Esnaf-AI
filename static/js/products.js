const TOKEN_STORAGE_KEY = "esnaf_ai_token";

const state = {
  token: localStorage.getItem(TOKEN_STORAGE_KEY),
  user: null,
  business: null,
  categories: [],
  products: [],
  limit: 12,
  offset: 0,
  total: 0,
  search: "",
  categoryId: "",
  stockStatus: "",
};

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

function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) modal.classList.add("is-open");
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) modal.classList.remove("is-open");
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

async function initSession() {
  if (!state.token) {
    window.location.href = "/login";
    return false;
  }

  try {
    const data = await apiFetch("/api/auth/me");
    state.user = data.user;
    state.business = data.business;

    document.getElementById("nav-business-name").textContent = data.business.name;
    document.getElementById("nav-user-name").textContent = data.user.full_name;
    document.getElementById("nav-user-role").textContent =
      data.user.role === "owner" ? "İşletme Sahibi" : "Personel";
    return true;
  } catch {
    return false;
  }
}

async function loadCategories() {
  const data = await apiFetch("/api/categories?limit=200");
  state.categories = data.items || [];

  const filterSelect = document.getElementById("filter-category");
  const formSelect = document.getElementById("product-category");
  const currentFilter = filterSelect.value;

  filterSelect.innerHTML = '<option value="">Tüm Kategoriler</option>';
  formSelect.innerHTML = '<option value="">Kategorisiz</option>';

  state.categories.forEach((cat) => {
    const opt1 = document.createElement("option");
    opt1.value = String(cat.id);
    opt1.textContent = cat.name;
    filterSelect.appendChild(opt1);

    const opt2 = document.createElement("option");
    opt2.value = String(cat.id);
    opt2.textContent = cat.name;
    formSelect.appendChild(opt2);
  });

  if (currentFilter) filterSelect.value = currentFilter;
  renderCategoryList();
}

function renderCategoryList() {
  const list = document.getElementById("category-list");
  list.innerHTML = "";

  if (!state.categories.length) {
    const empty = document.createElement("p");
    empty.className = "card-subtitle";
    empty.textContent = "Henüz kategori eklenmemiş.";
    list.appendChild(empty);
    return;
  }

  state.categories.forEach((cat) => {
    const item = document.createElement("div");
    item.className = "category-item";

    const info = document.createElement("div");
    const nameEl = document.createElement("strong");
    nameEl.textContent = cat.name;
    info.appendChild(nameEl);

    if (cat.description) {
      const descEl = document.createElement("div");
      descEl.style.fontSize = "0.8rem";
      descEl.style.color = "var(--text-secondary)";
      descEl.textContent = cat.description;
      info.appendChild(descEl);
    }

    item.appendChild(info);

    if (state.user?.role === "owner") {
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-danger btn-sm";
      delBtn.textContent = "Sil";
      delBtn.addEventListener("click", () => handleDeleteCategory(cat.id, cat.name));
      item.appendChild(delBtn);
    }

    list.appendChild(item);
  });
}

async function handleDeleteCategory(categoryId, name) {
  if (!confirm(`"${name}" kategorisini silmek istediğinize emin misiniz?`)) return;
  try {
    await apiFetch(`/api/categories/${categoryId}`, { method: "DELETE" });
    showToast("Kategori silindi.", "success");
    await loadCategories();
    await loadProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function buildStatusBadge(status, stockQuantity) {
  const badge = document.createElement("span");
  if (status === "critical") {
    badge.className = "stock-badge stock-badge--critical";
    badge.textContent = stockQuantity === 0 ? "Tükendi" : "Kritik Stok";
  } else if (status === "warning") {
    badge.className = "stock-badge stock-badge--warning";
    badge.textContent = "Azalıyor";
  } else {
    badge.className = "stock-badge stock-badge--normal";
    badge.textContent = "Yeterli";
  }
  return badge;
}

async function loadProducts() {
  const params = new URLSearchParams({
    limit: String(state.limit),
    offset: String(state.offset),
  });
  if (state.search) params.set("search", state.search);
  if (state.categoryId) params.set("category_id", state.categoryId);
  if (state.stockStatus) params.set("stock_status", state.stockStatus);

  const data = await apiFetch(`/api/products?${params.toString()}`);
  state.products = data.items || [];
  state.total = data.total || 0;

  if (!state.search && !state.categoryId && !state.stockStatus) {
    document.getElementById("kpi-total-count").textContent = String(data.total);
  }
  document.getElementById("kpi-critical-count").textContent = String(data.critical_count);
  document.getElementById("kpi-warning-count").textContent = String(data.warning_count);

  renderProductsTable();
  updatePagination();
}

async function loadInactiveCount() {
  try {
    const data = await apiFetch("/api/products/inactive?days=30&limit=1");
    document.getElementById("kpi-inactive-count").textContent = String(data.total || 0);
  } catch {
    document.getElementById("kpi-inactive-count").textContent = "0";
  }
}

function renderProductsTable() {
  const tbody = document.getElementById("products-tbody");
  const emptyEl = document.getElementById("products-empty");
  const wrapperEl = document.getElementById("products-table-wrapper");
  tbody.innerHTML = "";

  if (!state.products.length) {
    emptyEl.classList.remove("hidden");
    wrapperEl.classList.add("hidden");
    return;
  }

  emptyEl.classList.add("hidden");
  wrapperEl.classList.remove("hidden");

  const isOwner = state.user?.role === "owner";

  state.products.forEach((product) => {
    const tr = document.createElement("tr");

    const nameTd = document.createElement("td");
    nameTd.className = "product-name-cell";
    const strong = document.createElement("strong");
    strong.textContent = product.name;
    nameTd.appendChild(strong);
    const metaParts = [];
    if (product.sku) metaParts.push(`Kod: ${product.sku}`);
    if (product.barcode) metaParts.push(`Barkod: ${product.barcode}`);
    if (metaParts.length) {
      const span = document.createElement("span");
      span.textContent = metaParts.join(" · ");
      nameTd.appendChild(span);
    }
    tr.appendChild(nameTd);

    const catTd = document.createElement("td");
    catTd.textContent = product.category_name || "Kategorisiz";
    tr.appendChild(catTd);

    const priceTd = document.createElement("td");
    priceTd.innerHTML = "";
    const saleStrong = document.createElement("strong");
    saleStrong.textContent = formatCurrency(product.sale_price);
    const costDiv = document.createElement("div");
    costDiv.style.fontSize = "0.78rem";
    costDiv.style.color = "var(--text-muted)";
    costDiv.textContent = `Alış: ${formatCurrency(product.cost_price)}`;
    priceTd.appendChild(saleStrong);
    priceTd.appendChild(costDiv);
    tr.appendChild(priceTd);

    const stockTd = document.createElement("td");
    stockTd.textContent = `${product.stock_quantity} ${product.unit}`;
    tr.appendChild(stockTd);

    const minTd = document.createElement("td");
    minTd.textContent = `${product.min_stock_level} ${product.unit}`;
    tr.appendChild(minTd);

    const statusTd = document.createElement("td");
    statusTd.appendChild(buildStatusBadge(product.stock_status, product.stock_quantity));
    tr.appendChild(statusTd);

    const actionsTd = document.createElement("td");
    const actionWrap = document.createElement("div");
    actionWrap.className = "row-actions";

    const stockBtn = document.createElement("button");
    stockBtn.type = "button";
    stockBtn.className = "btn btn-primary btn-sm";
    stockBtn.textContent = "Stok Güncelle";
    stockBtn.addEventListener("click", () => openStockModal(product));
    actionWrap.appendChild(stockBtn);

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-secondary btn-sm";
    editBtn.textContent = "Düzenle";
    editBtn.addEventListener("click", () => openEditProductModal(product));
    actionWrap.appendChild(editBtn);

    if (isOwner) {
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-danger btn-sm";
      delBtn.textContent = "Sil";
      delBtn.addEventListener("click", () => handleDeleteProduct(product));
      actionWrap.appendChild(delBtn);
    }

    actionsTd.appendChild(actionWrap);
    tr.appendChild(actionsTd);
    tbody.appendChild(tr);
  });
}

function updatePagination() {
  const info = document.getElementById("pagination-info");
  const prevBtn = document.getElementById("btn-prev-page");
  const nextBtn = document.getElementById("btn-next-page");

  if (state.total === 0) {
    info.textContent = "0 ürün gösteriliyor";
    prevBtn.disabled = true;
    nextBtn.disabled = true;
    return;
  }

  const start = state.offset + 1;
  const end = Math.min(state.offset + state.products.length, state.total);
  info.textContent = `${state.total} üründen ${start}-${end} arası gösteriliyor`;
  prevBtn.disabled = state.offset === 0;
  nextBtn.disabled = state.offset + state.limit >= state.total;
}

function openNewProductModal() {
  document.getElementById("product-modal-title").textContent = "Yeni Ürün Ekle";
  document.getElementById("product-id").value = "";
  document.getElementById("product-form").reset();
  document.getElementById("product-unit").value = "Adet";
  document.getElementById("product-cost").value = "0";
  document.getElementById("product-stock").value = "0";
  document.getElementById("product-min-stock").value = "5";
  document.getElementById("product-initial-stock-group").classList.remove("hidden");
  document.getElementById("product-cost").disabled = false;
  document.getElementById("product-sale").disabled = false;
  openModal("product-modal");
}

function openEditProductModal(product) {
  document.getElementById("product-modal-title").textContent = "Ürünü Düzenle";
  document.getElementById("product-id").value = String(product.id);
  document.getElementById("product-name").value = product.name;
  document.getElementById("product-category").value = product.category_id ? String(product.category_id) : "";
  document.getElementById("product-unit").value = product.unit;
  document.getElementById("product-sku").value = product.sku || "";
  document.getElementById("product-barcode").value = product.barcode || "";
  document.getElementById("product-cost").value = String(product.cost_price);
  document.getElementById("product-sale").value = String(product.sale_price);
  document.getElementById("product-min-stock").value = String(product.min_stock_level);
  document.getElementById("product-initial-stock-group").classList.add("hidden");

  const isStaff = state.user?.role !== "owner";
  document.getElementById("product-cost").disabled = isStaff;
  document.getElementById("product-sale").disabled = isStaff;
  openModal("product-modal");
}

async function handleProductSubmit(event) {
  event.preventDefault();
  const submitBtn = document.getElementById("product-submit-btn");
  const productId = document.getElementById("product-id").value;

  const payload = {
    name: document.getElementById("product-name").value.trim(),
    category_id: document.getElementById("product-category").value
      ? Number(document.getElementById("product-category").value)
      : null,
    unit: document.getElementById("product-unit").value.trim() || "Adet",
    sku: document.getElementById("product-sku").value.trim() || null,
    barcode: document.getElementById("product-barcode").value.trim() || null,
    min_stock_level: Number(document.getElementById("product-min-stock").value || 0),
  };

  if (state.user?.role === "owner" || !productId) {
    payload.cost_price = Number(document.getElementById("product-cost").value || 0);
    payload.sale_price = Number(document.getElementById("product-sale").value || 0);
  }

  if (!productId) {
    payload.stock_quantity = Number(document.getElementById("product-stock").value || 0);
  }

  setLoading(submitBtn, true);
  try {
    if (productId) {
      await apiFetch(`/api/products/${productId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showToast("Ürün bilgileri güncellendi.", "success");
    } else {
      await apiFetch("/api/products", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Yeni ürün başarıyla eklendi.", "success");
    }
    closeModal("product-modal");
    await Promise.all([loadProducts(), loadInactiveCount()]);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(submitBtn, false);
  }
}

async function handleDeleteProduct(product) {
  if (!confirm(`"${product.name}" ürününü silmek istediğinize emin misiniz?`)) return;
  try {
    await apiFetch(`/api/products/${product.id}`, { method: "DELETE" });
    showToast("Ürün silindi.", "success");
    await Promise.all([loadProducts(), loadInactiveCount()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openStockModal(product) {
  document.getElementById("stock-modal-title").textContent = `Stok Güncelle — ${product.name}`;
  document.getElementById("stock-modal-current").textContent =
    `Mevcut stok: ${product.stock_quantity} ${product.unit} (Kritik eşik: ${product.min_stock_level})`;
  document.getElementById("stock-product-id").value = String(product.id);
  document.getElementById("stock-form").reset();
  openModal("stock-modal");
  await loadProductMovements(product.id);
}

async function loadProductMovements(productId) {
  const listEl = document.getElementById("stock-history-list");
  listEl.innerHTML = '<span style="color: var(--text-muted); font-size: 0.85rem;">Yükleniyor...</span>';

  try {
    const data = await apiFetch(`/api/stock/movements?product_id=${productId}&limit=5`);
    listEl.innerHTML = "";
    if (!data.items.length) {
      const empty = document.createElement("span");
      empty.style.color = "var(--text-muted)";
      empty.style.fontSize = "0.85rem";
      empty.textContent = "Henüz stok hareketi yok.";
      listEl.appendChild(empty);
      return;
    }

    const typeLabels = { in: "Giriş (+)", out: "Çıkış (-)", adjustment: "Sayım (=)" };
    data.items.forEach((m) => {
      const row = document.createElement("div");
      row.className = "movement-item";
      const left = document.createElement("span");
      left.textContent = `${typeLabels[m.movement_type]} ${m.quantity} (${m.previous_stock} → ${m.new_stock})`;
      const right = document.createElement("span");
      right.style.color = "var(--text-secondary)";
      right.textContent = m.reason || "-";
      row.appendChild(left);
      row.appendChild(right);
      listEl.appendChild(row);
    });
  } catch {
    listEl.textContent = "Hareket geçmişi yüklenemedi.";
  }
}

async function handleStockSubmit(event) {
  event.preventDefault();
  const submitBtn = document.getElementById("stock-submit-btn");
  const productId = Number(document.getElementById("stock-product-id").value);
  const movementType = document.getElementById("stock-movement-type").value;
  const quantity = Number(document.getElementById("stock-quantity").value);
  const reason = document.getElementById("stock-reason").value.trim() || null;

  setLoading(submitBtn, true);
  try {
    const result = await apiFetch("/api/stock/movements", {
      method: "POST",
      body: JSON.stringify({
        product_id: productId,
        movement_type: movementType,
        quantity,
        reason,
      }),
    });
    showToast(`Stok güncellendi. Yeni stok: ${result.new_stock} ${result.product_unit}`, "success");
    closeModal("stock-modal");
    await Promise.all([loadProducts(), loadInactiveCount()]);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(submitBtn, false);
  }
}

async function handleCategorySubmit(event) {
  event.preventDefault();
  const submitBtn = document.getElementById("category-submit-btn");
  const name = document.getElementById("category-name").value.trim();
  const description = document.getElementById("category-desc").value.trim() || null;

  if (!name) {
    showToast("Lütfen kategori adı girin.", "error");
    return;
  }

  setLoading(submitBtn, true);
  try {
    await apiFetch("/api/categories", {
      method: "POST",
      body: JSON.stringify({ name, description }),
    });
    document.getElementById("category-form").reset();
    showToast("Kategori eklendi.", "success");
    await loadCategories();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(submitBtn, false);
  }
}

async function loadInactiveReport() {
  const days = document.getElementById("inactive-days-select").value;
  const tbody = document.getElementById("inactive-tbody");
  const emptyEl = document.getElementById("inactive-empty");
  const wrapperEl = document.getElementById("inactive-table-wrapper");

  const data = await apiFetch(`/api/products/inactive?days=${days}&limit=50`);
  tbody.innerHTML = "";

  if (!data.items.length) {
    emptyEl.classList.remove("hidden");
    wrapperEl.classList.add("hidden");
    return;
  }

  emptyEl.classList.add("hidden");
  wrapperEl.classList.remove("hidden");

  data.items.forEach((item) => {
    const tr = document.createElement("tr");
    const cells = [
      item.name,
      item.category_name || "Kategorisiz",
      `${item.stock_quantity} ${item.unit}`,
      formatCurrency(item.sale_price),
      `${item.days_without_sale} gün`,
    ];
    cells.forEach((text) => {
      const td = document.createElement("td");
      td.textContent = text;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
}

function bindEvents() {
  document.getElementById("nav-logout-btn").addEventListener("click", () => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    window.location.href = "/login";
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.getAttribute("data-close-modal")));
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("is-open");
    });
  });

  document.getElementById("btn-open-new-product").addEventListener("click", openNewProductModal);
  document.getElementById("btn-empty-new-product").addEventListener("click", openNewProductModal);
  document.getElementById("btn-open-categories").addEventListener("click", () => openModal("categories-modal"));
  document.getElementById("btn-open-inactive").addEventListener("click", async () => {
    openModal("inactive-modal");
    await loadInactiveReport();
  });

  document.getElementById("kpi-all").addEventListener("click", () => {
    document.getElementById("filter-status").value = "";
    state.stockStatus = "";
    state.offset = 0;
    loadProducts();
  });

  document.getElementById("kpi-critical").addEventListener("click", () => {
    document.getElementById("filter-status").value = "critical";
    state.stockStatus = "critical";
    state.offset = 0;
    loadProducts();
  });

  document.getElementById("kpi-warning").addEventListener("click", () => {
    document.getElementById("filter-status").value = "warning";
    state.stockStatus = "warning";
    state.offset = 0;
    loadProducts();
  });

  document.getElementById("kpi-inactive").addEventListener("click", async () => {
    openModal("inactive-modal");
    await loadInactiveReport();
  });

  const debouncedSearch = debounce((value) => {
    state.search = value;
    state.offset = 0;
    loadProducts();
  }, 300);

  document.getElementById("search-input").addEventListener("input", (e) => {
    debouncedSearch(e.target.value.trim());
  });

  document.getElementById("filter-category").addEventListener("change", (e) => {
    state.categoryId = e.target.value;
    state.offset = 0;
    loadProducts();
  });

  document.getElementById("filter-status").addEventListener("change", (e) => {
    state.stockStatus = e.target.value;
    state.offset = 0;
    loadProducts();
  });

  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    document.getElementById("search-input").value = "";
    document.getElementById("filter-category").value = "";
    document.getElementById("filter-status").value = "";
    state.search = "";
    state.categoryId = "";
    state.stockStatus = "";
    state.offset = 0;
    loadProducts();
  });

  document.getElementById("btn-prev-page").addEventListener("click", () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadProducts();
  });

  document.getElementById("btn-next-page").addEventListener("click", () => {
    state.offset += state.limit;
    loadProducts();
  });

  document.getElementById("product-form").addEventListener("submit", handleProductSubmit);
  document.getElementById("stock-form").addEventListener("submit", handleStockSubmit);
  document.getElementById("category-form").addEventListener("submit", handleCategorySubmit);
  document.getElementById("inactive-days-select").addEventListener("change", loadInactiveReport);
}

document.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  const ok = await initSession();
  if (!ok) return;
  await Promise.all([loadCategories(), loadProducts(), loadInactiveCount()]);
});
