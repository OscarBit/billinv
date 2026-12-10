"""Customer, electronic invoice, PDF download, and credit note endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.models import CreditNote, Customer, GemBox, Invoice, InvoiceItem, User
from backend.routers.admin import get_or_create_company_config
from backend.security import get_current_user, require_roles, serialize_entity
from backend.siigo_client import SiigoClient, get_siigo_client

router = APIRouter(tags=["billing"])


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _resolve_idempotency_key(raw_key: str | None) -> str:
    if raw_key is None or not raw_key.strip():
        return str(uuid.uuid4())
    try:
        parsed = uuid.UUID(raw_key.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key must be a valid UUID v4",
        ) from exc
    if parsed.version != 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key must be a valid UUID v4",
        )
    return str(parsed)


class CustomerCreateRequest(BaseModel):
    """Payload for POST /customers."""

    identification: str = Field(min_length=1, max_length=40)
    id_type: str = Field(default="13", min_length=1, max_length=16)
    branch_office: int = Field(default=0, ge=0)
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=150)


class InvoiceItemRequest(BaseModel):
    """Line item for POST /invoices."""

    box_code: str = Field(min_length=1, max_length=64)
    sold_carats: Decimal = Field(gt=Decimal("0"))
    sold_stones: int = Field(ge=1)
    unit_price_per_carat_cop: Decimal | None = Field(default=None, ge=Decimal("0"))
    discount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))


class InvoiceCreateRequest(BaseModel):
    """Payload for POST /invoices."""

    customer_id: int | None = None
    customer_identification: str | None = None
    items: list[InvoiceItemRequest] = Field(min_length=1)
    payment_type_id: int | None = None
    observations: str | None = None


class CreditNoteCreateRequest(BaseModel):
    """Payload for POST /credit-notes."""

    invoice_id: int
    reason_code: str = Field(default="1", min_length=1, max_length=32)
    observations: str | None = None


def _serialize_invoice_with_items(invoice: Invoice, role: str) -> dict[str, Any]:
    data = serialize_entity("Invoice", invoice, role)
    data["items"] = [serialize_entity("InvoiceItem", item, role) for item in invoice.items]
    return data


def _resolve_or_create_consumidor_final(db: Session, identification: str) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.identification == identification))
    if customer is not None:
        return customer
    customer = Customer(
        identification=identification,
        id_type="13",
        branch_office=0,
        name="Consumidor Final",
        email="consumidorfinal@mz.local",
    )
    db.add(customer)
    db.flush()
    return customer


@router.get("/customers")
def list_customers(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    identification: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    """Search or list DIAN customers."""
    stmt = select(Customer).order_by(Customer.id)
    if identification is not None:
        stmt = stmt.where(Customer.identification == identification)
    elif q is not None and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where((Customer.identification.ilike(pattern)) | (Customer.name.ilike(pattern)))
    customers = db.scalars(stmt).all()
    return [serialize_entity("Customer", c, current_user.role) for c in customers]


@router.post("/customers", status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    siigo_client: Annotated[SiigoClient, Depends(get_siigo_client)],
) -> dict[str, Any]:
    """Create a DIAN customer and sync with Siigo /v1/customers."""
    existing = db.scalar(select(Customer).where(Customer.identification == payload.identification))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Customer '{payload.identification}' already exists",
        )
    siigo_cust = await siigo_client.ensure_customer(
        identification=payload.identification,
        id_type=payload.id_type,
        branch_office=payload.branch_office,
        name=payload.name,
        email=payload.email,
    )
    customer = Customer(
        identification=payload.identification,
        id_type=payload.id_type,
        branch_office=payload.branch_office,
        name=payload.name,
        email=payload.email,
        siigo_customer_id=str(siigo_cust["id"]),
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return serialize_entity("Customer", customer, current_user.role)


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
async def create_invoice(
    payload: InvoiceCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    siigo_client: Annotated[SiigoClient, Depends(get_siigo_client)],
    idempotency_key_header: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, Any]:
    """Emit an atomic electronic invoice with RN-02..RN-07 enforcement and Siigo sync."""
    idempotency_key = _resolve_idempotency_key(idempotency_key_header)
    config = get_or_create_company_config(db)
    settings = get_settings()

    # Resolve customer first
    customer: Customer | None = None
    if payload.customer_id is not None:
        customer = db.get(Customer, payload.customer_id)
    elif payload.customer_identification is not None:
        if payload.customer_identification == config.consumidor_final_nit:
            customer = _resolve_or_create_consumidor_final(db, config.consumidor_final_nit)
        else:
            customer = db.scalar(
                select(Customer).where(Customer.identification == payload.customer_identification)
            )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found",
        )

    # Check idempotency key BEFORE locking or mutating stock (RN-07)
    existing_invoice = db.scalar(select(Invoice).where(Invoice.idempotency_key == idempotency_key))
    if existing_invoice is not None:
        req_sig = sorted(
            (
                i.box_code,
                Decimal(i.sold_carats),
                int(i.sold_stones),
                Decimal(i.discount).quantize(Decimal("0.01")),
            )
            for i in payload.items
        )
        existing_sig = sorted(
            (
                i.box_code,
                Decimal(i.sold_carats),
                int(i.sold_stones),
                Decimal(i.discount_cop).quantize(Decimal("0.01")),
            )
            for i in existing_invoice.items
        )
        if existing_invoice.customer_id != customer.id or req_sig != existing_sig:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key already used with a different invoice payload",
            )
        return _serialize_invoice_with_items(existing_invoice, current_user.role)

    # Deterministic lock ordering by box_code to prevent deadlocks (RN-WEB-03)
    unique_codes = sorted({item.box_code for item in payload.items})
    locked_boxes = db.scalars(
        select(GemBox)
        .where(GemBox.box_code.in_(unique_codes))
        .order_by(GemBox.box_code)
        .with_for_update()
    ).all()
    boxes_by_code = {b.box_code: b for b in locked_boxes}
    for code in unique_codes:
        if code not in boxes_by_code:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"GemBox '{code}' not found",
            )

    # Validate RN-02 and RN-03 across all items before any mutation
    pending_carats: dict[str, Decimal] = {c: Decimal("0.00") for c in unique_codes}
    pending_stones: dict[str, int] = {c: 0 for c in unique_codes}
    for item in payload.items:
        pending_carats[item.box_code] += item.sold_carats
        pending_stones[item.box_code] += item.sold_stones

    for code in unique_codes:
        box = boxes_by_code[code]
        req_carats = pending_carats[code]
        req_stones = pending_stones[code]
        avail_carats = Decimal(box.stock_carats)
        avail_stones = int(box.stock_stones)

        if req_carats <= Decimal("0") or req_carats > avail_carats:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"RN-02: Insufficient carats in '{code}' "
                    f"(requested {req_carats}, available {avail_carats})"
                ),
            )
        if req_stones < 1 or req_stones > avail_stones:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"RN-02: Insufficient stones in '{code}' "
                    f"(requested {req_stones}, available {avail_stones})"
                ),
            )

        rem_stones = avail_stones - req_stones
        rem_carats = avail_carats - req_carats
        if rem_stones == 0 and rem_carats != Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"RN-03: Final stone sale in '{code}' must consume 100% "
                    f"of remaining carats ({avail_carats})"
                ),
            )
        if rem_stones > 0 and rem_carats <= Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"RN-03: Remaining {rem_stones} stones in '{code}' must retain positive carats"
                ),
            )

    # Calculate totals in Decimal (RN-04)
    iva_rate = Decimal(config.iva_rate)
    subtotal_cop = Decimal("0.00")
    total_discount_cop = Decimal("0.00")
    siigo_items: list[dict[str, Any]] = []
    line_records: list[tuple[InvoiceItemRequest, Decimal, Decimal]] = []

    for item in payload.items:
        box = boxes_by_code[item.box_code]
        unit_price = (
            item.unit_price_per_carat_cop
            if item.unit_price_per_carat_cop is not None
            else Decimal(box.price_per_carat_cop)
        )
        line_gross = _quantize_money(item.sold_carats * unit_price)
        line_net = line_gross - item.discount
        if line_net < Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Discount exceeds line gross for '{item.box_code}'",
            )
        line_iva = _quantize_money(line_net * iva_rate)
        line_total = _quantize_money(line_net + line_iva)

        subtotal_cop += line_gross
        total_discount_cop += item.discount
        line_records.append((item, unit_price, line_total))

        siigo_items.append(
            {
                "code": box.box_code,
                "description": f"{box.shape} {box.box_code} ({item.sold_stones} stones)",
                "quantity": float(item.sold_carats),
                "price": float(unit_price),
                "discount": float(item.discount),
                "taxes": [{"id": settings.SIIGO_DEFAULT_TAX_IVA_ID}],
                "warehouse_id": settings.SIIGO_DEFAULT_WAREHOUSE_ID,
            }
        )

    net_base = subtotal_cop - total_discount_cop
    iva_cop = _quantize_money(net_base * iva_rate)
    total_cop = _quantize_money(net_base + iva_cop)

    # Validate RN-05 UVT threshold for Consumidor Final
    uvt_threshold = Decimal(config.max_uvt_consumidor_final) * Decimal(config.uvt_value_cop)
    if customer.identification == config.consumidor_final_nit and total_cop >= uvt_threshold:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"RN-05: Consumidor Final ({config.consumidor_final_nit}) is not allowed "
                f"for invoices >= {uvt_threshold} COP"
            ),
        )

    # Ensure customer and products exist in Siigo before emitting invoice
    if customer.siigo_customer_id is None:
        siigo_cust = await siigo_client.ensure_customer(
            identification=customer.identification,
            id_type=customer.id_type,
            branch_office=customer.branch_office,
            name=customer.name,
            email=customer.email,
        )
        customer.siigo_customer_id = str(siigo_cust["id"])

    for code in unique_codes:
        box = boxes_by_code[code]
        if box.siigo_product_id is None:
            siigo_prod = await siigo_client.ensure_product(
                code=box.box_code,
                name=f"{box.shape} {box.box_code}",
                price_per_carat=Decimal(box.price_per_carat_cop),
                available_quantity=Decimal(box.stock_carats),
            )
            box.siigo_product_id = str(siigo_prod["id"])

    payment_id = payload.payment_type_id or settings.SIIGO_DEFAULT_PAYMENT_TYPE_ID
    siigo_payload: dict[str, Any] = {
        "document": {"id": settings.SIIGO_DEFAULT_DOCUMENT_TYPE_ID},
        "date": datetime.now(UTC).strftime("%Y-%m-%d"),
        "customer": {
            "identification": customer.identification,
            "branch_office": customer.branch_office,
        },
        "seller": settings.SIIGO_DEFAULT_SELLER_ID,
        "items": siigo_items,
        "payments": [{"id": payment_id, "value": float(total_cop)}],
        "observations": payload.observations,
        "stamp": {"send": True},
        "mail": {"send": False},
    }
    siigo_invoice = await siigo_client.create_invoice(
        payload=siigo_payload,
        idempotency_key=idempotency_key,
    )

    # Atomically deduct local stock and persist Invoice + InvoiceItems
    for code in unique_codes:
        box = boxes_by_code[code]
        box.stock_carats = Decimal(box.stock_carats) - pending_carats[code]
        box.stock_stones = int(box.stock_stones) - pending_stones[code]
        box.sold_carats = Decimal(box.sold_carats) + pending_carats[code]
        box.sold_stones = int(box.sold_stones) + pending_stones[code]
        box.status = "SOLD_OUT" if box.stock_stones == 0 else "AVAILABLE"

    cufe = str(siigo_invoice.get("stamp", {}).get("cufe", ""))
    invoice = Invoice(
        siigo_invoice_id=str(siigo_invoice["id"]),
        idempotency_key=idempotency_key,
        customer_id=customer.id,
        seller_id=current_user.id,
        subtotal_cop=subtotal_cop,
        discount_cop=total_discount_cop,
        iva_cop=iva_cop,
        total_cop=total_cop,
        status="EMITTED",
        dian_cufe=cufe,
    )
    db.add(invoice)
    db.flush()

    for item, unit_price, line_total in line_records:
        db.add(
            InvoiceItem(
                invoice_id=invoice.id,
                box_code=item.box_code,
                sold_carats=item.sold_carats,
                sold_stones=item.sold_stones,
                unit_price_per_carat_cop=unit_price,
                discount_cop=item.discount,
                line_total_cop=line_total,
            )
        )

    db.commit()
    db.refresh(invoice)
    return _serialize_invoice_with_items(invoice, current_user.role)


def _get_authorized_invoice(db: Session, invoice_id: int, current_user: User) -> Invoice:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice {invoice_id} not found",
        )
    if current_user.role == "Vendedor" and invoice.seller_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="RN-WEB-02: Vendedor can only access their own invoices",
        )
    return invoice


@router.get("/invoices")
def list_invoices(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    """List invoices (Vendedor sees only own invoices; Admin/Contable see all)."""
    stmt = select(Invoice).order_by(Invoice.id.desc())
    if current_user.role == "Vendedor":
        stmt = stmt.where(Invoice.seller_id == current_user.id)
    invoices = db.scalars(stmt).all()
    return [_serialize_invoice_with_items(inv, current_user.role) for inv in invoices]


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Get invoice details with object-level ownership check."""
    invoice = _get_authorized_invoice(db, invoice_id, current_user)
    return _serialize_invoice_with_items(invoice, current_user.role)


