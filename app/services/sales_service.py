"""Business logic for customers, atomic sales transactions, and purchase history."""

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.finance import CashFlowDirection, CashFlowLog, CashFlowReferenceType
from app.models.inventory import Product, StockMovement, StockMovementType
from app.models.sales import Customer, PaymentMethod, Sale, SaleItem
from app.models.user import User
from app.schemas.sales import (
    CustomerCreate,
    CustomerHistoryResponse,
    CustomerRead,
    CustomerUpdate,
    FavoriteProductRead,
    SaleCreate,
    SaleItemRead,
    SaleRead,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_sale_read(sale: Sale) -> SaleRead:
    return SaleRead(
        id=sale.id,
        business_id=sale.business_id,
        customer_id=sale.customer_id,
        customer_name=(
            sale.customer.full_name
            if sale.customer and sale.customer.is_active
            else ("Silinmiş Müşteri" if sale.customer_id else None)
        ),
        user_id=sale.user_id,
        user_name=sale.user.full_name if sale.user else None,
        payment_method=sale.payment_method,
        total_amount=float(sale.total_amount),
        discount_amount=float(sale.discount_amount),
        final_amount=float(sale.final_amount),
        note=sale.note,
        sale_date=sale.sale_date,
        created_at=sale.created_at,
        items=[
            SaleItemRead(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name,
                quantity=item.quantity,
                unit_price=float(item.unit_price),
                line_total=float(item.line_total),
            )
            for item in sale.items
        ],
    )


def _get_active_customer_or_404(db: Session, business_id: int, customer_id: int) -> Customer:
    customer = (
        db.query(Customer)
        .filter(
            Customer.id == customer_id,
            Customer.business_id == business_id,
            Customer.is_active.is_(True),
        )
        .first()
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Müşteri bulunamadı.",
        )
    return customer


def _build_customer_stats_map(
    db: Session,
    business_id: int,
    customer_ids: list[int],
) -> dict[int, tuple[int, float, datetime | None]]:
    if not customer_ids:
        return {}
    rows = (
        db.query(
            Sale.customer_id,
            func.count(Sale.id),
            func.coalesce(func.sum(Sale.final_amount), 0),
            func.max(Sale.sale_date),
        )
        .filter(
            Sale.business_id == business_id,
            Sale.customer_id.in_(customer_ids),
        )
        .group_by(Sale.customer_id)
        .all()
    )
    return {
        row[0]: (int(row[1]), float(row[2] or 0), row[3])
        for row in rows
        if row[0] is not None
    }


def _to_customer_read(
    customer: Customer,
    stats: tuple[int, float, datetime | None] | None = None,
) -> CustomerRead:
    purchase_count, total_spent, last_purchase_at = stats or (0, 0.0, None)
    return CustomerRead(
        id=customer.id,
        business_id=customer.business_id,
        full_name=customer.full_name,
        phone=customer.phone,
        email=customer.email,
        notes=customer.notes,
        is_active=customer.is_active,
        purchase_count=purchase_count,
        total_spent=round(total_spent, 2),
        last_purchase_at=last_purchase_at,
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------


def list_customers(
    db: Session,
    business_id: int,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[CustomerRead], int]:
    """List paginated active customers for the authenticated business."""
    query = db.query(Customer).filter(
        Customer.business_id == business_id,
        Customer.is_active.is_(True),
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Customer.full_name.ilike(term),
                Customer.phone.ilike(term),
                Customer.email.ilike(term),
            )
        )

    total = query.count()
    customers = (
        query.order_by(Customer.created_at.desc(), Customer.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    stats_map = _build_customer_stats_map(
        db=db,
        business_id=business_id,
        customer_ids=[c.id for c in customers],
    )
    return [_to_customer_read(c, stats_map.get(c.id)) for c in customers], total


def create_customer(
    db: Session,
    business_id: int,
    payload: CustomerCreate,
) -> CustomerRead:
    """Create a new customer scoped to the authenticated business."""
    customer = Customer(
        business_id=business_id,
        full_name=payload.full_name,
        phone=payload.phone,
        email=payload.email,
        notes=payload.notes,
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return _to_customer_read(customer)


def update_customer(
    db: Session,
    business_id: int,
    customer_id: int,
    payload: CustomerUpdate,
) -> CustomerRead:
    """Update an existing active customer."""
    customer = _get_active_customer_or_404(db, business_id, customer_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(customer, field, value)

    db.commit()
    db.refresh(customer)
    stats_map = _build_customer_stats_map(db, business_id, [customer.id])
    return _to_customer_read(customer, stats_map.get(customer.id))


def soft_delete_customer(db: Session, business_id: int, customer_id: int) -> None:
    """Soft-delete a customer so historical sales remain intact."""
    customer = _get_active_customer_or_404(db, business_id, customer_id)
    customer.is_active = False
    db.commit()


def get_customer_history(
    db: Session,
    business_id: int,
    customer_id: int,
    limit: int = 20,
    offset: int = 0,
) -> CustomerHistoryResponse:
    """Return customer summary, top preferred products, and paginated sales history."""
    customer = _get_active_customer_or_404(db, business_id, customer_id)
    stats_map = _build_customer_stats_map(db, business_id, [customer.id])
    customer_read = _to_customer_read(customer, stats_map.get(customer.id))

    fav_rows = (
        db.query(
            SaleItem.product_id,
            SaleItem.product_name,
            func.sum(SaleItem.quantity).label("total_qty"),
            func.sum(SaleItem.line_total).label("total_spent"),
        )
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(
            Sale.business_id == business_id,
            Sale.customer_id == customer.id,
            SaleItem.business_id == business_id,
        )
        .group_by(SaleItem.product_id, SaleItem.product_name)
        .order_by(func.sum(SaleItem.quantity).desc(), func.sum(SaleItem.line_total).desc())
        .limit(5)
        .all()
    )
    favorite_products = [
        FavoriteProductRead(
            product_id=row[0],
            product_name=row[1],
            total_quantity=int(row[2] or 0),
            total_spent=round(float(row[3] or 0), 2),
        )
        for row in fav_rows
    ]

    sales_query = (
        db.query(Sale)
        .options(
            joinedload(Sale.customer),
            joinedload(Sale.user),
            selectinload(Sale.items),
        )
        .filter(
            Sale.business_id == business_id,
            Sale.customer_id == customer.id,
        )
    )
    total_sales = sales_query.count()
    sales = (
        sales_query.order_by(Sale.sale_date.desc(), Sale.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return CustomerHistoryResponse(
        customer=customer_read,
        favorite_products=favorite_products,
        sales=[_to_sale_read(sale) for sale in sales],
        total_sales=total_sales,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# Sales (Atomic Transaction)
# ---------------------------------------------------------------------------


def create_sale(
    db: Session,
    current_user: User,
    payload: SaleCreate,
) -> SaleRead:
    """Create a sale, deduct product stock, and log stock movements atomically."""
    business_id = current_user.business_id

    # Consolidate duplicate product IDs in the cart so stock validation is exact.
    consolidated_quantities: dict[int, int] = {}
    for item in payload.items:
        consolidated_quantities[item.product_id] = (
            consolidated_quantities.get(item.product_id, 0) + item.quantity
        )

    try:
        if payload.customer_id is not None:
            _get_active_customer_or_404(db, business_id, payload.customer_id)

        product_ids = list(consolidated_quantities.keys())
        products = (
            db.query(Product)
            .filter(
                Product.business_id == business_id,
                Product.id.in_(product_ids),
            )
            .all()
        )
        product_map = {product.id: product for product in products}

        now = _utcnow()
        total_amount = Decimal("0.00")
        prepared_lines: list[tuple[Product, int, Decimal, Decimal]] = []

        for product_id, qty in consolidated_quantities.items():
            product = product_map.get(product_id)
            if product is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Sepetteki ürünlerden biri bulunamadı.",
                )
            if not product.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Pasif ürün satılamaz: '{product.name}'.",
                )
            if product.stock_quantity < qty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Yetersiz stok: '{product.name}' ürününden yalnızca "
                        f"{product.stock_quantity} {product.unit} kaldı."
                    ),
                )

            unit_price = Decimal(str(product.sale_price))
            line_total = (unit_price * qty).quantize(Decimal("0.01"))
            total_amount += line_total
            prepared_lines.append((product, qty, unit_price, line_total))

        discount_amount = Decimal(str(payload.discount_amount)).quantize(Decimal("0.01"))
        if discount_amount > total_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="İndirim tutarı toplam satış tutarından büyük olamaz.",
            )

        final_amount = (total_amount - discount_amount).quantize(Decimal("0.01"))

        sale = Sale(
            business_id=business_id,
            customer_id=payload.customer_id,
            user_id=current_user.id,
            payment_method=payload.payment_method,
            total_amount=total_amount,
            discount_amount=discount_amount,
            final_amount=final_amount,
            note=payload.note,
            sale_date=now,
        )
        db.add(sale)
        db.flush()

        for product, qty, unit_price, line_total in prepared_lines:
            previous_stock = product.stock_quantity
            new_stock = previous_stock - qty
            product.stock_quantity = new_stock
            product.last_sold_at = now

            db.add(
                SaleItem(
                    business_id=business_id,
                    sale_id=sale.id,
                    product_id=product.id,
                    product_name=product.name,
                    quantity=qty,
                    unit_price=unit_price,
                    line_total=line_total,
                )
            )
            db.add(
                StockMovement(
                    business_id=business_id,
                    product_id=product.id,
                    user_id=current_user.id,
                    movement_type=StockMovementType.OUT,
                    quantity=qty,
                    previous_stock=previous_stock,
                    new_stock=new_stock,
                    reason=f"Satış #{sale.id}",
                )
            )

        db.add(
            CashFlowLog(
                business_id=business_id,
                user_id=current_user.id,
                direction=CashFlowDirection.INFLOW,
                reference_type=CashFlowReferenceType.SALE,
                reference_id=sale.id,
                amount=final_amount,
                description=f"Satış #{sale.id}",
                occurred_at=now,
            )
        )

        db.commit()
    except Exception:
        db.rollback()
        raise

    return get_sale_detail(db=db, business_id=business_id, sale_id=sale.id)


def list_sales(
    db: Session,
    business_id: int,
    customer_id: int | None = None,
    payment_method: PaymentMethod | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[SaleRead], int, float]:
    """List paginated sales for the authenticated business."""
    base_query = db.query(Sale).filter(Sale.business_id == business_id)

    if customer_id is not None:
        base_query = base_query.filter(Sale.customer_id == customer_id)
    if payment_method is not None:
        base_query = base_query.filter(Sale.payment_method == payment_method)

    total = base_query.count()
    revenue_query = db.query(func.coalesce(func.sum(Sale.final_amount), 0)).filter(
        Sale.business_id == business_id
    )
    if customer_id is not None:
        revenue_query = revenue_query.filter(Sale.customer_id == customer_id)
    if payment_method is not None:
        revenue_query = revenue_query.filter(Sale.payment_method == payment_method)
    total_revenue = round(float(revenue_query.scalar() or 0), 2)

    sales = (
        base_query.options(
            joinedload(Sale.customer),
            joinedload(Sale.user),
            selectinload(Sale.items),
        )
        .order_by(Sale.sale_date.desc(), Sale.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_sale_read(sale) for sale in sales], total, total_revenue


def get_sale_detail(db: Session, business_id: int, sale_id: int) -> SaleRead:
    """Return a single sale detail scoped to the authenticated business."""
    sale = (
        db.query(Sale)
        .options(
            joinedload(Sale.customer),
            joinedload(Sale.user),
            selectinload(Sale.items),
        )
        .filter(
            Sale.id == sale_id,
            Sale.business_id == business_id,
        )
        .first()
    )
    if sale is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Satış kaydı bulunamadı.",
        )
    return _to_sale_read(sale)
