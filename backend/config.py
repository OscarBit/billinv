"""Application configuration loaded from environment variables."""

from __future__ import annotations

import secrets
from decimal import Decimal
from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_EPHEMERAL_DEV_JWT_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    """Runtime settings for billinv backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "sqlite:///./billinv.db"
    JWT_SECRET: str = Field(
        default=_EPHEMERAL_DEV_JWT_SECRET,
        validation_alias=AliasChoices("BILLINV_JWT_SECRET", "APP_JWT_SECRET", "JWT_SECRET"),
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    SIIGO_BASE_URL: str = "http://127.0.0.1:8001"
    SIIGO_USERNAME: str = "siigo_sandbox"
    SIIGO_ACCESS_KEY: str = "sandbox_access_key"
    SIIGO_PARTNER_ID: str = "billinvPOS"
    SIIGO_TIMEOUT_SECONDS: float = Field(default=120.0, ge=120.0)
    SIIGO_DEFAULT_WAREHOUSE_ID: int = 1270
    SIIGO_DEFAULT_DOCUMENT_TYPE_ID: int = 24446
    SIIGO_DEFAULT_PAYMENT_TYPE_ID: int = 5636
    SIIGO_DEFAULT_TAX_IVA_ID: int = 13156
    SIIGO_DEFAULT_SELLER_ID: int = 629

    APP_TOTP_ISSUER: str = "billinv"
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    COMPANY_NAME: str = "Empresa MZ"
    COMPANY_NIT: str = "900000000-1"
    COMPANY_ADDRESS: str = "Calle 00 # 00-00, Bogota, Colombia"
    COMPANY_EMAIL: str = "facturacion@ejemplo.com"
    COMPANY_PHONE: str = "+57 300 000 0000"
    IVA_RATE: Decimal = Decimal("0.19")
    UVT_VALUE_COP: Decimal = Decimal("49799.00")
    MAX_UVT_CONSUMIDOR_FINAL: Decimal = Decimal("5.00")
    CONSUMIDOR_FINAL_NIT: str = "222222222222"


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
