"""Business logic for categories, products, critical stock, and stock movements."""

from datetime import datetime, timedelta, timezone
import re

import httpx
from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models.inventory import Category, Product, StockMovement, StockMovementType
from app.models.user import User, UserRole
from app.schemas.inventory import (
    BarcodeLookupResponse,
    CategoryCreate,
    CategoryUpdate,
    InactiveProductRead,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    StockMovementCreate,
    StockMovementRead,
    StockStatusType,
    compute_stock_status,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_product_read(product: Product) -> ProductRead:
    return ProductRead(
        id=product.id,
        business_id=product.business_id,
        category_id=product.category_id,
        category_name=product.category.name if product.category and product.category.is_active else None,
        name=product.name,
        sku=product.sku,
        barcode=product.barcode,
        unit=product.unit,
        cost_price=float(product.cost_price),
        sale_price=float(product.sale_price),
        stock_quantity=product.stock_quantity,
        min_stock_level=product.min_stock_level,
        stock_status=compute_stock_status(product.stock_quantity, product.min_stock_level),
        last_sold_at=product.last_sold_at,
        is_active=product.is_active,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def _to_movement_read(movement: StockMovement) -> StockMovementRead:
    return StockMovementRead(
        id=movement.id,
        business_id=movement.business_id,
        product_id=movement.product_id,
        product_name=movement.product.name if movement.product else "Silinmiş Ürün",
        product_unit=movement.product.unit if movement.product else "Adet",
        user_id=movement.user_id,
        user_name=movement.user.full_name if movement.user else None,
        movement_type=movement.movement_type,
        quantity=movement.quantity,
        previous_stock=movement.previous_stock,
        new_stock=movement.new_stock,
        reason=movement.reason,
        created_at=movement.created_at,
    )


def _get_active_category_or_404(db: Session, business_id: int, category_id: int) -> Category:
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.business_id == business_id,
            Category.is_active.is_(True),
        )
        .first()
    )
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kategori bulunamadı.",
        )
    return category


def _get_active_product_or_404(db: Session, business_id: int, product_id: int) -> Product:
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.id == product_id,
            Product.business_id == business_id,
            Product.is_active.is_(True),
        )
        .first()
    )
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ürün bulunamadı.",
        )
    return product


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


