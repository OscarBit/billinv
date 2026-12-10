"""JWT authentication utilities for Siigo API v1 mock."""

from __future__ import annotations

import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

JWT_ALGORITHM = "HS256"
TOKEN_TTL_SECONDS = 86400

_RUNTIME_SECRET = secrets.token_urlsafe(32)


def _get_jwt_secret() -> str:
    return os.getenv("SIIGO_MOCK_JWT_SECRET") or _RUNTIME_SECRET


def verify_credentials(username: str, access_key: str) -> bool:
    """Verify Siigo API credentials using constant-time comparison."""
    expected_user = (
        os.getenv("SIIGO_MOCK_USER") or os.getenv("SIIGO_MOCK_USERNAME") or "siigo_sandbox"
    )
    expected_key = os.getenv("SIIGO_MOCK_ACCESS_KEY") or "sandbox_access_key"
    user_ok = hmac.compare_digest(username.encode("utf-8"), expected_user.encode("utf-8"))
    key_ok = hmac.compare_digest(access_key.encode("utf-8"), expected_key.encode("utf-8"))
    return user_ok and key_ok


def create_access_token(subject: str) -> str:
    """Create a signed JWT valid for 24 hours (86400s)."""
    now = datetime.now(tz=UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=TOKEN_TTL_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a Bearer JWT."""
    decoded: dict[str, Any] = jwt.decode(
        token,
        _get_jwt_secret(),
        algorithms=[JWT_ALGORITHM],
    )
    return decoded
