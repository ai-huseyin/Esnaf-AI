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