def list_categories(
    db: Session,
    business_id: int,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Category], int]:
    """Return paginated active categories for a business."""
    base_query = db.query(Category).filter(
        Category.business_id == business_id,
        Category.is_active.is_(True),
    )
    total = base_query.count()
    items = (
        base_query.order_by(Category.name.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total


def _normalize_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").strip().casefold()


def create_category(db: Session, business_id: int, payload: CategoryCreate) -> Category:
    """Create a new category scoped to business_id."""
    target = _normalize_tr(payload.name)
    active_categories = (
        db.query(Category)
        .filter(Category.business_id == business_id, Category.is_active.is_(True))
        .all()
    )
    if any(_normalize_tr(cat.name) == target for cat in active_categories):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu isimde bir kategori zaten mevcut.",
        )

    category = Category(
        business_id=business_id,
        name=payload.name,
        description=payload.description,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def update_category(
    db: Session,
    business_id: int,
    category_id: int,
    payload: CategoryUpdate,
) -> Category:
    """Update category name or description."""
    category = _get_active_category_or_404(db, business_id, category_id)

    if payload.name is not None:
        target = _normalize_tr(payload.name)
        active_categories = (
            db.query(Category)
            .filter(
                Category.business_id == business_id,
                Category.is_active.is_(True),
                Category.id != category_id,
            )
            .all()
        )
        if any(_normalize_tr(cat.name) == target for cat in active_categories):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bu isimde başka bir kategori zaten mevcut.",
            )
        category.name = payload.name

    if payload.description is not None:
        category.description = payload.description.strip() or None

    db.commit()
    db.refresh(category)
    return category


def soft_delete_category(db: Session, business_id: int, category_id: int) -> None:
    """Soft delete a category and detach it from active products."""
    category = _get_active_category_or_404(db, business_id, category_id)
    category.is_active = False
    (
        db.query(Product)
        .filter(
            Product.business_id == business_id,
            Product.category_id == category_id,
        )
        .update({"category_id": None}, synchronize_session=False)
    )
    db.commit()


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


def _apply_stock_status_filter(query, stock_status: StockStatusType):
    if stock_status == "critical":
        return query.filter(Product.stock_quantity <= Product.min_stock_level)
    if stock_status == "warning":
        return query.filter(
            Product.stock_quantity > Product.min_stock_level,
            or_(
                Product.stock_quantity <= Product.min_stock_level + 2,
                Product.stock_quantity * 2 <= Product.min_stock_level * 3,
            ),
        )
    return query.filter(
        Product.stock_quantity > Product.min_stock_level + 2,
        Product.stock_quantity * 2 > Product.min_stock_level * 3,
    )


def list_products(
    db: Session,
    business_id: int,
    search: str | None = None,
    category_id: int | None = None,
    stock_status: StockStatusType | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ProductRead], int, int, int]:
    """Return paginated active products plus critical and warning counts."""
    base_query = db.query(Product).filter(
        Product.business_id == business_id,
        Product.is_active.is_(True),
    )

    critical_count = base_query.filter(
        Product.stock_quantity <= Product.min_stock_level
    ).count()
    warning_count = _apply_stock_status_filter(base_query, "warning").count()

    filtered = base_query.options(joinedload(Product.category))
    if search:
        term = f"%{search.strip()}%"
        filtered = filtered.filter(
            or_(
                Product.name.ilike(term),
                Product.sku.ilike(term),
                Product.barcode.ilike(term),
            )
        )
    if category_id is not None:
        filtered = filtered.filter(Product.category_id == category_id)
    if stock_status is not None:
        filtered = _apply_stock_status_filter(filtered, stock_status)

    total = filtered.count()
    products = (
        filtered.order_by(Product.created_at.desc(), Product.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_product_read(p) for p in products], total, critical_count, warning_count


def get_product(db: Session, business_id: int, product_id: int) -> ProductRead:
    """Return a single active product for the authenticated business."""
    product = _get_active_product_or_404(db, business_id, product_id)
    return _to_product_read(product)


def create_product(
    db: Session,
    current_user: User,
    payload: ProductCreate,
) -> ProductRead:
    """Create a product and log initial stock movement if stock_quantity > 0."""
    business_id = current_user.business_id
    if payload.category_id is not None:
        _get_active_category_or_404(db, business_id, payload.category_id)

    product = Product(
        business_id=business_id,
        category_id=payload.category_id,
        name=payload.name,
        sku=payload.sku,
        barcode=payload.barcode,
        unit=payload.unit,
        cost_price=payload.cost_price,
        sale_price=payload.sale_price,
        stock_quantity=payload.stock_quantity,
        min_stock_level=payload.min_stock_level,
    )
    db.add(product)
    db.flush()

    if payload.stock_quantity > 0:
        movement = StockMovement(
            business_id=business_id,
            product_id=product.id,
            user_id=current_user.id,
            movement_type=StockMovementType.IN,
            quantity=payload.stock_quantity,
            previous_stock=0,
            new_stock=payload.stock_quantity,
            reason="Başlangıç stoğu",
        )
        db.add(movement)

    db.commit()
    return _to_product_read(_get_active_product_or_404(db, business_id, product.id))


def update_product(
    db: Session,
    current_user: User,
    product_id: int,
    payload: ProductUpdate,
) -> ProductRead:
    """Update product attributes; price changes are restricted to business owners."""
    business_id = current_user.business_id
    product = _get_active_product_or_404(db, business_id, product_id)

    if (payload.cost_price is not None or payload.sale_price is not None) and current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fiyat değiştirme işlemi yalnızca işletme sahibi tarafından yapılabilir.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if "category_id" in update_data and update_data["category_id"] is not None:
        _get_active_category_or_404(db, business_id, update_data["category_id"])

    for field, value in update_data.items():
        if field in ("sku", "barcode") and isinstance(value, str):
            value = value.strip() or None
        setattr(product, field, value)

    db.commit()
    return _to_product_read(_get_active_product_or_404(db, business_id, product.id))


def soft_delete_product(db: Session, business_id: int, product_id: int) -> None:
    """Soft delete a product by setting is_active=False."""
    product = _get_active_product_or_404(db, business_id, product_id)
    product.is_active = False
    db.commit()


def list_critical_stock_products(
    db: Session,
    business_id: int,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ProductRead], int]:
    """Return active products at or below their critical min_stock_level."""
    query = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            Product.stock_quantity <= Product.min_stock_level,
        )
    )
    total = query.count()
    items = (
        query.order_by((Product.stock_quantity - Product.min_stock_level).asc(), Product.name.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_product_read(p) for p in items], total


# ---------------------------------------------------------------------------
# Stock Movements & Inactive Products Report
# ---------------------------------------------------------------------------


def record_stock_movement(
    db: Session,
    current_user: User,
    payload: StockMovementCreate,
) -> StockMovementRead:
    """Record a stock movement and atomically update the product's stock_quantity."""
    business_id = current_user.business_id
    product = _get_active_product_or_404(db, business_id, payload.product_id)

    previous_stock = product.stock_quantity
    if payload.movement_type == StockMovementType.IN:
        new_stock = previous_stock + payload.quantity
        recorded_qty = payload.quantity
    elif payload.movement_type == StockMovementType.OUT:
        if payload.quantity > previous_stock:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Yetersiz stok: Bu üründen yalnızca {previous_stock} {product.unit} kaldı.",
            )
        new_stock = previous_stock - payload.quantity
        recorded_qty = payload.quantity
    else:
        new_stock = payload.quantity
        recorded_qty = abs(new_stock - previous_stock)

    product.stock_quantity = new_stock
    movement = StockMovement(
        business_id=business_id,
        product_id=product.id,
        user_id=current_user.id,
        movement_type=payload.movement_type,
        quantity=recorded_qty,
        previous_stock=previous_stock,
        new_stock=new_stock,
        reason=payload.reason,
    )
    db.add(movement)
    db.commit()

    saved = (
        db.query(StockMovement)
        .options(joinedload(StockMovement.product), joinedload(StockMovement.user))
        .filter(StockMovement.id == movement.id, StockMovement.business_id == business_id)
        .first()
    )
    return _to_movement_read(saved)


