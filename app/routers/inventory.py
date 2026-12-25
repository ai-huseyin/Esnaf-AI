"""Inventory API endpoints for categories, products, critical stock, and movements."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id, get_current_user, require_owner
from app.core.rate_limit import rate_limit
from app.models.inventory import StockMovementType
from app.models.user import User
from app.schemas.inventory import (
    BarcodeLookupResponse,
    CategoryCreate,
    CategoryListResponse,
    CategoryRead,
    CategoryUpdate,
    InactiveProductsResponse,
    ProductCreate,
    ProductListResponse,
    ProductRead,
    ProductUpdate,
    StockMovementCreate,
    StockMovementListResponse,
    StockMovementRead,
    StockStatusType,
    VoiceParseRequest,
    VoiceParseResponse,
)
from app.services import inventory_service
from app.services.voice_parser import parse_voice_product_text

router = APIRouter(prefix="/api", tags=["Ürün ve Stok Yönetimi"])


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


@router.get("/categories", response_model=CategoryListResponse)
def list_categories(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CategoryListResponse:
    """List active categories for the authenticated business."""
    items, total = inventory_service.list_categories(
        db=db,
        business_id=business_id,
        limit=limit,
        offset=offset,
    )
    return CategoryListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CategoryCreate,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CategoryRead:
    """Create a new product category."""
    return inventory_service.create_category(db=db, business_id=business_id, payload=payload)


@router.patch("/categories/{category_id}", response_model=CategoryRead)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CategoryRead:
    """Update a category belonging to the authenticated business."""
    return inventory_service.update_category(
        db=db,
        business_id=business_id,
        category_id=category_id,
        payload=payload,
    )


@router.delete("/categories/{category_id}", status_code=status.HTTP_200_OK)
def delete_category(
    category_id: int,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Soft delete a category (business owner only)."""
    inventory_service.soft_delete_category(
        db=db,
        business_id=current_user.business_id,
        category_id=category_id,
    )
    return {"detail": "Kategori başarıyla silindi."}


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


@router.get("/products", response_model=ProductListResponse)
def list_products(
    search: str | None = Query(default=None, max_length=120),
    category_id: int | None = Query(default=None, gt=0),
    stock_status: StockStatusType | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    """List paginated active products with optional search, category, and stock filters."""
    items, total, critical_count, warning_count = inventory_service.list_products(
        db=db,
        business_id=business_id,
        search=search,
        category_id=category_id,
        stock_status=stock_status,
        limit=limit,
        offset=offset,
    )
    return ProductListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        critical_count=critical_count,
        warning_count=warning_count,
    )


@router.get("/products/critical", response_model=ProductListResponse)
def list_critical_products(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    """List products whose stock is at or below min_stock_level."""
    items, total = inventory_service.list_critical_stock_products(
        db=db,
        business_id=business_id,
        limit=limit,
        offset=offset,
    )
    return ProductListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        critical_count=total,
        warning_count=0,
    )


@router.get("/products/inactive", response_model=InactiveProductsResponse)
def list_inactive_products(
    days: int = Query(default=30, ge=0, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> InactiveProductsResponse:
    """List in-stock products with no sales or stock exits in the given day window."""
    items, total = inventory_service.list_inactive_products(
        db=db,
        business_id=business_id,
        days=days,
        limit=limit,
        offset=offset,
    )
    return InactiveProductsResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        days_threshold=days,
    )


@router.get("/products/barcode-lookup/{barcode}", response_model=BarcodeLookupResponse)
async def barcode_lookup(
    barcode: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(rate_limit("barcode_lookup", max_requests=30, window_seconds=60)),
    db: Session = Depends(get_db),
) -> BarcodeLookupResponse:
    """Look up a barcode in local business inventory first, then OpenFoodFacts."""
    return await inventory_service.lookup_product_by_barcode(
        db=db,
        business_id=current_user.business_id,
        barcode=barcode,
    )


@router.post("/products/parse-voice", response_model=VoiceParseResponse)
def parse_voice_product(
    payload: VoiceParseRequest,
    _current_user: User = Depends(get_current_user),
    _: None = Depends(rate_limit("voice_parse", max_requests=30, window_seconds=60)),
) -> VoiceParseResponse:
    """Parse a Turkish spoken or typed product command into structured product fields."""
    return parse_voice_product_text(payload.text)


@router.get("/products/{product_id}", response_model=ProductRead)
def get_product(
    product_id: int,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ProductRead:
    """Retrieve a single active product by ID."""
    return inventory_service.get_product(db=db, business_id=business_id, product_id=product_id)


@router.post(
    "/products",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    payload: ProductCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductRead:
    """Create a new product card."""
    return inventory_service.create_product(db=db, current_user=current_user, payload=payload)


@router.patch("/products/{product_id}", response_model=ProductRead)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductRead:
    """Update product information (price updates require owner role)."""
    return inventory_service.update_product(
        db=db,
        current_user=current_user,
        product_id=product_id,
        payload=payload,
    )


@router.delete("/products/{product_id}", status_code=status.HTTP_200_OK)
def delete_product(
    product_id: int,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Soft delete a product (business owner only)."""
    inventory_service.soft_delete_product(
        db=db,
        business_id=current_user.business_id,
        product_id=product_id,
    )
    return {"detail": "Ürün başarıyla silindi."}


# ---------------------------------------------------------------------------
# Stock Movements
# ---------------------------------------------------------------------------


@router.get("/stock/movements", response_model=StockMovementListResponse)
def list_stock_movements(
    product_id: int | None = Query(default=None, gt=0),
    movement_type: StockMovementType | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> StockMovementListResponse:
    """List paginated stock movements for the authenticated business."""
    items, total = inventory_service.list_stock_movements(
        db=db,
        business_id=business_id,
        product_id=product_id,
        movement_type=movement_type,
        limit=limit,
        offset=offset,
    )
    return StockMovementListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/stock/movements",
    response_model=StockMovementRead,
    status_code=status.HTTP_201_CREATED,
)
def create_stock_movement(
    payload: StockMovementCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StockMovementRead:
    """Record a stock entry, exit, or count adjustment."""
    return inventory_service.record_stock_movement(
        db=db,
        current_user=current_user,
        payload=payload,
    )
