"""FastAPI dependencies for authentication, RBAC, and multi-tenant isolation."""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate JWT token and return the active authenticated User.

    Always verifies both user_id (`sub`) and `business_id` from the token
    against the database so client-supplied tenant IDs are never trusted.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Oturumunuz geçersiz veya süresi dolmuş. Lütfen tekrar giriş yapın.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    sub = payload.get("sub")
    token_business_id = payload.get("business_id")
    if sub is None or token_business_id is None:
        raise credentials_exception

    try:
        user_id = int(sub)
        business_id = int(token_business_id)
    except (TypeError, ValueError):
        raise credentials_exception

    user = (
        db.query(User)
        .options(joinedload(User.business))
        .filter(
            User.id == user_id,
            User.business_id == business_id,
            User.is_active.is_(True),
        )
        .first()
    )
    if user is None or user.business is None or not user.business.is_active:
        raise credentials_exception

    return user


def get_current_business_id(current_user: User = Depends(get_current_user)) -> int:
    """Return the authenticated user's isolated business_id from JWT/session."""
    return current_user.business_id


def require_owner(current_user: User = Depends(get_current_user)) -> User:
    """Restrict access to business owners only."""
    if current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem yalnızca işletme sahibi tarafından yapılabilir.",
        )
    return current_user
