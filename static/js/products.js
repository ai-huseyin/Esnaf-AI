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
  } catch (err) {
    document.getElementById("nav-business-name").textContent = "Bağlantı Hatası";
    showToast(err?.message || "Sunucuya bağlanılamadı.", "error");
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

function setProductUnitValue(unitValue) {
  const select = document.getElementById("product-unit");
  const target = (unitValue || "Adet").trim();
  const matched = Array.from(select.options).find(
    (opt) => opt.value.toLowerCase() === target.toLowerCase()
  );
  if (matched) {
    select.value = matched.value;
    return;
  }
  const customOpt = document.createElement("option");
  customOpt.value = target;
  customOpt.textContent = target;
  select.appendChild(customOpt);
  select.value = target;
}

function openEditProductModal(product) {
  document.getElementById("product-modal-title").textContent = "Ürünü Düzenle";
  document.getElementById("product-id").value = String(product.id);
  document.getElementById("product-name").value = product.name;
  document.getElementById("product-category").value = product.category_id ? String(product.category_id) : "";
  setProductUnitValue(product.unit);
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

  bindSmartEntryEvents();
}

// ---------------------------------------------------------------------------
// Faz 12: Canlı Barkod Tarayıcı & Sesli AI Ürün Ekleme
// ---------------------------------------------------------------------------

let html5QrScanner = null;
let isBarcodeProcessing = false;
let speechRecognition = null;
let isVoiceListening = false;

function playBeepSound() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.14);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.15);
  } catch {
    // Ses çalma tarayıcı tarafından engellenirse sessizce devam et
  }
}

function setBarcodeAlert(message, level = "warning") {
  const box = document.getElementById("barcode-status-box");
  if (!box) return;
  if (!message) {
    box.className = "smart-alert-box hidden";
    box.textContent = "";
    return;
  }
  box.className = `smart-alert-box is-${level}`;
  box.textContent = message;
}

async function stopBarcodeScanner() {
  if (!html5QrScanner) return;
  try {
    if (html5QrScanner.isScanning) {
      await html5QrScanner.stop();
    }
    html5QrScanner.clear();
  } catch {
    // Kapatma hatası yoksayılır
  }
  html5QrScanner = null;
}

async function closeBarcodeModal() {
  await stopBarcodeScanner();
  closeModal("barcode-modal");
}

function matchCategoryByHint(hint) {
  if (!hint) return "";
  const needle = hint.toLowerCase();
  const matched = state.categories.find(
    (cat) => cat.name.toLowerCase().includes(needle) || needle.includes(cat.name.toLowerCase())
  );
  return matched ? String(matched.id) : "";
}

async function performBarcodeLookup(rawBarcode) {
  const barcode = (rawBarcode || "").trim();
  if (!barcode) {
    showToast("Lütfen geçerli bir barkod girin.", "error");
    return;
  }

  const manualBtn = document.getElementById("btn-barcode-manual-lookup");
  setLoading(manualBtn, true);
  try {
    const data = await apiFetch(`/api/products/barcode-lookup/${encodeURIComponent(barcode)}`);
    await closeBarcodeModal();

    if (data.source === "local" && data.existing_product) {
      showToast(data.message, "success");
      await openStockModal(data.existing_product);
      document.getElementById("stock-movement-type").value = "in";
      return;
    }

    openNewProductModal();
    document.getElementById("product-barcode").value = data.barcode || barcode;

    if (data.found) {
      if (data.name) document.getElementById("product-name").value = data.name;
      setProductUnitValue(data.unit || "Adet");
      const matchedCatId = matchCategoryByHint(data.category_hint);
      if (matchedCatId) document.getElementById("product-category").value = matchedCatId;
      showToast(data.message, "success");
    } else {
      showToast(data.message || "Ürün katalogda bulunamadı.", "warning");
    }
  } catch (err) {
    setBarcodeAlert(err.message || "Barkod sorgulanamadı.", "error");
  } finally {
    setLoading(manualBtn, false);
  }
}

async function openBarcodeModal() {
  isBarcodeProcessing = false;
  setBarcodeAlert("");
  document.getElementById("barcode-manual-input").value = "";
  openModal("barcode-modal");

  if (typeof window.Html5Qrcode === "undefined") {
    setBarcodeAlert(
      "Kamera barkod kütüphanesi yüklenemedi. Aşağıdaki alandan barkodu elle arayabilirsiniz.",
      "warning"
    );
    return;
  }

  try {
    html5QrScanner = new window.Html5Qrcode("barcode-reader");
    await html5QrScanner.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: { width: 250, height: 150 } },
      async (decodedText) => {
        if (isBarcodeProcessing) return;
        isBarcodeProcessing = true;
        playBeepSound();
        await stopBarcodeScanner();
        await performBarcodeLookup(decodedText);
      },
      () => {}
    );
  } catch (err) {
    const msg = String(err?.message || err || "");
    if (msg.toLowerCase().includes("permission") || msg.toLowerCase().includes("notallowed")) {
      setBarcodeAlert(
        "Kamera izni reddedildi. Tarayıcı adres çubuğundan kamera izni verin veya aşağıdan barkodu elle girin.",
        "error"
      );
    } else {
      setBarcodeAlert(
        "Cihazda kullanılabilir kamera bulunamadı veya kamera başlatılamadı. Barkodu aşağıdan elle girebilirsiniz.",
        "warning"
      );
    }
  }
}

function stopVoiceRecognition() {
  if (speechRecognition && isVoiceListening) {
    try {
      speechRecognition.stop();
    } catch {
      // Yoksay
    }
  }
  isVoiceListening = false;
  const micBtn = document.getElementById("btn-voice-mic");
  if (micBtn) micBtn.classList.remove("is-listening");
}

