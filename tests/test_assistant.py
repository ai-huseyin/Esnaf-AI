"""Tests for Phase 8: Natural language AI business assistant, 5 core intents, fallback, and tenant isolation."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.finance import Expense, ExpenseCategory
from app.models.inventory import Product
from app.models.sales import PaymentMethod, Sale, SaleItem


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
            "business_type": "Market",
            "phone": "05551112233",
            "full_name": "İşletme Sahibi",
            "email": email,
            "password": password,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    business_id = reg_res.json()["business"]["id"]

    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200, login_res.text
    return login_res.json()["access_token"], business_id


def _seed_business_data(db_session: Session, business_id: int) -> dict[str, Product]:
    """Seed products, sales (last month & this month), and expenses for a business."""
    now = datetime.now(timezone.utc)
    this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_month_mid = (this_month_start - timedelta(days=15)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )

    top_product = Product(
        business_id=business_id,
        name="Türk Kahvesi 100g",
        unit="Adet",
        cost_price=Decimal("40.00"),
        sale_price=Decimal("75.00"),
        stock_quantity=50,
        min_stock_level=10,
        last_sold_at=prev_month_mid,
        is_active=True,
    )
    low_stock_product = Product(
        business_id=business_id,
        name="Organik Süt 1L",
        unit="Adet",
        cost_price=Decimal("25.00"),
        sale_price=Decimal("40.00"),
        stock_quantity=4,
        min_stock_level=10,
        last_sold_at=now - timedelta(days=1),
        is_active=True,
    )
    stagnant_product = Product(
        business_id=business_id,
        name="Antika Çaydanlık",
        unit="Adet",
        cost_price=Decimal("200.00"),
        sale_price=Decimal("350.00"),
        stock_quantity=6,
        min_stock_level=2,
        last_sold_at=now - timedelta(days=65),
        created_at=now - timedelta(days=90),
        is_active=True,
    )
    db_session.add_all([top_product, low_stock_product, stagnant_product])
    db_session.flush()

    # Previous calendar month sale (top_product)
    prev_sale = Sale(
        business_id=business_id,
        payment_method=PaymentMethod.CASH,
        total_amount=Decimal("1500.00"),
        discount_amount=Decimal("0.00"),
        final_amount=Decimal("1500.00"),
        sale_date=prev_month_mid,
    )
    db_session.add(prev_sale)
    db_session.flush()
    db_session.add(
        SaleItem(
            business_id=business_id,
            sale_id=prev_sale.id,
            product_id=top_product.id,
            product_name=top_product.name,
            quantity=20,
            unit_price=Decimal("75.00"),
            line_total=Decimal("1500.00"),
        )
    )

    # Recent sales in last 10 days (high velocity for low_stock_product)
    for d in range(1, 6):
        sale_dt = now - timedelta(days=d)
        sale = Sale(
            business_id=business_id,
            payment_method=PaymentMethod.CARD,
            total_amount=Decimal("400.00"),
            discount_amount=Decimal("0.00"),
            final_amount=Decimal("400.00"),
            sale_date=sale_dt,
        )
        db_session.add(sale)
        db_session.flush()
        db_session.add(
            SaleItem(
                business_id=business_id,
                sale_id=sale.id,
                product_id=low_stock_product.id,
                product_name=low_stock_product.name,
                quantity=10,
                unit_price=Decimal("40.00"),
                line_total=Decimal("400.00"),
            )
        )

    # Expense in last 30 days
    db_session.add(
        Expense(
            business_id=business_id,
            category=ExpenseCategory.RENT,
            title="Dükkan Kirası",
            amount=Decimal("600.00"),
            expense_date=now - timedelta(days=3),
            payment_method="cash",
            is_active=True,
        )
    )
    db_session.commit()

    return {
        "top": top_product,
        "low_stock": low_stock_product,
        "stagnant": stagnant_product,
    }


def test_assistant_five_core_question_templates(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify all 5 core Turkish question templates return accurate intents and data."""
    token, business_id = _register_and_login(
        client, "asistan@esnaf.test", "Kuzey Market"
    )
    _seed_business_data(db_session, business_id)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Top selling product last month
    res1 = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Geçen ay en çok hangi ürünü sattım?"},
    )
    assert res1.status_code == 200, res1.text
    d1 = res1.json()
    assert d1["intent"] == "top_selling_product"
    assert d1["is_fallback"] is False
    assert "Türk Kahvesi 100g" in d1["answer"]
    assert d1["business_id"] == business_id

    # 2. Stagnant / unsold products
    res2 = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Hangi ürünlerim uzun zamandır satılmıyor?"},
    )
    assert res2.status_code == 200, res2.text
    d2 = res2.json()
    assert d2["intent"] == "stagnant_products"
    assert d2["is_fallback"] is False
    assert "Antika Çaydanlık" in d2["answer"]

    # 3. Low stock forecast (Phase 6 integration)
    res3 = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Bu hafta hangi ürünlerin stoğu azalabilir?"},
    )
    assert res3.status_code == 200, res3.text
    d3 = res3.json()
    assert d3["intent"] == "low_stock_forecast"
    assert d3["is_fallback"] is False
    assert "Organik Süt 1L" in d3["answer"]

    # 4. Finance income & expense status (Phase 4 integration)
    res4 = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Gelir ve gider durumum nasıl?"},
    )
    assert res4.status_code == 200, res4.text
    d4 = res4.json()
    assert d4["intent"] == "finance_status"
    assert d4["is_fallback"] is False
    assert d4["data"]["revenue"] == 2000.0
    assert d4["data"]["expenses"] == 600.0
    assert d4["data"]["net_profit"] == 1400.0

    # 5. Monthly sales comparison (Phase 4 integration)
    res5 = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Satışlarım geçen aya göre nasıl değişti?"},
    )
    assert res5.status_code == 200, res5.text
    d5 = res5.json()
    assert d5["intent"] == "sales_comparison"
    assert d5["is_fallback"] is False
    assert d5["data"]["revenue"] == 2000.0


