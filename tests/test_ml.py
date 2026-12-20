"""Tests for Phase 6: ML sales forecasting, .joblib caching, fallback, reorder suggestions, and tenant isolation."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.inventory import Product
from app.models.sales import Customer, PaymentMethod, Sale, SaleItem
from app.services import ml_service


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


def _seed_daily_sales(
    db_session: Session,
    business_id: int,
    days: int,
    base_amount: float,
    step_amount: float = 0.0,
) -> None:
    """Seed deterministic historical daily sales for a given business."""
    now = datetime.now(timezone.utc)
    for offset in range(days, 0, -1):
        sale_dt = now - timedelta(days=offset)
        amount = Decimal(str(round(base_amount + (days - offset) * step_amount, 2)))
        sale = Sale(
            business_id=business_id,
            payment_method=PaymentMethod.CASH,
            total_amount=amount,
            discount_amount=Decimal("0.00"),
            final_amount=amount,
            sale_date=sale_dt,
        )
        db_session.add(sale)
    db_session.commit()


@pytest.fixture(autouse=True)
def _isolated_models_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    models_dir = tmp_path / "models"
    monkeypatch.setattr(settings, "MODELS_DIR", str(models_dir))
    monkeypatch.setenv("MODELS_DIR", str(models_dir))
    return models_dir


def test_sales_forecast_fallback_when_no_or_insufficient_data(
    client: TestClient,
    db_session: Session,
    _isolated_models_dir: Path,
) -> None:
    """Insufficient history (< 7 days) returns safe statistical fallback without crashing or saving .joblib."""
    token, business_id = _register_and_login(
        client, "fallback@example.com", "Yeni Esnaf"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # 0 sales -> fallback with zero predictions
    res_empty = client.get("/api/ml/sales-forecast", headers=headers)
    assert res_empty.status_code == 200, res_empty.text
    data_empty = res_empty.json()
    assert data_empty["is_fallback"] is True
    assert data_empty["model_type"] == "statistical_fallback"
    assert data_empty["model_cached"] is False
    assert data_empty["daily_forecast"] == 0.0
    assert data_empty["mae"] is None
    assert data_empty["rmse"] is None
    assert not (_isolated_models_dir / f"{business_id}_sales.joblib").exists()

    # 3 days of sales (< MIN_TRAINING_DAYS=7) -> statistical average fallback
    _seed_daily_sales(db_session, business_id, days=3, base_amount=200.0)
    res_few = client.get("/api/ml/sales-forecast", headers=headers)
    assert res_few.status_code == 200, res_few.text
    data_few = res_few.json()
    assert data_few["is_fallback"] is True
    assert data_few["training_days"] == 3
    assert data_few["daily_forecast"] == pytest.approx(200.0, rel=0.05)
    assert data_few["weekly_forecast"] == pytest.approx(1400.0, rel=0.05)
    assert not (_isolated_models_dir / f"{business_id}_sales.joblib").exists()


def test_sales_forecast_trains_saves_joblib_and_uses_cache(
    client: TestClient,
    db_session: Session,
    _isolated_models_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sufficient history trains Ridge model, logs MAE/RMSE, saves .joblib, and serves from cache."""
    token, business_id = _register_and_login(
        client, "ml@example.com", "Tahmin Market"
    )
    headers = {"Authorization": f"Bearer {token}"}

    _seed_daily_sales(db_session, business_id, days=15, base_amount=500.0, step_amount=25.0)

    # First call: trains and persists models/{business_id}_sales.joblib
    res_first = client.get("/api/ml/sales-forecast", headers=headers)
    assert res_first.status_code == 200, res_first.text
    first = res_first.json()

    model_file = _isolated_models_dir / f"{business_id}_sales.joblib"
    assert model_file.exists()
    assert first["is_fallback"] is False
    assert first["model_type"] == "ridge_regression"
    assert first["model_cached"] is False
    assert first["training_days"] >= 15
    assert first["mae"] is not None and first["mae"] >= 0.0
    assert first["rmse"] is not None and first["rmse"] >= 0.0
    assert first["daily_forecast"] > 0.0
    assert first["weekly_forecast"] > first["daily_forecast"]
    assert first["monthly_forecast"] > first["weekly_forecast"]
    assert first["trend_direction"] == "up"
    assert first["seasonal_insights"]["peak_day"] is not None
    assert len(first["daily_series"]) == 7

    # Second call: must serve from .joblib cache without calling _train_and_save_model
    def _fail_if_retrained(*_args, **_kwargs):
        raise AssertionError("Model should be loaded from .joblib cache, not retrained.")

    monkeypatch.setattr(ml_service, "_train_and_save_model", _fail_if_retrained)
    res_cached = client.get("/api/ml/sales-forecast", headers=headers)
    assert res_cached.status_code == 200, res_cached.text
    cached = res_cached.json()
    assert cached["model_cached"] is True
    assert cached["daily_forecast"] == first["daily_forecast"]
    assert cached["mae"] == first["mae"]
    assert cached["rmse"] == first["rmse"]


