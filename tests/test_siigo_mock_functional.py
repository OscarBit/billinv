from __future__ import annotations

import os
import uuid
from decimal import Decimal
from typing import Any, cast

os.environ.setdefault("SIIGO_MOCK_USER", "sandbox@mz.co")
os.environ.setdefault("SIIGO_MOCK_ACCESS_KEY", "sandbox-access-key")
os.environ.setdefault("SIIGO_MOCK_JWT_SECRET", "test-jwt-secret-key-for-siigo-mock-32b")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from siigo_mock.main import app  # noqa: E402


def _extract_list(payload: Any) -> list[dict[str, Any]]:
    """Support both direct list responses and Siigo paginated {'results': [...]}."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        return cast(list[dict[str, Any]], payload["results"])
    raise AssertionError(f"Expected list or {{'results': [...]}} payload, got: {type(payload)!r}")


def _extract_stock(product: dict[str, Any]) -> Decimal:
    """Extract available stock from product 'available_quantity' or 'warehouses'."""
    if "available_quantity" in product and product["available_quantity"] is not None:
        return Decimal(str(product["available_quantity"]))
    warehouses = product.get("warehouses") or []
    return sum((Decimal(str(w.get("quantity", 0))) for w in warehouses), Decimal("0"))


@pytest.fixture
def client() -> TestClient:
    """Return a fresh TestClient per test."""
    return TestClient(app)


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    """Authenticate against POST /auth and return valid Authorization + Partner-Id headers."""
    username = os.environ["SIIGO_MOCK_USER"]
    access_key = os.environ["SIIGO_MOCK_ACCESS_KEY"]
    resp = client.post(
        "/auth",
        json={"username": username, "access_key": access_key},
    )
    assert resp.status_code == 200, f"Auth failed: {resp.status_code} {resp.text}"
    data = resp.json()
    assert data.get("token_type") == "Bearer"
    assert data.get("expires_in") == 86400
    assert isinstance(data.get("access_token"), str) and len(data["access_token"]) > 10
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "Partner-Id": os.getenv("SIIGO_PARTNER_ID", "billinv-mz"),
    }


def _get_catalog_ids(client: TestClient, headers: dict[str, str]) -> dict[str, int]:
    """Fetch warehouse, account_group, tax (IVA 19%), document_type (FV), and payment_type IDs."""
    warehouses = _extract_list(client.get("/v1/warehouses", headers=headers).json())
    account_groups = _extract_list(client.get("/v1/account-groups", headers=headers).json())
    taxes = _extract_list(client.get("/v1/taxes", headers=headers).json())
    doc_types = _extract_list(
        client.get("/v1/document-types", params={"type": "FV"}, headers=headers).json()
    )
    pay_types = _extract_list(
        client.get("/v1/payment-types", params={"document_type": "FV"}, headers=headers).json()
    )

    iva_19 = next(
        (t for t in taxes if t.get("id") == 13156 or Decimal(str(t.get("percentage", 0))) == 19),
        None,
    )
    assert iva_19 is not None, f"IVA 19% tax not found in /v1/taxes: {taxes}"
    assert warehouses, "Expected at least one warehouse"
    assert account_groups, "Expected at least one account group"
    assert doc_types, "Expected at least one FV document type"
    assert pay_types, "Expected at least one FV payment type"

    return {
        "warehouse_id": int(warehouses[0]["id"]),
        "account_group_id": int(account_groups[0]["id"]),
        "iva_tax_id": int(iva_19["id"]),
        "document_type_id": int(doc_types[0]["id"]),
        "payment_type_id": int(pay_types[0]["id"]),
    }


def _create_product(
    client: TestClient,
    headers: dict[str, str],
    catalogs: dict[str, int],
    *,
    code: str,
    price: float = 100000.0,
    quantity: float = 10.0,
    stock_control: bool = True,
    active: bool = True,
) -> dict[str, Any]:
    """Create a product in siigo_mock and return the created representation."""
    payload = {
        "code": code,
        "name": f"Esmeralda {code}",
        "account_group": catalogs["account_group_id"],
        "type": "Product",
        "stock_control": stock_control,
        "active": active,
        "tax_classification": "Taxed",
        "taxes": [{"id": catalogs["iva_tax_id"]}],
        "prices": [
            {
                "currency_code": "COP",
                "price_list": [{"position": 1, "value": price}],
            }
        ],
        "available_quantity": quantity,
        "warehouses": [{"id": catalogs["warehouse_id"], "quantity": quantity}],
    }
    resp = client.post("/v1/products", json=payload, headers=headers)
    assert resp.status_code in (200, 201), (
        f"Product creation failed: {resp.status_code} {resp.text}"
    )
    return cast(dict[str, Any], resp.json())


# ---------------------------------------------------------------------------
# 1. Authentication & Header Guardrails
# ---------------------------------------------------------------------------


def test_auth_valid_and_invalid_credentials(client: TestClient) -> None:
    """POST /auth returns 24h Bearer JWT for valid credentials and rejects invalid ones."""
    username = os.environ["SIIGO_MOCK_USER"]
    access_key = os.environ["SIIGO_MOCK_ACCESS_KEY"]

    ok_resp = client.post("/auth", json={"username": username, "access_key": access_key})
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 86400
    assert body["access_token"]

    bad_resp = client.post("/auth", json={"username": username, "access_key": "wrong-key"})
    assert bad_resp.status_code in (400, 401)


def test_v1_rejects_missing_auth_or_partner_id(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """/v1/* endpoints reject requests missing Authorization or Partner-Id headers."""
    resp_none = client.get("/v1/warehouses")
    assert resp_none.status_code in (400, 401)

    resp_no_partner = client.get(
        "/v1/warehouses",
        headers={"Authorization": auth_headers["Authorization"]},
    )
    assert resp_no_partner.status_code in (400, 401)

    resp_no_auth = client.get(
        "/v1/warehouses",
        headers={"Partner-Id": auth_headers["Partner-Id"]},
    )
    assert resp_no_auth.status_code in (400, 401)

    resp_bad_jwt = client.get(
        "/v1/warehouses",
        headers={
            "Authorization": "Bearer invalid.jwt.token",
            "Partner-Id": auth_headers["Partner-Id"],
        },
    )
    assert resp_bad_jwt.status_code == 401


# ---------------------------------------------------------------------------
# 2. Catalogs (warehouses, account-groups, taxes IVA 19%, document-types, payment-types)
# ---------------------------------------------------------------------------


def test_catalogs_return_expected_siigo_v1_data(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """All mandatory Siigo v1 catalog endpoints return non-empty data including IVA 19%."""
    catalogs = _get_catalog_ids(client, auth_headers)
    assert catalogs["iva_tax_id"] == 13156

    taxes = _extract_list(client.get("/v1/taxes", headers=auth_headers).json())
    iva = next(t for t in taxes if t["id"] == 13156)
    assert Decimal(str(iva["percentage"])) == Decimal("19")

    cf_resp = client.get(
        "/v1/customers",
        params={"identification": "222222222222"},
        headers=auth_headers,
    )
    assert cf_resp.status_code == 200
    customers = _extract_list(cf_resp.json())
    assert any(c.get("identification") == "222222222222" for c in customers)


# ---------------------------------------------------------------------------
# 3. Products: stock_control, ?code= lookup, PUT price update preserves stock
# ---------------------------------------------------------------------------


def test_products_create_lookup_by_code_and_put_preserves_stock(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Create stock-controlled product, query via ?code=, and update price keeping stock."""
    catalogs = _get_catalog_ids(client, auth_headers)
    sku = f"MZ-GEM-{uuid.uuid4().hex[:6].upper()}"
    created = _create_product(
        client,
        auth_headers,
        catalogs,
        code=sku,
        price=250000.0,
        quantity=12.5,
        stock_control=True,
    )
    product_id = created["id"]
    assert created["stock_control"] is True
    assert _extract_stock(created) == Decimal("12.5")

    list_resp = client.get("/v1/products", params={"code": sku}, headers=auth_headers)
    assert list_resp.status_code == 200
    found = _extract_list(list_resp.json())
    assert len(found) == 1
    assert found[0]["code"] == sku

    put_payload = {
        "code": sku,
        "name": f"Esmeralda Premium {sku}",
        "account_group": catalogs["account_group_id"],
        "stock_control": True,
        "active": True,
        "prices": [
            {
                "currency_code": "COP",
                "price_list": [{"position": 1, "value": 300000.0}],
            }
        ],
        "available_quantity": 999.0,
    }
    put_resp = client.put(f"/v1/products/{product_id}", json=put_payload, headers=auth_headers)
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert updated["name"] == f"Esmeralda Premium {sku}"
    assert Decimal(str(updated["prices"][0]["price_list"][0]["value"])) == Decimal("300000")
    assert _extract_stock(updated) == Decimal("12.5")


# ---------------------------------------------------------------------------
# 4. Invoices: minimal mandatory payload vs full optional payload
# ---------------------------------------------------------------------------


def test_invoice_minimal_and_full_payload_with_pdf(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """POST /v1/invoices succeeds with minimal mandatory payload and full optional payload."""
    catalogs = _get_catalog_ids(client, auth_headers)
    sku = f"MZ-INV-{uuid.uuid4().hex[:6].upper()}"
    _create_product(client, auth_headers, catalogs, code=sku, price=100000.0, quantity=10.0)

    min_payload = {
        "document": {"id": catalogs["document_type_id"]},
        "date": "2026-12-09",
        "customer": {"identification": "222222222222", "branch_office": 0},
        "seller": 1,
        "items": [
            {
                "code": sku,
                "quantity": 1,
                "price": 100000.0,
                "taxes": [{"id": catalogs["iva_tax_id"]}],
            }
        ],
        "payments": [{"id": catalogs["payment_type_id"], "value": 119000.0}],
    }
    min_headers = {**auth_headers, "Idempotency-Key": str(uuid.uuid4())}
    resp_min = client.post("/v1/invoices", json=min_payload, headers=min_headers)
    assert resp_min.status_code == 201, f"Minimal invoice failed: {resp_min.text}"
    inv_min = resp_min.json()
    assert inv_min["id"]

    pdf_resp = client.get(f"/v1/invoices/{inv_min['id']}/pdf", headers=auth_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-1.4")

    # 2 * 100,000 - 20,000 = 180,000 net base; IVA 19% = 34,200; total = 214,200
    full_payload = {
        "document": {"id": catalogs["document_type_id"]},
        "date": "2026-12-09",
        "customer": {"identification": "222222222222", "branch_office": 0},
        "seller": 1,
        "observations": "Entrega certificada MZ",
        "stamp": {"send": True},
        "mail": {"send": True},
        "items": [
            {
                "code": sku,
                "quantity": 2,
                "price": 100000.0,
                "discount": 20000.0,
                "taxes": [{"id": catalogs["iva_tax_id"]}],
            }
        ],
        "payments": [{"id": catalogs["payment_type_id"], "value": 214200.0}],
    }
    full_headers = {**auth_headers, "Idempotency-Key": str(uuid.uuid4())}
    resp_full = client.post("/v1/invoices", json=full_payload, headers=full_headers)
    assert resp_full.status_code == 201, f"Full invoice failed: {resp_full.text}"
    inv_full = resp_full.json()
    assert inv_full["id"] != inv_min["id"]

    prod_after = client.get("/v1/products", params={"code": sku}, headers=auth_headers).json()
    assert _extract_stock(_extract_list(prod_after)[0]) == Decimal("7")


# ---------------------------------------------------------------------------
# 5. Invoice Rejections (400/422) & Multi-Item Atomicity
# ---------------------------------------------------------------------------


def test_invoice_rejections_payment_mismatch_stock_inactive_missing(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Reject mismatched payments, insufficient stock, inactive/missing products, missing fields."""
    catalogs = _get_catalog_ids(client, auth_headers)
    active_sku = f"MZ-ACT-{uuid.uuid4().hex[:6].upper()}"
    inactive_sku = f"MZ-INA-{uuid.uuid4().hex[:6].upper()}"
    _create_product(client, auth_headers, catalogs, code=active_sku, price=100000.0, quantity=2.0)
    _create_product(
        client,
        auth_headers,
        catalogs,
        code=inactive_sku,
        price=100000.0,
        quantity=5.0,
        active=False,
    )

    def _post_inv(payload: dict[str, Any]) -> int:
        headers = {**auth_headers, "Idempotency-Key": str(uuid.uuid4())}
        return int(client.post("/v1/invoices", json=payload, headers=headers).status_code)

    # 5a. Payment mismatch (100,000 instead of 119,000 with IVA 19%)
    assert _post_inv(
        {
            "document": {"id": catalogs["document_type_id"]},
            "date": "2026-12-09",
            "customer": {"identification": "222222222222", "branch_office": 0},
            "seller": 1,
            "items": [
                {
                    "code": active_sku,
                    "quantity": 1,
                    "price": 100000.0,
                    "taxes": [{"id": catalogs["iva_tax_id"]}],
                }
            ],
            "payments": [{"id": catalogs["payment_type_id"], "value": 100000.0}],
        }
    ) in (400, 422)

    # 5b. Insufficient stock (requesting 5 when only 2 available)
    assert _post_inv(
        {
            "document": {"id": catalogs["document_type_id"]},
            "date": "2026-12-09",
            "customer": {"identification": "222222222222", "branch_office": 0},
            "seller": 1,
            "items": [
                {
                    "code": active_sku,
                    "quantity": 5,
                    "price": 100000.0,
                    "taxes": [{"id": catalogs["iva_tax_id"]}],
                }
            ],
            "payments": [{"id": catalogs["payment_type_id"], "value": 595000.0}],
        }
    ) in (400, 422)

    # 5c. Multi-item atomicity: item 1 has stock, item 2 is inactive -> item 1 stock untouched
    assert _post_inv(
        {
            "document": {"id": catalogs["document_type_id"]},
            "date": "2026-12-09",
            "customer": {"identification": "222222222222", "branch_office": 0},
            "seller": 1,
            "items": [
                {
                    "code": active_sku,
                    "quantity": 1,
                    "price": 100000.0,
                    "taxes": [{"id": catalogs["iva_tax_id"]}],
                },
                {
                    "code": inactive_sku,
                    "quantity": 1,
                    "price": 100000.0,
                    "taxes": [{"id": catalogs["iva_tax_id"]}],
                },
            ],
            "payments": [{"id": catalogs["payment_type_id"], "value": 238000.0}],
        }
    ) in (400, 422)

    # 5d. Nonexistent product
    assert _post_inv(
        {
            "document": {"id": catalogs["document_type_id"]},
            "date": "2026-12-09",
            "customer": {"identification": "222222222222", "branch_office": 0},
            "seller": 1,
            "items": [
                {
                    "code": "MZ-DOES-NOT-EXIST",
                    "quantity": 1,
                    "price": 100000.0,
                    "taxes": [{"id": catalogs["iva_tax_id"]}],
                }
            ],
            "payments": [{"id": catalogs["payment_type_id"], "value": 119000.0}],
        }
    ) in (400, 404, 422)

    # 5e. Missing mandatory fields
    assert _post_inv(
        {
            "document": {"id": catalogs["document_type_id"]},
            "date": "2026-12-09",
        }
    ) in (400, 422)

    # 5f. Missing Idempotency-Key on POST /v1/invoices
    no_idem_resp = client.post(
        "/v1/invoices",
        json={
            "document": {"id": catalogs["document_type_id"]},
            "date": "2026-12-09",
            "customer": {"identification": "222222222222", "branch_office": 0},
            "seller": 1,
            "items": [
                {
                    "code": active_sku,
                    "quantity": 1,
                    "price": 100000.0,
                    "taxes": [{"id": catalogs["iva_tax_id"]}],
                }
            ],
            "payments": [{"id": catalogs["payment_type_id"], "value": 119000.0}],
        },
        headers=auth_headers,
    )
    assert no_idem_resp.status_code in (400, 422)

    prod = _extract_list(
        client.get("/v1/products", params={"code": active_sku}, headers=auth_headers).json()
    )[0]
    assert _extract_stock(prod) == Decimal("2")


# ---------------------------------------------------------------------------
# 6. Idempotency-Key: same key returns same invoice ID & deducts stock once
# ---------------------------------------------------------------------------


def test_invoice_idempotency_key_deducts_stock_once(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Duplicate POST /v1/invoices returns same id; different payload with same key -> 409."""
    catalogs = _get_catalog_ids(client, auth_headers)
    sku = f"MZ-IDEM-{uuid.uuid4().hex[:6].upper()}"
    _create_product(client, auth_headers, catalogs, code=sku, price=100000.0, quantity=5.0)

    idem_key = str(uuid.uuid4())
    headers = {**auth_headers, "Idempotency-Key": idem_key}
    payload = {
        "document": {"id": catalogs["document_type_id"]},
        "date": "2026-12-09",
        "customer": {"identification": "222222222222", "branch_office": 0},
        "seller": 1,
        "items": [
            {
                "code": sku,
                "quantity": 2,
                "price": 100000.0,
                "taxes": [{"id": catalogs["iva_tax_id"]}],
            }
        ],
        "payments": [{"id": catalogs["payment_type_id"], "value": 238000.0}],
    }

    r1 = client.post("/v1/invoices", json=payload, headers=headers)
    r2 = client.post("/v1/invoices", json=payload, headers=headers)
    assert r1.status_code == 201
    assert r2.status_code in (200, 201)
    assert r1.json()["id"] == r2.json()["id"]

    # Reusing same Idempotency-Key with a different payload must return 409 Conflict
    modified_payload = {
        **payload,
        "items": [
            {
                "code": sku,
                "quantity": 1,
                "price": 100000.0,
                "taxes": [{"id": catalogs["iva_tax_id"]}],
            }
        ],
        "payments": [{"id": catalogs["payment_type_id"], "value": 119000.0}],
    }
    r_conflict = client.post("/v1/invoices", json=modified_payload, headers=headers)
    assert r_conflict.status_code == 409

    prod = _extract_list(
        client.get("/v1/products", params={"code": sku}, headers=auth_headers).json()
    )[0]
    assert _extract_stock(prod) == Decimal("3")


# ---------------------------------------------------------------------------
# 7. Credit Notes & Blocked DELETE /v1/invoices/{id}
# ---------------------------------------------------------------------------


def test_credit_note_restores_stock_and_delete_invoice_is_blocked(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """POST /v1/credit-notes reverses invoice & restores stock; double CN -> 409; DELETE blocked."""
    catalogs = _get_catalog_ids(client, auth_headers)
    sku = f"MZ-CN-{uuid.uuid4().hex[:6].upper()}"
    _create_product(client, auth_headers, catalogs, code=sku, price=100000.0, quantity=8.0)

    inv_payload = {
        "document": {"id": catalogs["document_type_id"]},
        "date": "2026-12-09",
        "customer": {"identification": "222222222222", "branch_office": 0},
        "seller": 1,
        "items": [
            {
                "code": sku,
                "quantity": 3,
                "price": 100000.0,
                "taxes": [{"id": catalogs["iva_tax_id"]}],
            }
        ],
        "payments": [{"id": catalogs["payment_type_id"], "value": 357000.0}],
    }
    inv_resp = client.post(
        "/v1/invoices",
        json=inv_payload,
        headers={**auth_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert inv_resp.status_code == 201
    invoice_id = inv_resp.json()["id"]

    prod_mid = _extract_list(
        client.get("/v1/products", params={"code": sku}, headers=auth_headers).json()
    )[0]
    assert _extract_stock(prod_mid) == Decimal("5")

    del_resp = client.delete(f"/v1/invoices/{invoice_id}", headers=auth_headers)
    assert del_resp.status_code in (404, 405)

    cn_payload = {
        "document": {"id": catalogs["document_type_id"]},
        "date": "2026-12-09",
        "invoice": invoice_id,
        "reason": 2,
        "items": [
            {
                "code": sku,
                "quantity": 3,
                "price": 100000.0,
                "taxes": [{"id": catalogs["iva_tax_id"]}],
            }
        ],
        "payments": [{"id": catalogs["payment_type_id"], "value": 357000.0}],
    }
    cn_resp = client.post(
        "/v1/credit-notes",
        json=cn_payload,
        headers={**auth_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert cn_resp.status_code == 201, f"Credit note failed: {cn_resp.text}"

    # Second Credit Note for already-reversed invoice (different Idempotency-Key) -> 409 Conflict
    cn_dup = client.post(
        "/v1/credit-notes",
        json=cn_payload,
        headers={**auth_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert cn_dup.status_code == 409

    prod_after = _extract_list(
        client.get("/v1/products", params={"code": sku}, headers=auth_headers).json()
    )[0]
    assert _extract_stock(prod_after) == Decimal("8")
