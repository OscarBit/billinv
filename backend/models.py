"""SQLAlchemy 2.0 ORM models aligned 100% with contracts/domain_contract.yaml."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    """Internal MZ user with mandatory TOTP 2FA support and RBAC role."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    document_id: Mapped[str] = mapped_column(String(40), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    recepcion_habilitada: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # never_expose fields
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    totp_recovery_codes: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_token_hash: Mapped[str | None] = mapped_column(String(256), nullable=True)


class CompanyConfig(Base):
    """Editable MZ fiscal, DIAN/UVT, and Siigo integration parameters."""

    __tablename__ = "company_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    company_name: Mapped[str] = mapped_column(String(150), nullable=False)
    nit: Mapped[str] = mapped_column(String(40), nullable=False)
    address: Mapped[str] = mapped_column(String(250), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    uvt_value_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    max_uvt_consumidor_final: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    consumidor_final_nit: Mapped[str] = mapped_column(
        String(40), nullable=False, default="222222222222"
    )
    iva_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 4), nullable=False, default=Decimal("0.19")
    )
    siigo_username: Mapped[str] = mapped_column(String(150), nullable=False)
    siigo_partner_id: Mapped[str] = mapped_column(String(80), nullable=False)

    # never_expose field
    siigo_access_key: Mapped[str] = mapped_column(String(256), nullable=False)


class GemBox(Base):
    """Emerald box/lot tracked by carats, stone count, and Micro QR linked to Siigo SKU."""

    __tablename__ = "gem_boxes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    box_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    siigo_product_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    initial_carats: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    initial_stones: Mapped[int] = mapped_column(Integer, nullable=False)
    sold_carats: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00")
    )
    sold_stones: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stock_carats: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock_stones: Mapped[int] = mapped_column(Integer, nullable=False)
    shape: Mapped[str] = mapped_column(String(80), nullable=False, default="Esmeralda")
    treatment: Mapped[str] = mapped_column(String(80), nullable=False, default="Natural")
    dimensions: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    price_per_carat_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="AVAILABLE")
    qr_payload: Mapped[str] = mapped_column(String(255), nullable=False)


class Customer(Base):
    """DIAN buyer/third-party synced with Siigo /v1/customers."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    identification: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    id_type: Mapped[str] = mapped_column(String(16), nullable=False, default="13")
    branch_office: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    siigo_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Invoice(Base):
    """Electronic sales invoice stamped via Siigo POST /v1/invoices (append-only)."""

    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    siigo_invoice_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    subtotal_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount_cop: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    iva_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="EMITTED")
    dian_cufe: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    items: Mapped[list[InvoiceItem]] = relationship(
        "InvoiceItem", back_populates="invoice", cascade="all, delete-orphan"
    )


class InvoiceItem(Base):
    """Line item deducting carats and stones from a specific GemBox."""

    __tablename__ = "invoice_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), nullable=False)
    box_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("gem_boxes.box_code"), nullable=False
    )
    sold_carats: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    sold_stones: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_per_carat_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount_cop: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    line_total_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    invoice: Mapped[Invoice] = relationship("Invoice", back_populates="items")


class InventoryReceipt(Base):
    """New existence intake record created only by Admin or Vendedor with recepcion_habilitada."""

    __tablename__ = "inventory_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    box_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("gem_boxes.box_code"), nullable=False
    )
    added_carats: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    added_stones: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class CreditNote(Base):
    """DIAN credit note via Siigo POST /v1/credit-notes to revert an emitted invoice."""

    __tablename__ = "credit_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), unique=True, nullable=False)
    siigo_credit_note_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False, default="1")
    total_cop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
