"""Phase 11 automated security hardening tests."""

import base64
import io
import json
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from jose import jwt
from PIL import Image

from app.core.config import settings
from app.core.logging_utils import mask_sensitive_text
from app.core.rate_limit import reset_rate_limiter
from app.services.report_service import _sanitize_excel_cell


def _register_and_get_token(
    client: TestClient,
    business_name: str,
    email: str,
    password: str = "GucluSifre123!",
) -> tuple[str, int]:
    res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "sector": "Market",
            "full_name": "Test Sahip",
            "email": email,
            "password": password,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], data["business"]["id"]


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (120, 120), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_unauthenticated_access_returns_401(client: TestClient) -> None:
    """All protected API endpoints must reject unauthenticated requests with 401."""
    protected_gets = [
        "/api/auth/me",
        "/api/products",
        "/api/sales",
        "/api/customers",
        "/api/finance/summary",
        "/api/receipts",
        "/api/reports/pdf",
        "/api/reports/excel",
        "/api/ml/sales-forecast",
        "/api/assistant/suggestions",
        "/api/dashboard/summary",
    ]
    for path in protected_gets:
        res = client.get(path)
        assert res.status_code == 401, f"{path} returned {res.status_code}"

    res_post = client.post("/api/assistant/ask", json={"question": "Durumum nasıl?"})
    assert res_post.status_code == 401


def test_jwt_none_algorithm_and_missing_exp_rejected(client: TestClient) -> None:
    """Tokens using alg=none or missing exp claim must be rejected."""
    header_b64 = base64.urlsafe_b64encode(
        json.dumps({"alg": "none", "typ": "JWT"}).encode()
    ).rstrip(b"=").decode()
    payload_b64 = base64.urlsafe_b64encode(
        json.dumps({"sub": "1", "business_id": 1, "exp": 9999999999}).encode()
    ).rstrip(b"=").decode()
    none_token = f"{header_b64}.{payload_b64}."

    res_none = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {none_token}"},
    )
    assert res_none.status_code == 401

    no_exp_token = jwt.encode(
        {"sub": "1", "business_id": 1},
        settings.SECRET_KEY,
        algorithm="HS256",
    )
    res_no_exp = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {no_exp_token}"},
    )
    assert res_no_exp.status_code == 401


@pytest.mark.parametrize(
    "weak_password",
    ["123456", "kisa1A", "sadeceharf", "HEPSIBUYUK1", "hepsikucuk1"],
)
def test_weak_password_rejected_on_register(
    client: TestClient,
    weak_password: str,
) -> None:
    """Registration must enforce >=8 chars, uppercase, lowercase, and digit."""
    res = client.post(
        "/api/auth/register",
        json={
            "business_name": "Zayıf Şifre Test",
            "full_name": "Deneme Kullanıcı",
            "email": "weak@example.com",
            "password": weak_password,
        },
    )
    assert res.status_code == 422


