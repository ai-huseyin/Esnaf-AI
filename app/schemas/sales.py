"""Pydantic schemas for customers, sales, sale items, and purchase history."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.sales import PaymentMethod


class CustomerBase(BaseModel):
    """Shared fields for customer creation and updates."""

    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Müşteri adı en az 2 karakter olmalıdır.")
        return cleaned

    @field_validator("phone", "email", "notes")
    @classmethod
    def normalize_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CustomerCreate(CustomerBase):
    """Schema for creating a new customer."""


class CustomerUpdate(BaseModel):
    """Schema for updating an existing customer."""

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Müşteri adı en az 2 karakter olmalıdır.")
        return cleaned

    @field_validator("phone", "email", "notes")
    @classmethod
    def normalize_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CustomerRead(BaseModel):
    """Serialized customer profile with aggregated purchase metrics."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    full_name: str
    phone: str | None
    email: str | None
    notes: str | None
    is_active: bool
    purchase_count: int = 0
    total_spent: float = 0.0
    last_purchase_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CustomerListResponse(BaseModel):
    """Paginated customer list response."""

    items: list[CustomerRead]
    total: int
    limit: int
    offset: int


class FavoriteProductRead(BaseModel):
    """Most frequently purchased product for a specific customer."""

    product_id: int
    product_name: str
    total_quantity: int
    total_spent: float


class SaleItemInput(BaseModel):
    """Single cart line submitted when creating a sale."""

    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0)

    @field_validator("quantity")
    @classmethod
    def validate_quantity(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Satış adedi en az 1 olmalıdır.")
        return value


class SaleCreate(BaseModel):
    """Schema for creating a quick sale transaction."""

    customer_id: int | None = Field(default=None, gt=0)
    payment_method: PaymentMethod = PaymentMethod.CASH
    discount_amount: float = Field(default=0.0, ge=0.0)
    note: str | None = Field(default=None, max_length=255)
    items: list[SaleItemInput] = Field(..., min_length=1)

    @field_validator("discount_amount")
    @classmethod
    def validate_discount(cls, value: float) -> float:
        if value < 0:
            raise ValueError("İndirim tutarı negatif olamaz.")
        return round(float(value), 2)

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class SaleItemRead(BaseModel):
    """Serialized sale line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name: str
    quantity: int
    unit_price: float
    line_total: float


class SaleRead(BaseModel):
    """Serialized sale transaction."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    customer_id: int | None
    customer_name: str | None = None
    user_id: int | None
    user_name: str | None = None
    payment_method: PaymentMethod
    total_amount: float
    discount_amount: float
    final_amount: float
    note: str | None
    sale_date: datetime
    created_at: datetime
    items: list[SaleItemRead] = []


class SaleListResponse(BaseModel):
    """Paginated sale list response."""

    items: list[SaleRead]
    total: int
    total_revenue: float
    limit: int
    offset: int


class CustomerHistoryResponse(BaseModel):
    """Customer profile with favorite products and paginated sales history."""

    customer: CustomerRead
    favorite_products: list[FavoriteProductRead]
    sales: list[SaleRead]
    total_sales: int
    limit: int
    offset: int