@router.get("/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    siigo_client: Annotated[SiigoClient, Depends(get_siigo_client)],
) -> Response:
    """Download official Siigo PDF for an emitted invoice."""
    invoice = _get_authorized_invoice(db, invoice_id, current_user)
    pdf_bytes = await siigo_client.get_invoice_pdf(invoice.siigo_invoice_id)
    return Response(content=pdf_bytes, media_type="application/pdf")


@router.post("/credit-notes", status_code=status.HTTP_201_CREATED)
async def create_credit_note(
    payload: CreditNoteCreateRequest,
    current_user: Annotated[User, Depends(require_roles("Administrador", "Contable"))],
    db: Annotated[Session, Depends(get_db)],
    siigo_client: Annotated[SiigoClient, Depends(get_siigo_client)],
    idempotency_key_header: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, Any]:
    """RN-06: Emit Credit Note via Siigo POST /v1/credit-notes and re-enter stock."""
    idempotency_key = _resolve_idempotency_key(idempotency_key_header)
    settings = get_settings()

    existing_cn = db.scalar(select(CreditNote).where(CreditNote.idempotency_key == idempotency_key))
    if existing_cn is not None:
        if existing_cn.invoice_id != payload.invoice_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key already used for a different invoice",
            )
        return serialize_entity("CreditNote", existing_cn, current_user.role)

    invoice = db.scalar(select(Invoice).where(Invoice.id == payload.invoice_id).with_for_update())
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice {payload.invoice_id} not found",
        )
    if invoice.status == "REVERSED" or (
        db.scalar(select(CreditNote).where(CreditNote.invoice_id == invoice.id)) is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"RN-06: Invoice {invoice.id} has already been reversed by a credit note",
        )

    unique_codes = sorted({item.box_code for item in invoice.items})
    locked_boxes = db.scalars(
        select(GemBox)
        .where(GemBox.box_code.in_(unique_codes))
        .order_by(GemBox.box_code)
        .with_for_update()
    ).all()
    boxes_by_code = {b.box_code: b for b in locked_boxes}

    siigo_items = [
        {
            "code": item.box_code,
            "description": f"Devolución {item.box_code}",
            "quantity": float(item.sold_carats),
            "price": float(item.unit_price_per_carat_cop),
            "discount": float(item.discount_cop),
            "taxes": [{"id": settings.SIIGO_DEFAULT_TAX_IVA_ID}],
            "warehouse_id": settings.SIIGO_DEFAULT_WAREHOUSE_ID,
        }
        for item in invoice.items
    ]
    siigo_payload: dict[str, Any] = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d"),
        "invoice": invoice.siigo_invoice_id,
        "reason": payload.reason_code,
        "items": siigo_items,
        "observations": payload.observations,
        "stamp": {"send": True},
    }
    siigo_cn = await siigo_client.create_credit_note(
        payload=siigo_payload,
        idempotency_key=idempotency_key,
    )

    # Re-enter stock into GemBox
    for item in invoice.items:
        box = boxes_by_code[item.box_code]
        box.stock_carats = Decimal(box.stock_carats) + Decimal(item.sold_carats)
        box.stock_stones = int(box.stock_stones) + int(item.sold_stones)
        box.sold_carats = max(Decimal("0.00"), Decimal(box.sold_carats) - Decimal(item.sold_carats))
        box.sold_stones = max(0, int(box.sold_stones) - int(item.sold_stones))
        box.status = "AVAILABLE"

    invoice.status = "REVERSED"
    cn = CreditNote(
        invoice_id=invoice.id,
        siigo_credit_note_id=str(siigo_cn["id"]),
        idempotency_key=idempotency_key,
        reason_code=payload.reason_code,
        total_cop=Decimal(invoice.total_cop),
        created_by=current_user.id,
    )
    db.add(cn)
    db.commit()
    db.refresh(cn)
    return serialize_entity("CreditNote", cn, current_user.role)