def test_idor_cross_tenant_isolation(client: TestClient) -> None:
    """Business A must not access, modify, or delete Business B's resources."""
    token_a, _ = _register_and_get_token(client, "İşletme A", "a@esnaf.com")
    token_b, _ = _register_and_get_token(client, "İşletme B", "b@esnaf.com")

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    prod_res = client.post(
        "/api/products",
        headers=headers_b,
        json={
            "name": "İşletme B Özel Ürünü",
            "cost_price": 10.0,
            "sale_price": 20.0,
            "stock_quantity": 50,
            "min_stock_level": 5,
            "unit": "adet",
        },
    )
    assert prod_res.status_code == 201
    prod_b_id = prod_res.json()["id"]

    # Business A tries to read/update/delete Business B's product
    assert client.get(f"/api/products/{prod_b_id}", headers=headers_a).status_code == 404
    assert (
        client.patch(
            f"/api/products/{prod_b_id}",
            headers=headers_a,
            json={"name": "Hack"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/products/{prod_b_id}", headers=headers_a).status_code == 404

    # Business A creates a customer in Business B? No, Business A lists only its own
    cust_res = client.post(
        "/api/customers",
        headers=headers_b,
        json={"full_name": "B Müşterisi", "phone": "05550001122"},
    )
    assert cust_res.status_code == 201
    cust_b_id = cust_res.json()["id"]
    assert client.delete(f"/api/customers/{cust_b_id}", headers=headers_a).status_code == 404


def test_login_rate_limiting_returns_429(client: TestClient) -> None:
    """Exceeding login attempts must return 429 Too Many Requests."""
    reset_rate_limiter()
    _register_and_get_token(client, "Rate Test", "rate@esnaf.com")

    for i in range(10):
        res = client.post(
            "/api/auth/login",
            json={"email": "rate@esnaf.com", "password": "YanlisPassword99"},
        )
        assert res.status_code == 401, f"Attempt {i + 1} expected 401, got {res.status_code}"

    blocked = client.post(
        "/api/auth/login",
        json={"email": "rate@esnaf.com", "password": "YanlisPassword99"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_sqli_and_xss_payload_handling(client: TestClient) -> None:
    """SQLi and XSS payloads must not execute SQL or break parameterized queries."""
    token, _ = _register_and_get_token(client, "Enjeksiyon Test", "inj@esnaf.com")
    headers = {"Authorization": f"Bearer {token}"}

    sqli_search = client.get(
        "/api/products",
        params={"search": "' OR '1'='1'; DROP TABLE products; --"},
        headers=headers,
    )
    assert sqli_search.status_code == 200
    assert sqli_search.json()["items"] == []

    xss_name = '<script>alert("xss")</script>'
    create_res = client.post(
        "/api/products",
        headers=headers,
        json={
            "name": xss_name,
            "cost_price": 5.0,
            "sale_price": 10.0,
            "stock_quantity": 10,
            "min_stock_level": 2,
            "unit": "adet",
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["name"] == xss_name


def test_excel_formula_injection_sanitized(client: TestClient) -> None:
    """Excel cells starting with =, +, -, @ must be neutralized against Formula Injection."""
    assert _sanitize_excel_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert _sanitize_excel_cell("+1+1") == "'+1+1"
    assert _sanitize_excel_cell("-2+3") == "'-2+3"
    assert _sanitize_excel_cell("@SUM(1+1)") == "'@SUM(1+1)"
    assert _sanitize_excel_cell(-150.0) == -150.0

    token, _ = _register_and_get_token(client, "=1+1 İşletme", "excel@esnaf.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.post(
        "/api/products",
        headers=headers,
        json={
            "name": "=HYPERLINK(\"http://evil.com\",\"Tıkla\")",
            "cost_price": 10.0,
            "sale_price": 20.0,
            "stock_quantity": 5,
            "min_stock_level": 1,
            "unit": "adet",
        },
    )
    res = client.get("/api/reports/excel", headers=headers)
    assert res.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(res.content))
    ws_prod = wb["Ürünler ve Stok"]
    prod_name_cell = ws_prod.cell(row=2, column=2).value
    assert str(prod_name_cell).startswith("'=")


def test_receipt_upload_rejects_fake_extension_and_oversized_file(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fake .jpg scripts and >5 MB uploads must be rejected; valid uploads use UUID names."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    token, _ = _register_and_get_token(client, "Fiş Güvenlik", "fis@esnaf.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Fake .jpg containing a shell script
    fake_res = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("evil.jpg", b"#!/bin/sh\nrm -rf /\n", "image/jpeg")},
    )
    assert fake_res.status_code == 400

    # 2. Oversized file (> 5 MB)
    oversized = b"\xff\xd8\xff" + (b"A" * (5 * 1024 * 1024 + 100))
    big_res = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("big.jpg", oversized, "image/jpeg")},
    )
    assert big_res.status_code == 413

    # 3. Path traversal filename with valid PNG content -> stored safely with UUID
    png_bytes = _make_png_bytes()
    ok_res = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("../../traversal.png", png_bytes, "image/png")},
    )
    assert ok_res.status_code == 201
    data = ok_res.json()
    assert ".." not in data["stored_filename"]
    assert "/" not in data["stored_filename"]
    assert data["original_filename"] == "traversal.png"


def test_security_headers_and_log_masking(client: TestClient) -> None:
    """HTTP responses must include security headers and logs must mask secrets."""
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    permissions_policy = res.headers.get("Permissions-Policy", "")
    assert "camera=(self)" in permissions_policy
    assert "microphone=(self)" in permissions_policy
    assert "geolocation=()" in permissions_policy
    csp = res.headers.get("Content-Security-Policy", "")
    assert "default-src 'self'" in csp
    assert "https://cdn.jsdelivr.net" in csp
    assert "https://unpkg.com" in csp

    masked = mask_sensitive_text(
        'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def password="Secret123"'
    )
    assert "eyJhbGciOiJIUzI1NiJ9" not in masked
    assert "Secret123" not in masked
    assert "[MASKED_TOKEN]" in masked


def test_rate_limit_ignores_spoofed_x_forwarded_for(client: TestClient) -> None:
    """Untrusted X-Forwarded-For headers must not bypass IP-based rate limiting."""
    reset_rate_limiter()
    _register_and_get_token(client, "Spoof Test", "spoof@esnaf.com")

    for i in range(10):
        res = client.post(
            "/api/auth/login",
            headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
            json={"email": "spoof@esnaf.com", "password": "YanlisPassword99"},
        )
        assert res.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        headers={"X-Forwarded-For": "192.168.1.99"},
        json={"email": "spoof@esnaf.com", "password": "YanlisPassword99"},
    )
    assert blocked.status_code == 429


def test_pdf_report_escapes_xml_characters_in_business_name(client: TestClient) -> None:
    """PDF export must escape <, >, & in business_name so ReportLab Paragraph does not crash."""
    token, _ = _register_and_get_token(
        client,
        "Ali & Veli <Market>",
        "pdfxml@esnaf.com",
    )
    res = client.get(
        "/api/reports/pdf",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.content.startswith(b"%PDF")


def test_production_config_rejects_weak_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production mode (case-insensitive) must reject placeholder or short SECRET_KEYs."""
    from app.core.config import Settings

    monkeypatch.setenv("APP_ENV", "Production")
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://u:p@127.0.0.1:3306/db")
    monkeypatch.setenv("JWT_SECRET_KEY", "")
    monkeypatch.setenv("SECRET_KEY", "short-secret")

    with pytest.raises(RuntimeError):
        Settings()

    monkeypatch.setenv("SECRET_KEY", "buraya-guclu-ve-rastgele-bir-gizli-anahtar-yazin")
    with pytest.raises(RuntimeError):
        Settings()

    monkeypatch.setenv("SECRET_KEY", "A" * 32)
    prod_settings = Settings()
    assert prod_settings.is_production is True
    assert prod_settings.DEBUG is False
