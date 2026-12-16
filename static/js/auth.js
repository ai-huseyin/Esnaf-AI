const TOKEN_STORAGE_KEY = "esnaf_ai_token";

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

function translateRole(role) {
  return role === "owner" ? "İşletme Sahibi" : "Personel";
}

function showSessionPanel(data) {
  const loginSection = document.getElementById("login-section");
  const sessionPanel = document.getElementById("session-panel");
  if (!loginSection || !sessionPanel) return;

  document.getElementById("session-business-name").textContent = data.business.name;
  document.getElementById("session-user-name").textContent = data.user.full_name;
  document.getElementById("session-user-role").textContent = translateRole(data.user.role);

  loginSection.classList.add("hidden");
  sessionPanel.classList.add("is-visible");
}

function showLoginForm() {
  const loginSection = document.getElementById("login-section");
  const sessionPanel = document.getElementById("session-panel");
  if (!loginSection || !sessionPanel) return;

  loginSection.classList.remove("hidden");
  sessionPanel.classList.remove("is-visible");
}

async function checkExistingSession() {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (!token) return;

  try {
    const response = await fetch("/api/auth/me", {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      return;
    }
    const data = await response.json();
    showSessionPanel(data);
  } catch {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function initLoginForm() {
  const form = document.getElementById("login-form");
  const submitBtn = document.getElementById("login-submit");
  if (!form) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;

    if (!email || !password) {
      showToast("Lütfen e-posta adresinizi ve parolanızı girin.", "error");
      return;
    }

    setLoading(submitBtn, true);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await response.json();

      if (!response.ok) {
        showToast(data.detail || "Giriş yapılamadı. Bilgilerinizi kontrol edin.", "error");
        return;
      }

      localStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
      showToast("Başarıyla giriş yaptınız.", "success");
      showSessionPanel(data);
    } catch {
      showToast("Sunucuya bağlanırken bir sorun oluştu. Lütfen tekrar deneyin.", "error");
    } finally {
      setLoading(submitBtn, false);
    }
  });
}

function initRegisterForm() {
  const form = document.getElementById("register-form");
  const submitBtn = document.getElementById("register-submit");
  if (!form) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = {
      business_name: document.getElementById("business-name").value.trim(),
      sector: document.getElementById("sector").value.trim() || null,
      phone: document.getElementById("phone").value.trim() || null,
      address: document.getElementById("address").value.trim() || null,
      full_name: document.getElementById("full-name").value.trim(),
      email: document.getElementById("register-email").value.trim(),
      password: document.getElementById("register-password").value,
    };

    if (!payload.business_name || !payload.full_name || !payload.email || payload.password.length < 6) {
      showToast("Lütfen zorunlu alanları doldurun (parola en az 6 karakter olmalı).", "error");
      return;
    }

    setLoading(submitBtn, true);
    try {
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();

      if (!response.ok) {
        showToast(data.detail || "Kayıt işlemi tamamlanamadı.", "error");
        return;
      }

      localStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
      showToast("İşletme kaydınız oluşturuldu! Yönlendiriliyorsunuz...", "success");
      setTimeout(() => {
        window.location.href = "/login";
      }, 900);
    } catch {
      showToast("Sunucuya bağlanırken bir sorun oluştu. Lütfen tekrar deneyin.", "error");
    } finally {
      setLoading(submitBtn, false);
    }
  });
}

function initLogoutButton() {
  const logoutBtn = document.getElementById("logout-btn");
  if (!logoutBtn) return;

  logoutBtn.addEventListener("click", () => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    showLoginForm();
    showToast("Oturumunuz güvenli şekilde kapatıldı.", "success");
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initLoginForm();
  initRegisterForm();
  initLogoutButton();
  checkExistingSession();
});
