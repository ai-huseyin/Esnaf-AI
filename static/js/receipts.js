const TOKEN_STORAGE_KEY = "esnaf_ai_token";
const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"];

const STATUS_LABELS = {
  scanned: { text: "Tarandı", cls: "badge-info" },
  manual_required: { text: "Manuel Kontrol", cls: "badge-warning" },
  converted: { text: "Gidere Dönüştürüldü", cls: "badge-success" },
};

const state = {
  token: localStorage.getItem(TOKEN_STORAGE_KEY),
  activeReceipt: null,
  previewObjectUrl: null,
};

function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast toast--${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 4200);
}

function redirectToLogin() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  window.location.href = "/login";
}

async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) {
    headers.set("Authorization", `Bearer ${state.token}`);
  }
  const response = await fetch(url, { ...options, headers });
  if (response.status === 401) {
    redirectToLogin();
    throw new Error("Oturum süresi doldu.");
  }
  return response;
}

function formatCurrency(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "-";
  return new Intl.NumberFormat("tr-TR", {
    style: "currency",
    currency: "TRY",
    minimumFractionDigits: 2,
  }).format(Number(value));
}

function formatDateInput(isoString) {
  if (!isoString) return "";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "";
  return date.toISOString().slice(0, 10);
}

function formatDisplayDate(isoString) {
  if (!isoString) return "-";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "-";
  return date.toLocaleDateString("tr-TR");
}

function setScanningState(isScanning) {
  const spinner = document.getElementById("ocr-spinner");
  const dropzone = document.getElementById("receipt-dropzone");
  if (isScanning) {
    spinner.classList.remove("hidden");
    dropzone.classList.add("is-disabled");
  } else {
    spinner.classList.add("hidden");
    dropzone.classList.remove("is-disabled");
  }
}

function showPreviewFromFile(file) {
  if (state.previewObjectUrl) {
    URL.revokeObjectURL(state.previewObjectUrl);
  }
  state.previewObjectUrl = URL.createObjectURL(file);
  const previewBox = document.getElementById("receipt-preview-box");
  const previewImg = document.getElementById("receipt-preview-img");
  const previewName = document.getElementById("preview-filename");

  previewImg.src = state.previewObjectUrl;
  previewName.textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
  previewBox.classList.remove("hidden");
}

async function showPreviewFromReceipt(receipt) {
  const previewBox = document.getElementById("receipt-preview-box");
  const previewImg = document.getElementById("receipt-preview-img");
  const previewName = document.getElementById("preview-filename");

  try {
    const res = await apiFetch(receipt.image_url);
    if (!res.ok) return;
    const blob = await res.blob();
    if (state.previewObjectUrl) {
      URL.revokeObjectURL(state.previewObjectUrl);
    }
    state.previewObjectUrl = URL.createObjectURL(blob);
    previewImg.src = state.previewObjectUrl;
    previewName.textContent = receipt.original_filename;
    previewBox.classList.remove("hidden");
  } catch {
    // Önizleme yüklenemezse formu etkileme
  }
}

function clearFormAndPreview() {
  state.activeReceipt = null;
  if (state.previewObjectUrl) {
    URL.revokeObjectURL(state.previewObjectUrl);
    state.previewObjectUrl = null;
  }
  document.getElementById("receipt-preview-box").classList.add("hidden");
  document.getElementById("receipt-preview-img").removeAttribute("src");
  document.getElementById("receipt-file-input").value = "";
  document.getElementById("active-receipt-id").value = "";
  document.getElementById("receipt-merchant").value = "";
  document.getElementById("receipt-total").value = "";
  document.getElementById("receipt-date").value = "";
  document.getElementById("receipt-notes").value = "";
  document.getElementById("receipt-raw-text").value = "";
  document.getElementById("ocr-warning-banner").classList.add("hidden");

  const statusBadge = document.getElementById("receipt-status-badge");
  statusBadge.textContent = "Tarama Bekleniyor";
  statusBadge.className = "badge-muted";

  const btn = document.getElementById("convert-expense-btn");
  btn.disabled = true;
  btn.textContent = "Tek Tıkla Gider Kaydına Dönüştür";
}

