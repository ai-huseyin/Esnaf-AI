"""Business logic for expenses, cash flow, profit/loss summaries, margins, and anomalies."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.finance import (
    CashFlowDirection,
    CashFlowLog,
    CashFlowReferenceType,
    Expense,
    ExpenseCategory,
)
from app.models.inventory import Product
from app.models.sales import Sale, SaleItem
from app.models.user import User
from app.schemas.finance import (
    CashFlowLogRead,
    CategoryBreakdownItem,
    ExpenseAnomalyItem,
    ExpenseCreate,
    ExpenseRead,
    FinanceSummaryResponse,
    PeriodComparison,
    ProductMarginItem,
    ProductMarginsResponse,
)

CATEGORY_LABELS: dict[ExpenseCategory, str] = {
    ExpenseCategory.RENT: "Kira",
    ExpenseCategory.UTILITIES: "Fatura (Elektrik / Su / İnternet)",
    ExpenseCategory.SUPPLIES: "Tedarik / Mal Alımı",
    ExpenseCategory.SALARY: "Personel / Maaş",
    ExpenseCategory.TAX: "Vergi / SGK",
    ExpenseCategory.MARKETING: "Pazarlama / Reklam",
    ExpenseCategory.MAINTENANCE: "Bakım / Onarım",
    ExpenseCategory.OTHER: "Diğer",
}

PERIOD_LABELS: dict[str, str] = {
    "daily": "Bugün",
    "weekly": "Son 7 Gün",
    "monthly": "Son 30 Gün",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_expense_read(expense: Expense) -> ExpenseRead:
    return ExpenseRead(
        id=expense.id,
        business_id=expense.business_id,
        user_id=expense.user_id,
        user_name=expense.user.full_name if expense.user else None,
        category=expense.category,
        title=expense.title,
        amount=float(expense.amount),
        expense_date=expense.expense_date,
        payment_method=expense.payment_method,
        notes=expense.notes,
        is_active=expense.is_active,
        created_at=expense.created_at,
        updated_at=expense.updated_at,
    )


def _calc_change_pct(current: float, previous: float) -> float | None:
    if previous == 0:
        return 0.0 if current == 0 else None
    return round(((current - previous) / abs(previous)) * 100, 1)


def _period_bounds(
    period: Literal["daily", "weekly", "monthly"],
    now: datetime,
) -> tuple[datetime, datetime, datetime, datetime]:
    """Return (curr_start, curr_end, prev_start, prev_end) in UTC."""
    if period == "daily":
        curr_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        prev_start = curr_start - timedelta(days=1)
        return curr_start, now, prev_start, curr_start
    if period == "weekly":
        curr_start = now - timedelta(days=7)
        prev_start = now - timedelta(days=14)
        return curr_start, now, prev_start, curr_start
    curr_start = now - timedelta(days=30)
    prev_start = now - timedelta(days=60)
    return curr_start, now, prev_start, curr_start


def _aggregate_period_totals(
    db: Session,
    business_id: int,
    start: datetime,
    end: datetime,
    include_end: bool = True,
) -> tuple[float, float, float]:
    """Aggregate (revenue, expenses, cogs) for a date range using SQL SUM."""
    sale_date_upper = Sale.sale_date <= end if include_end else Sale.sale_date < end
    exp_date_upper = (
        Expense.expense_date <= end if include_end else Expense.expense_date < end
    )

    revenue_val = (
        db.query(func.coalesce(func.sum(Sale.final_amount), 0))
        .filter(
            Sale.business_id == business_id,
            Sale.sale_date >= start,
            sale_date_upper,
        )
        .scalar()
    )

    expenses_val = (
        db.query(func.coalesce(func.sum(Expense.amount), 0))
        .filter(
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
            Expense.expense_date >= start,
            exp_date_upper,
        )
        .scalar()
    )

    cogs_val = (
        db.query(func.coalesce(func.sum(SaleItem.quantity * Product.cost_price), 0))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(Product, Product.id == SaleItem.product_id)
        .filter(
            SaleItem.business_id == business_id,
            Sale.business_id == business_id,
            Sale.sale_date >= start,
            sale_date_upper,
        )
        .scalar()
    )

    return (
        round(float(revenue_val or 0), 2),
        round(float(expenses_val or 0), 2),
        round(float(cogs_val or 0), 2),
    )


def _build_period_comparison(
    db: Session,
    business_id: int,
    period: Literal["daily", "weekly", "monthly"],
    now: datetime,
) -> PeriodComparison:
    curr_start, curr_end, prev_start, prev_end = _period_bounds(period, now)
    revenue, expenses, cogs = _aggregate_period_totals(
        db, business_id, curr_start, curr_end, include_end=True
    )
    prev_revenue, prev_expenses, _ = _aggregate_period_totals(
        db, business_id, prev_start, prev_end, include_end=False
    )

    net_profit = round(revenue - expenses, 2)
    prev_net_profit = round(prev_revenue - prev_expenses, 2)
    status_str: Literal["profit", "loss", "neutral"] = (
        "profit" if net_profit > 0 else ("loss" if net_profit < 0 else "neutral")
    )

    return PeriodComparison(
        period=period,
        period_label=PERIOD_LABELS[period],
        revenue=revenue,
        expenses=expenses,
        cogs=cogs,
        net_profit=net_profit,
        previous_revenue=prev_revenue,
        previous_expenses=prev_expenses,
        previous_net_profit=prev_net_profit,
        revenue_change_pct=_calc_change_pct(revenue, prev_revenue),
        expense_change_pct=_calc_change_pct(expenses, prev_expenses),
        net_profit_change_pct=_calc_change_pct(net_profit, prev_net_profit),
        status=status_str,
    )


# ---------------------------------------------------------------------------
# Expenses & Cash Flow
# ---------------------------------------------------------------------------


def create_expense(
    db: Session,
    current_user: User,
    payload: ExpenseCreate,
) -> ExpenseRead:
    """Create a new expense and record a corresponding cash outflow log."""
    now = _utcnow()
    expense_date = payload.expense_date or now
    if expense_date.tzinfo is None:
        expense_date = expense_date.replace(tzinfo=timezone.utc)

    amount_decimal = Decimal(str(payload.amount)).quantize(Decimal("0.01"))

    expense = Expense(
        business_id=current_user.business_id,
        user_id=current_user.id,
        category=payload.category,
        title=payload.title,
        amount=amount_decimal,
        expense_date=expense_date,
        payment_method=payload.payment_method,
        notes=payload.notes,
        is_active=True,
    )
    db.add(expense)
    db.flush()

    db.add(
        CashFlowLog(
            business_id=current_user.business_id,
            user_id=current_user.id,
            direction=CashFlowDirection.OUTFLOW,
            reference_type=CashFlowReferenceType.EXPENSE,
            reference_id=expense.id,
            amount=amount_decimal,
            description=f"Gider: {expense.title}",
            occurred_at=expense_date,
        )
    )
    db.commit()

    created = (
        db.query(Expense)
        .options(joinedload(Expense.user))
        .filter(Expense.id == expense.id)
        .first()
    )
    return _to_expense_read(created or expense)


def list_expenses(
    db: Session,
    business_id: int,
    category: ExpenseCategory | None = None,
    search: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ExpenseRead], int]:
    """List paginated active expenses for the authenticated business."""
    query = (
        db.query(Expense)
        .options(joinedload(Expense.user))
        .filter(
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
        )
    )

    if category is not None:
        query = query.filter(Expense.category == category)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Expense.title.ilike(term),
                Expense.notes.ilike(term),
            )
        )

    if start_date is not None:
        query = query.filter(Expense.expense_date >= start_date)
    if end_date is not None:
        query = query.filter(Expense.expense_date <= end_date)

    total = query.count()
    expenses = (
        query.order_by(Expense.expense_date.desc(), Expense.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_expense_read(exp) for exp in expenses], total


def soft_delete_expense(
    db: Session,
    business_id: int,
    expense_id: int,
) -> None:
    """Soft delete an expense (owner only) and remove its cash flow log entry."""
    expense = (
        db.query(Expense)
        .filter(
            Expense.id == expense_id,
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
        )
        .first()
    )
    if expense is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gider kaydı bulunamadı.",
        )

    expense.is_active = False
    (
        db.query(CashFlowLog)
        .filter(
            CashFlowLog.business_id == business_id,
            CashFlowLog.reference_type == CashFlowReferenceType.EXPENSE,
            CashFlowLog.reference_id == expense_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()


# ---------------------------------------------------------------------------
# Anomaly Detection (Z-score & Threshold)
# ---------------------------------------------------------------------------


def detect_expense_anomalies(
    db: Session,
    business_id: int,
    lookback_days: int = 90,
) -> list[ExpenseAnomalyItem]:
    """Detect unusual expense spikes using leave-one-out z-score and ratio thresholds."""
    since = _utcnow() - timedelta(days=lookback_days)
    expenses = (
        db.query(Expense)
        .filter(
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
            Expense.expense_date >= since,
        )
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
        .limit(500)
        .all()
    )

    if len(expenses) < 4:
        return []

    all_amounts = [(exp.id, exp.category, float(exp.amount)) for exp in expenses]
    anomalies: list[ExpenseAnomalyItem] = []

    for exp in expenses:
        amount = float(exp.amount)
        cat_others = [
            amt for eid, cat, amt in all_amounts if eid != exp.id and cat == exp.category
        ]
        baseline_values = (
            cat_others
            if len(cat_others) >= 3
            else [amt for eid, _, amt in all_amounts if eid != exp.id]
        )

        if len(baseline_values) < 3:
            continue

        arr = np.array(baseline_values, dtype=float)
        mean = float(np.mean(arr))
        std = float(np.std(arr))

        if mean <= 0:
            continue

        ratio = amount / mean
        if std > 0:
            z_score = (amount - mean) / std
            is_anomaly = z_score >= 2.0 and ratio >= 1.5
        else:
            z_score = ratio * 2.0 if ratio >= 2.0 else 0.0
            is_anomaly = ratio >= 2.0

        if not is_anomaly:
            continue

        severity: Literal["high", "medium"] = (
            "high" if (z_score >= 3.0 or ratio >= 3.0) else "medium"
        )
        cat_label = CATEGORY_LABELS.get(exp.category, exp.category.value)
        reason = (
            f"'{cat_label}' ortalamasının ({mean:,.2f} ₺) "
            f"{ratio:.1f} katı harcama tespit edildi (Z-skor: {z_score:.2f})."
        )

        anomalies.append(
            ExpenseAnomalyItem(
                expense_id=exp.id,
                title=exp.title,
                category=exp.category,
                amount=round(amount, 2),
                expense_date=exp.expense_date,
                baseline_mean=round(mean, 2),
                baseline_std=round(std, 2),
                z_score=round(z_score, 2),
                ratio_to_mean=round(ratio, 2),
                severity=severity,
                reason=reason,
            )
        )

    anomalies.sort(key=lambda item: (item.severity != "high", -item.z_score))
    return anomalies[:10]


# ---------------------------------------------------------------------------
# Financial Summary & Product Margins
# ---------------------------------------------------------------------------


def get_finance_summary(
    db: Session,
    business_id: int,
    period: Literal["daily", "weekly", "monthly"] = "monthly",
) -> FinanceSummaryResponse:
    """Compute daily/weekly/monthly profit summaries, category breakdown, and anomalies."""
    now = _utcnow()
    periods = {
        "daily": _build_period_comparison(db, business_id, "daily", now),
        "weekly": _build_period_comparison(db, business_id, "weekly", now),
        "monthly": _build_period_comparison(db, business_id, "monthly", now),
    }

    curr_start, curr_end, _, _ = _period_bounds(period, now)
    breakdown_rows = (
        db.query(
            Expense.category,
            func.coalesce(func.sum(Expense.amount), 0),
            func.count(Expense.id),
        )
        .filter(
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
            Expense.expense_date >= curr_start,
            Expense.expense_date <= curr_end,
        )
        .group_by(Expense.category)
        .order_by(func.sum(Expense.amount).desc())
        .all()
    )

    total_period_expenses = sum(float(row[1] or 0) for row in breakdown_rows)
    category_breakdown = [
        CategoryBreakdownItem(
            category=row[0],
            category_label=CATEGORY_LABELS.get(row[0], str(row[0])),
            total_amount=round(float(row[1] or 0), 2),
            percentage=round((float(row[1] or 0) / total_period_expenses) * 100, 1)
            if total_period_expenses > 0
            else 0.0,
            count=int(row[2] or 0),
        )
        for row in breakdown_rows
    ]

    cash_flows = (
        db.query(CashFlowLog)
        .filter(CashFlowLog.business_id == business_id)
        .order_by(CashFlowLog.occurred_at.desc(), CashFlowLog.id.desc())
        .limit(15)
        .all()
    )

    return FinanceSummaryResponse(
        selected_period=period,
        period_summary=periods[period],
        periods=periods,
        category_breakdown=category_breakdown,
        anomalies=detect_expense_anomalies(db, business_id),
        recent_cash_flows=[
            CashFlowLogRead(
                id=log.id,
                business_id=log.business_id,
                direction=log.direction,
                reference_type=log.reference_type,
                reference_id=log.reference_id,
                amount=float(log.amount),
                description=log.description,
                occurred_at=log.occurred_at,
                created_at=log.created_at,
            )
            for log in cash_flows
        ],
    )


def get_product_margins(
    db: Session,
    business_id: int,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ProductMarginsResponse:
    """Compare unit cost, sale price, profit margin, and realized sales profit per product."""
    query = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
        )
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Product.name.ilike(term),
                Product.sku.ilike(term),
            )
        )

    total = query.count()
    products = (
        query.order_by(Product.name.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    product_ids = [p.id for p in products]
    sales_stats: dict[int, tuple[int, float]] = {}
    if product_ids:
        rows = (
            db.query(
                SaleItem.product_id,
                func.coalesce(func.sum(SaleItem.quantity), 0),
                func.coalesce(func.sum(SaleItem.line_total), 0),
            )
            .filter(
                SaleItem.business_id == business_id,
                SaleItem.product_id.in_(product_ids),
            )
            .group_by(SaleItem.product_id)
            .all()
        )
        sales_stats = {
            row[0]: (int(row[1] or 0), float(row[2] or 0))
            for row in rows
        }

    items: list[ProductMarginItem] = []
    for product in products:
        cost_price = round(float(product.cost_price), 2)
        sale_price = round(float(product.sale_price), 2)
        unit_profit = round(sale_price - cost_price, 2)
        margin_pct = round((unit_profit / sale_price) * 100, 2) if sale_price > 0 else 0.0
        markup_pct = round((unit_profit / cost_price) * 100, 2) if cost_price > 0 else 0.0

        sold_qty, total_revenue = sales_stats.get(product.id, (0, 0.0))
        total_revenue = round(total_revenue, 2)
        total_cost = round(sold_qty * cost_price, 2)
        total_profit = round(total_revenue - total_cost, 2)

        items.append(
            ProductMarginItem(
                product_id=product.id,
                product_name=product.name,
                sku=product.sku,
                category_name=product.category.name if product.category else None,
                cost_price=cost_price,
                sale_price=sale_price,
                unit_profit=unit_profit,
                margin_pct=margin_pct,
                markup_pct=markup_pct,
                sold_quantity=sold_qty,
                total_revenue=total_revenue,
                total_cost=total_cost,
                total_profit=total_profit,
            )
        )

    avg_margin = (
        round(sum(item.margin_pct for item in items) / len(items), 2)
        if items
        else 0.0
    )

    return ProductMarginsResponse(
        items=items,
        total=total,
        average_margin_pct=avg_margin,
    )
