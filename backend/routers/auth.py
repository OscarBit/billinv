"""Authentication and Google Authenticator TOTP 2FA endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User
from backend.security import (
    create_access_token,
    generate_totp_secret,
    get_current_user,
    get_mfa_auth_user,
    get_totp_uri,
    serialize_entity,
    verify_password,
    verify_totp_code,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    """Credentials + optional TOTP code for POST /auth/login."""

    username: str = Field(min_length=1)
    password: str = Field(min_length=1)
    totp_code: str | None = None


class TotpVerifyRequest(BaseModel):
    """6-digit TOTP verification payload."""

    totp_code: str = Field(min_length=6, max_length=12)


@router.post("/login")
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Authenticate user with scrypt password and mandatory TOTP when enabled."""
    user = db.scalar(select(User).where(User.username == payload.username))
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if user.totp_enabled:
        if (
            not payload.totp_code
            or not user.totp_secret
            or not verify_totp_code(user.totp_secret, payload.totp_code)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid TOTP 2FA code is required",
            )
        token = create_access_token(user, mfa_verified=True)
        return {
            "access_token": token,
            "token_type": "bearer",
            "mfa_verified": True,
            "totp_enabled": True,
            "user": serialize_entity("User", user, user.role),
        }

    # Pre-2FA isolation: issue short-lived mfa_pending token only for /auth/2fa/setup & verify
    pending_token = create_access_token(user, mfa_verified=False)
    return {
        "access_token": pending_token,
        "token_type": "bearer",
        "mfa_verified": False,
        "totp_enabled": False,
        "user": serialize_entity("User", user, user.role),
    }


@router.post("/2fa/setup")
def setup_2fa(
    current_user: Annotated[User, Depends(get_mfa_auth_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    """Generate a Google Authenticator TOTP secret if 2FA is not yet enabled."""
    if current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="2FA TOTP is already enabled for this account",
        )
    secret = generate_totp_secret()
    current_user.totp_secret = secret
    db.commit()
    return {
        "secret": secret,
        "otpauth_url": get_totp_uri(secret, current_user.username),
    }


@router.post("/2fa/verify")
def verify_2fa(
    payload: TotpVerifyRequest,
    current_user: Annotated[User, Depends(get_mfa_auth_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Verify TOTP code, enable 2FA on the user, and return an MFA-verified session JWT."""
    if not current_user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="2FA setup has not been initialized",
        )
    if not verify_totp_code(current_user.totp_secret, payload.totp_code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid TOTP code",
        )
    current_user.totp_enabled = True
    db.commit()
    token = create_access_token(current_user, mfa_verified=True)
    return {
        "access_token": token,
        "token_type": "bearer",
        "mfa_verified": True,
        "totp_enabled": True,
    }


@router.get("/me")
def get_me(current_user: Annotated[User, Depends(get_current_user)]) -> dict[str, Any]:
    """Return the authenticated user's profile filtered by field-level RBAC."""
    return serialize_entity("User", current_user, current_user.role)
