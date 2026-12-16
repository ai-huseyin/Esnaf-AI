"""Sales and customer management API endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id, get_current_user, require_owner
from app.models.sales import PaymentMethod
from app.models.user import User
from app.schemas.sales import (
    CustomerCreate,
    CustomerHistoryResponse,
    CustomerListResponse,
    CustomerRead,
    CustomerUpdate,
    SaleCreate,
    SaleListResponse,
    SaleRead,
)
from app.services import sales_service

router = APIRouter(prefix="/api", tags=["Satış ve Müşteri Yönetimi"])


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------


@router.get("/customers", response_model=CustomerListResponse)
def list_customers(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CustomerListResponse:
    """List paginated active customers for the authenticated business."""
    items, total = sales_service.list_customers(
        db=db,
        business_id=business_id,
        search=search,
        limit=limit,
        offset=offset,
    )
    return CustomerListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/customers",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
)
def create_customer(
    payload: CustomerCreate,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CustomerRead:
    """Create a new customer profile."""
    return sales_service.create_customer(db=db, business_id=business_id, payload=payload)


@router.patch("/customers/{customer_id}", response_model=CustomerRead)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CustomerRead:
    """Update a customer profile belonging to the authenticated business."""
    return sales_service.update_customer(
        db=db,
        business_id=business_id,
        customer_id=customer_id,
        payload=payload,
    )


@router.delete("/customers/{customer_id}", status_code=status.HTTP_200_OK)
def delete_customer(
    customer_id: int,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Soft delete a customer (business owner only)."""
    sales_service.soft_delete_customer(
        db=db,
        business_id=current_user.business_id,
        customer_id=customer_id,
    )
    return {"detail": "Müşteri kaydı başarıyla silindi."}


@router.get("/customers/{customer_id}/history", response_model=CustomerHistoryResponse)
def get_customer_history(
    customer_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CustomerHistoryResponse:
    """Return customer purchase history and most preferred products."""
    return sales_service.get_customer_history(
        db=db,
        business_id=business_id,
        customer_id=customer_id,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# Sales
# ---------------------------------------------------------------------------


@router.get("/sales", response_model=SaleListResponse)
def list_sales(
    customer_id: int | None = Query(default=None, gt=0),
    payment_method: PaymentMethod | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> SaleListResponse:
    """List paginated sales transactions for the authenticated business."""
    items, total, total_revenue = sales_service.list_sales(
        db=db,
        business_id=business_id,
        customer_id=customer_id,
        payment_method=payment_method,
        limit=limit,
        offset=offset,
    )
    return SaleListResponse(
        items=items,
        total=total,
        total_revenue=total_revenue,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/sales",
    response_model=SaleRead,
    status_code=status.HTTP_201_CREATED,
)
def create_sale(
    payload: SaleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SaleRead:
    """Create a quick sale and deduct stock atomically."""
    return sales_service.create_sale(db=db, current_user=current_user, payload=payload)


@router.get("/sales/{sale_id}", response_model=SaleRead)
def get_sale_detail(
    sale_id: int,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> SaleRead:
    """Retrieve a single sale transaction detail."""
    return sales_service.get_sale_detail(db=db, business_id=business_id, sale_id=sale_id)
