"""Service layer for Phase 9 Executive Dashboard KPIs, chart data, and Notification Center."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.finance import Expense
from app.models.inventory import Category, Product
from app.models.sales import Customer, Sale, SaleItem
from app.schemas.dashboard import (
    CategorySalesItem,
    DashboardCustomerSegments,
    DashboardForecastSummary,
    DashboardKPIs,
    DashboardSummaryResponse,
    NotificationItem,
    NotificationsResponse,
    SalesExpensePoint,
)
from app.services import finance_service, ml_service

TURKISH_MONTHS = (
    "Oca",
    "Şub",
    "Mar",
    "Nis",
    "May",
    "Haz",
    "Tem",
    "Ağu",
    "Eyl",
    "Eki",
    "Kas",
    "Ara",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _month_shift(year: int, month: int, delta_months: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    new_year, new_month_zero = divmod(total, 12)
    return new_year, new_month_zero + 1


def _build_sales_vs_expenses(
    db: Session,
    business_id: int,
    months: int = 6,
) -> list[SalesExpensePoint]:
    """Aggregate monthly sales revenue and expenses for the last `months` months."""
    now = _utcnow()
    buckets: list[tuple[int, int, str, str]] = []
    for offset in range(-(months - 1), 1):
        y, m = _month_shift(now.year, now.month, offset)
        key = f"{y:04d}-{m:02d}"
        label = f"{TURKISH_MONTHS[m - 1]} {y}"
        buckets.append((y, m, key, label))

    first_y, first_m, _, _ = buckets[0]
    window_start = datetime(first_y, first_m, 1, tzinfo=timezone.utc)

    sales_rows = (
        db.query(Sale.sale_date, Sale.final_amount)
        .filter(
            Sale.business_id == business_id,
            Sale.sale_date >= window_start,
        )
        .all()
    )
    expense_rows = (
        db.query(Expense.expense_date, Expense.amount)
        .filter(
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
            Expense.expense_date >= window_start,
        )
        .all()
    )

    sales_by_month: dict[str, float] = {b[2]: 0.0 for b in buckets}
    expenses_by_month: dict[str, float] = {b[2]: 0.0 for b in buckets}

    for sale_dt, amount in sales_rows:
        if sale_dt is None:
            continue
        key = f"{sale_dt.year:04d}-{sale_dt.month:02d}"
        if key in sales_by_month:
            sales_by_month[key] += float(amount or 0.0)

    for exp_dt, amount in expense_rows:
        if exp_dt is None:
            continue
        key = f"{exp_dt.year:04d}-{exp_dt.month:02d}"
        if key in expenses_by_month:
            expenses_by_month[key] += float(amount or 0.0)

    return [
        SalesExpensePoint(
            month_key=key,
            label=label,
            sales=round(sales_by_month[key], 2),
            expenses=round(expenses_by_month[key], 2),
        )
        for _, _, key, label in buckets
    ]


def _build_category_sales(
    db: Session,
    business_id: int,
    days: int = 30,
) -> list[CategorySalesItem]:
    """Aggregate sales revenue and quantity by product category over the last `days` days."""
    since = _utcnow() - timedelta(days=days)
    rows = (
        db.query(
            func.coalesce(Category.name, "Kategorisiz"),
            func.coalesce(func.sum(SaleItem.line_total), 0),
            func.coalesce(func.sum(SaleItem.quantity), 0),
        )
        .select_from(SaleItem)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(Product, Product.id == SaleItem.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .filter(
            SaleItem.business_id == business_id,
            Sale.business_id == business_id,
            Sale.sale_date >= since,
        )
        .group_by(func.coalesce(Category.name, "Kategorisiz"))
        .order_by(func.sum(SaleItem.line_total).desc())
        .all()
    )

    grand_total = sum(float(r[1] or 0.0) for r in rows)
    return [
        CategorySalesItem(
            category_name=str(r[0]),
            total_amount=round(float(r[1] or 0.0), 2),
            total_quantity=int(r[2] or 0),
            percentage=round((float(r[1] or 0.0) / grand_total) * 100, 1) if grand_total > 0 else 0.0,
        )
        for r in rows
    ]


def get_dashboard_summary(db: Session, business_id: int) -> DashboardSummaryResponse:
    """Return all KPIs and chart datasets for the executive dashboard in a single call."""
    finance_summary = finance_service.get_finance_summary(
        db=db,
        business_id=business_id,
        period="monthly",
    )
    monthly = finance_summary.period_summary

    total_product_count = (
        db.query(func.count(Product.id))
        .filter(Product.business_id == business_id, Product.is_active.is_(True))
        .scalar()
        or 0
    )
    critical_stock_count = (
        db.query(func.count(Product.id))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            Product.stock_quantity <= Product.min_stock_level,
        )
        .scalar()
        or 0
    )
    warning_stock_count = (
        db.query(func.count(Product.id))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            Product.stock_quantity > Product.min_stock_level,
            Product.stock_quantity <= Product.min_stock_level * 2,
        )
        .scalar()
        or 0
    )
    active_customer_count = (
        db.query(func.count(Customer.id))
        .filter(Customer.business_id == business_id, Customer.is_active.is_(True))
        .scalar()
        or 0
    )
    total_sales_count = (
        db.query(func.count(Sale.id))
        .filter(Sale.business_id == business_id)
        .scalar()
        or 0
    )
    total_expenses_count = (
        db.query(func.count(Expense.id))
        .filter(Expense.business_id == business_id, Expense.is_active.is_(True))
        .scalar()
        or 0
    )

    is_empty = (
        total_product_count == 0
        and active_customer_count == 0
        and total_sales_count == 0
        and total_expenses_count == 0
    )

    forecast_resp = ml_service.get_sales_forecast(db=db, business_id=business_id)
    segments_resp = ml_service.get_customer_segments(db=db, business_id=business_id)
    sales_vs_expenses = _build_sales_vs_expenses(db=db, business_id=business_id, months=6)
    category_sales = _build_category_sales(db=db, business_id=business_id, days=30)

    return DashboardSummaryResponse(
        business_id=business_id,
        is_empty=is_empty,
        kpis=DashboardKPIs(
            total_sales=round(monthly.revenue, 2),
            total_expenses=round(monthly.expenses, 2),
            net_profit=round(monthly.net_profit, 2),
            critical_stock_count=int(critical_stock_count),
            warning_stock_count=int(warning_stock_count),
            active_customer_count=int(active_customer_count),
            total_product_count=int(total_product_count),
            sales_change_pct=monthly.revenue_change_pct,
            net_profit_change_pct=monthly.net_profit_change_pct,
            period_label=monthly.period_label,
        ),
        sales_vs_expenses=sales_vs_expenses,
        sales_forecast=DashboardForecastSummary(
            daily_forecast=forecast_resp.daily_forecast,
            weekly_forecast=forecast_resp.weekly_forecast,
            monthly_forecast=forecast_resp.monthly_forecast,
            trend_direction=forecast_resp.trend_direction,
            trend_percentage=forecast_resp.trend_percentage,
            trend_summary=forecast_resp.trend_summary,
            is_fallback=forecast_resp.is_fallback,
            model_type=forecast_resp.model_type,
            daily_series=forecast_resp.daily_series,
        ),
        category_sales=category_sales,
        customer_segments=DashboardCustomerSegments(
            total_customers=segments_resp.total_customers,
            model_type=segments_resp.model_type,
            is_fallback=segments_resp.is_fallback,
            summary=segments_resp.summary,
        ),
    )


def get_notifications(db: Session, business_id: int) -> NotificationsResponse:
    """Aggregate critical stock, expense anomaly, and churn risk alerts sorted by priority."""
    items: list[NotificationItem] = []

    # 1. Critical Stock Alerts (priority 1 if out of stock, 2 if <= min_stock_level)
    critical_products = (
        db.query(Product)
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            Product.stock_quantity <= Product.min_stock_level,
        )
        .order_by(Product.stock_quantity.asc(), Product.id.asc())
        .all()
    )
    for product in critical_products:
        is_out = product.stock_quantity <= 0
        severity = "critical" if is_out else "high"
        priority = 1 if is_out else 2
        title = (
            f"Stok Tükendi: {product.name}"
            if is_out
            else f"Kritik Stok: {product.name}"
        )
        message = (
            f"{product.name} ürününde stok 0 {product.unit} seviyesinde. Acil tedarik gerekiyor."
            if is_out
            else (
                f"{product.name} için mevcut stok {product.stock_quantity} {product.unit} "
                f"(minimum eşik: {product.min_stock_level} {product.unit})."
            )
        )
        items.append(
            NotificationItem(
                id=f"stock-{product.id}",
                type="critical_stock",
                severity=severity,
                priority=priority,
                title=title,
                message=message,
                action_url="/products",
                action_label="Stoku Yönet",
                meta={
                    "product_id": product.id,
                    "stock_quantity": product.stock_quantity,
                    "min_stock_level": product.min_stock_level,
                },
            )
        )

    # 2. Expense Anomaly Alerts (priority 1 if high severity, 3 if medium)
    anomalies = finance_service.detect_expense_anomalies(db=db, business_id=business_id)
    for anomaly in anomalies:
        is_high = anomaly.severity == "high"
        severity = "critical" if is_high else "medium"
        priority = 1 if is_high else 3
        items.append(
            NotificationItem(
                id=f"anomaly-{anomaly.expense_id}",
                type="expense_anomaly",
                severity=severity,
                priority=priority,
                title=f"Harcama Anomalisi: {anomaly.title}",
                message=anomaly.reason,
                action_url="/finance",
                action_label="Finansı İncele",
                meta={
                    "expense_id": anomaly.expense_id,
                    "amount": anomaly.amount,
                    "z_score": anomaly.z_score,
                    "ratio_to_mean": anomaly.ratio_to_mean,
                },
            )
        )

    # 3. Churn Risk Alerts (priority 2 if high risk, 3 if medium risk)
    churn_resp = ml_service.get_churn_risk(db=db, business_id=business_id)
    for cust in churn_resp.items:
        if cust.risk_level not in ("high", "medium"):
            continue
        is_high = cust.risk_level == "high"
        severity = "high" if is_high else "medium"
        priority = 2 if is_high else 3
        items.append(
            NotificationItem(
                id=f"churn-{cust.customer_id}",
                type="churn_risk",
                severity=severity,
                priority=priority,
                title=f"Müşteri Kayıp Riski ({cust.risk_label}): {cust.full_name}",
                message=(
                    f"{cust.full_name} için kayıp riski %{round(cust.churn_score * 100)}. "
                    f"Öneri: {cust.recommended_action}"
                ),
                action_url="/customers",
                action_label="Müşteriye Git",
                meta={
                    "customer_id": cust.customer_id,
                    "churn_score": cust.churn_score,
                    "risk_level": cust.risk_level,
                    "recency_days": cust.recency_days,
                },
            )
        )

    items.sort(key=lambda item: (item.priority, item.type, item.id))

    critical_count = sum(1 for item in items if item.severity == "critical")
    high_count = sum(1 for item in items if item.severity == "high")
    medium_count = sum(1 for item in items if item.severity == "medium")

    return NotificationsResponse(
        business_id=business_id,
        total_count=len(items),
        critical_count=critical_count,
        high_count=high_count,
        medium_count=medium_count,
        items=items,
    )
