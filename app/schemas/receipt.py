"""Pydantic schemas for OCR receipt scanning and expense conversion."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.finance import ExpenseCategory
from app.models.receipt import ReceiptStatus
from app.models.sales import PaymentMethod
from app.schemas.finance import ExpenseRead


class ReceiptRead(BaseModel):
    """Serialized receipt scan result."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    user_id: int | None = None
    user_name: str | None = None
    expense_id: int | None = None
    original_filename: str
    stored_filename: str
    content_type: str
    file_size_bytes: int
    image_url: str
    raw_text: str | None = None
    merchant_name: str | None = None
    receipt_date: datetime | None = None
    total_amount: float | None = None
    ocr_warning: str | None = None
    needs_manual_review: bool = False
    status: ReceiptStatus
    created_at: datetime
    updated_at: datetime


class ReceiptListResponse(BaseModel):
    """Paginated receipt list response."""

    items: list[ReceiptRead]
    total: int
    limit: int
    offset: int


class ReceiptToExpenseRequest(BaseModel):
    """Reviewed receipt fields submitted to create a Faz 4 Expense."""

    merchant_name: str = Field(min_length=2, max_length=160)
    total_amount: float = Field(gt=0)
    receipt_date: datetime | None = None
    category: ExpenseCategory = ExpenseCategory.SUPPLIES
    payment_method: PaymentMethod = PaymentMethod.CASH
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("merchant_name")
    @classmethod
    def validate_merchant_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("İşletme / fiş başlığı en az 2 karakter olmalıdır.")
        return cleaned

    @field_validator("total_amount")
    @classmethod
    def validate_total_amount(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("Toplam tutar sıfırdan büyük olmalıdır.")
        return round(value, 2)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ReceiptToExpenseResponse(BaseModel):
    """Response returned when a receipt is converted into an Expense."""

    receipt: ReceiptRead
    expense: ExpenseRead
    detail: str
