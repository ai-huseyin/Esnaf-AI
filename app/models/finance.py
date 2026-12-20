"""Finance ORM models: Expense and CashFlowLog."""

import enum
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.sales import PaymentMethod


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ExpenseCategory(str, enum.Enum):
    """Supported expense categories for small businesses."""

    RENT = "rent"
    UTILITIES = "utilities"
    SUPPLIES = "supplies"
    SALARY = "salary"
    TAX = "tax"
    MARKETING = "marketing"
    MAINTENANCE = "maintenance"
    OTHER = "other"


class CashFlowDirection(str, enum.Enum):
    """Cash flow movement direction."""

    INFLOW = "inflow"
    OUTFLOW = "outflow"


class CashFlowReferenceType(str, enum.Enum):
    """Origin entity type for a cash flow log entry."""

    SALE = "sale"
    EXPENSE = "expense"
    MANUAL = "manual"


class Expense(Base):
    """Business expense entry scoped to a single business."""

    __tablename__ = "expenses"
    __table_args__ = (
        Index("ix_expenses_business_date", "business_id", "expense_date"),
        Index("ix_expenses_business_category", "business_id", "category"),
        Index("ix_expenses_business_active", "business_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    category: Mapped[ExpenseCategory] = mapped_column(
        Enum(ExpenseCategory, values_callable=lambda obj: [e.value for e in obj]),
        default=ExpenseCategory.OTHER,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    expense_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        Enum(PaymentMethod, values_callable=lambda obj: [e.value for e in obj]),
        default=PaymentMethod.CASH,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    business = relationship("Business")
    user = relationship("User")


class CashFlowLog(Base):
    """Chronological cash inflow and outflow ledger scoped to a single business."""

    __tablename__ = "cash_flow_logs"
    __table_args__ = (
        Index("ix_cash_flow_logs_business_created", "business_id", "created_at"),
        Index("ix_cash_flow_logs_business_occurred", "business_id", "occurred_at"),
        Index("ix_cash_flow_logs_business_direction", "business_id", "direction"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    direction: Mapped[CashFlowDirection] = mapped_column(
        Enum(CashFlowDirection, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    reference_type: Mapped[CashFlowReferenceType] = mapped_column(
        Enum(CashFlowReferenceType, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    reference_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )

    business = relationship("Business")
    user = relationship("User")
