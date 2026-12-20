const TOKEN_STORAGE_KEY = "esnaf_ai_token";

const FALLBACK_QUICK_QUESTIONS = [
  "Geçen ay en çok hangi ürünü sattım?",
  "Hangi ürünlerim uzun zamandır satılmıyor?",
  "Bu hafta hangi ürünlerin stoğu azalabilir?",
  "Gelir ve gider durumum nasıl?",
  "Satışlarım geçen aya göre nasıl değişti?",
];

let isSending = false;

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

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatRichText(text) {
  const escaped = escapeHtml(text);
  return escaped.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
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

  document.getElementById("nav-business-name").textContent = data.business?.name || "İşletme";
  document.getElementById("nav-user-name").textContent = data.user?.full_name || "-";
  document.getElementById("nav-user-role").textContent = translateRole(data.user?.role);
}

function scrollToBottom() {
  const container = document.getElementById("chat-messages");
  if (!container) return;
  container.scrollTop = container.scrollHeight;
}

function appendUserMessage(text) {
  const container = document.getElementById("chat-messages");
  if (!container) return;

  const row = document.createElement("article");
  row.className = "chat-row chat-row--user";
  row.innerHTML = `
    <div class="chat-bubble chat-bubble--user">
      <p class="chat-text">${escapeHtml(text)}</p>
    </div>
  `;
  container.appendChild(row);
  scrollToBottom();
}

function showTypingIndicator() {
  const container = document.getElementById("chat-messages");
  if (!container) return null;

  const row = document.createElement("article");
  row.id = "typing-indicator-row";
  row.className = "chat-row chat-row--assistant";
  row.innerHTML = `
    <div class="chat-avatar" aria-hidden="true">AI</div>
    <div class="chat-bubble chat-bubble--assistant chat-bubble--typing">
      <span class="typing-label">Yanıt hazırlanıyor</span>
      <span class="typing-dots" aria-hidden="true">
        <span></span><span></span><span></span>
      </span>
    </div>
  `;
  container.appendChild(row);
  scrollToBottom();
  return row;
}

function removeTypingIndicator() {
  const existing = document.getElementById("typing-indicator-row");
  if (existing) existing.remove();
}

function appendAssistantMessage(payload) {
  const container = document.getElementById("chat-messages");
  if (!container) return;

  const row = document.createElement("article");
  row.className = "chat-row chat-row--assistant";

  const badgeClass = payload.is_fallback ? "badge-warning" : "badge-info";
  const badgeText = escapeHtml(payload.intent_label || "Asistan");

  const highlightsHtml = Array.isArray(payload.highlights) && payload.highlights.length > 0
    ? `<div class="assistant-highlights">
        ${payload.highlights
          .map(
            (card) => `
            <div class="assistant-metric-card assistant-metric-card--${escapeHtml(card.tone || "neutral")}">
              <span class="assistant-metric-label">${escapeHtml(card.label)}</span>
              <strong class="assistant-metric-value">${escapeHtml(card.value)}</strong>
            </div>`
          )
          .join("")}
      </div>`
    : "";

  const suggestionsHtml = Array.isArray(payload.suggestions) && payload.suggestions.length > 0
    ? `<div class="assistant-suggestions">
        ${payload.suggestions
          .map(
            (q) =>
              `<button type="button" class="chat-chip chat-chip--suggestion" data-question="${escapeHtml(q)}">${escapeHtml(q)}</button>`
          )
          .join("")}
      </div>`
    : "";

  row.innerHTML = `
    <div class="chat-avatar" aria-hidden="true">AI</div>
    <div class="chat-bubble chat-bubble--assistant">
      <div class="chat-bubble-meta">
        <strong>ESNAF AI Asistan</strong>
        <span class="${badgeClass}">${badgeText}</span>
      </div>
      <p class="chat-text">${formatRichText(payload.answer)}</p>
      ${highlightsHtml}
      ${suggestionsHtml}
    </div>
  `;

  row.querySelectorAll(".chat-chip--suggestion").forEach((btn) => {
    btn.addEventListener("click", () => {
      const q = btn.getAttribute("data-question");
      if (q) sendQuestion(q);
    });
  });

  container.appendChild(row);
  scrollToBottom();
}

function renderQuickChips(questions) {
  const chipsContainer = document.getElementById("quick-chips");
  if (!chipsContainer) return;

  chipsContainer.innerHTML = "";
  questions.forEach((q) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chat-chip";
    btn.textContent = q;
    btn.addEventListener("click", () => sendQuestion(q));
    chipsContainer.appendChild(btn);
  });
}

async function loadSuggestions() {
  try {
    const response = await apiFetch("/api/assistant/suggestions");
    if (!response || !response.ok) {
      renderQuickChips(FALLBACK_QUICK_QUESTIONS);
      return;
    }
    const data = await response.json();
    const list = Array.isArray(data.suggestions) && data.suggestions.length > 0
      ? data.suggestions
      : FALLBACK_QUICK_QUESTIONS;
    renderQuickChips(list);
  } catch {
    renderQuickChips(FALLBACK_QUICK_QUESTIONS);
  }
}

async function sendQuestion(rawText) {
  const question = (rawText || "").trim();
  if (!question || isSending) return;

  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("chat-send-btn");

  isSending = true;
  if (sendBtn) sendBtn.disabled = true;
  if (input && input.value.trim() === question) {
    input.value = "";
  }

  appendUserMessage(question);
  showTypingIndicator();

  try {
    const response = await apiFetch("/api/assistant/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    removeTypingIndicator();

    if (!response) return;
    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      showToast(err.detail || "Asistan yanıt verirken bir hata oluştu.", "error");
      appendAssistantMessage({
        intent_label: "Hata",
        is_fallback: true,
        answer: err.detail || "Şu anda yanıt oluşturulamadı. Lütfen tekrar deneyin.",
        highlights: [],
        suggestions: FALLBACK_QUICK_QUESTIONS,
      });
      return;
    }

    const data = await response.json();
    appendAssistantMessage(data);
  } catch {
    removeTypingIndicator();
    showToast("Sunucuya bağlanılamadı.", "error");
  } finally {
    isSending = false;
    if (sendBtn) sendBtn.disabled = false;
    if (input) input.focus();
  }
}

document.addEventListener("DOMContentLoaded", () => {
  if (!getToken()) {
    redirectToLogin();
    return;
  }

  loadUserHeader();
  loadSuggestions();

  document.getElementById("nav-logout-btn")?.addEventListener("click", redirectToLogin);

  document.getElementById("chat-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const input = document.getElementById("chat-input");
    if (input) sendQuestion(input.value);
  });

  document.getElementById("clear-chat-btn")?.addEventListener("click", () => {
    const container = document.getElementById("chat-messages");
    if (!container) return;
    container.innerHTML = "";
    appendAssistantMessage({
      intent_label: "Hazır",
      is_fallback: false,
      answer: "Sohbet temizlendi. İşletmeniz hakkında yeni bir soru sorabilirsiniz.",
      highlights: [],
      suggestions: [],
    });
  });
});
