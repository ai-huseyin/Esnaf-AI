"""Pydantic schemas for Machine Learning sales forecasting and stock reorder suggestions."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DailyForecastPoint(BaseModel):
    """Single day sales forecast point."""

    date: str
    day_name: str
    predicted_amount: float = Field(ge=0.0)


class SeasonalInsight(BaseModel):
    """Seasonal and weekday pattern insight derived from historical sales."""

    peak_day: str | None = None
    lowest_day: str | None = None
    weekend_share_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    summary: str


class SalesForecastResponse(BaseModel):
    """Response payload for /api/ml/sales-forecast."""

    business_id: int
    daily_forecast: float = Field(ge=0.0)
    weekly_forecast: float = Field(ge=0.0)
    monthly_forecast: float = Field(ge=0.0)
    trend_direction: Literal["up", "down", "stable"]
    trend_percentage: float
    trend_summary: str
    seasonal_insights: SeasonalInsight
    daily_series: list[DailyForecastPoint] = Field(default_factory=list)
    training_days: int = Field(ge=0)
    is_fallback: bool
    model_type: Literal["ridge_regression", "statistical_fallback"]
    model_cached: bool
    mae: float | None = None
    rmse: float | None = None
    trained_at: datetime | None = None
    message: str


class ReorderSuggestionItem(BaseModel):
    """Product-level smart stock reorder recommendation."""

    product_id: int
    product_name: str
    sku: str | None = None
    unit: str
    current_stock: int
    min_stock_level: int
    total_sold_lookback: int = Field(ge=0)
    daily_sales_velocity: float = Field(ge=0.0)
    days_until_stockout: float | None = None
    recommended_order_quantity: int = Field(ge=0)
    urgency: Literal["critical", "warning", "normal"]
    urgency_label: str
    reason: str


class ReorderSuggestionsResponse(BaseModel):
    """Response payload for /api/ml/reorder-suggestions."""

    business_id: int
    lookback_days: int
    target_coverage_days: int
    total_products: int
    critical_count: int
    warning_count: int
    normal_count: int
    items: list[ReorderSuggestionItem] = Field(default_factory=list)
    message: str


CustomerSegmentType = Literal["loyal", "potential", "at_risk"]
ChurnRiskLevel = Literal["low", "medium", "high"]


class CustomerSegmentItem(BaseModel):
    """RFM metrics and K-Means segment assignment for a single customer."""

    customer_id: int
    full_name: str
    phone: str | None = None
    recency_days: int = Field(ge=0)
    frequency: int = Field(ge=0)
    monetary: float = Field(ge=0.0)
    segment: CustomerSegmentType
    segment_label: str
    rfm_summary: str


class CustomerSegmentSummary(BaseModel):
    """Aggregate counts per customer segment."""

    loyal_count: int = Field(ge=0)
    potential_count: int = Field(ge=0)
    at_risk_count: int = Field(ge=0)


class CustomerSegmentsResponse(BaseModel):
    """Response payload for /api/ml/customer-segments."""

    business_id: int
    total_customers: int = Field(ge=0)
    model_type: Literal["kmeans", "rfm_rule_fallback"]
    model_cached: bool
    is_fallback: bool
    trained_at: datetime | None = None
    summary: CustomerSegmentSummary
    customers: list[CustomerSegmentItem] = Field(default_factory=list)
    message: str


class ChurnRiskItem(BaseModel):
    """Churn probability score and retention campaign recommendation for a customer."""

    customer_id: int
    full_name: str
    phone: str | None = None
    recency_days: int = Field(ge=0)
    frequency: int = Field(ge=0)
    monetary: float = Field(ge=0.0)
    churn_score: float = Field(ge=0.0, le=1.0)
    risk_level: ChurnRiskLevel
    risk_label: str
    recommended_action: str
    campaign_message: str


class ChurnRiskResponse(BaseModel):
    """Response payload for /api/ml/churn-risk."""

    business_id: int
    total_customers: int = Field(ge=0)
    high_risk_count: int = Field(ge=0)
    medium_risk_count: int = Field(ge=0)
    low_risk_count: int = Field(ge=0)
    model_type: Literal["logistic_regression", "heuristic_fallback"]
    model_cached: bool
    is_fallback: bool
    trained_at: datetime | None = None
    items: list[ChurnRiskItem] = Field(default_factory=list)
    message: str


class PriceSimulationRequest(BaseModel):
    """Input payload for smart price elasticity simulation."""

    product_id: int = Field(gt=0)
    price_change_percent: float = Field(ge=-80.0, le=200.0)
    elasticity: float = Field(default=-1.2, ge=-5.0, le=0.0)
    lookback_days: int = Field(default=30, ge=7, le=180)


class PriceSimulationResponse(BaseModel):
    """Response payload for /api/ml/price-simulation."""

    business_id: int
    product_id: int
    product_name: str
    unit: str
    cost_price: float = Field(ge=0.0)
    current_price: float = Field(ge=0.0)
    simulated_price: float = Field(ge=0.0)
    price_change_percent: float
    elasticity: float
    current_monthly_units: int = Field(ge=0)
    estimated_monthly_units: int = Field(ge=0)
    unit_change_percent: float
    current_monthly_revenue: float = Field(ge=0.0)
    estimated_monthly_revenue: float = Field(ge=0.0)
    current_monthly_profit: float
    estimated_monthly_profit: float
    profit_change_amount: float
    profit_change_percent: float
    current_margin_percent: float
    simulated_margin_percent: float
    is_below_cost: bool
    recommendation: str