def test_reorder_suggestions_urgency_and_velocity(
    client: TestClient,
    db_session: Session,
) -> None:
    """Reorder suggestions compute daily velocity, stockout days, and critical/warning/normal badges."""
    token, business_id = _register_and_login(
        client, "reorder@example.com", "Stok Market"
    )
    headers = {"Authorization": f"Bearer {token}"}

    prod_critical = Product(
        business_id=business_id,
        name="Acil Süt",
        sku="SUT-01",
        unit="Adet",
        cost_price=Decimal("20.00"),
        sale_price=Decimal("30.00"),
        stock_quantity=2,
        min_stock_level=5,
    )
    prod_warning = Product(
        business_id=business_id,
        name="Yakında Ekmek",
        sku="EKM-01",
        unit="Adet",
        cost_price=Decimal("8.00"),
        sale_price=Decimal("12.00"),
        stock_quantity=10,
        min_stock_level=3,
    )
    prod_normal = Product(
        business_id=business_id,
        name="Yeterli Makarna",
        sku="MAK-01",
        unit="Paket",
        cost_price=Decimal("15.00"),
        sale_price=Decimal("25.00"),
        stock_quantity=120,
        min_stock_level=10,
    )
    db_session.add_all([prod_critical, prod_warning, prod_normal])
    db_session.flush()

    sale = Sale(
        business_id=business_id,
        payment_method=PaymentMethod.CARD,
        total_amount=Decimal("1995.00"),
        discount_amount=Decimal("0.00"),
        final_amount=Decimal("1995.00"),
        sale_date=datetime.now(timezone.utc) - timedelta(days=2),
    )
    db_session.add(sale)
    db_session.flush()

    # Over 30-day lookback: 30 units = 1/day (2 days left -> critical),
    # 60 units = 2/day (5 days left -> warning), 15 units = 0.5/day (240 days left -> normal)
    db_session.add_all(
        [
            SaleItem(
                business_id=business_id,
                sale_id=sale.id,
                product_id=prod_critical.id,
                product_name=prod_critical.name,
                quantity=30,
                unit_price=Decimal("30.00"),
                line_total=Decimal("900.00"),
            ),
            SaleItem(
                business_id=business_id,
                sale_id=sale.id,
                product_id=prod_warning.id,
                product_name=prod_warning.name,
                quantity=60,
                unit_price=Decimal("12.00"),
                line_total=Decimal("720.00"),
            ),
            SaleItem(
                business_id=business_id,
                sale_id=sale.id,
                product_id=prod_normal.id,
                product_name=prod_normal.name,
                quantity=15,
                unit_price=Decimal("25.00"),
                line_total=Decimal("375.00"),
            ),
        ]
    )
    db_session.commit()

    res = client.get(
        "/api/ml/reorder-suggestions?lookback_days=30&target_coverage_days=14",
        headers=headers,
    )
    assert res.status_code == 200, res.text
    payload = res.json()

    assert payload["total_products"] == 3
    assert payload["critical_count"] == 1
    assert payload["warning_count"] == 1
    assert payload["normal_count"] == 1

    items = payload["items"]
    assert items[0]["product_name"] == "Acil Süt"
    assert items[0]["urgency"] == "critical"
    assert items[0]["daily_sales_velocity"] == pytest.approx(1.0)
    assert items[0]["days_until_stockout"] == pytest.approx(2.0)
    assert items[0]["recommended_order_quantity"] == 12

    assert items[1]["product_name"] == "Yakında Ekmek"
    assert items[1]["urgency"] == "warning"
    assert items[1]["daily_sales_velocity"] == pytest.approx(2.0)
    assert items[1]["days_until_stockout"] == pytest.approx(5.0)
    assert items[1]["recommended_order_quantity"] == 18

    assert items[2]["product_name"] == "Yeterli Makarna"
    assert items[2]["urgency"] == "normal"
    assert items[2]["recommended_order_quantity"] == 0


