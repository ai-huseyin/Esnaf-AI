"""Pydantic schemas for categories, products, and stock movements."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.inventory import StockMovementType

StockStatusType = Literal["critical", "warning", "normal"]


def compute_stock_status(stock_quantity: int, min_stock_level: int) -> StockStatusType:
    """Classify product stock level into critical, warning, or normal."""
    if stock_quantity <= min_stock_level:
        return "critical"
    warning_ceiling = min_stock_level + max(2, min_stock_level // 2)
    if stock_quantity <= warning_ceiling:
        return "warning"
    return "normal"


class CategoryCreate(BaseModel):
    """Payload for creating a product category."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Kategori adı boş bırakılamaz.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CategoryUpdate(BaseModel):
    """Payload for updating a category."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Kategori adı boş bırakılamaz.")
        return cleaned


class CategoryRead(BaseModel):
    """Serialized category response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CategoryListResponse(BaseModel):
    """Paginated category list response."""

    items: list[CategoryRead]
    total: int
    limit: int
    offset: int


class ProductCreate(BaseModel):
    """Payload for creating a new product."""

    name: str = Field(..., min_length=1, max_length=160)
    category_id: int | None = None
    sku: str | None = Field(default=None, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    unit: str = Field(default="Adet", min_length=1, max_length=30)
    cost_price: Decimal = Field(default=Decimal("0.00"))
    sale_price: Decimal = Field(...)
    stock_quantity: int = Field(default=0)
    min_stock_level: int = Field(default=5)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Ürün adı boş bırakılamaz.")
        return cleaned

    @field_validator("sku", "barcode")
    @classmethod
    def clean_optional_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Birim alanı boş bırakılamaz.")
        return cleaned

    @field_validator("cost_price", "sale_price")
    @classmethod
    def validate_non_negative_price(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError("Fiyat değeri negatif olamaz.")
        return value

    @field_validator("stock_quantity", "min_stock_level")
    @classmethod
    def validate_non_negative_stock(cls, value: int) -> int:
        if value < 0:
            raise ValueError("Stok miktarı veya kritik eşik negatif olamaz.")
        return value


class ProductUpdate(BaseModel):
    """Payload for partially updating an existing product."""

    name: str | None = Field(default=None, min_length=1, max_length=160)
    category_id: int | None = None
    sku: str | None = Field(default=None, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    cost_price: Decimal | None = None
    sale_price: Decimal | None = None
    min_stock_level: int | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Ürün adı boş bırakılamaz.")
        return cleaned

    @field_validator("cost_price", "sale_price")
    @classmethod
    def validate_non_negative_price(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("Fiyat değeri negatif olamaz.")
        return value

    @field_validator("min_stock_level")
    @classmethod
    def validate_non_negative_min_stock(cls, value: int | None) -> int | None:
        if value is not None and value < 0:
            raise ValueError("Kritik stok eşiği negatif olamaz.")
        return value


class ProductRead(BaseModel):
    """Serialized product response with category info and stock status."""

    id: int
    business_id: int
    category_id: int | None
    category_name: str | None
    name: str
    sku: str | None
    barcode: str | None
    unit: str
    cost_price: float
    sale_price: float
    stock_quantity: int
    min_stock_level: int
    stock_status: StockStatusType
    last_sold_at: datetime | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductListResponse(BaseModel):
    """Paginated product list response with summary counts."""

    items: list[ProductRead]
    total: int
    limit: int
    offset: int
    critical_count: int
    warning_count: int


class StockMovementCreate(BaseModel):
    """Payload for recording a stock entry, exit, or count adjustment."""

    product_id: int = Field(..., gt=0)
    movement_type: StockMovementType
    quantity: int
    reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_quantity_for_type(self) -> "StockMovementCreate":
        if self.movement_type in (StockMovementType.IN, StockMovementType.OUT):
            if self.quantity <= 0:
                raise ValueError("Giriş ve çıkış işlemlerinde adet 0'dan büyük olmalıdır.")
        elif self.quantity < 0:
            raise ValueError("Sayım düzeltmesinde stok miktarı negatif olamaz.")
        return self

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class StockMovementRead(BaseModel):
    """Serialized stock movement record."""

    id: int
    business_id: int
    product_id: int
    product_name: str
    product_unit: str
    user_id: int | None
    user_name: str | None
    movement_type: StockMovementType
    quantity: int
    previous_stock: int
    new_stock: int
    reason: str | None
    created_at: datetime


class StockMovementListResponse(BaseModel):
    """Paginated stock movement list response."""

    items: list[StockMovementRead]
    total: int
    limit: int
    offset: int


class InactiveProductRead(BaseModel):
    """Serialized inactive (hareketsiz) product report item."""

    id: int
    name: str
    sku: str | None
    category_name: str | None
    unit: str
    stock_quantity: int
    min_stock_level: int
    sale_price: float
    days_without_sale: int
    last_activity_at: datetime


class InactiveProductsResponse(BaseModel):
    """Paginated inactive products report response."""

    items: list[InactiveProductRead]
    total: int
    limit: int
    offset: int
    days_threshold: int


class BarcodeLookupResponse(BaseModel):
    """Response for barcode lookup (local inventory first, then OpenFoodFacts)."""

    found: bool
    source: Literal["local", "openfoodfacts", "none"]
    barcode: str
    name: str | None = None
    brand: str | None = None
    category_hint: str | None = None
    quantity_text: str | None = None
    unit: str = "Adet"
    existing_product: ProductRead | None = None
    message: str


class VoiceParseRequest(BaseModel):
    """Payload for parsing Turkish voice transcript into product fields."""

    text: str = Field(..., min_length=2, max_length=500)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Lütfen ürün bilgisini içeren en az 2 karakterlik bir metin girin.")
        return cleaned


class VoiceParseResponse(BaseModel):
    """Structured product fields extracted from a Turkish voice transcript."""

    raw_text: str
    name: str | None = None
    stock_quantity: int | None = None
    unit: str = "Adet"
    cost_price: float | None = None
    sale_price: float | None = None
    min_stock_level: int | None = None
    notes: list[str] = Field(default_factory=list)
