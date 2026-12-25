"""Pydantic schemas for authentication and business registration."""

import re
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user import UserRole


def _validate_strong_password(value: str) -> str:
    """Enforce password complexity: >=8 chars, uppercase, lowercase, and digit."""
    if len(value) < 8:
        raise ValueError("Parola en az 8 karakter olmalıdır.")
    if not re.search(r"[A-ZÇĞİÖŞÜ]", value):
        raise ValueError("Parola en az 1 büyük harf içermelidir.")
    if not re.search(r"[a-zçğıöşü]", value):
        raise ValueError("Parola en az 1 küçük harf içermelidir.")
    if not re.search(r"[0-9]", value):
        raise ValueError("Parola en az 1 rakam içermelidir.")
    return value


class BusinessRegisterRequest(BaseModel):
    """Payload for registering a new business and its owner account."""

    business_name: str = Field(..., min_length=2, max_length=150)
    sector: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return _validate_strong_password(value)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Lütfen geçerli bir e-posta adresi girin.")
        return cleaned

    @field_validator("business_name", "full_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Bu alan en az 2 karakter olmalıdır.")
        return cleaned


class UserLoginRequest(BaseModel):
    """Payload for email + password login."""

    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class StaffCreateRequest(BaseModel):
    """Payload for an owner to add a staff member to their own business."""

    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return _validate_strong_password(value)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Lütfen geçerli bir e-posta adresi girin.")
        return cleaned


class BusinessResponse(BaseModel):
    """Public business representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sector: str | None = None
    phone: str | None = None
    address: str | None = None
    is_active: bool
    created_at: datetime


class UserResponse(BaseModel):
    """Public user representation (never exposes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT access token response with user and business context."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    business: BusinessResponse


class AuthMeResponse(BaseModel):
    """Authenticated session profile response."""

    user: UserResponse
    business: BusinessResponse