def test_ml_tenant_isolation_and_auth_required(
    client: TestClient,
    db_session: Session,
    _isolated_models_dir: Path,
) -> None:
    """Models, forecasts, and reorder suggestions are strictly isolated per business_id."""
    unauth = client.get("/api/ml/sales-forecast")
    assert unauth.status_code == 401

    token_a, biz_a = _register_and_login(client, "tenant_a@example.com", "İşletme A")
    token_b, biz_b = _register_and_login(client, "tenant_b@example.com", "İşletme B")

    _seed_daily_sales(db_session, biz_a, days=12, base_amount=5000.0)
    _seed_daily_sales(db_session, biz_b, days=12, base_amount=100.0)

    db_session.add(
        Product(
            business_id=biz_a,
            name="A Özel Ürün",
            unit="Adet",
            cost_price=Decimal("10.00"),
            sale_price=Decimal("20.00"),
            stock_quantity=1,
            min_stock_level=5,
        )
    )
    db_session.commit()

    res_a = client.get("/api/ml/sales-forecast", headers={"Authorization": f"Bearer {token_a}"})
    res_b = client.get("/api/ml/sales-forecast", headers={"Authorization": f"Bearer {token_b}"})
    assert res_a.status_code == 200
    assert res_b.status_code == 200

    assert res_a.json()["business_id"] == biz_a
    assert res_b.json()["business_id"] == biz_b
    assert res_a.json()["daily_forecast"] > 3000.0
    assert res_b.json()["daily_forecast"] < 500.0
    assert (_isolated_models_dir / f"{biz_a}_sales.joblib").exists()
    assert (_isolated_models_dir / f"{biz_b}_sales.joblib").exists()

    reorder_b = client.get(
        "/api/ml/reorder-suggestions",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert reorder_b.status_code == 200
    assert reorder_b.json()["total_products"] == 0
    assert reorder_b.json()["items"] == []


# ---------------------------------------------------------------------------
# Phase 7 Tests: Customer RFM / K-Means, Churn Risk & Price Simulation
# ---------------------------------------------------------------------------


def _seed_customer_with_sales(
    db_session: Session,
    business_id: int,
    full_name: str,
    recency_days: int,
    purchase_count: int,
    amount_per_purchase: float,
) -> Customer:
    """Create an active customer with deterministic purchase history."""
    now = datetime.now(timezone.utc)
    customer = Customer(
        business_id=business_id,
        full_name=full_name,
        phone="05550000000",
        is_active=True,
        created_at=now - timedelta(days=max(recency_days + 10, 100)),
    )
    db_session.add(customer)
    db_session.flush()

    for idx in range(purchase_count):
        sale_dt = now - timedelta(days=recency_days + idx * 3)
        amt = Decimal(str(round(amount_per_purchase, 2)))
        db_session.add(
            Sale(
                business_id=business_id,
                customer_id=customer.id,
                payment_method=PaymentMethod.CARD,
                total_amount=amt,
                discount_amount=Decimal("0.00"),
                final_amount=amt,
                sale_date=sale_dt,
            )
        )
    db_session.commit()
    return customer


def test_customer_segments_and_churn_fallback_when_insufficient_customers(
    client: TestClient,
    db_session: Session,
    _isolated_models_dir: Path,
) -> None:
    """Fewer than 6 customers safely falls back to rule-based RFM & heuristic churn."""
    token, business_id = _register_and_login(
        client, "cust_fallback@example.com", "Küçük Esnaf"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # 0 customers -> empty fallback
    seg_empty = client.get("/api/ml/customer-segments", headers=headers)
    assert seg_empty.status_code == 200
    assert seg_empty.json()["is_fallback"] is True
    assert seg_empty.json()["total_customers"] == 0

    churn_empty = client.get("/api/ml/churn-risk", headers=headers)
    assert churn_empty.status_code == 200
    assert churn_empty.json()["is_fallback"] is True
    assert churn_empty.json()["total_customers"] == 0

    # 3 customers (< 6) -> rule fallback
    _seed_customer_with_sales(db_session, business_id, "Sadık Ayşe", recency_days=3, purchase_count=5, amount_per_purchase=400.0)
    _seed_customer_with_sales(db_session, business_id, "Potansiyel Mehmet", recency_days=25, purchase_count=2, amount_per_purchase=200.0)
    _seed_customer_with_sales(db_session, business_id, "Riskli Ali", recency_days=75, purchase_count=1, amount_per_purchase=100.0)

    seg_res = client.get("/api/ml/customer-segments", headers=headers)
    assert seg_res.status_code == 200, seg_res.text
    seg_data = seg_res.json()
    assert seg_data["is_fallback"] is True
    assert seg_data["model_type"] == "rfm_rule_fallback"
    assert seg_data["summary"]["loyal_count"] == 1
    assert seg_data["summary"]["potential_count"] == 1
    assert seg_data["summary"]["at_risk_count"] == 1
    assert not (_isolated_models_dir / f"{business_id}_customer_segments.joblib").exists()

    churn_res = client.get("/api/ml/churn-risk", headers=headers)
    assert churn_res.status_code == 200, churn_res.text
    churn_data = churn_res.json()
    assert churn_data["is_fallback"] is True
    assert churn_data["model_type"] == "heuristic_fallback"
    for item in churn_data["items"]:
        assert 0.0 <= item["churn_score"] <= 1.0
        assert item["recommended_action"]
        assert item["campaign_message"]
    assert not (_isolated_models_dir / f"{business_id}_churn.joblib").exists()


def test_customer_segments_kmeans_and_churn_model_with_joblib_cache(
    client: TestClient,
    db_session: Session,
    _isolated_models_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sufficient customers train K-Means & LogisticRegression, persist .joblib, and serve from cache."""
    token, business_id = _register_and_login(
        client, "cust_ml@example.com", "Büyük Market"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # 3 Loyal, 3 Potential, 3 At-Risk customers
    for i in range(3):
        _seed_customer_with_sales(db_session, business_id, f"Sadık {i}", recency_days=2 + i, purchase_count=8 + i, amount_per_purchase=500.0)
        _seed_customer_with_sales(db_session, business_id, f"Potansiyel {i}", recency_days=18 + i * 2, purchase_count=3, amount_per_purchase=220.0)
        _seed_customer_with_sales(db_session, business_id, f"Riskli {i}", recency_days=65 + i * 10, purchase_count=1, amount_per_purchase=80.0)

    # First call trains K-Means and saves .joblib
    seg_first = client.get("/api/ml/customer-segments", headers=headers)
    assert seg_first.status_code == 200, seg_first.text
    seg_data = seg_first.json()
    assert seg_data["is_fallback"] is False
    assert seg_data["model_type"] == "kmeans"
    assert seg_data["model_cached"] is False
    assert seg_data["total_customers"] == 9
    assert (_isolated_models_dir / f"{business_id}_customer_segments.joblib").exists()
    assert (
        seg_data["summary"]["loyal_count"]
        + seg_data["summary"]["potential_count"]
        + seg_data["summary"]["at_risk_count"]
        == 9
    )

    # First call trains Churn model and saves .joblib
    churn_first = client.get("/api/ml/churn-risk", headers=headers)
    assert churn_first.status_code == 200, churn_first.text
    churn_data = churn_first.json()
    assert churn_data["is_fallback"] is False
    assert churn_data["model_type"] == "logistic_regression"
    assert churn_data["model_cached"] is False
    assert (_isolated_models_dir / f"{business_id}_churn.joblib").exists()
    for item in churn_data["items"]:
        assert 0.0 <= item["churn_score"] <= 1.0
        assert item["risk_level"] in ("high", "medium", "low")

    # Second calls must load from .joblib cache without retraining
    def _fail_retrain(*_args, **_kwargs):
        raise AssertionError("Should load from .joblib cache, not retrain.")

    monkeypatch.setattr(ml_service, "_train_and_save_kmeans", _fail_retrain)
    monkeypatch.setattr(ml_service, "_train_and_save_churn_model", _fail_retrain)

    seg_cached = client.get("/api/ml/customer-segments", headers=headers)
    assert seg_cached.status_code == 200
    assert seg_cached.json()["model_cached"] is True

    churn_cached = client.get("/api/ml/churn-risk", headers=headers)
    assert churn_cached.status_code == 200
    assert churn_cached.json()["model_cached"] is True


def test_price_simulation_elasticity_below_cost_and_tenant_isolation(
    client: TestClient,
    db_session: Session,
) -> None:
    """Price simulation computes demand/profit elasticity, warns below cost, and enforces tenant isolation."""
    token_a, biz_a = _register_and_login(client, "sim_a@example.com", "Simülasyon A")
    token_b, _biz_b = _register_and_login(client, "sim_b@example.com", "Simülasyon B")

    product = Product(
        business_id=biz_a,
        name="Zeytinyağı 1L",
        unit="Şişe",
        cost_price=Decimal("50.00"),
        sale_price=Decimal("100.00"),
        stock_quantity=40,
        min_stock_level=5,
    )
    db_session.add(product)
    db_session.flush()

    sale = Sale(
        business_id=biz_a,
        payment_method=PaymentMethod.CASH,
        total_amount=Decimal("3000.00"),
        discount_amount=Decimal("0.00"),
        final_amount=Decimal("3000.00"),
        sale_date=datetime.now(timezone.utc) - timedelta(days=5),
    )
    db_session.add(sale)
    db_session.flush()

    db_session.add(
        SaleItem(
            business_id=biz_a,
            sale_id=sale.id,
            product_id=product.id,
            product_name=product.name,
            quantity=30,
            unit_price=Decimal("100.00"),
            line_total=Decimal("3000.00"),
        )
    )
    db_session.commit()

    # +20% price increase with elasticity -1.2 -> -24% demand -> 23 units
    res_up = client.post(
        "/api/ml/price-simulation",
        json={
            "product_id": product.id,
            "price_change_percent": 20.0,
            "elasticity": -1.2,
            "lookback_days": 30,
        },
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res_up.status_code == 200, res_up.text
    up_data = res_up.json()
    assert up_data["current_price"] == 100.0
    assert up_data["simulated_price"] == 120.0
    assert up_data["current_monthly_units"] == 30
    assert up_data["estimated_monthly_units"] == 23
    assert up_data["is_below_cost"] is False
    assert up_data["estimated_monthly_profit"] > up_data["current_monthly_profit"]

    # -60% discount -> simulated price 40.0 < cost 50.0 -> below cost warning
    res_down = client.post(
        "/api/ml/price-simulation",
        json={
            "product_id": product.id,
            "price_change_percent": -60.0,
            "elasticity": -1.2,
            "lookback_days": 30,
        },
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res_down.status_code == 200, res_down.text
    down_data = res_down.json()
    assert down_data["simulated_price"] == 40.0
    assert down_data["is_below_cost"] is True

    # Tenant isolation: business B cannot simulate business A's product
    res_cross = client.post(
        "/api/ml/price-simulation",
        json={"product_id": product.id, "price_change_percent": 10.0},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_cross.status_code == 404