function populateReceiptForm(receipt) {
  state.activeReceipt = receipt;
  document.getElementById("active-receipt-id").value = String(receipt.id);
  document.getElementById("receipt-merchant").value = receipt.merchant_name || "";
  document.getElementById("receipt-total").value =
    receipt.total_amount !== null && receipt.total_amount !== undefined
      ? Number(receipt.total_amount).toFixed(2)
      : "";
  document.getElementById("receipt-date").value = formatDateInput(receipt.receipt_date);
  document.getElementById("receipt-raw-text").value = receipt.raw_text || "";

  const warningBanner = document.getElementById("ocr-warning-banner");
  if (receipt.ocr_warning) {
    warningBanner.textContent = receipt.ocr_warning;
    warningBanner.classList.remove("hidden");
  } else {
    warningBanner.classList.add("hidden");
  }

  const badgeMeta = STATUS_LABELS[receipt.status] || { text: receipt.status, cls: "badge-muted" };
  const statusBadge = document.getElementById("receipt-status-badge");
  statusBadge.textContent = badgeMeta.text;
  statusBadge.className = badgeMeta.cls;

  const btn = document.getElementById("convert-expense-btn");
  if (receipt.status === "converted") {
    btn.disabled = true;
    btn.textContent = `Gidere Dönüştürüldü (Gider #${receipt.expense_id || "-"})`;
  } else {
    btn.disabled = false;
    btn.textContent = "Tek Tıkla Gider Kaydına Dönüştür";
  }
}

function validateClientFile(file) {
  if (!file) return "Dosya seçilmedi.";
  const lower = file.name.toLowerCase();
  const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasValidExt) {
    return "Yalnızca .jpg, .jpeg, .png ve .webp formatları desteklenir.";
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return "Dosya boyutu maksimum 5 MB olabilir.";
  }
  return null;
}

