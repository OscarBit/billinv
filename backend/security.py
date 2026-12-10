"""Authentication, scrypt password hashing, TOTP 2FA, RBAC, and contract-driven serialization."""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

import jwt
import pyotp
import yaml
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.models import User

CONTRACT_PATH = Path(__file__).resolve().parent.parent / "contracts" / "domain_contract.yaml"
_bearer_scheme = HTTPBearer(auto_error=False)

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    """Hash a password using hashlib.scrypt with a random 16-byte salt."""
    salt = os.urandom(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash using hmac.compare_digest."""
    try:
        algo, n_str, r_str, p_str, salt_hex, hash_hex = stored_hash.split("$")
        if algo != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(bytes.fromhex(hash_hex)),
        )
        return hmac.compare_digest(derived.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def create_access_token(user: User, *, mfa_verified: bool = True) -> str:
    """Create a signed HS256 JWT session or mfa_pending token for a user."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire_minutes = settings.JWT_EXPIRE_MINUTES if mfa_verified else 10
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "mfa_verified": mfa_verified,
        "token_use": "session" if mfa_verified else "mfa_pending",
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and verify a session JWT token."""
    settings = get_settings()
    decoded: dict[str, Any] = jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=[settings.JWT_ALGORITHM],
    )
    return decoded


def generate_totp_secret() -> str:
    """Generate a base32 TOTP secret compatible with Google Authenticator."""
    return pyotp.random_base32()


def get_totp_uri(secret: str, username: str) -> str:
    """Build otpauth:// provisioning URI for Google Authenticator QR enrollment."""
    settings = get_settings()
    return pyotp.TOTP(secret).provisioning_uri(
        name=username,
        issuer_name=settings.APP_TOTP_ISSUER,
    )


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code against the user's secret."""
    cleaned = code.strip()
    if not cleaned:
        return False
    return bool(pyotp.TOTP(secret).verify(cleaned, valid_window=1))


def _resolve_user_from_credentials(
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    *,
    require_mfa: bool,
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc

    if require_mfa and not bool(payload.get("mfa_verified", False)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="2FA TOTP verification required before accessing this resource",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve and validate the current MFA-verified User from Bearer JWT."""
    return _resolve_user_from_credentials(credentials, db, require_mfa=True)


def get_mfa_auth_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve user from either mfa_pending or verified JWT for 2FA enrollment/verify."""
    return _resolve_user_from_credentials(credentials, db, require_mfa=False)


def require_roles(*allowed_roles: str) -> Any:
    """FastAPI dependency factory enforcing role membership."""

    def _dependency(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this operation",
            )
        return current_user

    return _dependency


def require_inventory_intake(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """RN-08: Allow only Administrador or Vendedor with recepcion_habilitada=True."""
    if current_user.role == "Administrador":
        return current_user
    if current_user.role == "Vendedor" and current_user.recepcion_habilitada:
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "RN-08: Only Administrador or Vendedor with recepcion_habilitada=True "
            "may register inventory"
        ),
    )


@lru_cache
def _load_contract() -> dict[str, Any]:
    with CONTRACT_PATH.open("r", encoding="utf-8") as fh:
        data: Any = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise RuntimeError("Invalid domain_contract.yaml structure")
    return data


def _field_permission(field_spec: dict[str, Any], role: str) -> str:
    if "access" in field_spec and isinstance(field_spec["access"], dict):
        return str(field_spec["access"].get(role, "none"))
    return str(field_spec.get(role, "none"))


def serialize_entity(entity_name: str, obj: Any, role: str) -> dict[str, Any]:
    """Serialize an ORM model or object strictly according to domain_contract.yaml RBAC.

    Never includes fields in `never_expose` or fields where the role's permission is `none`.
    """
    contract = _load_contract()
    never_expose = set(contract.get("never_expose", {}).get(entity_name, []))
    entities = contract.get("entities", {})
    entity_def = entities.get(entity_name, {})
    fields = entity_def.get("fields", {})

    result: dict[str, Any] = {}
    for field_name, field_spec in fields.items():
        if field_name in never_expose:
            continue
        if not isinstance(field_spec, dict):
            continue
        perm = _field_permission(field_spec, role)
        if perm == "none":
            continue
        if hasattr(obj, field_name):
            result[field_name] = getattr(obj, field_name)
    return result
