"""Pydantic schemas for expenses, cash flow, profit summaries, margins, and anomalies."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.finance import CashFlowDirection, CashFlowReferenceType, ExpenseCategory
from app.models.sales import PaymentMethod


class ExpenseCreate(BaseModel):
    """Payload to record a new business expense."""

    category: ExpenseCategory = ExpenseCategory.OTHER
    title: str = Field(min_length=2, max_length=160)
    amount: float = Field(gt=0)
    expense_date: datetime | None = None
    payment_method: PaymentMethod = PaymentMethod.CASH
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Gider başlığı en az 2 karakter olmalıdır.")
        return cleaned

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("Gider tutarı sıfırdan büyük olmalıdır.")
        return round(value, 2)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ExpenseRead(BaseModel):
    """Serialized expense response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    user_id: int | None = None
    user_name: str | None = None
    category: ExpenseCategory
    title: str
    amount: float
    expense_date: datetime
    payment_method: PaymentMethod
    notes: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ExpenseListResponse(BaseModel):
    """Paginated expense list response."""

    items: list[ExpenseRead]
    total: int
    limit: int
    offset: int


class CashFlowLogRead(BaseModel):
    """Serialized cash flow log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    direction: CashFlowDirection
    reference_type: CashFlowReferenceType
    reference_id: int | None = None
    amount: float
    description: str
    occurred_at: datetime
    created_at: datetime


class PeriodComparison(BaseModel):
    """Income, expense, and net profit metrics with previous-period comparison."""

    period: Literal["daily", "weekly", "monthly"]
    period_label: str
    revenue: float
    expenses: float
    cogs: float
    net_profit: float
    previous_revenue: float
    previous_expenses: float
    previous_net_profit: float
    revenue_change_pct: float | None = None
    expense_change_pct: float | None = None
    net_profit_change_pct: float | None = None
    status: Literal["profit", "loss", "neutral"]


class CategoryBreakdownItem(BaseModel):
    """Aggregated expense breakdown for a single category."""

    category: ExpenseCategory
    category_label: str
    total_amount: float
    percentage: float
    count: int


class ExpenseAnomalyItem(BaseModel):
    """Detected unusual expense spike using z-score and threshold rules."""

    expense_id: int
    title: str
    category: ExpenseCategory
    amount: float
    expense_date: datetime
    baseline_mean: float
    baseline_std: float
    z_score: float
    ratio_to_mean: float
    severity: Literal["high", "medium"]
    reason: str


class FinanceSummaryResponse(BaseModel):
    """Comprehensive financial summary for the business owner."""

    selected_period: Literal["daily", "weekly", "monthly"]
    period_summary: PeriodComparison
    periods: dict[str, PeriodComparison]
    category_breakdown: list[CategoryBreakdownItem]
    anomalies: list[ExpenseAnomalyItem]
    recent_cash_flows: list[CashFlowLogRead]


class ProductMarginItem(BaseModel):
    """Unit cost, sale price, margin, and realized sales profit per product."""

    product_id: int
    product_name: str
    sku: str | None = None
    category_name: str | None = None
    cost_price: float
    sale_price: float
    unit_profit: float
    margin_pct: float
    markup_pct: float
    sold_quantity: int
    total_revenue: float
    total_cost: float
    total_profit: float


class ProductMarginsResponse(BaseModel):
    """Product profit margin comparison list."""

    items: list[ProductMarginItem]
    total: int
    average_margin_pct: float