async function handleFileUpload(file) {
  const validationError = validateClientFile(file);
  if (validationError) {
    showToast(validationError, "error");
    return;
  }

  showPreviewFromFile(file);
  setScanningState(true);

  try {
    const formData = new FormData();
    formData.append("file", file);

    const response = await apiFetch("/api/receipts/scan", {
      method: "POST",
      body: formData,
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Fiş taraması başarısız oldu.");
    }

    populateReceiptForm(data);
    if (data.ocr_warning) {
      showToast("Fiş yüklendi; lütfen eksik alanları manuel kontrol edin.", "warning");
    } else {
      showToast("Fiş başarıyla tarandı ve alanlar dolduruldu.", "success");
    }
    await loadReceiptsHistory();
  } catch (err) {
    showToast(err.message || "OCR işlemi sırasında hata oluştu.", "error");
  } finally {
    setScanningState(false);
  }
}

async function handleConvertToExpense(event) {
  event.preventDefault();
  const receiptId = document.getElementById("active-receipt-id").value;
  if (!receiptId) {
    showToast("Önce bir fiş tarayın veya listeden seçin.", "error");
    return;
  }

  const merchantName = document.getElementById("receipt-merchant").value.trim();
  const totalAmount = Number(document.getElementById("receipt-total").value);
  const receiptDateStr = document.getElementById("receipt-date").value;
  const category = document.getElementById("receipt-category").value;
  const paymentMethod = document.getElementById("receipt-payment-method").value;
  const notes = document.getElementById("receipt-notes").value.trim();

  if (merchantName.length < 2) {
    showToast("İşletme / fiş başlığı en az 2 karakter olmalıdır.", "error");
    return;
  }
  if (!Number.isFinite(totalAmount) || totalAmount <= 0) {
    showToast("Geçerli bir toplam tutar girin.", "error");
    return;
  }

  const btn = document.getElementById("convert-expense-btn");
  btn.disabled = true;
  btn.textContent = "Kaydediliyor...";

  try {
    const payload = {
      merchant_name: merchantName,
      total_amount: totalAmount,
      receipt_date: receiptDateStr ? `${receiptDateStr}T12:00:00Z` : null,
      category,
      payment_method: paymentMethod,
      notes: notes || null,
    };

    const response = await apiFetch(`/api/receipts/${receiptId}/to-expense`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Gider kaydı oluşturulamadı.");
    }

    populateReceiptForm(data.receipt);
    showToast("Fiş tek tıkla gider kaydına dönüştürüldü!", "success");
    await loadReceiptsHistory();
  } catch (err) {
    btn.disabled = false;
    btn.textContent = "Tek Tıkla Gider Kaydına Dönüştür";
    showToast(err.message || "Dönüştürme hatası.", "error");
  }
}

async function loadReceiptsHistory() {
  const tbody = document.getElementById("receipts-table-body");
  try {
    const response = await apiFetch("/api/receipts?limit=15&offset=0");
    if (!response.ok) return;
    const data = await response.json();

    if (!data.items || data.items.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">Henüz taranmış fiş yok.</td></tr>';
      return;
    }

    tbody.innerHTML = "";
    data.items.forEach((item) => {
      const tr = document.createElement("tr");
      const badge = STATUS_LABELS[item.status] || { text: item.status, cls: "badge-muted" };

      const tdFile = document.createElement("td");
      tdFile.textContent = item.original_filename;

      const tdMerchant = document.createElement("td");
      tdMerchant.textContent = item.merchant_name || "Belirtilmedi";

      const tdDate = document.createElement("td");
      tdDate.textContent = formatDisplayDate(item.receipt_date || item.created_at);

      const tdAmount = document.createElement("td");
      tdAmount.textContent = formatCurrency(item.total_amount);

      const tdStatus = document.createElement("td");
      const span = document.createElement("span");
      span.className = badge.cls;
      span.textContent = badge.text;
      tdStatus.appendChild(span);

      const tdAction = document.createElement("td");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-secondary btn-sm";
      btn.textContent = "İncele";
      btn.addEventListener("click", () => {
        populateReceiptForm(item);
        showPreviewFromReceipt(item);
      });
      tdAction.appendChild(btn);

      tr.append(tdFile, tdMerchant, tdDate, tdAmount, tdStatus, tdAction);
      tbody.appendChild(tr);
    });
  } catch {
    // Sessiz geç
  }
}

async function initUserSession() {
  if (!state.token) {
    redirectToLogin();
    return;
  }
  const response = await apiFetch("/api/auth/me");
  if (!response.ok) {
    redirectToLogin();
    return;
  }
  const data = await response.json();
  document.getElementById("nav-business-name").textContent = data.business.name;
  document.getElementById("nav-user-name").textContent = data.user.full_name;
  document.getElementById("nav-user-role").textContent =
    data.user.role === "owner" ? "İşletme Sahibi" : "Personel";
}

function setupDropzone() {
  const dropzone = document.getElementById("receipt-dropzone");
  const fileInput = document.getElementById("receipt-file-input");

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) {
      handleFileUpload(fileInput.files[0]);
    }
  });

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.add("is-dragover");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.remove("is-dragover");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    const files = e.dataTransfer?.files;
    if (files && files[0]) {
      handleFileUpload(files[0]);
    }
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("nav-logout-btn").addEventListener("click", redirectToLogin);
  document.getElementById("clear-preview-btn").addEventListener("click", clearFormAndPreview);
  document.getElementById("refresh-receipts-btn").addEventListener("click", loadReceiptsHistory);
  document.getElementById("receipt-expense-form").addEventListener("submit", handleConvertToExpense);

  setupDropzone();
  await initUserSession();
  await loadReceiptsHistory();
});
