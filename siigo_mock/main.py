"""FastAPI application for Siigo API v1 mock."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import jwt
from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse

from siigo_mock.auth import (
    TOKEN_TTL_SECONDS,
    create_access_token,
    decode_access_token,
    verify_credentials,
)
from siigo_mock.models import (
    AuthRequest,
    AuthResponse,
    CreditNoteCreate,
    CustomerCreate,
    InvoiceCreate,
    ProductCreate,
    ProductUpdate,
)
from siigo_mock.pdf import build_invoice_pdf
from siigo_mock.store import IdempotencyRecord, SiigoStore

app = FastAPI(
    title="Siigo API v1 Mock",
    version="1.0.0",
    description="Local DIAN/Siigo API v1 mock for billinv (MZ).",
)

_store = SiigoStore()


def _validate_uuid_v4(raw_key: str) -> str:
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


async def _run_idempotent_post(
    request: Request,
    payload_dict: dict[str, Any],
    action: Callable[[], dict[str, Any]],
    *,
    require_key: bool,
    status_code: int = status.HTTP_201_CREATED,
) -> JSONResponse:
    raw_key = request.headers.get("Idempotency-Key")
    norm_key: str | None = None
    if raw_key is not None and raw_key.strip():
        norm_key = _validate_uuid_v4(raw_key)
    elif require_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required Idempotency-Key header",
        )

    canonical = json.dumps(payload_dict, sort_keys=True, default=str)
    req_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    cache_key = (request.url.path, norm_key) if norm_key is not None else None

    async with _store.lock:
        if cache_key is not None and cache_key in _store.idempotency_cache:
            existing = _store.idempotency_cache[cache_key]
            if existing.request_hash != req_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency-Key already used with a different request payload",
                )
            return JSONResponse(status_code=existing.status_code, content=existing.body)

        result = action()
        if cache_key is not None:
            _store.idempotency_cache[cache_key] = IdempotencyRecord(
                request_hash=req_hash,
                status_code=status_code,
                body=result,
            )
        return JSONResponse(status_code=status_code, content=result)


@app.middleware("http")
async def siigo_v1_auth_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Enforce Bearer JWT and Partner-Id on all /v1/* endpoints."""
    path = request.url.path
    if path.startswith("/v1/") or path == "/v1":
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Missing or invalid Authorization Bearer token"},
            )
        token = auth_header[len("Bearer ") :].strip()
        if not token:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Empty Bearer token"},
            )
        try:
            decode_access_token(token)
        except jwt.PyJWTError:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Invalid or expired JWT token"},
            )

        partner_id = request.headers.get("Partner-Id", "").strip()
        if not partner_id:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Missing Partner-Id header"},
            )

    return await call_next(request)


@app.get("/health")
async def healthcheck() -> dict[str, str]:
    """Unauthenticated liveness probe for Docker healthcheck."""
    return {"status": "ok"}


@app.post("/auth", response_model=AuthResponse)
async def authenticate(payload: AuthRequest) -> AuthResponse:
    """Issue a 24-hour Bearer JWT for valid Siigo credentials."""
    if not verify_credentials(payload.username, payload.access_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or access_key",
        )
    token = create_access_token(payload.username)
    return AuthResponse(
        access_token=token,
        expires_in=TOKEN_TTL_SECONDS,
        token_type="Bearer",  # noqa: S106
    )


@app.get("/v1/warehouses")
async def list_warehouses() -> list[dict[str, Any]]:
    """Return configured Siigo warehouses."""
    return _store.warehouses


@app.get("/v1/account-groups")
async def list_account_groups() -> list[dict[str, Any]]:
    """Return configured Siigo account groups."""
    return _store.account_groups


@app.get("/v1/taxes")
async def list_taxes() -> list[dict[str, Any]]:
    """Return configured Siigo taxes (includes IVA 19% id=13156)."""
    return _store.taxes


@app.get("/v1/document-types")
async def list_document_types(
    doc_type: str | None = Query(default=None, alias="type"),
) -> list[dict[str, Any]]:
    """Return Siigo document types, optionally filtered by ?type=FV."""
    if doc_type is None:
        return _store.document_types
    return [d for d in _store.document_types if str(d["type"]).upper() == doc_type.upper()]


