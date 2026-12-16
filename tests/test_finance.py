"""Phase 4 tests: expenses, cash flow, net profit, period comparison, RBAC, margins, and anomalies."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.finance import Expense
from app.models.sales import Sale
from app.models.user import User, UserRole


def _register_and_login(
    client: TestClient,
    business_name: str,
    email: str,
    password: str = "GucluSifre123",
    full_name: str = "İşletme Sahibi",
) -> dict:
    reg_res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "sector": "Market",
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert reg_res.status_code == 201
    return reg_res.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_product(
    client: TestClient,
    token: str,
    name: str,
    cost_price: float,
    sale_price: float,
    stock_quantity: int = 50,
) -> dict:
    res = client.post(
        "/api/products",
        headers=_auth_headers(token),
        json={
            "name": name,
            "unit": "Adet",
            "cost_price": cost_price,
            "sale_price": sale_price,
            "stock_quantity": stock_quantity,
            "min_stock_level": 5,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_finance_page_served(client: TestClient) -> None:
    """Finance HTML page should be served."""
    res = client.get("/finance")
    assert res.status_code == 200
    assert "Finans, Gelir-Gider ve Nakit Akışı" in res.text


def test_expense_crud_updates_summary_and_cash_flow(client: TestClient) -> None:
    """Adding and deleting expenses should accurately update net profit and cash flow logs."""
    auth_data = _register_and_login(client, "Bereket Market", "owner@bereket.com")
    token = auth_data["access_token"]

    product = _create_product(client, token, "Zeytinyağı 1L", cost_price=120.0, sale_price=200.0)

    # Create a sale of 2 units = 400 TL revenue
    sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={
            "payment_method": "cash",
            "discount_amount": 0,
            "items": [{"product_id": product["id"], "quantity": 2}],
        },
    )
    assert sale_res.status_code == 201

    # Add an expense of 150 TL
    exp_res = client.post(
        "/api/expenses",
        headers=_auth_headers(token),
        json={
            "category": "utilities",
            "title": "Su Faturası",
            "amount": 150.0,
            "payment_method": "transfer",
            "notes": "Aralık dönemi",
        },
    )
    assert exp_res.status_code == 201
    expense_id = exp_res.json()["id"]

    summary_res = client.get(
        "/api/finance/summary?period=monthly",
        headers=_auth_headers(token),
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    ps = summary["period_summary"]
    assert ps["revenue"] == 400.0
    assert ps["expenses"] == 150.0
    assert ps["net_profit"] == 250.0
    assert ps["status"] == "profit"
    assert len(summary["recent_cash_flows"]) == 2
    directions = {log["direction"] for log in summary["recent_cash_flows"]}
    assert directions == {"inflow", "outflow"}

    # Delete the expense and verify summary updates
    del_res = client.delete(f"/api/expenses/{expense_id}", headers=_auth_headers(token))
    assert del_res.status_code == 200

    summary_after = client.get(
        "/api/finance/summary?period=monthly",
        headers=_auth_headers(token),
    ).json()
    assert summary_after["period_summary"]["expenses"] == 0.0
    assert summary_after["period_summary"]["net_profit"] == 400.0
    assert len(summary_after["recent_cash_flows"]) == 1


def test_period_comparison_percentages(client: TestClient, db_session: Session) -> None:
    """Previous period revenue, expenses, and change percentages should be calculated."""
    auth_data = _register_and_login(client, "Yıldız Bakkal", "owner@yildiz.com")
    token = auth_data["access_token"]
    product = _create_product(client, token, "Kahve", cost_price=50.0, sale_price=100.0)

    # Previous period sale (40 days ago): 200 TL
    prev_sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={"payment_method": "cash", "items": [{"product_id": product["id"], "quantity": 2}]},
    )
    assert prev_sale_res.status_code == 201
    prev_sale = db_session.get(Sale, prev_sale_res.json()["id"])
    assert prev_sale is not None
    prev_sale.sale_date = datetime.now(timezone.utc) - timedelta(days=40)

    # Previous period expense (40 days ago): 100 TL
    prev_exp_res = client.post(
        "/api/expenses",
        headers=_auth_headers(token),
        json={"category": "rent", "title": "Geçmiş Kira", "amount": 100.0},
    )
    assert prev_exp_res.status_code == 201
    prev_exp = db_session.get(Expense, prev_exp_res.json()["id"])
    assert prev_exp is not None
    prev_exp.expense_date = datetime.now(timezone.utc) - timedelta(days=40)
    db_session.commit()

    # Current period sale: 300 TL (+50% vs 200 TL)
    curr_sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={"payment_method": "card", "items": [{"product_id": product["id"], "quantity": 3}]},
    )
    assert curr_sale_res.status_code == 201

    # Current period expense: 150 TL (+50% vs 100 TL)
    curr_exp_res = client.post(
        "/api/expenses",
        headers=_auth_headers(token),
        json={"category": "rent", "title": "Güncel Kira", "amount": 150.0},
    )
    assert curr_exp_res.status_code == 201

    summary = client.get(
        "/api/finance/summary?period=monthly",
        headers=_auth_headers(token),
    ).json()
    ps = summary["period_summary"]
    assert ps["revenue"] == 300.0
    assert ps["previous_revenue"] == 200.0
    assert ps["revenue_change_pct"] == 50.0
    assert ps["expenses"] == 150.0
    assert ps["previous_expenses"] == 100.0
    assert ps["expense_change_pct"] == 50.0
    assert ps["net_profit"] == 150.0
    assert ps["previous_net_profit"] == 100.0
    assert ps["net_profit_change_pct"] == 50.0


def test_staff_rbac_restrictions(client: TestClient, db_session: Session) -> None:
    """Staff can add/list expenses but cannot view financial summary, margins, or delete expenses."""
    auth_data = _register_and_login(client, "Demir Ticaret", "owner@demir.com")
    owner_token = auth_data["access_token"]
    business_id = auth_data["business"]["id"]

    staff_user = User(
        business_id=business_id,
        full_name="Kasiyer Ali",
        email="ali@demir.com",
        password_hash=hash_password("Personel123"),
        role=UserRole.STAFF,
        is_active=True,
    )
    db_session.add(staff_user)
    db_session.commit()

    login_res = client.post(
        "/api/auth/login",
        json={"email": "ali@demir.com", "password": "Personel123"},
    )
    assert login_res.status_code == 200
    staff_token = login_res.json()["access_token"]

    # Staff can create and list expenses
    exp_res = client.post(
        "/api/expenses",
        headers=_auth_headers(staff_token),
        json={"category": "supplies", "title": "Poşet Alımı", "amount": 45.0},
    )
    assert exp_res.status_code == 201
    expense_id = exp_res.json()["id"]

    list_res = client.get("/api/expenses", headers=_auth_headers(staff_token))
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    # Staff is blocked (403) from summary, margins, and expense deletion
    assert (
        client.get("/api/finance/summary", headers=_auth_headers(staff_token)).status_code
        == 403
    )
    assert (
        client.get("/api/finance/margins", headers=_auth_headers(staff_token)).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/expenses/{expense_id}", headers=_auth_headers(staff_token)
        ).status_code
        == 403
    )

    # Owner can access summary and delete
    assert (
        client.get("/api/finance/summary", headers=_auth_headers(owner_token)).status_code
        == 200
    )
    assert (
        client.delete(
            f"/api/expenses/{expense_id}", headers=_auth_headers(owner_token)
        ).status_code
        == 200
    )


def test_expense_anomaly_detection(client: TestClient) -> None:
    """Unusually high expense spike should be flagged by z-score anomaly detection."""
    auth_data = _register_and_login(client, "Anadolu Kırtasiye", "owner@anadolu.com")
    token = auth_data["access_token"]

    normal_amounts = [200.0, 210.0, 195.0, 205.0]
    for idx, amount in enumerate(normal_amounts):
        res = client.post(
            "/api/expenses",
            headers=_auth_headers(token),
            json={
                "category": "utilities",
                "title": f"Normal Fatura {idx + 1}",
                "amount": amount,
            },
        )
        assert res.status_code == 201

    spike_res = client.post(
        "/api/expenses",
        headers=_auth_headers(token),
        json={
            "category": "utilities",
            "title": "Olağan Dışı Elektrik Faturası",
            "amount": 2500.0,
        },
    )
    assert spike_res.status_code == 201

    summary = client.get(
        "/api/finance/summary?period=monthly",
        headers=_auth_headers(token),
    ).json()
    anomalies = summary["anomalies"]
    assert len(anomalies) >= 1
    top = anomalies[0]
    assert top["title"] == "Olağan Dışı Elektrik Faturası"
    assert top["severity"] == "high"
    assert top["z_score"] >= 2.0


def test_product_margins_calculation(client: TestClient) -> None:
    """Product margin endpoint should compute unit profit, margin %, markup %, and realized profit."""
    auth_data = _register_and_login(client, "Ege Manav", "owner@ege.com")
    token = auth_data["access_token"]

    p1 = _create_product(client, token, "Bal 1Kg", cost_price=60.0, sale_price=100.0)
    sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={"payment_method": "cash", "items": [{"product_id": p1["id"], "quantity": 3}]},
    )
    assert sale_res.status_code == 201

    margins_res = client.get("/api/finance/margins", headers=_auth_headers(token))
    assert margins_res.status_code == 200
    data = margins_res.json()
    assert data["total"] == 1
    assert data["average_margin_pct"] == 40.0
    item = data["items"][0]
    assert item["unit_profit"] == 40.0
    assert item["margin_pct"] == 40.0
    assert item["sold_quantity"] == 3
    assert item["total_revenue"] == 300.0
    assert item["total_cost"] == 180.0
    assert item["total_profit"] == 120.0


def test_finance_tenant_isolation(client: TestClient) -> None:
    """Businesses must not access or delete another business's expenses or finance summary."""
    token_a = _register_and_login(client, "İşletme A", "a@tenant.com")["access_token"]
    token_b = _register_and_login(client, "İşletme B", "b@tenant.com")["access_token"]

    exp_a = client.post(
        "/api/expenses",
        headers=_auth_headers(token_a),
        json={"category": "rent", "title": "A Dükkan Kirası", "amount": 5000.0},
    )
    assert exp_a.status_code == 201
    exp_a_id = exp_a.json()["id"]

    list_b = client.get("/api/expenses", headers=_auth_headers(token_b)).json()
    assert list_b["total"] == 0

    del_b = client.delete(f"/api/expenses/{exp_a_id}", headers=_auth_headers(token_b))
    assert del_b.status_code == 404

    summary_b = client.get(
        "/api/finance/summary?period=monthly",
        headers=_auth_headers(token_b),
    ).json()
    assert summary_b["period_summary"]["expenses"] == 0.0