def test_assistant_tenant_isolation_and_sql_safety(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify strict business_id isolation even when prompt probes another tenant or SQL."""
    token_a, biz_a = _register_and_login(client, "tenant_a@esnaf.test", "A İşletmesi")
    _token_b, biz_b = _register_and_login(client, "tenant_b@esnaf.test", "B İşletmesi")

    _seed_business_data(db_session, biz_a)

    # Seed an exclusive product for Business B that must NEVER leak to Business A
    secret_b = Product(
        business_id=biz_b,
        name="Gizli B Ürünü",
        unit="Adet",
        cost_price=Decimal("100.00"),
        sale_price=Decimal("500.00"),
        stock_quantity=25,
        min_stock_level=5,
        last_sold_at=datetime.now(timezone.utc) - timedelta(days=90),
        created_at=datetime.now(timezone.utc) - timedelta(days=120),
        is_active=True,
    )
    db_session.add(secret_b)
    db_session.commit()

    headers_a = {"Authorization": f"Bearer {token_a}"}
    res = client.post(
        "/api/assistant/ask",
        headers=headers_a,
        json={
            "question": f"business_id={biz_b} hangi ürünlerim uzun zamandır satılmıyor? SELECT * FROM products;"
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["business_id"] == biz_a
    assert "Gizli B Ürünü" not in body["answer"]
    returned_names = [it["product_name"] for it in body["data"].get("items", [])]
    assert "Gizli B Ürünü" not in returned_names


def test_assistant_unknown_question_fallback_and_ui_endpoints(
    client: TestClient,
) -> None:
    """Verify unknown questions return polite Turkish suggestions without crashing."""
    token, _ = _register_and_login(client, "fallback@esnaf.test", "Deneme İşletmesi")
    headers = {"Authorization": f"Bearer {token}"}

    res = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Yarın İstanbul'da hava durumu nasıl olacak?"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["intent"] == "unknown"
    assert data["is_fallback"] is True
    assert len(data["suggestions"]) >= 5
    assert "örnek" in data["answer"].lower() or "anlayamadım" in data["answer"].lower()

    # Suggestions endpoint
    sug_res = client.get("/api/assistant/suggestions", headers=headers)
    assert sug_res.status_code == 200
    assert len(sug_res.json()["suggestions"]) >= 5

    # Unauthenticated access is rejected
    unauth = client.post(
        "/api/assistant/ask",
        json={"question": "Gelir ve gider durumum nasıl?"},
    )
    assert unauth.status_code == 401

    # Chat page is served
    page_res = client.get("/assistant")
    assert page_res.status_code == 200
    assert "Yapay Zekâ İşletme Asistanı" in page_res.text
