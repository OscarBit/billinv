"""Async HTTP client for Siigo API v1 with 24h JWT caching and >=120s DIAN timeouts."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from fastapi import HTTPException, status

from backend.config import get_settings


class SiigoClientError(HTTPException):
    """Error raised when Siigo API v1 returns an unexpected or error response."""


class SiigoClient:
    """Async Siigo API v1 client supporting injectable httpx.AsyncBaseTransport for tests."""

    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        access_key: str,
        partner_id: str,
        timeout_seconds: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.access_key = access_key
        self.partner_id = partner_id
        self.timeout_seconds = max(float(timeout_seconds), 120.0)
        self.transport = transport
        self._token: str | None = None
        self._token_expires_at: datetime | None = None
        self._token_lock = asyncio.Lock()

    def _build_client(self) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {
            "base_url": self.base_url,
            "timeout": httpx.Timeout(self.timeout_seconds),
        }
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.AsyncClient(**kwargs)

    async def get_token(self, *, force_refresh: bool = False) -> str:
        """Return a cached 24h Siigo Bearer JWT or authenticate via POST /auth."""
        async with self._token_lock:
            now = datetime.now(UTC)
            if (
                not force_refresh
                and self._token is not None
                and self._token_expires_at is not None
                and now < (self._token_expires_at - timedelta(minutes=5))
            ):
                return self._token

            async with self._build_client() as client:
                resp = await client.post(
                    "/auth",
                    json={"username": self.username, "access_key": self.access_key},
                )
            if resp.status_code != status.HTTP_200_OK:
                raise SiigoClientError(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Siigo auth failed ({resp.status_code}): {resp.text}",
                )
            data = resp.json()
            token = str(data["access_token"])
            expires_in = int(data.get("expires_in", 86400))
            self._token = token
            self._token_expires_at = now + timedelta(seconds=expires_in)
            return token

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> httpx.Response:
        token = await self.get_token()
        headers: dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Partner-Id": self.partner_id,
        }
        if idempotency_key is not None:
            parsed = uuid.UUID(idempotency_key)
            if parsed.version != 4:
                raise ValueError("Idempotency-Key must be a valid UUID v4")
            headers["Idempotency-Key"] = str(parsed)

        async with self._build_client() as client:
            resp = await client.request(
                method,
                path,
                headers=headers,
                json=json_body,
                params=params,
            )
            if resp.status_code == status.HTTP_401_UNAUTHORIZED:
                token = await self.get_token(force_refresh=True)
                headers["Authorization"] = f"Bearer {token}"
                resp = await client.request(
                    method,
                    path,
                    headers=headers,
                    json=json_body,
                    params=params,
                )
        return resp

    async def ensure_product(
        self,
        *,
        code: str,
        name: str,
        price_per_carat: Decimal,
        available_quantity: Decimal,
        tax_id: int | None = None,
        warehouse_id: int | None = None,
    ) -> dict[str, Any]:
        """Find product by code in Siigo or create it with stock_control=True."""
        settings = get_settings()
        resp = await self._request("GET", "/v1/products", params={"code": code})
        if resp.status_code == status.HTTP_200_OK:
            results = resp.json().get("results", [])
            if results:
                product: dict[str, Any] = results[0]
                return product

        wh_id = warehouse_id or settings.SIIGO_DEFAULT_WAREHOUSE_ID
        t_id = tax_id or settings.SIIGO_DEFAULT_TAX_IVA_ID
        payload: dict[str, Any] = {
            "code": code,
            "name": name,
            "account_group": 1,
            "type": "Product",
            "stock_control": True,
            "active": True,
            "tax_classification": "Taxed",
            "taxes": [{"id": t_id}],
            "prices": [
                {
                    "currency_code": "COP",
                    "price_list": [{"position": 1, "value": float(price_per_carat)}],
                }
            ],
            "available_quantity": float(available_quantity),
            "warehouses": [{"id": wh_id, "quantity": float(available_quantity)}],
        }
        create_resp = await self._request(
            "POST",
            "/v1/products",
            json_body=payload,
            idempotency_key=str(uuid.uuid4()),
        )
        if create_resp.status_code not in (status.HTTP_200_OK, status.HTTP_201_CREATED):
            raise SiigoClientError(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Siigo product sync failed ({create_resp.status_code}): {create_resp.text}",
            )
        created: dict[str, Any] = create_resp.json()
        return created

    async def ensure_customer(
        self,
        *,
        identification: str,
        id_type: str,
        branch_office: int,
        name: str,
        email: str,
    ) -> dict[str, Any]:
        """Find customer by identification in Siigo or create a third-party record."""
        resp = await self._request(
            "GET", "/v1/customers", params={"identification": identification}
        )
        if resp.status_code == status.HTTP_200_OK:
            results = resp.json().get("results", [])
            if results:
                existing: dict[str, Any] = results[0]
                return existing

        parts = [p for p in name.strip().split(" ") if p] or [name]
        first_name = parts[0]
        last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
        payload: dict[str, Any] = {
            "type": "Customer",
            "person_type": "Company" if id_type == "31" else "Person",
            "id_type": id_type,
            "identification": identification,
            "branch_office": branch_office,
            "name": parts,
            "active": True,
            "contacts": [
                {
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                }
            ],
        }
        create_resp = await self._request(
            "POST",
            "/v1/customers",
            json_body=payload,
            idempotency_key=str(uuid.uuid4()),
        )
        if create_resp.status_code not in (status.HTTP_200_OK, status.HTTP_201_CREATED):
            raise SiigoClientError(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    f"Siigo customer sync failed ({create_resp.status_code}): {create_resp.text}"
                ),
            )
        created: dict[str, Any] = create_resp.json()
        return created

    async def create_invoice(
        self,
        *,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Emit an electronic invoice in Siigo via POST /v1/invoices."""
        resp = await self._request(
            "POST",
            "/v1/invoices",
            json_body=payload,
            idempotency_key=idempotency_key,
        )
        if resp.status_code not in (status.HTTP_200_OK, status.HTTP_201_CREATED):
            raise SiigoClientError(
                status_code=resp.status_code
                if resp.status_code in (400, 404, 409)
                else status.HTTP_502_BAD_GATEWAY,
                detail=f"Siigo invoice error ({resp.status_code}): {resp.text}",
            )
        result: dict[str, Any] = resp.json()
        return result

    async def get_invoice_pdf(self, siigo_invoice_id: str) -> bytes:
        """Download PDF bytes for an emitted Siigo invoice."""
        resp = await self._request("GET", f"/v1/invoices/{siigo_invoice_id}/pdf")
        if resp.status_code != status.HTTP_200_OK:
            raise SiigoClientError(
                status_code=resp.status_code
                if resp.status_code == 404
                else status.HTTP_502_BAD_GATEWAY,
                detail=f"Siigo PDF error ({resp.status_code}): {resp.text}",
            )
        return resp.content

    async def create_credit_note(
        self,
        *,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Emit a credit note in Siigo via POST /v1/credit-notes."""
        resp = await self._request(
            "POST",
            "/v1/credit-notes",
            json_body=payload,
            idempotency_key=idempotency_key,
        )
        if resp.status_code not in (status.HTTP_200_OK, status.HTTP_201_CREATED):
            raise SiigoClientError(
                status_code=resp.status_code
                if resp.status_code in (400, 404, 409)
                else status.HTTP_502_BAD_GATEWAY,
                detail=f"Siigo credit note error ({resp.status_code}): {resp.text}",
            )
        result: dict[str, Any] = resp.json()
        return result


_default_siigo_client: SiigoClient | None = None


def get_siigo_client() -> SiigoClient:
    """FastAPI dependency returning the configured SiigoClient singleton."""
    global _default_siigo_client
    if _default_siigo_client is None:
        settings = get_settings()
        _default_siigo_client = SiigoClient(
            base_url=settings.SIIGO_BASE_URL,
            username=settings.SIIGO_USERNAME,
            access_key=settings.SIIGO_ACCESS_KEY,
            partner_id=settings.SIIGO_PARTNER_ID,
            timeout_seconds=settings.SIIGO_TIMEOUT_SECONDS,
        )
    return _default_siigo_client
