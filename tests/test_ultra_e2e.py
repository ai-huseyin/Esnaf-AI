"""Ultra end-to-end integration, CSP compliance, and stress tests across all modules."""

import io
from pathlib import Path
import re

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw


def test_all_pages_and_static_assets_csp_compliant(client: TestClient) -> None:
    """Every HTML page and static JS/CSS asset must load with 200 OK and obey CSP."""
    pages = [
        "/",
        "/login",
        "/register",
        "/products",
        "/sales",
        "/customers",
        "/finance",
        "/receipts",
        "/ml",
        "/assistant",
        "/dashboard",
    ]
    for path in pages:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} failed with {resp.status_code}"
        assert "Content-Security-Policy" in resp.headers
        # Inline event handlers (onclick=...) and inline <script> blocks are blocked by CSP
        inline_handlers = re.findall(r"\s(on[a-z]+)=[\"']", resp.text, re.IGNORECASE)
        assert not inline_handlers, f"{path} contains CSP-blocked inline handlers: {inline_handlers}"
        inline_scripts = re.findall(
            r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>",
            resp.text,
            re.DOTALL | re.IGNORECASE,
        )
        non_empty_inline = [s.strip() for s in inline_scripts if s.strip()]
        assert not non_empty_inline, f"{path} contains CSP-blocked inline <script>"

        for src in re.findall(r'src=["\'](/static/[^"\']+)["\']', resp.text):
            asset_resp = client.get(src)
            assert asset_resp.status_code == 200, f"Missing JS asset {src} referenced in {path}"

        for href in re.findall(r'href=["\'](/static/[^"\']+)["\']', resp.text):
            asset_resp = client.get(href)
            assert asset_resp.status_code == 200, f"Missing CSS/static asset {href} referenced in {path}"


