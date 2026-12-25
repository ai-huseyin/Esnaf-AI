"""Authentication, session profile, and tenant-isolated staff endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id, get_current_user, require_owner
from app.core.rate_limit import rate_limit
from app.models.user import User
from app.schemas.auth import (
    AuthMeResponse,
    BusinessRegisterRequest,
    BusinessResponse,
    StaffCreateRequest,
    TokenResponse,
    UserLoginRequest,
    UserResponse,
)
from app.services.auth_service import (
    authenticate_user,
    create_staff_user,
    register_business_and_owner,
)

router = APIRouter(prefix="/api/auth", tags=["Kimlik Doğrulama"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni işletme ve işletme sahibi kaydı",
    dependencies=[Depends(rate_limit("auth_register", max_requests=5, window_seconds=60))],
)
def register(
    payload: BusinessRegisterRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return register_business_and_owner(db=db, payload=payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="E-posta ve parola ile giriş",
    dependencies=[Depends(rate_limit("auth_login", max_requests=10, window_seconds=60))],
)
def login(
    payload: UserLoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return authenticate_user(db=db, payload=payload)


@router.get(
    "/me",
    response_model=AuthMeResponse,
    summary="Oturum açmış kullanıcı ve işletme bilgisi",
)
def get_me(current_user: User = Depends(get_current_user)) -> AuthMeResponse:
    return AuthMeResponse(
        user=UserResponse.model_validate(current_user),
        business=BusinessResponse.model_validate(current_user.business),
    )


@router.post(
    "/staff",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="İşletmeye yeni personel ekle (yalnızca sahip)",
)
def add_staff(
    payload: StaffCreateRequest,
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> UserResponse:
    staff = create_staff_user(db=db, business_id=owner.business_id, payload=payload)
    return UserResponse.model_validate(staff)


@router.get(
    "/staff",
    response_model=list[UserResponse],
    summary="İşletme kullanıcılarını listele (business_id izole)",
)
def list_staff(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> list[UserResponse]:
    users = (
        db.query(User)
        .filter(User.business_id == business_id)
        .order_by(User.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [UserResponse.model_validate(u) for u in users]


@router.get(
    "/staff/{staff_id}",
    response_model=UserResponse,
    summary="Tekil kullanıcı detayı (business_id izole)",
)
def get_staff_detail(
    staff_id: int,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = (
        db.query(User)
        .filter(User.id == staff_id, User.business_id == business_id)
        .first()
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı.",
        )
    return UserResponse.model_validate(user)
