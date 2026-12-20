"""Tests for Phase 10: PDF and Excel report generation, Turkish character safety, RBAC, and tenant isolation."""

from datetime import date, timedelta
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User, UserRole


def _register_owner(
    client: TestClient,
    email: str,
    business_name: str,
    password: str = "GucluSifre123!",
) -> tuple[str, int]:
    reg_res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "business_type": "Market",
            "phone": "05551112233",
            "full_name": "İşletme Sahibi",
            "email": email,
            "password": password,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    business_id = reg_res.json()["business"]["id"]
    login_res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text
    return login_res.json()["access_token"], business_id


def test_pdf_and_excel_reports_with_turkish_characters(client: TestClient) -> None:
    """Owner can download valid PDF and Excel reports containing Turkish characters and KPIs."""
    token, _ = _register_owner(client, "rapor@esnaf.com", "Şahin Çarşı Marketi")
    headers = {"Authorization": f"Bearer {token}"}

    cat_res = client.post("/api/categories", json={"name": "İçecekler & Şekerleme"}, headers=headers)
    assert cat_res.status_code == 201, cat_res.text
    category_id = cat_res.json()["id"]

    prod_res = client.post(
        "/api/products",
        json={
            "name": "Türk Kahvesi Öğütülmüş 250g",
            "category_id": category_id,
            "sku": "KAHVE-250",
            "unit": "Paket",
            "cost_price": 45.0,
            "sale_price": 80.0,
            "stock_quantity": 4,
            "min_stock_level": 10,
        },
        headers=headers,
    )
    assert prod_res.status_code == 201, prod_res.text
    product_id = prod_res.json()["id"]

    cust_res = client.post(
        "/api/customers",
        json={"full_name": "Çağrı Gökçe", "phone": "05321234567"},
        headers=headers,
    )
    assert cust_res.status_code == 201, cust_res.text
    customer_id = cust_res.json()["id"]

    sale_res = client.post(
        "/api/sales",
        json={
            "customer_id": customer_id,
            "payment_method": "card",
            "discount_amount": 0,
            "items": [{"product_id": product_id, "quantity": 2}],
            "note": "Öğle satışı",
        },
        headers=headers,
    )
    assert sale_res.status_code == 201, sale_res.text

    exp_res = client.post(
        "/api/expenses",
        json={
            "title": "Dükkan Elektrik Faturası",
            "category": "utilities",
            "amount": 120.0,
            "payment_method": "transfer",
            "notes": "Şubat dönemi",
        },
        headers=headers,
    )
    assert exp_res.status_code == 201, exp_res.text

    today = date.today()
    start = (today - timedelta(days=7)).isoformat()
    end = today.isoformat()

    pdf_res = client.get(f"/api/reports/pdf?start_date={start}&end_date={end}", headers=headers)
    assert pdf_res.status_code == 200, pdf_res.text
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert f"esnaf_rapor_{today.strftime('%Y%m%d')}.pdf" in pdf_res.headers["content-disposition"]
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 1000

    xlsx_res = client.get(f"/api/reports/excel?start_date={start}&end_date={end}", headers=headers)
    assert xlsx_res.status_code == 200, xlsx_res.text
    assert (
        xlsx_res.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert f"esnaf_rapor_{today.strftime('%Y%m%d')}.xlsx" in xlsx_res.headers["content-disposition"]

    wb = load_workbook(BytesIO(xlsx_res.content))
    assert wb.sheetnames == ["Özet", "Ürünler ve Stok", "Satışlar", "Finans ve Giderler"]

    summary_rows = list(wb["Özet"].iter_rows(values_only=True))
    summary_dict = {row[0]: row[1] for row in summary_rows[1:]}
    assert summary_dict["İşletme Adı"] == "Şahin Çarşı Marketi"
    assert summary_dict["Toplam Satış (TL)"] == 160.0
    assert summary_dict["Toplam Gider (TL)"] == 120.0
    assert summary_dict["Net Kâr (TL)"] == 40.0

    product_rows = list(wb["Ürünler ve Stok"].iter_rows(values_only=True))
    assert product_rows[1][1] == "Türk Kahvesi Öğütülmüş 250g"
    assert product_rows[1][9] == "Kritik"

    sale_rows = list(wb["Satışlar"].iter_rows(values_only=True))
    assert sale_rows[1][2] == "Çağrı Gökçe"
    assert sale_rows[1][6] == 160.0

    expense_rows = list(wb["Finans ve Giderler"].iter_rows(values_only=True))
    assert expense_rows[1][2] == "Dükkan Elektrik Faturası"
    assert expense_rows[1][3] == "Faturalar"


def test_reports_require_owner_role_and_valid_dates(client: TestClient, db_session: Session) -> None:
    """Staff users are blocked (403) from reports and invalid date ranges return 422."""
    owner_token, business_id = _register_owner(client, "owner@esnaf.com", "Sahip Market")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    staff_user = User(
        business_id=business_id,
        full_name="Kasiyer Personel",
        email="kasiyer@esnaf.com",
        password_hash=hash_password("Personel123!"),
        role=UserRole.STAFF,
        is_active=True,
    )
    db_session.add(staff_user)
    db_session.commit()

    staff_login = client.post(
        "/api/auth/login",
        json={"email": "kasiyer@esnaf.com", "password": "Personel123!"},
    )
    assert staff_login.status_code == 200
    staff_headers = {"Authorization": f"Bearer {staff_login.json()['access_token']}"}

    assert client.get("/api/reports/pdf", headers=staff_headers).status_code == 403
    assert client.get("/api/reports/excel", headers=staff_headers).status_code == 403
    assert client.get("/api/reports/pdf").status_code == 401

    invalid_pdf = client.get(
        "/api/reports/pdf?start_date=2026-05-10&end_date=2026-05-01",
        headers=owner_headers,
    )
    assert invalid_pdf.status_code == 422

    invalid_excel = client.get(
        "/api/reports/excel?start_date=2026-05-10&end_date=2026-05-01",
        headers=owner_headers,
    )
    assert invalid_excel.status_code == 422


def test_reports_tenant_isolation(client: TestClient) -> None:
    """Business B's Excel report never includes Business A's products, sales, or expenses."""
    token_a, _ = _register_owner(client, "a_rapor@esnaf.com", "İşletme A")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    client.post(
        "/api/products",
        json={
            "name": "Gizli Ürün A",
            "cost_price": 10.0,
            "sale_price": 20.0,
            "stock_quantity": 5,
            "min_stock_level": 2,
        },
        headers=headers_a,
    )

    token_b, _ = _register_owner(client, "b_rapor@esnaf.com", "İşletme B")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    res_b = client.get("/api/reports/excel", headers=headers_b)
    assert res_b.status_code == 200
    wb_b = load_workbook(BytesIO(res_b.content))
    product_rows_b = list(wb_b["Ürünler ve Stok"].iter_rows(values_only=True))
    assert len(product_rows_b) == 1  # Header row only
