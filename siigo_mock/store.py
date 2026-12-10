"""In-memory state store and business logic for Siigo API v1 mock."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fastapi import HTTPException, status

from siigo_mock.models import (
    CreditNoteCreate,
    CustomerCreate,
    InvoiceCreate,
    ProductCreate,
    ProductUpdate,
)

CONSUMIDOR_FINAL_ID = "222222222222"
IVA_TAX_ID = 13156
DEFAULT_WAREHOUSE_ID = 1


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_json_decimal(value: Decimal) -> float:
    return float(value)


@dataclass
class IdempotencyRecord:
    """Cached response for an idempotent POST request."""

    request_hash: str
    status_code: int
    body: Any


@dataclass
class SiigoStore:
    """Thread/async-safe in-memory Siigo state store."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    warehouses: list[dict[str, Any]] = field(default_factory=list)
    account_groups: list[dict[str, Any]] = field(default_factory=list)
    taxes: list[dict[str, Any]] = field(default_factory=list)
    document_types: list[dict[str, Any]] = field(default_factory=list)
    payment_types: list[dict[str, Any]] = field(default_factory=list)
    products_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    product_id_by_code: dict[str, str] = field(default_factory=dict)
    customers_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    invoices_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    invoice_allocations: dict[str, list[tuple[str, int, Decimal]]] = field(default_factory=dict)
    reversed_invoice_ids: set[str] = field(default_factory=set)
    credit_notes_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    idempotency_cache: dict[tuple[str, str], IdempotencyRecord] = field(default_factory=dict)
    _invoice_seq: int = 1
    _credit_note_seq: int = 1

    def __post_init__(self) -> None:
        self._seed_defaults()

    def _seed_defaults(self) -> None:
        self.warehouses = [
            {
                "id": DEFAULT_WAREHOUSE_ID,
                "name": "Bodega Principal MZ",
                "active": True,
                "has_movements": True,
            },
            {
                "id": 2,
                "name": "Bodega Bóveda",
                "active": True,
                "has_movements": False,
            },
        ]
        self.account_groups = [
            {"id": 1, "name": "Esmeraldas y Piedras Preciosas", "active": True},
            {"id": 2, "name": "Inventarios Generales", "active": True},
        ]
        self.taxes = [
            {
                "id": IVA_TAX_ID,
                "name": "IVA 19%",
                "type": "IVA",
                "percentage": 19.0,
                "active": True,
            },
            {
                "id": 13157,
                "name": "IVA 5%",
                "type": "IVA",
                "percentage": 5.0,
                "active": True,
            },
            {
                "id": 13158,
                "name": "Exento 0%",
                "type": "IVA",
                "percentage": 0.0,
                "active": True,
            },
        ]
        self.document_types = [
            {
                "id": 24446,
                "code": "FV",
                "name": "Factura de Venta",
                "description": "Factura Electrónica de Venta",
                "type": "FV",
                "active": True,
                "electronic_type": "ElectronicInvoice",
            },
            {
                "id": 24447,
                "code": "NC",
                "name": "Nota Crédito",
                "description": "Nota Crédito Electrónica",
                "type": "NC",
                "active": True,
                "electronic_type": "CreditNote",
            },
        ]
        self.payment_types = [
            {
                "id": 5636,
                "name": "Efectivo",
                "type": "Cash",
                "document_type": "FV",
                "active": True,
                "due_date": False,
            },
            {
                "id": 5637,
                "name": "Transferencia Bancaria",
                "type": "BankTransfer",
                "document_type": "FV",
                "active": True,
                "due_date": False,
            },
            {
                "id": 5638,
                "name": "Tarjeta Crédito/Débito",
                "type": "Card",
                "document_type": "FV",
                "active": True,
                "due_date": False,
            },
            {
                "id": 5639,
                "name": "Devolución Efectivo",
                "type": "Cash",
                "document_type": "NC",
                "active": True,
                "due_date": False,
            },
        ]
        cf_id = "00000000-0000-4000-8000-222222222222"
        self.customers_by_id[cf_id] = {
            "id": cf_id,
            "type": "Customer",
            "person_type": "Person",
            "id_type": {"code": "13", "name": "Cédula de ciudadanía"},
            "identification": CONSUMIDOR_FINAL_ID,
            "branch_office": 0,
            "name": ["Consumidor", "Final"],
            "active": True,
            "contacts": [
                {
                    "first_name": "Consumidor",
                    "last_name": "Final",
                    "email": "consumidorfinal@mz.local",
                }
            ],
        }

    def get_tax_percentage(self, tax_id: int) -> Decimal | None:
        """Return tax percentage as Decimal for a known active tax ID."""
        for tax in self.taxes:
            if int(tax["id"]) == tax_id and tax.get("active", True):
                return Decimal(str(tax["percentage"]))
        return None

    def create_product(self, payload: ProductCreate) -> dict[str, Any]:
        """Create a new product, respecting stock_control and warehouse allocations."""
        if payload.code in self.product_id_by_code:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Product with code '{payload.code}' already exists",
            )

        warehouses_out: list[dict[str, Any]] = []
        if payload.warehouses:
            for wh in payload.warehouses:
                warehouses_out.append(
                    {
                        "id": wh.id,
                        "name": wh.name or f"Bodega {wh.id}",
                        "quantity": _to_json_decimal(wh.quantity),
                    }
                )
            total_qty = sum((wh.quantity for wh in payload.warehouses), Decimal("0"))
            if payload.available_quantity > Decimal("0"):
                total_qty = payload.available_quantity
        else:
            total_qty = payload.available_quantity
            if total_qty > Decimal("0") or payload.stock_control:
                warehouses_out.append(
                    {
                        "id": DEFAULT_WAREHOUSE_ID,
                        "name": "Bodega Principal MZ",
                        "quantity": _to_json_decimal(total_qty),
                    }
                )

        product_id = str(uuid.uuid4())
        prices_out = [
            {
                "currency_code": p.currency_code,
                "price_list": [
                    {"position": pl.position, "value": _to_json_decimal(pl.value)}
                    for pl in p.price_list
                ],
            }
            for p in payload.prices
        ]

        product: dict[str, Any] = {
            "id": product_id,
            "code": payload.code,
            "name": payload.name,
            "account_group": {
                "id": payload.account_group,
                "name": "Esmeraldas y Piedras Preciosas",
            },
            "type": payload.type,
            "stock_control": payload.stock_control,
            "active": payload.active,
            "tax_classification": payload.tax_classification,
            "taxes": [{"id": t.id} for t in payload.taxes],
            "prices": prices_out,
            "unit": payload.unit or {"code": "94", "name": "Unidad"},
            "available_quantity": _to_json_decimal(total_qty),
            "warehouses": warehouses_out,
        }
        self.products_by_id[product_id] = product
        self.product_id_by_code[payload.code] = product_id
        return product

    def update_product(self, product_id: str, payload: ProductUpdate) -> dict[str, Any]:
        """Update product metadata/prices/active without modifying stock."""
        product = self.products_by_id.get(product_id)
        if product is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product '{product_id}' not found",
            )

        if payload.name is not None:
            product["name"] = payload.name
        if payload.account_group is not None:
            product["account_group"] = {
                "id": payload.account_group,
                "name": "Esmeraldas y Piedras Preciosas",
            }
        if payload.type is not None:
            product["type"] = payload.type
        if payload.active is not None:
            product["active"] = payload.active
        if payload.tax_classification is not None:
            product["tax_classification"] = payload.tax_classification
        if payload.taxes is not None:
            product["taxes"] = [{"id": t.id} for t in payload.taxes]
        if payload.prices is not None:
            product["prices"] = [
                {
                    "currency_code": p.currency_code,
                    "price_list": [
                        {"position": pl.position, "value": _to_json_decimal(pl.value)}
                        for pl in p.price_list
                    ],
                }
                for p in payload.prices
            ]
        if payload.unit is not None:
            product["unit"] = payload.unit

        return product

    def create_customer(self, payload: CustomerCreate) -> dict[str, Any]:
        """Create a customer third-party record."""
        customer_id = str(uuid.uuid4())
        id_type_obj = (
            {"code": payload.id_type, "name": "Documento"}
            if isinstance(payload.id_type, str)
            else payload.id_type.model_dump()
        )
        customer: dict[str, Any] = {
            "id": customer_id,
            "type": payload.type,
            "person_type": payload.person_type,
            "id_type": id_type_obj,
            "identification": payload.identification,
            "branch_office": payload.branch_office,
            "name": payload.name,
            "active": payload.active,
            "contacts": [c.model_dump() for c in payload.contacts],
        }
        self.customers_by_id[customer_id] = customer
        return customer

    def _find_warehouse_entry(
        self, product: dict[str, Any], warehouse_id: int | None
    ) -> dict[str, Any] | None:
        warehouses: list[dict[str, Any]] = product.get("warehouses", [])
        if warehouse_id is not None:
            for wh in warehouses:
                if int(wh["id"]) == warehouse_id:
                    return wh
            return None
        if warehouses:
            return warehouses[0]
        return None

    def create_invoice(self, payload: InvoiceCreate) -> dict[str, Any]:
        """Validate stock & payment parity, then atomically deduct stock and emit invoice."""
        validated_items: list[tuple[dict[str, Any], int, Decimal]] = []
        subtotal = Decimal("0")
        total_discount = Decimal("0")
        total_tax = Decimal("0")
        items_out: list[dict[str, Any]] = []

        for item in payload.items:
            product_id = self.product_id_by_code.get(item.code)
            if product_id is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Product with code '{item.code}' does not exist",
                )
            product = self.products_by_id[product_id]
            if not product.get("active", False):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Product '{item.code}' is inactive",
                )

            target_wh_id = item.warehouse_id or DEFAULT_WAREHOUSE_ID
            if product.get("stock_control", False):
                wh_entry = self._find_warehouse_entry(product, item.warehouse_id)
                if item.warehouse_id is not None and wh_entry is None:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Warehouse {item.warehouse_id} not found for product '{item.code}'",
                    )
                available = (
                    Decimal(str(wh_entry["quantity"]))
                    if wh_entry is not None
                    else Decimal(str(product.get("available_quantity", 0)))
                )
                if wh_entry is not None:
                    target_wh_id = int(wh_entry["id"])
                if available < item.quantity:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            f"Insufficient stock for '{item.code}': "
                            f"requested {item.quantity}, available {available}"
                        ),
                    )
            else:
                wh_entry = self._find_warehouse_entry(product, item.warehouse_id)
                if wh_entry is not None:
                    target_wh_id = int(wh_entry["id"])

            validated_items.append((product, target_wh_id, item.quantity))

            line_gross = item.quantity * item.price
            line_discount = item.discount
            line_net = line_gross - line_discount
            if line_net < Decimal("0"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Discount exceeds line gross for product '{item.code}'",
                )

            line_tax = Decimal("0")
            item_taxes_out: list[dict[str, Any]] = []
            for tax_ref in item.taxes:
                pct = self.get_tax_percentage(tax_ref.id)
                if pct is None:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unknown or inactive tax id {tax_ref.id}",
                    )
                tax_value = _quantize_money(line_net * pct / Decimal("100"))
                line_tax += tax_value
                item_taxes_out.append(
                    {
                        "id": tax_ref.id,
                        "name": f"IVA {pct}%",
                        "type": "IVA",
                        "percentage": float(pct),
                        "value": float(tax_value),
                    }
                )

            subtotal += line_gross
            total_discount += line_discount
            total_tax += line_tax

            items_out.append(
                {
                    "code": item.code,
                    "description": item.description or product["name"],
                    "quantity": float(item.quantity),
                    "price": float(item.price),
                    "discount": float(item.discount),
                    "taxes": item_taxes_out,
                    "total": float(_quantize_money(line_net + line_tax)),
                }
            )

        expected_total = _quantize_money(subtotal - total_discount + total_tax)
        payments_total = _quantize_money(sum((p.value for p in payload.payments), Decimal("0")))
        if payments_total != expected_total:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Payment total {payments_total} does not match invoice total {expected_total}"
                ),
            )

        # Atomic stock deduction after all validations pass
        allocations: list[tuple[str, int, Decimal]] = []
        for product, wh_id, qty in validated_items:
            if product.get("stock_control", False):
                wh_entry = self._find_warehouse_entry(product, wh_id)
                if wh_entry is not None:
                    new_wh_qty = Decimal(str(wh_entry["quantity"])) - qty
                    wh_entry["quantity"] = float(new_wh_qty)
                new_avail = Decimal(str(product["available_quantity"])) - qty
                product["available_quantity"] = float(new_avail)
            allocations.append((str(product["code"]), wh_id, qty))

        invoice_id = str(uuid.uuid4())
        seq = self._invoice_seq
        self._invoice_seq += 1
        invoice_name = f"FV-1-{seq}"

        stamp_send = bool(payload.stamp and payload.stamp.send)
        mail_send = bool(payload.mail and payload.mail.send)
        cufe = hashlib.sha256(f"{invoice_id}:{invoice_name}".encode()).hexdigest()

        invoice: dict[str, Any] = {
            "id": invoice_id,
            "document": {"id": payload.document.id},
            "number": seq,
            "name": invoice_name,
            "date": payload.date,
            "customer": payload.customer.model_dump(),
            "seller": payload.seller,
            "cost_center": payload.cost_center,
            "currency": payload.currency or {"code": "COP", "exchange_rate": 1},
            "items": items_out,
            "payments": [
                {
                    "id": p.id,
                    "value": float(_quantize_money(p.value)),
                    "due_date": p.due_date,
                }
                for p in payload.payments
            ],
            "subtotal": float(_quantize_money(subtotal)),
            "discount": float(_quantize_money(total_discount)),
            "taxes": float(_quantize_money(total_tax)),
            "total": float(expected_total),
            "observations": payload.observations,
            "stamp": ({"status": "Accepted", "cufe": cufe} if stamp_send else {"status": "Draft"}),
            "mail": {"status": "Sent" if mail_send else "NotSent"},
            "metadata": payload.metadata or {"created_by": "siigo-mock"},
        }
        self.invoices_by_id[invoice_id] = invoice
        self.invoice_allocations[invoice_id] = allocations
        return invoice

    def create_credit_note(self, payload: CreditNoteCreate) -> dict[str, Any]:
        """Validate existing non-reversed invoice and re-enter stock into warehouse."""
        invoice = self.invoices_by_id.get(payload.invoice)
        if invoice is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Invoice '{payload.invoice}' not found",
            )
        if payload.invoice in self.reversed_invoice_ids:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invoice '{payload.invoice}' has already been reversed by a credit note",
            )

        orig_allocs = self.invoice_allocations.get(payload.invoice, [])
        orig_wh_by_code = {code: wh_id for code, wh_id, _qty in orig_allocs}

        validated_returns: list[tuple[dict[str, Any], int, Decimal]] = []
        total_amount = Decimal("0")
        items_out: list[dict[str, Any]] = []

        for item in payload.items:
            product_id = self.product_id_by_code.get(item.code)
            if product_id is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Product with code '{item.code}' does not exist",
                )
            product = self.products_by_id[product_id]
            target_wh_id = item.warehouse_id or orig_wh_by_code.get(item.code, DEFAULT_WAREHOUSE_ID)
            validated_returns.append((product, target_wh_id, item.quantity))

            line_net = item.quantity * item.price - item.discount
            line_tax = Decimal("0")
            for tax_ref in item.taxes:
                pct = self.get_tax_percentage(tax_ref.id)
                if pct is None:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unknown or inactive tax id {tax_ref.id}",
                    )
                line_tax += _quantize_money(line_net * pct / Decimal("100"))
            line_total = _quantize_money(line_net + line_tax)
            total_amount += line_total
            items_out.append(
                {
                    "code": item.code,
                    "description": item.description or product["name"],
                    "quantity": float(item.quantity),
                    "price": float(item.price),
                    "discount": float(item.discount),
                    "total": float(line_total),
                }
            )

        # Re-enter stock into warehouse atomically
        for product, wh_id, qty in validated_returns:
            if product.get("stock_control", False):
                wh_entry = self._find_warehouse_entry(product, wh_id)
                if wh_entry is not None:
                    wh_entry["quantity"] = float(Decimal(str(wh_entry["quantity"])) + qty)
                else:
                    product.setdefault("warehouses", []).append(
                        {
                            "id": wh_id,
                            "name": f"Bodega {wh_id}",
                            "quantity": float(qty),
                        }
                    )
                product["available_quantity"] = float(
                    Decimal(str(product["available_quantity"])) + qty
                )

        cn_id = str(uuid.uuid4())
        seq = self._credit_note_seq
        self._credit_note_seq += 1
        cn_name = f"NC-1-{seq}"
        cude = hashlib.sha256(f"{cn_id}:{cn_name}".encode()).hexdigest()

        credit_note: dict[str, Any] = {
            "id": cn_id,
            "document": {"id": payload.document.id if payload.document else 24447},
            "number": seq,
            "name": cn_name,
            "date": payload.date,
            "invoice": payload.invoice,
            "reason": payload.reason,
            "items": items_out,
            "total": float(_quantize_money(total_amount)),
            "observations": payload.observations,
            "stamp": {"status": "Accepted", "cude": cude},
        }
        self.credit_notes_by_id[cn_id] = credit_note
        self.reversed_invoice_ids.add(payload.invoice)
        return credit_note