def list_stock_movements(
    db: Session,
    business_id: int,
    product_id: int | None = None,
    movement_type: StockMovementType | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[StockMovementRead], int]:
    """Return paginated stock movement history for a business."""
    query = (
        db.query(StockMovement)
        .options(joinedload(StockMovement.product), joinedload(StockMovement.user))
        .filter(StockMovement.business_id == business_id)
    )
    if product_id is not None:
        query = query.filter(StockMovement.product_id == product_id)
    if movement_type is not None:
        query = query.filter(StockMovement.movement_type == movement_type)

    total = query.count()
    items = (
        query.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_movement_read(m) for m in items], total


def list_inactive_products(
    db: Session,
    business_id: int,
    days: int = 30,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[InactiveProductRead], int]:
    """Return in-stock products with no sales or stock exits for at least `days` days."""
    now = _utcnow()
    cutoff = now - timedelta(days=days)

    query = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            Product.stock_quantity > 0,
        )
    )

    if days > 0:
        recent_out_ids = (
            db.query(StockMovement.product_id)
            .filter(
                StockMovement.business_id == business_id,
                StockMovement.movement_type == StockMovementType.OUT,
                StockMovement.created_at > cutoff,
            )
            .distinct()
        )
        query = query.filter(
            or_(
                Product.last_sold_at.is_(None) & (Product.created_at <= cutoff),
                Product.last_sold_at <= cutoff,
            ),
            ~Product.id.in_(recent_out_ids),
        )
    else:
        query = query.filter(Product.last_sold_at.is_(None))

    total = query.count()
    products = (
        query.order_by(Product.last_sold_at.asc(), Product.created_at.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    results: list[InactiveProductRead] = []
    for product in products:
        last_activity = _ensure_utc(product.last_sold_at or product.created_at)
        days_without_sale = max(0, (now - last_activity).days)
        results.append(
            InactiveProductRead(
                id=product.id,
                name=product.name,
                sku=product.sku,
                category_name=product.category.name if product.category and product.category.is_active else None,
                unit=product.unit,
                stock_quantity=product.stock_quantity,
                min_stock_level=product.min_stock_level,
                sale_price=float(product.sale_price),
                days_without_sale=days_without_sale,
                last_activity_at=last_activity,
            )
        )
    return results, total


_BARCODE_RE = re.compile(r"^[A-Za-z0-9\-_]{4,64}$")
_OPENFOODFACTS_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"


def _infer_unit_from_quantity(quantity_text: str | None) -> str:
    """Map an OpenFoodFacts quantity string (e.g. '500 g', '1 L') to a supported Turkish unit."""
    if not quantity_text:
        return "Adet"
    lowered = quantity_text.lower()
    if "koli" in lowered:
        return "Koli"
    if "paket" in lowered or "x" in lowered:
        return "Paket"
    if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:kg|kilogram)\b", lowered):
        return "Kg"
    if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:l|lt|litre)\b", lowered) and "ml" not in lowered:
        return "Litre"
    if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:g|gr|gram)\b", lowered):
        return "Gram"
    return "Adet"