@app.get("/v1/payment-types")
async def list_payment_types(
    document_type: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    """Return Siigo payment types, optionally filtered by ?document_type=FV."""
    if document_type is None:
        return _store.payment_types
    return [
        p for p in _store.payment_types if str(p["document_type"]).upper() == document_type.upper()
    ]


@app.get("/v1/products")
async def list_products(code: str | None = Query(default=None)) -> dict[str, Any]:
    """List products, optionally filtered by exact ?code=."""
    if code is not None:
        product_id = _store.product_id_by_code.get(code)
        results = [_store.products_by_id[product_id]] if product_id else []
    else:
        results = list(_store.products_by_id.values())
    return {
        "pagination": {
            "page": 1,
            "page_size": max(len(results), 25),
            "total_results": len(results),
        },
        "results": results,
    }


@app.get("/v1/products/{product_id}")
async def get_product(product_id: str) -> dict[str, Any]:
    """Get a single product by ID."""
    product = _store.products_by_id.get(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product '{product_id}' not found",
        )
    return product


@app.post("/v1/products", status_code=status.HTTP_201_CREATED)
async def create_product(request: Request, payload: ProductCreate) -> JSONResponse:
    """Create a product with optional stock control and warehouse allocations."""
    return await _run_idempotent_post(
        request,
        payload.model_dump(mode="json"),
        lambda: _store.create_product(payload),
        require_key=False,
        status_code=status.HTTP_201_CREATED,
    )


@app.put("/v1/products/{product_id}")
async def update_product(product_id: str, payload: ProductUpdate) -> dict[str, Any]:
    """Update product attributes/prices/active without modifying stock."""
    async with _store.lock:
        return _store.update_product(product_id, payload)


@app.get("/v1/customers")
async def list_customers(identification: str | None = Query(default=None)) -> dict[str, Any]:
    """List customers, optionally filtered by ?identification=."""
    all_customers = list(_store.customers_by_id.values())
    if identification is not None:
        results = [c for c in all_customers if c.get("identification") == identification]
    else:
        results = all_customers
    return {
        "pagination": {
            "page": 1,
            "page_size": max(len(results), 25),
            "total_results": len(results),
        },
        "results": results,
    }


@app.post("/v1/customers", status_code=status.HTTP_201_CREATED)
async def create_customer(request: Request, payload: CustomerCreate) -> JSONResponse:
    """Create a customer third-party record."""
    return await _run_idempotent_post(
        request,
        payload.model_dump(mode="json"),
        lambda: _store.create_customer(payload),
        require_key=False,
        status_code=status.HTTP_201_CREATED,
    )


@app.post("/v1/invoices", status_code=status.HTTP_201_CREATED)
async def create_invoice(request: Request, payload: InvoiceCreate) -> JSONResponse:
    """Emit an electronic invoice with atomic stock deduction and payment parity check."""
    return await _run_idempotent_post(
        request,
        payload.model_dump(mode="json"),
        lambda: _store.create_invoice(payload),
        require_key=True,
        status_code=status.HTTP_201_CREATED,
    )


@app.get("/v1/invoices/{invoice_id}")
async def get_invoice(invoice_id: str) -> dict[str, Any]:
    """Retrieve an emitted invoice by ID."""
    invoice = _store.invoices_by_id.get(invoice_id)
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_id}' not found",
        )
    return invoice


@app.get("/v1/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(invoice_id: str) -> Response:
    """Return valid %PDF-1.4 bytes for an emitted invoice."""
    invoice = _store.invoices_by_id.get(invoice_id)
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_id}' not found",
        )
    pdf_bytes = build_invoice_pdf(
        invoice_name=str(invoice["name"]),
        date=str(invoice["date"]),
        customer_id=str(invoice["customer"]["identification"]),
        total_str=str(invoice["total"]),
    )
    return Response(content=pdf_bytes, media_type="application/pdf")


@app.post("/v1/credit-notes", status_code=status.HTTP_201_CREATED)
async def create_credit_note(request: Request, payload: CreditNoteCreate) -> JSONResponse:
    """Emit a credit note to reverse an invoice and re-enter stock into warehouse."""
    return await _run_idempotent_post(
        request,
        payload.model_dump(mode="json"),
        lambda: _store.create_credit_note(payload),
        require_key=True,
        status_code=status.HTTP_201_CREATED,
    )
