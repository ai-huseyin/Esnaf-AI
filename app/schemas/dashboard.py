"""Pydantic schemas for the Phase 9 Executive Dashboard and Notification Center."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.ml import CustomerSegmentSummary, DailyForecastPoint


class DashboardKPIs(BaseModel):
    """Top-level KPI summary for a business."""

    total_sales: float = Field(ge=0.0)
    total_expenses: float = Field(ge=0.0)
    net_profit: float
    critical_stock_count: int = Field(ge=0)
    warning_stock_count: int = Field(ge=0)
    active_customer_count: int = Field(ge=0)
    total_product_count: int = Field(ge=0)
    sales_change_pct: float | None = None
    net_profit_change_pct: float | None = None
    period_label: str = "Son 30 Gün"


class SalesExpensePoint(BaseModel):
    """Monthly comparison point between total sales revenue and expenses."""

    month_key: str
    label: str
    sales: float = Field(ge=0.0)
    expenses: float = Field(ge=0.0)


class CategorySalesItem(BaseModel):
    """Aggregated sales distribution for a product category."""

    category_name: str
    total_amount: float = Field(ge=0.0)
    total_quantity: int = Field(ge=0)
    percentage: float = Field(ge=0.0, le=100.0)


class DashboardForecastSummary(BaseModel):
    """Next-month forecast summary and daily series for dashboard charting."""

    daily_forecast: float = Field(ge=0.0)
    weekly_forecast: float = Field(ge=0.0)
    monthly_forecast: float = Field(ge=0.0)
    trend_direction: Literal["up", "down", "stable"]
    trend_percentage: float
    trend_summary: str
    is_fallback: bool
    model_type: Literal["ridge_regression", "statistical_fallback"]
    daily_series: list[DailyForecastPoint] = Field(default_factory=list)


class DashboardCustomerSegments(BaseModel):
    """Customer segment counts and model info for dashboard doughnut/bar chart."""

    total_customers: int = Field(ge=0)
    model_type: Literal["kmeans", "rfm_rule_fallback"]
    is_fallback: bool
    summary: CustomerSegmentSummary


class DashboardSummaryResponse(BaseModel):
    """Single-request payload for /api/dashboard/summary."""

    business_id: int
    is_empty: bool
    kpis: DashboardKPIs
    sales_vs_expenses: list[SalesExpensePoint] = Field(default_factory=list)
    sales_forecast: DashboardForecastSummary
    category_sales: list[CategorySalesItem] = Field(default_factory=list)
    customer_segments: DashboardCustomerSegments


NotificationType = Literal["critical_stock", "expense_anomaly", "churn_risk"]
NotificationSeverity = Literal["critical", "high", "medium", "low"]


class NotificationItem(BaseModel):
    """Single actionable alert in the Notification Center."""

    id: str
    type: NotificationType
    severity: NotificationSeverity
    priority: int = Field(ge=1, le=4)
    title: str
    message: str
    action_url: str
    action_label: str
    meta: dict[str, Any] = Field(default_factory=dict)


class NotificationsResponse(BaseModel):
    """Response payload for /api/notifications."""

    business_id: int
    total_count: int = Field(ge=0)
    critical_count: int = Field(ge=0)
    high_count: int = Field(ge=0)
    medium_count: int = Field(ge=0)
    items: list[NotificationItem] = Field(default_factory=list)
