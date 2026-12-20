"""Tests for Phase 10: Comprehensive edge-case validation across all ESNAF AI modules."""

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def _register_and_login(
    client: TestClient,
    email: str,
    business_name: str,
    password: str = "GucluSifre123!",
) -> tuple[str, int]:
    reg_res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "business_type": "Bakkal",
            "phone": "05559998877",
            "full_name": "Test Sahip",
            "email": email,
            "password": password,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    business_id = reg_res.json()["business"]["id"]
    login_res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text
    return login_res.json()["access_token"], business_id


def test_empty_business_across_all_modules(client: TestClient) -> None:
    """A brand-new business with zero records works safely across all endpoints without 500 errors."""
    token, _ = _register_and_login(client, "bos@esnaf.com", "Boş İşletme")
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/products", headers=headers).status_code == 200
    assert client.get("/api/sales", headers=headers).status_code == 200
    assert client.get("/api/customers", headers=headers).status_code == 200
    assert client.get("/api/finance/summary", headers=headers).status_code == 200
    assert client.get("/api/dashboard/summary", headers=headers).status_code == 200
    assert client.get("/api/notifications", headers=headers).status_code == 200
    assert client.get("/api/reports/pdf", headers=headers).status_code == 200
    assert client.get("/api/reports/excel", headers=headers).status_code == 200

    # ML endpoints with insufficient/zero data must fall back gracefully
    forecast_res = client.get("/api/ml/sales-forecast", headers=headers)
    assert forecast_res.status_code == 200, forecast_res.text
    assert forecast_res.json()["monthly_forecast"] == 0.0
    assert forecast_res.json()["is_fallback"] is True

    reorder_res = client.get("/api/ml/reorder-suggestions", headers=headers)
    assert reorder_res.status_code == 200, reorder_res.text
    assert reorder_res.json()["items"] == []

    seg_res = client.get("/api/ml/customer-segments", headers=headers)
    assert seg_res.status_code == 200, seg_res.text
    assert seg_res.json()["total_customers"] == 0

    churn_res = client.get("/api/ml/churn-risk", headers=headers)
    assert churn_res.status_code == 200, churn_res.text
    assert churn_res.json()["items"] == []

    ask_res = client.post(
        "/api/assistant/ask",
        json={"question": "Geçen ay en çok hangi ürünü sattım?"},
        headers=headers,
    )
    assert ask_res.status_code == 200, ask_res.text


def test_cross_tenant_unauthorized_access_returns_404(client: TestClient) -> None:
    """Business B cannot read, update, or delete Business A's resources."""
    token_a, _ = _register_and_login(client, "tenant_a@esnaf.com", "İşletme A")
    headers_a = {"Authorization": f"Bearer {token_a}"}

    prod_a = client.post(
        "/api/products",
        json={
            "name": "Ürün A",
            "cost_price": 10.0,
            "sale_price": 25.0,
            "stock_quantity": 10,
            "min_stock_level": 2,
        },
        headers=headers_a,
    ).json()
    cust_a = client.post(
        "/api/customers",
        json={"full_name": "Müşteri A"},
        headers=headers_a,
    ).json()
    exp_a = client.post(
        "/api/expenses",
        json={"title": "Gider A", "category": "other", "amount": 50.0, "payment_method": "cash"},
        headers=headers_a,
    ).json()

    token_b, _ = _register_and_login(client, "tenant_b@esnaf.com", "İşletme B")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    assert client.get(f"/api/products/{prod_a['id']}", headers=headers_b).status_code == 404
    assert (
        client.patch(f"/api/products/{prod_a['id']}", json={"name": "Hack"}, headers=headers_b).status_code
        == 404
    )
    assert client.delete(f"/api/products/{prod_a['id']}", headers=headers_b).status_code == 404
    assert client.get(f"/api/customers/{cust_a['id']}/history", headers=headers_b).status_code == 404
    assert client.delete(f"/api/expenses/{exp_a['id']}", headers=headers_b).status_code == 404


def test_negative_stock_price_and_quantity_rejected(client: TestClient) -> None:
    """Negative stock, negative prices, and non-positive quantities are rejected with 422."""
    token, _ = _register_and_login(client, "validasyon@esnaf.com", "Doğrulama Market")
    headers = {"Authorization": f"Bearer {token}"}

    neg_stock = client.post(
        "/api/products",
        json={
            "name": "Hatalı Stok",
            "cost_price": 10.0,
            "sale_price": 15.0,
            "stock_quantity": -5,
            "min_stock_level": 2,
        },
        headers=headers,
    )
    assert neg_stock.status_code == 422

    neg_price = client.post(
        "/api/products",
        json={
            "name": "Hatalı Fiyat",
            "cost_price": -10.0,
            "sale_price": 15.0,
            "stock_quantity": 5,
            "min_stock_level": 2,
        },
        headers=headers,
    )
    assert neg_price.status_code == 422

    valid_prod = client.post(
        "/api/products",
        json={
            "name": "Sağlam Ürün",
            "cost_price": 10.0,
            "sale_price": 20.0,
            "stock_quantity": 5,
            "min_stock_level": 2,
        },
        headers=headers,
    ).json()

    neg_sale = client.post(
        "/api/sales",
        json={"payment_method": "cash", "items": [{"product_id": valid_prod["id"], "quantity": -1}]},
        headers=headers,
    )
    assert neg_sale.status_code == 422

    neg_exp = client.post(
        "/api/expenses",
        json={"title": "Hatalı Gider", "category": "other", "amount": -50.0, "payment_method": "cash"},
        headers=headers,
    )
    assert neg_exp.status_code == 422


def test_corrupted_and_blank_ocr_receipt_handling(client: TestClient) -> None:
    """Corrupted receipt bytes and blank images are handled safely without 500 errors."""
    token, _ = _register_and_login(client, "ocr_edge@esnaf.com", "OCR Edge Market")
    headers = {"Authorization": f"Bearer {token}"}

    bad_ext = client.post(
        "/api/receipts/scan",
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    corrupted_img = client.post(
        "/api/receipts/scan",
        files={"file": ("bozuk.png", b"not-a-valid-png-image", "image/png")},
        headers=headers,
    )
    assert corrupted_img.status_code in (400, 422)

    blank_buf = BytesIO()
    Image.new("RGB", (200, 200), color="white").save(blank_buf, format="PNG")
    blank_res = client.post(
        "/api/receipts/scan",
        files={"file": ("bos_fis.png", blank_buf.getvalue(), "image/png")},
        headers=headers,
    )
    assert blank_res.status_code == 201, blank_res.text
    assert blank_res.json()["status"] in ("manual_required", "scanned")


def test_ml_insufficient_data_fallback(client: TestClient) -> None:
    """ML sales forecast with only 1 sale falls back safely instead of crashing."""
    token, _ = _register_and_login(client, "ml_edge@esnaf.com", "ML Edge Market")
    headers = {"Authorization": f"Bearer {token}"}

    prod = client.post(
        "/api/products",
        json={
            "name": "Tek Satış Ürün",
            "cost_price": 20.0,
            "sale_price": 40.0,
            "stock_quantity": 20,
            "min_stock_level": 5,
        },
        headers=headers,
    ).json()
    client.post(
        "/api/sales",
        json={"payment_method": "cash", "items": [{"product_id": prod["id"], "quantity": 1}]},
        headers=headers,
    )

    forecast_res = client.get("/api/ml/sales-forecast", headers=headers)
    assert forecast_res.status_code == 200, forecast_res.text
    data = forecast_res.json()
    assert data["is_fallback"] is True
    assert "daily_series" in data
    assert len(data["daily_series"]) >= 1
