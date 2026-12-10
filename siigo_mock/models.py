"""Pydantic schemas for Siigo API v1 mock requests and responses."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class AuthRequest(BaseModel):
    """Credentials payload for POST /auth."""

    username: str = Field(min_length=1)
    access_key: str = Field(min_length=1)


class AuthResponse(BaseModel):
    """JWT token response for POST /auth."""

    access_token: str
    expires_in: int = 86400
    token_type: str = "Bearer"  # noqa: S105


class TaxRef(BaseModel):
    """Reference to a tax entry by Siigo ID."""

    id: int


class PriceListEntry(BaseModel):
    """Single price tier inside a currency price list."""

    position: int = 1
    value: Decimal = Field(ge=Decimal("0"))


class PriceEntry(BaseModel):
    """Currency-scoped price list."""

    currency_code: str = "COP"
    price_list: list[PriceListEntry] = Field(default_factory=list)


class WarehouseStock(BaseModel):
    """Warehouse stock allocation for a product."""

    id: int
    name: str | None = None
    quantity: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class ProductCreate(BaseModel):
    """Payload for POST /v1/products."""

    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    account_group: int = 1
    type: str = "Product"
    stock_control: bool = False
    active: bool = True
    tax_classification: str = "Taxed"
    taxes: list[TaxRef] = Field(default_factory=list)
    prices: list[PriceEntry] = Field(default_factory=list)
    unit: dict[str, Any] | str | None = None
    available_quantity: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    warehouses: list[WarehouseStock] = Field(default_factory=list)


class ProductUpdate(BaseModel):
    """Payload for PUT /v1/products/{id} (never mutates stock)."""

    name: str | None = Field(default=None, min_length=1)
    account_group: int | None = None
    type: str | None = None
    active: bool | None = None
    tax_classification: str | None = None
    taxes: list[TaxRef] | None = None
    prices: list[PriceEntry] | None = None
    unit: dict[str, Any] | str | None = None
    available_quantity: Decimal | None = None
    warehouses: list[WarehouseStock] | None = None


class CustomerIdType(BaseModel):
    """Identification type descriptor for a customer."""

    code: str = "13"
    name: str = "Cédula de ciudadanía"


class CustomerContact(BaseModel):
    """Contact person for a customer."""

    first_name: str
    last_name: str = ""
    email: str | None = None


class CustomerCreate(BaseModel):
    """Payload for POST /v1/customers."""

    type: str = "Customer"
    person_type: str = "Person"
    id_type: str | CustomerIdType = "13"
    identification: str = Field(min_length=1)
    branch_office: int = 0
    name: list[str] = Field(min_length=1)
    active: bool = True
    contacts: list[CustomerContact] = Field(default_factory=list)


class DocumentRef(BaseModel):
    """Document type reference."""

    id: int


class CustomerRef(BaseModel):
    """Customer reference on an invoice."""

    identification: str = Field(min_length=1)
    branch_office: int = 0


class InvoiceItemIn(BaseModel):
    """Line item on POST /v1/invoices."""

    code: str = Field(min_length=1)
    description: str | None = None
    quantity: Decimal = Field(gt=Decimal("0"))
    price: Decimal = Field(ge=Decimal("0"))
    discount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    taxes: list[TaxRef] = Field(default_factory=list)
    warehouse_id: int | None = None


class PaymentIn(BaseModel):
    """Payment entry on an invoice or credit note."""

    id: int
    value: Decimal = Field(ge=Decimal("0"))
    due_date: str | None = None


class ToggleFlag(BaseModel):
    """Optional stamp/mail toggle block."""

    send: bool = False


class InvoiceCreate(BaseModel):
    """Payload for POST /v1/invoices."""

    document: DocumentRef
    date: str = Field(min_length=1)
    customer: CustomerRef
    items: list[InvoiceItemIn] = Field(min_length=1)
    payments: list[PaymentIn] = Field(min_length=1)
    seller: int | None = None
    cost_center: int | None = None
    currency: dict[str, Any] | None = None
    observations: str | None = None
    stamp: ToggleFlag | None = None
    mail: ToggleFlag | None = None
    metadata: dict[str, Any] | None = None


class CreditNoteItemIn(BaseModel):
    """Line item on POST /v1/credit-notes."""

    code: str = Field(min_length=1)
    description: str | None = None
    quantity: Decimal = Field(gt=Decimal("0"))
    price: Decimal = Field(ge=Decimal("0"))
    discount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    taxes: list[TaxRef] = Field(default_factory=list)
    warehouse_id: int | None = None


class CreditNoteCreate(BaseModel):
    """Payload for POST /v1/credit-notes."""

    document: DocumentRef | None = None
    date: str = Field(min_length=1)
    invoice: str = Field(min_length=1)
    reason: int | str = 1
    items: list[CreditNoteItemIn] = Field(min_length=1)
    payments: list[PaymentIn] = Field(default_factory=list)
    observations: str | None = None
    stamp: ToggleFlag | None = None