function openVoiceModal() {
  document.getElementById("voice-transcript-input").value = "";
  const statusEl = document.getElementById("voice-status-text");
  const micBtn = document.getElementById("btn-voice-mic");
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRec) {
    micBtn.disabled = true;
    statusEl.textContent =
      "Tarayıcınız ses tanımayı desteklemiyor. Ürün bilgisini aşağıya yazıp 'Metinden Doldur' butonuna basabilirsiniz.";
  } else {
    micBtn.disabled = false;
    statusEl.textContent = "Mikrofona dokunup ürünü söyleyin (Türkçe)";
  }
  openModal("voice-modal");
}

function toggleVoiceListening() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) return;

  if (isVoiceListening) {
    stopVoiceRecognition();
    return;
  }

  const micBtn = document.getElementById("btn-voice-mic");
  const statusEl = document.getElementById("voice-status-text");
  const transcriptEl = document.getElementById("voice-transcript-input");

  speechRecognition = new SpeechRec();
  speechRecognition.lang = "tr-TR";
  speechRecognition.interimResults = true;
  speechRecognition.continuous = false;

  speechRecognition.onstart = () => {
    isVoiceListening = true;
    micBtn.classList.add("is-listening");
    statusEl.textContent = "Dinleniyor... Ürünü, miktarı ve fiyatları söyleyin.";
  };

  speechRecognition.onresult = (event) => {
    let text = "";
    for (let i = 0; i < event.results.length; i += 1) {
      text += event.results[i][0].transcript;
    }
    transcriptEl.value = text.trim();
  };

  speechRecognition.onerror = (event) => {
    stopVoiceRecognition();
    if (event.error === "not-allowed") {
      statusEl.textContent =
        "Mikrofon izni reddedildi. İzin verin veya metni aşağıya yazarak devam edin.";
    } else {
      statusEl.textContent =
        "Ses algılanamadı. Tekrar deneyin veya metni aşağıya yazın.";
    }
  };

  speechRecognition.onend = () => {
    const hadText = Boolean(transcriptEl.value.trim());
    stopVoiceRecognition();
    if (hadText) {
      statusEl.textContent = "Konuşma alındı, ayrıştırılıyor...";
      submitVoiceTranscript();
    } else {
      statusEl.textContent = "Mikrofona dokunup ürünü söyleyin (Türkçe)";
    }
  };

  speechRecognition.start();
}

async function submitVoiceTranscript() {
  const text = document.getElementById("voice-transcript-input").value.trim();
  if (text.length < 2) {
    showToast("Lütfen önce ürün bilgisini söyleyin veya yazın.", "error");
    return;
  }

  const parseBtn = document.getElementById("btn-voice-parse");
  setLoading(parseBtn, true);
  try {
    const parsed = await apiFetch("/api/products/parse-voice", {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    stopVoiceRecognition();
    closeModal("voice-modal");

    openNewProductModal();
    if (parsed.name) document.getElementById("product-name").value = parsed.name;
    if (parsed.stock_quantity !== null && parsed.stock_quantity !== undefined) {
      document.getElementById("product-stock").value = String(parsed.stock_quantity);
    }
    setProductUnitValue(parsed.unit || "Adet");
    if (parsed.cost_price !== null && parsed.cost_price !== undefined) {
      document.getElementById("product-cost").value = String(parsed.cost_price);
    }
    if (parsed.sale_price !== null && parsed.sale_price !== undefined) {
      document.getElementById("product-sale").value = String(parsed.sale_price);
    }
    if (parsed.min_stock_level !== null && parsed.min_stock_level !== undefined) {
      document.getElementById("product-min-stock").value = String(parsed.min_stock_level);
    }
    showToast("Bilgiler forma aktarıldı. Kontrol edip kaydedebilirsiniz.", "success");
  } catch (err) {
    showToast(err.message || "Metin ayrıştırılamadı.", "error");
  } finally {
    setLoading(parseBtn, false);
  }
}

function bindSmartEntryEvents() {
  document.getElementById("btn-open-barcode-scan").addEventListener("click", openBarcodeModal);
  document.getElementById("btn-open-voice-entry").addEventListener("click", openVoiceModal);
  document.getElementById("btn-voice-mic").addEventListener("click", toggleVoiceListening);
  document.getElementById("btn-voice-parse").addEventListener("click", submitVoiceTranscript);
  document.getElementById("btn-barcode-manual-lookup").addEventListener("click", () => {
    performBarcodeLookup(document.getElementById("barcode-manual-input").value);
  });
  document.getElementById("barcode-manual-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      performBarcodeLookup(e.target.value);
    }
  });

  const barcodeCloseBtn = document.querySelector('#barcode-modal [data-close-modal="barcode-modal"]');
  if (barcodeCloseBtn) {
    barcodeCloseBtn.addEventListener("click", () => {
      stopBarcodeScanner();
    });
  }
  const barcodeBackdrop = document.getElementById("barcode-modal");
  if (barcodeBackdrop) {
    barcodeBackdrop.addEventListener("click", (e) => {
      if (e.target === barcodeBackdrop) stopBarcodeScanner();
    });
  }
  const voiceBackdrop = document.getElementById("voice-modal");
  if (voiceBackdrop) {
    voiceBackdrop.addEventListener("click", (e) => {
      if (e.target === voiceBackdrop) stopVoiceRecognition();
    });
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  const ok = await initSession();
  if (!ok) return;
  await Promise.all([loadCategories(), loadProducts(), loadInactiveCount()]);
});
