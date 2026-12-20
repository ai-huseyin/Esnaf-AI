"""Tests for Phase 9: Executive Dashboard summary, Notification Center, priority ordering, and tenant isolation."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.finance import Expense, ExpenseCategory
from app.models.inventory import Category, Product
from app.models.sales import Customer, PaymentMethod, Sale, SaleItem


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


def test_dashboard_requires_auth_and_serves_page(client: TestClient) -> None:
    """Dashboard API endpoints require JWT while /dashboard HTML route is accessible."""
    res_summary = client.get("/api/dashboard/summary")
    assert res_summary.status_code == 401

    res_notif = client.get("/api/notifications")
    assert res_notif.status_code == 401

    res_page = client.get("/dashboard")
    assert res_page.status_code == 200
    assert "Akıllı Yönetim Paneli" in res_page.text


def test_dashboard_summary_and_notifications_empty_business(client: TestClient) -> None:
    """Brand-new business receives empty-state flag, zero KPIs, and zero notifications."""
    token, business_id = _register_and_login(
        client, "yeni@esnaf.com", "Yeni Market"
    )
    headers = {"Authorization": f"Bearer {token}"}

    summary_res = client.get("/api/dashboard/summary", headers=headers)
    assert summary_res.status_code == 200, summary_res.text
    data = summary_res.json()

    assert data["business_id"] == business_id
    assert data["is_empty"] is True
    assert data["kpis"]["total_sales"] == 0.0
    assert data["kpis"]["net_profit"] == 0.0
    assert data["kpis"]["critical_stock_count"] == 0
    assert data["kpis"]["active_customer_count"] == 0
    assert len(data["sales_vs_expenses"]) == 6
    assert data["category_sales"] == []
    assert data["customer_segments"]["total_customers"] == 0

    notif_res = client.get("/api/notifications", headers=headers)
    assert notif_res.status_code == 200, notif_res.text
    notif_data = notif_res.json()

    assert notif_data["business_id"] == business_id
    assert notif_data["total_count"] == 0
    assert notif_data["items"] == []


def test_dashboard_summary_populated_data(
    client: TestClient,
    db_session: Session,
) -> None:
    """Populated business returns accurate KPIs, category distribution, and monthly series."""
    token, business_id = _register_and_login(
        client, "dolu@esnaf.com", "Bereket Market"
    )
    now = datetime.now(timezone.utc)

    cat_drink = Category(business_id=business_id, name="İçecek", is_active=True)
    cat_snack = Category(business_id=business_id, name="Atıştırmalık", is_active=True)
    db_session.add_all([cat_drink, cat_snack])
    db_session.flush()

    p1 = Product(
        business_id=business_id,
        category_id=cat_drink.id,
        name="Türk Kahvesi",
        unit="Adet",
        cost_price=Decimal("40.00"),
        sale_price=Decimal("100.00"),
        stock_quantity=3,
        min_stock_level=5,
        is_active=True,
    )
    p2 = Product(
        business_id=business_id,
        category_id=cat_snack.id,
        name="Fındık Bar",
        unit="Adet",
        cost_price=Decimal("15.00"),
        sale_price=Decimal("30.00"),
        stock_quantity=40,
        min_stock_level=5,
        is_active=True,
    )
    c1 = Customer(business_id=business_id, full_name="Ahmet Kaya", is_active=True)
    c2 = Customer(business_id=business_id, full_name="Ayşe Demir", is_active=True)
    db_session.add_all([p1, p2, c1, c2])
    db_session.flush()

    sale = Sale(
        business_id=business_id,
        customer_id=c1.id,
        payment_method=PaymentMethod.CASH,
        total_amount=Decimal("260.00"),
        discount_amount=Decimal("0.00"),
        final_amount=Decimal("260.00"),
        sale_date=now - timedelta(hours=2),
    )
    db_session.add(sale)
    db_session.flush()

    db_session.add_all([
        SaleItem(
            business_id=business_id,
            sale_id=sale.id,
            product_id=p1.id,
            product_name=p1.name,
            quantity=2,
            unit_price=Decimal("100.00"),
            line_total=Decimal("200.00"),
        ),
        SaleItem(
            business_id=business_id,
            sale_id=sale.id,
            product_id=p2.id,
            product_name=p2.name,
            quantity=2,
            unit_price=Decimal("30.00"),
            line_total=Decimal("60.00"),
        ),
    ])

    expense = Expense(
        business_id=business_id,
        category=ExpenseCategory.RENT,
        title="Dükkan Kirası",
        amount=Decimal("50.00"),
        expense_date=now - timedelta(hours=3),
        payment_method=PaymentMethod.TRANSFER,
        is_active=True,
    )
    db_session.add(expense)
    db_session.commit()

    headers = {"Authorization": f"Bearer {token}"}
    res = client.get("/api/dashboard/summary", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["is_empty"] is False
    kpis = data["kpis"]
    assert kpis["total_sales"] == 260.0
    assert kpis["total_expenses"] == 50.0
    # Net profit from finance_service (revenue 260 - expenses 50 - cogs 0 = 210)
    assert kpis["net_profit"] == 210.0
    assert kpis["critical_stock_count"] == 1
    assert kpis["active_customer_count"] == 2
    assert kpis["total_product_count"] == 2

    cat_names = {item["category_name"]: item for item in data["category_sales"]}
    assert "İçecek" in cat_names
    assert cat_names["İçecek"]["total_amount"] == 200.0
    assert "Atıştırmalık" in cat_names
    assert cat_names["Atıştırmalık"]["total_amount"] == 60.0

    current_month = data["sales_vs_expenses"][-1]
    assert current_month["sales"] == 260.0
    assert current_month["expenses"] == 50.0
    assert data["customer_segments"]["total_customers"] == 2


def test_notifications_priority_ordering(
    client: TestClient,
    db_session: Session,
) -> None:
    """Notification center collects critical stock, expense anomaly, and churn alerts sorted by priority."""
    token, business_id = _register_and_login(
        client, "alarm@esnaf.com", "Alarm Market"
    )
    now = datetime.now(timezone.utc)

    # 1) Out-of-stock (priority 1, critical) + Low stock (priority 2, high)
    out_prod = Product(
        business_id=business_id,
        name="Süt 1L",
        unit="Adet",
        cost_price=Decimal("20.00"),
        sale_price=Decimal("32.00"),
        stock_quantity=0,
        min_stock_level=10,
        is_active=True,
    )
    low_prod = Product(
        business_id=business_id,
        name="Ekmek",
        unit="Adet",
        cost_price=Decimal("6.00"),
        sale_price=Decimal("10.00"),
        stock_quantity=4,
        min_stock_level=5,
        is_active=True,
    )
    db_session.add_all([out_prod, low_prod])

    # 2) Normal baseline expenses + 1 huge anomaly expense
    for i in range(4):
        db_session.add(
            Expense(
                business_id=business_id,
                category=ExpenseCategory.UTILITIES,
                title=f"Rutin Fatura {i}",
                amount=Decimal("100.00"),
                expense_date=now - timedelta(days=i + 2),
                payment_method=PaymentMethod.TRANSFER,
                is_active=True,
            )
        )
    db_session.add(
        Expense(
            business_id=business_id,
            category=ExpenseCategory.UTILITIES,
            title="Olağandışı Elektrik Faturası",
            amount=Decimal("2500.00"),
            expense_date=now - timedelta(hours=1),
            payment_method=PaymentMethod.TRANSFER,
            is_active=True,
        )
    )

    # 3) Customer with old purchase -> churn risk
    old_customer = Customer(
        business_id=business_id,
        full_name="Zeynep Yılmaz",
        is_active=True,
    )
    db_session.add(old_customer)
    db_session.flush()
    db_session.add(
        Sale(
            business_id=business_id,
            customer_id=old_customer.id,
            payment_method=PaymentMethod.CASH,
            total_amount=Decimal("150.00"),
            discount_amount=Decimal("0.00"),
            final_amount=Decimal("150.00"),
            sale_date=now - timedelta(days=95),
        )
    )
    db_session.commit()

    headers = {"Authorization": f"Bearer {token}"}
    res = client.get("/api/notifications", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()

    items = data["items"]
    assert data["total_count"] == len(items)
    assert data["total_count"] >= 3

    priorities = [item["priority"] for item in items]
    assert priorities == sorted(priorities)

    types = {item["type"] for item in items}
    assert "critical_stock" in types
    assert "expense_anomaly" in types
    assert "churn_risk" in types
    assert items[0]["priority"] == 1
    assert items[0]["severity"] == "critical"


def test_dashboard_and_notifications_tenant_isolation(
    client: TestClient,
    db_session: Session,
) -> None:
    """Business B cannot see Business A's KPIs, charts, or notifications."""
    token_a, biz_a = _register_and_login(client, "a@esnaf.com", "İşletme A")
    token_b, biz_b = _register_and_login(client, "b@esnaf.com", "İşletme B")

    prod_a = Product(
        business_id=biz_a,
        name="Gizli Ürün A",
        unit="Adet",
        cost_price=Decimal("10.00"),
        sale_price=Decimal("25.00"),
        stock_quantity=0,
        min_stock_level=5,
        is_active=True,
    )
    cust_a = Customer(business_id=biz_a, full_name="Gizli Müşteri A", is_active=True)
    db_session.add_all([prod_a, cust_a])
    db_session.flush()
    db_session.add(
        Sale(
            business_id=biz_a,
            customer_id=cust_a.id,
            payment_method=PaymentMethod.CASH,
            total_amount=Decimal("500.00"),
            discount_amount=Decimal("0.00"),
            final_amount=Decimal("500.00"),
            sale_date=datetime.now(timezone.utc),
        )
    )
    db_session.commit()

    res_b_summary = client.get(
        "/api/dashboard/summary",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_b_summary.status_code == 200
    b_data = res_b_summary.json()
    assert b_data["business_id"] == biz_b
    assert b_data["is_empty"] is True
    assert b_data["kpis"]["total_sales"] == 0.0
    assert b_data["kpis"]["critical_stock_count"] == 0

    res_b_notif = client.get(
        "/api/notifications",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_b_notif.status_code == 200
    assert res_b_notif.json()["total_count"] == 0

    res_a_notif = client.get(
        "/api/notifications",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res_a_notif.status_code == 200
    assert res_a_notif.json()["total_count"] >= 1