async def lookup_product_by_barcode(
    db: Session,
    business_id: int,
    barcode: str,
) -> BarcodeLookupResponse:
    """Look up a barcode in the business's inventory first, then fall back to OpenFoodFacts."""
    cleaned = barcode.strip()
    if not _BARCODE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Geçersiz barkod formatı. Barkod 4-64 karakter uzunluğunda harf, rakam veya tire içermelidir.",
        )

    existing = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            Product.barcode == cleaned,
        )
        .first()
    )
    if existing is not None:
        return BarcodeLookupResponse(
            found=True,
            source="local",
            barcode=cleaned,
            name=existing.name,
            category_hint=existing.category.name if existing.category and existing.category.is_active else None,
            unit=existing.unit,
            existing_product=_to_product_read(existing),
            message="Bu barkod işletmenizde zaten kayıtlı. Mevcut ürün stoğunu artırabilirsiniz.",
        )

    if not (cleaned.isdigit() and 6 <= len(cleaned) <= 18):
        return BarcodeLookupResponse(
            found=False,
            source="none",
            barcode=cleaned,
            message="Ürün kataloğunuzda bulunamadı. Bilgileri manuel girebilirsiniz.",
        )

    try:
        async with httpx.AsyncClient(
            timeout=5.0,
            headers={"User-Agent": "EsnafAI/1.0"},
        ) as client:
            resp = await client.get(_OPENFOODFACTS_URL.format(barcode=cleaned))
        if resp.status_code != 200:
            return BarcodeLookupResponse(
                found=False,
                source="none",
                barcode=cleaned,
                message="Ürün bilgisi dış katalogda bulunamadı. Bilgileri manuel girebilirsiniz.",
            )
        payload = resp.json()
    except (httpx.HTTPError, ValueError):
        return BarcodeLookupResponse(
            found=False,
            source="none",
            barcode=cleaned,
            message="Katalog servisine şu an ulaşılamıyor. Bilgileri manuel girebilirsiniz.",
        )

    if not isinstance(payload, dict) or payload.get("status") != 1 or not isinstance(payload.get("product"), dict):
        return BarcodeLookupResponse(
            found=False,
            source="none",
            barcode=cleaned,
            message="Barkod katalogda bulunamadı. Bilgileri manuel girebilirsiniz.",
        )

    product_data = payload["product"]
    raw_name = str(
        product_data.get("product_name_tr")
        or product_data.get("product_name")
        or product_data.get("generic_name_tr")
        or product_data.get("generic_name")
        or ""
    ).strip()
    brand_raw = str(product_data.get("brands") or "").split(",")[0].strip()
    brand = brand_raw[:80] if brand_raw else None

    if brand and raw_name and brand.lower() not in raw_name.lower():
        display_name = f"{brand} {raw_name}".strip()
    else:
        display_name = raw_name or (brand or "")

    if not display_name:
        return BarcodeLookupResponse(
            found=False,
            source="none",
            barcode=cleaned,
            message="Barkod bulundu ancak ürün adı bilgisi eksik. Bilgileri manuel girebilirsiniz.",
        )

    quantity_raw = str(product_data.get("quantity") or "").strip()
    quantity_text = quantity_raw[:60] if quantity_raw else None
    unit = _infer_unit_from_quantity(quantity_text)

    categories_raw = str(product_data.get("categories") or "").strip()
    category_hint = categories_raw.split(",")[0].strip()[:60] if categories_raw else None

    return BarcodeLookupResponse(
        found=True,
        source="openfoodfacts",
        barcode=cleaned,
        name=display_name[:160],
        brand=brand,
        category_hint=category_hint or None,
        quantity_text=quantity_text,
        unit=unit,
        existing_product=None,
        message="Ürün bilgisi otomatik getirildi. Fiyat ve stok girerek kaydedebilirsiniz.",
    )
