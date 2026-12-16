"""Authentication and tenant onboarding business logic."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.security import create_access_token, hash_password, verify_password
from app.models.business import Business
from app.models.user import User, UserRole
from app.schemas.auth import (
    BusinessRegisterRequest,
    BusinessResponse,
    StaffCreateRequest,
    TokenResponse,
    UserLoginRequest,
    UserResponse,
)


def _issue_token_response(user: User, business: Business) -> TokenResponse:
    token = create_access_token(
        data={
            "sub": str(user.id),
            "business_id": business.id,
            "role": user.role.value,
        }
    )
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
        business=BusinessResponse.model_validate(business),
    )


def register_business_and_owner(
    db: Session,
    payload: BusinessRegisterRequest,
) -> TokenResponse:
    """Create a new business tenant and its initial owner user."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi ile daha önce kayıt oluşturulmuş.",
        )

    business = Business(
        name=payload.business_name,
        sector=payload.sector.strip() if payload.sector else None,
        phone=payload.phone.strip() if payload.phone else None,
        address=payload.address.strip() if payload.address else None,
        is_active=True,
    )
    db.add(business)
    db.flush()

    owner = User(
        business_id=business.id,
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.OWNER,
        is_active=True,
    )
    db.add(owner)
    db.commit()
    db.refresh(business)
    db.refresh(owner)

    return _issue_token_response(owner, business)


def authenticate_user(db: Session, payload: UserLoginRequest) -> TokenResponse:
    """Authenticate an existing user by email and password."""
    user = (
        db.query(User)
        .options(joinedload(User.business))
        .filter(User.email == payload.email)
        .first()
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-posta adresi veya parola hatalı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active or user.business is None or not user.business.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hesabınız veya işletmeniz şu anda pasif durumda.",
        )

    return _issue_token_response(user, user.business)


def create_staff_user(
    db: Session,
    business_id: int,
    payload: StaffCreateRequest,
) -> User:
    """Create a staff user strictly scoped to the owner's business_id."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi zaten kullanımda.",
        )

    staff = User(
        business_id=business_id,
        full_name=payload.full_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.STAFF,
        is_active=True,
    )
    db.add(staff)
    db.commit()
    db.refresh(staff)
    return staff