def test_full_business_lifecycle_e2e(client: TestClient) -> None:
    """Walk through a complete real-world esnaf workflow across all 10 modules."""
    # 1. Owner registers
    reg = client.post(
        "/api/auth/register",
        json={
            "business_name": "Ultra Esnaf Market",
            "sector": "Perakende",
            "phone": "05551234567",
            "address": "İstanbul Kadıköy",
            "full_name": "Kemal Kaya",
            "email": "kemal@ultraesnaf.com",
            "password": "UltraStrong123!",
        },
    )
    assert reg.status_code == 201, reg.text
    owner_token = reg.json()["access_token"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # 2. Owner creates a staff user and verifies staff login + RBAC
    staff_reg = client.post(
        "/api/auth/staff",
        json={
            "full_name": "Zeynep Personel",
            "email": "zeynep@ultraesnaf.com",
            "password": "StaffStrong123!",
            "role": "staff",
        },
        headers=owner_headers,
    )
    assert staff_reg.status_code == 201, staff_reg.text

    staff_login = client.post(
        "/api/auth/login",
        json={"email": "zeynep@ultraesnaf.com", "password": "StaffStrong123!"},
    )
    assert staff_login.status_code == 200, staff_login.text
    staff_headers = {"Authorization": f"Bearer {staff_login.json()['access_token']}"}

    # Staff cannot access owner-only reports
    assert client.get("/api/reports/pdf", headers=staff_headers).status_code == 403

    # 3. Category & Product creation
    cat_resp = client.post(
        "/api/categories",
        json={"name": "Kahve & Çay", "description": "Sıcak içecekler"},
        headers=owner_headers,
    )
    assert cat_resp.status_code == 201, cat_resp.text
    cat_id = cat_resp.json()["id"]

    prod_resp = client.post(
        "/api/products",
        json={
            "category_id": cat_id,
            "name": "Türk Kahvesi 250g",
            "sku": "ULTRA-TK-250",
            "barcode": "869999900001",
            "unit": "adet",
            "purchase_price": "50.00",
            "sale_price": "90.00",
            "stock_quantity": 20,
            "critical_stock_level": 5,
        },
        headers=owner_headers,
    )
    assert prod_resp.status_code == 201, prod_resp.text
    prod_id = prod_resp.json()["id"]

    # 4. Stock movement in (+10 => 30)
    move_resp = client.post(
        "/api/stock/movements",
        json={"product_id": prod_id, "movement_type": "in", "quantity": 10, "note": "Depo girişi"},
        headers=owner_headers,
    )
    assert move_resp.status_code == 201, move_resp.text
    assert move_resp.json()["new_stock"] == 30

    # 5. Customer & Atomic Sale (with duplicate cart lines consolidated)
    cust_resp = client.post(
        "/api/customers",
        json={"full_name": "Mehmet Öz", "phone": "05321234567", "email": "mehmet@test.com"},
        headers=staff_headers,
    )
    assert cust_resp.status_code == 201, cust_resp.text
    cust_id = cust_resp.json()["id"]

    sale_resp = client.post(
        "/api/sales",
        json={
            "customer_id": cust_id,
            "payment_method": "card",
            "discount_amount": "10.00",
            "items": [
                {"product_id": prod_id, "quantity": 2},
                {"product_id": prod_id, "quantity": 3},
            ],
        },
        headers=staff_headers,
    )
    assert sale_resp.status_code == 201, sale_resp.text
    # 5 * 90 - 10 = 440.00; stock left = 25
    assert float(sale_resp.json()["final_amount"]) == 440.00

    # Stock oversell guard: requesting 26 when only 25 remain must fail atomically
    oversell = client.post(
        "/api/sales",
        json={
            "payment_method": "cash",
            "items": [
                {"product_id": prod_id, "quantity": 15},
                {"product_id": prod_id, "quantity": 11},
            ],
        },
        headers=staff_headers,
    )
    assert oversell.status_code == 400
    assert client.get(f"/api/products/{prod_id}", headers=owner_headers).json()["stock_quantity"] == 25

    # 6. Finance Expense & Summary
    exp_resp = client.post(
        "/api/expenses",
        json={
            "category": "rent",
            "title": "Dükkan Kirası",
            "amount": "5000.00",
            "payment_method": "transfer",
        },
        headers=owner_headers,
    )
    assert exp_resp.status_code == 201, exp_resp.text
    assert client.get("/api/finance/summary?period=monthly", headers=owner_headers).status_code == 200
    assert client.get("/api/finance/margins", headers=owner_headers).status_code == 200

    # 7. Receipt Upload + Convert to Expense + Double Conversion Guard
    img = Image.new("RGB", (300, 180), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((15, 20), "TEST MARKET\nTOPLAM 120.00 TL", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    rec_resp = client.post(
        "/api/receipts/scan",
        files={"file": ("ultra_fis.png", buf, "image/png")},
        headers=owner_headers,
    )
    assert rec_resp.status_code == 201, rec_resp.text
    rec_id = rec_resp.json()["id"]

    assert client.get(f"/api/receipts/{rec_id}/image", headers=owner_headers).status_code == 200

    conv = client.post(
        f"/api/receipts/{rec_id}/to-expense",
        json={
            "merchant_name": "Test Market",
            "total_amount": "120.00",
            "category": "supplies",
            "payment_method": "card",
        },
        headers=owner_headers,
    )
    assert conv.status_code == 200, conv.text

    # Second conversion of same receipt must be rejected
    conv_dup = client.post(
        f"/api/receipts/{rec_id}/to-expense",
        json={
            "merchant_name": "Test Market",
            "total_amount": "120.00",
            "category": "supplies",
            "payment_method": "card",
        },
        headers=owner_headers,
    )
    assert conv_dup.status_code == 400

    # 8. ML Endpoints
    for ep in (
        "/api/ml/sales-forecast",
        "/api/ml/reorder-suggestions",
        "/api/ml/customer-segments",
        "/api/ml/churn-risk",
    ):
        assert client.get(ep, headers=owner_headers).status_code == 200

    sim = client.post(
        "/api/ml/price-simulation",
        json={"product_id": prod_id, "price_change_percent": 10.0},
        headers=owner_headers,
    )
    assert sim.status_code == 200, sim.text

    sim_below_cost = client.post(
        "/api/ml/price-simulation",
        json={"product_id": prod_id, "price_change_percent": -50.0},
        headers=owner_headers,
    )
    assert sim_below_cost.status_code == 200, sim_below_cost.text

    # 9. Assistant
    assert client.get("/api/assistant/suggestions", headers=owner_headers).status_code == 200
    ask = client.post(
        "/api/assistant/ask",
        json={"question": "Bu ay ne kadar satış yaptım?"},
        headers=owner_headers,
    )
    assert ask.status_code == 200, ask.text

    # 10. Dashboard & Reports (PDF + Excel)
    assert client.get("/api/dashboard/summary", headers=owner_headers).status_code == 200
    assert client.get("/api/notifications", headers=owner_headers).status_code == 200

    pdf = client.get("/api/reports/pdf", headers=owner_headers)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    xlsx = client.get("/api/reports/excel", headers=owner_headers)
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
