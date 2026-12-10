"""Admin and fiscal configuration endpoints with field-level RBAC."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.models import CompanyConfig, User
from backend.security import (
    get_current_user,
    hash_password,
    require_roles,
    serialize_entity,
)

router = APIRouter(prefix="/admin", tags=["admin"])

RoleLiteral = Literal["Administrador", "Contable", "Vendedor"]


class UserCreateRequest(BaseModel):
    """Payload for POST /admin/users."""

    username: str = Field(min_length=2, max_length=64)
    full_name: str = Field(min_length=1, max_length=150)
    document_id: str = Field(min_length=1, max_length=40)
    email: str = Field(min_length=3, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: RoleLiteral
    recepcion_habilitada: bool = False
    is_active: bool = True


class UserUpdateRequest(BaseModel):
    """Payload for PATCH /admin/users/{user_id}."""

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    document_id: str | None = Field(default=None, min_length=1, max_length=40)
    email: str | None = Field(default=None, min_length=3, max_length=150)
    role: RoleLiteral | None = None
    recepcion_habilitada: bool | None = None
    is_active: bool | None = None


class CompanyConfigUpdateRequest(BaseModel):
    """Editable MZ fiscal, DIAN/UVT, and Siigo parameters."""

    company_name: str | None = Field(default=None, min_length=1, max_length=150)
    nit: str | None = Field(default=None, min_length=1, max_length=40)
    address: str | None = Field(default=None, min_length=1, max_length=250)
    email: str | None = Field(default=None, min_length=3, max_length=150)
    phone: str | None = Field(default=None, min_length=1, max_length=40)
    uvt_value_cop: Decimal | None = Field(default=None, ge=Decimal("1"))
    max_uvt_consumidor_final: Decimal | None = Field(default=None, ge=Decimal("0"))
    consumidor_final_nit: str | None = Field(default=None, min_length=1, max_length=40)
    iva_rate: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1"))
    siigo_username: str | None = Field(default=None, min_length=1, max_length=150)
    siigo_partner_id: str | None = Field(default=None, min_length=1, max_length=80)
    siigo_access_key: str | None = Field(default=None, min_length=1, max_length=256)


def get_or_create_company_config(db: Session) -> CompanyConfig:
    """Return singleton CompanyConfig (id=1), initializing from Settings if absent."""
    config = db.get(CompanyConfig, 1)
    if config is None:
        settings = get_settings()
        config = CompanyConfig(
            id=1,
            company_name=settings.COMPANY_NAME,
            nit=settings.COMPANY_NIT,
            address=settings.COMPANY_ADDRESS,
            email=settings.COMPANY_EMAIL,
            phone=settings.COMPANY_PHONE,
            uvt_value_cop=settings.UVT_VALUE_COP,
            max_uvt_consumidor_final=settings.MAX_UVT_CONSUMIDOR_FINAL,
            consumidor_final_nit=settings.CONSUMIDOR_FINAL_NIT,
            iva_rate=settings.IVA_RATE,
            siigo_username=settings.SIIGO_USERNAME,
            siigo_partner_id=settings.SIIGO_PARTNER_ID,
            siigo_access_key=settings.SIIGO_ACCESS_KEY,
        )
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


@router.get("/users")
def list_users(
    current_user: Annotated[User, Depends(require_roles("Administrador", "Contable"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    """List users serialized according to the caller's RBAC contract."""
    users = db.scalars(select(User).order_by(User.id)).all()
    return [serialize_entity("User", u, current_user.role) for u in users]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: Annotated[User, Depends(require_roles("Administrador"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Create a new internal MZ user (Administrador only)."""
    existing = db.scalar(select(User).where(User.username == payload.username))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists",
        )
    user = User(
        username=payload.username,
        full_name=payload.full_name,
        document_id=payload.document_id,
        email=payload.email,
        role=payload.role,
        recepcion_habilitada=payload.recepcion_habilitada,
        is_active=payload.is_active,
        totp_enabled=False,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return serialize_entity("User", user, current_user.role)


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    current_user: Annotated[User, Depends(require_roles("Administrador"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Update user role, recepcion_habilitada, or active status (Administrador only)."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return serialize_entity("User", user, current_user.role)


@router.get("/config")
def get_config(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Return CompanyConfig filtered by caller's RBAC (never exposes siigo_access_key)."""
    config = get_or_create_company_config(db)
    return serialize_entity("CompanyConfig", config, current_user.role)


@router.put("/config")
@router.patch("/config")
def update_config(
    payload: CompanyConfigUpdateRequest,
    current_user: Annotated[User, Depends(require_roles("Administrador", "Contable"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Update CompanyConfig (Contable may only edit uvt_value_cop and max_uvt_consumidor_final)."""
    updates = payload.model_dump(exclude_unset=True)
    if current_user.role == "Contable":
        contable_allowed = {"uvt_value_cop", "max_uvt_consumidor_final"}
        forbidden = set(updates.keys()) - contable_allowed
        if forbidden:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Contable cannot modify fields: {sorted(forbidden)}",
            )

    config = get_or_create_company_config(db)
    for field, value in updates.items():
        setattr(config, field, value)
    db.commit()
    db.refresh(config)
    return serialize_entity("CompanyConfig", config, current_user.role)
