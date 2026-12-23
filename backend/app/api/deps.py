"""FastAPI dependencies untuk autentikasi JWT, RBAC, dan token sinkronisasi internal."""

from __future__ import annotations

import hmac
import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import security_manager
from app.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validasi Bearer JWT dan kembalikan User aktif."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi diperlukan (Bearer token tidak ditemukan).",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = security_manager.decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload.get("sub")))
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid atau telah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Akun pengguna tidak ditemukan atau nonaktif.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., User]:
    """Dependency factory untuk membatasi akses endpoint sesuai role RBAC."""
    allowed_set = frozenset(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Akses ditolak untuk peran {current_user.role.value}.",
            )
        return current_user

    return _checker


def verify_sync_token(
    x_sync_token: str | None = Header(default=None, alias="X-Sync-Token"),
) -> str:
    """Validasi header X-Sync-Token untuk komunikasi internal PC Server <-> Mini Gateway."""
    expected = settings.SYNC_SHARED_SECRET
    if not x_sync_token or not hmac.compare_digest(x_sync_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-Sync-Token tidak valid.",
        )
    return x_sync_token
