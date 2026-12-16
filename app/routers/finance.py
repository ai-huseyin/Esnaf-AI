"""Finance, expense tracking, cash flow, and profit margin API endpoints."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id, get_current_user, require_owner
from app.models.finance import ExpenseCategory
from app.models.user import User
from app.schemas.finance import (
    ExpenseCreate,
    ExpenseListResponse,
    ExpenseRead,
    FinanceSummaryResponse,
    ProductMarginsResponse,
)
from app.services import finance_service

router = APIRouter(prefix="/api", tags=["Finans ve Muhasebe"])


@router.get("/expenses", response_model=ExpenseListResponse)
def list_expenses(
    category: ExpenseCategory | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ExpenseListResponse:
    """List paginated active expenses for the authenticated business."""
    items, total = finance_service.list_expenses(
        db=db,
        business_id=business_id,
        category=category,
        search=search,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )
    return ExpenseListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/expenses",
    response_model=ExpenseRead,
    status_code=status.HTTP_201_CREATED,
)
def create_expense(
    payload: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseRead:
    """Record a new business expense and log cash outflow."""
    return finance_service.create_expense(db=db, current_user=current_user, payload=payload)


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_200_OK)
def delete_expense(
    expense_id: int,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Soft delete an expense entry (business owner only)."""
    finance_service.soft_delete_expense(
        db=db,
        business_id=current_user.business_id,
        expense_id=expense_id,
    )
    return {"detail": "Gider kaydı başarıyla silindi."}


@router.get("/finance/summary", response_model=FinanceSummaryResponse)
def get_finance_summary(
    period: Literal["daily", "weekly", "monthly"] = Query(default="monthly"),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> FinanceSummaryResponse:
    """Return cash flow, net profit/loss, period comparisons, and expense anomalies (owner only)."""
    return finance_service.get_finance_summary(
        db=db,
        business_id=current_user.business_id,
        period=period,
    )


@router.get("/finance/margins", response_model=ProductMarginsResponse)
def get_product_margins(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> ProductMarginsResponse:
    """Compare unit cost, sale price, and profit margin across active products (owner only)."""
    return finance_service.get_product_margins(
        db=db,
        business_id=current_user.business_id,
        search=search,
        limit=limit,
        offset=offset,
    )
