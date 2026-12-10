"""Functional end-to-end test suite for billinv (Empresa MZ) backend + siigo_mock."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.database import Base, create_engine_for_url, get_db
from backend.main import app
from backend.models import User
from backend.security import hash_password
from backend.siigo_client import SiigoClient, get_siigo_client
from siigo_mock.main import app as siigo_app

NEVER_EXPOSE_USER_FIELDS = {
    "password_hash",
    "totp_secret",
    "totp_recovery_codes",
    "api_token_hash",
}
NEVER_EXPOSE_CONFIG_FIELDS = {"siigo_access_key"}


@pytest.fixture
def env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    """Provide an isolated SQLite DB per test and wire SiigoClient via ASGITransport."""
    db_path = tmp_path / "billinv_test.db"
    engine = create_engine_for_url(f"sqlite:///{db_path}")
    monkeypatch.setattr("backend.main.engine", engine)
    Base.metadata.create_all(bind=engine)
    testing_session_local: sessionmaker[Session] = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
        class_=Session,
    )

    siigo_user = os.getenv("SIIGO_MOCK_USER") or os.getenv("SIIGO_MOCK_USERNAME") or "siigo_sandbox"
    siigo_key = os.getenv("SIIGO_MOCK_ACCESS_KEY") or "sandbox_access_key"
    siigo_client = SiigoClient(
        base_url="http://siigo-mock.local",
        username=siigo_user,
        access_key=siigo_key,
        partner_id="billinvPOS",
        timeout_seconds=120.0,
        transport=httpx.ASGITransport(app=siigo_app),
    )

    def _override_get_db() -> Iterator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    def _override_get_siigo_client() -> SiigoClient:
        return siigo_client

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_siigo_client] = _override_get_siigo_client

    try:
        with TestClient(app) as client:
            yield client, testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _seed_user(
    session_factory: sessionmaker[Session],
    *,
    username: str,
    password: str,
    role: str,
    document_id: str = "1010101010",
    recepcion_habilitada: bool = False,
    totp_secret: str | None = None,
    totp_enabled: bool = False,
) -> int:
    with session_factory() as db:
        user = User(
            username=username,
            full_name=f"{username.title()} MZ",
            document_id=document_id,
            email=f"{username}@mz.local",
            role=role,
            recepcion_habilitada=recepcion_habilitada,
            is_active=True,
            totp_enabled=totp_enabled,
            password_hash=hash_password(password),
            totp_secret=totp_secret,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return int(user.id)


def _login_headers(
    client: TestClient,
    username: str,
    password: str,
    totp_secret: str,
) -> dict[str, str]:
    code = pyotp.TOTP(totp_secret).now()
    resp = client.post(
        "/auth/login",
        json={"username": username, "password": password, "totp_code": code},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.status_code} {resp.text}"
    data = resp.json()
    assert data["mfa_verified"] is True
    return {"Authorization": f"Bearer {data['access_token']}"}


def _create_box_via_api(
    client: TestClient,
    headers: dict[str, str],
    *,
    box_code: str,
    carats: str,
    stones: int,
    price_per_carat_cop: str,
) -> dict[str, Any]:
    resp = client.post(
        "/inventory/receipts",
        headers=headers,
        json={
            "box_code": box_code,
            "added_carats": carats,
            "added_stones": stones,
            "price_per_carat_cop": price_per_carat_cop,
            "shape": "Esmeralda Talla Esmeralda",
            "treatment": "Natural",
            "dimensions": "6.0x4.5x3.2",
        },
    )
    assert resp.status_code == 201, f"Box receipt failed: {resp.status_code} {resp.text}"
    result: dict[str, Any] = resp.json()
    return result


# ---------------------------------------------------------------------------
# 1. Auth & 2FA TOTP
# ---------------------------------------------------------------------------


def test_auth_and_2fa_totp_setup_verify_and_isolation(
    env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify scrypt login, TOTP setup/verify, pre-2FA isolation, and invalid code rejection."""
    client, session_factory = env
    _seed_user(
        session_factory,
        username="admin_2fa",
        password="StrongPassword!123",
        role="Administrador",
        totp_enabled=False,
    )

    # Wrong password rejected
    bad_pw = client.post(
        "/auth/login",
        json={"username": "admin_2fa", "password": "WrongPassword!999"},
    )
    assert bad_pw.status_code == 401

    # Initial login before 2FA setup issues mfa_pending token
    login_pending = client.post(
        "/auth/login",
        json={"username": "admin_2fa", "password": "StrongPassword!123"},
    )
    assert login_pending.status_code == 200
    pending_data = login_pending.json()
    assert pending_data["mfa_verified"] is False
    assert pending_data["totp_enabled"] is False
    pending_headers = {"Authorization": f"Bearer {pending_data['access_token']}"}

    # Pre-2FA token MUST NOT access business endpoints
    assert client.get("/admin/config", headers=pending_headers).status_code == 403
    assert client.get("/inventory/boxes", headers=pending_headers).status_code == 403

    # Setup 2FA
    setup_resp = client.post("/auth/2fa/setup", headers=pending_headers)
    assert setup_resp.status_code == 200
    secret = setup_resp.json()["secret"]
    assert setup_resp.json()["otpauth_url"].startswith("otpauth://totp/")

    # Invalid TOTP code rejected on /auth/2fa/verify
    bad_verify = client.post(
        "/auth/2fa/verify",
        headers=pending_headers,
        json={"totp_code": "000000"},
    )
    assert bad_verify.status_code == 401

    # Valid TOTP code activates 2FA and returns MFA-verified JWT
    valid_code = pyotp.TOTP(secret).now()
    good_verify = client.post(
        "/auth/2fa/verify",
        headers=pending_headers,
        json={"totp_code": valid_code},
    )
    assert good_verify.status_code == 200
    verified_data = good_verify.json()
    assert verified_data["mfa_verified"] is True
    assert verified_data["totp_enabled"] is True
    full_headers = {"Authorization": f"Bearer {verified_data['access_token']}"}

    # Cannot overwrite TOTP secret once enabled
    re_setup = client.post("/auth/2fa/setup", headers=full_headers)
    assert re_setup.status_code == 403

    # Subsequent login without TOTP code or with invalid code is rejected
    missing_totp = client.post(
        "/auth/login",
        json={"username": "admin_2fa", "password": "StrongPassword!123"},
    )
    assert missing_totp.status_code == 401

    wrong_totp = client.post(
        "/auth/login",
        json={"username": "admin_2fa", "password": "StrongPassword!123", "totp_code": "000000"},
    )
    assert wrong_totp.status_code == 401

    # Subsequent login with valid TOTP succeeds
    full_login = _login_headers(client, "admin_2fa", "StrongPassword!123", secret)
    assert client.get("/auth/me", headers=full_login).status_code == 200


# ---------------------------------------------------------------------------
# 2. RBAC & never_expose
# ---------------------------------------------------------------------------


def test_rbac_field_filtering_never_expose_and_rn08_intake_gate(
    env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Enforce field-level RBAC, never_expose filtering, and RN-08 inventory intake gate."""
    client, session_factory = env
    admin_secret = pyotp.random_base32()
    contable_secret = pyotp.random_base32()
    vendedor_std_secret = pyotp.random_base32()
    vendedor_rec_secret = pyotp.random_base32()

    _seed_user(
        session_factory,
        username="admin_rbac",
        password="Password!123",
        role="Administrador",
        document_id="900111222",
        totp_secret=admin_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="contable_rbac",
        password="Password!123",
        role="Contable",
        document_id="800222333",
        totp_secret=contable_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_std",
        password="Password!123",
        role="Vendedor",
        document_id="700333444",
        recepcion_habilitada=False,
        totp_secret=vendedor_std_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_rec",
        password="Password!123",
        role="Vendedor",
        document_id="700555666",
        recepcion_habilitada=True,
        totp_secret=vendedor_rec_secret,
        totp_enabled=True,
    )

    admin_h = _login_headers(client, "admin_rbac", "Password!123", admin_secret)
    contable_h = _login_headers(client, "contable_rbac", "Password!123", contable_secret)
    vend_std_h = _login_headers(client, "vendedor_std", "Password!123", vendedor_std_secret)
    vend_rec_h = _login_headers(client, "vendedor_rec", "Password!123", vendedor_rec_secret)

    # Vendedor cannot list other users (or see their document_id)
    assert client.get("/admin/users", headers=vend_std_h).status_code == 403

    # Vendedor's own /auth/me hides document_id, is_active, and all never_expose fields
    me_vend = client.get("/auth/me", headers=vend_std_h).json()
    assert "document_id" not in me_vend
    assert "is_active" not in me_vend
    assert NEVER_EXPOSE_USER_FIELDS.isdisjoint(me_vend.keys())

    # Vendedor's /admin/config hides siigo_access_key, siigo_username, siigo_partner_id
    cfg_vend = client.get("/admin/config", headers=vend_std_h).json()
    assert "siigo_username" not in cfg_vend
    assert "siigo_partner_id" not in cfg_vend
    assert NEVER_EXPOSE_CONFIG_FIELDS.isdisjoint(cfg_vend.keys())

    # Contable can list users (sees document_id), never sees never_expose fields
    users_contable = client.get("/admin/users", headers=contable_h).json()
    assert len(users_contable) == 4
    for u in users_contable:
        assert "document_id" in u
        assert NEVER_EXPOSE_USER_FIELDS.isdisjoint(u.keys())

    # Contable cannot create users
    create_user_attempt = client.post(
        "/admin/users",
        headers=contable_h,
        json={
            "username": "new_user",
            "full_name": "New User",
            "document_id": "12345678",
            "email": "new@mz.local",
            "password": "Password!123",
            "role": "Vendedor",
        },
    )
    assert create_user_attempt.status_code == 403

    # RN-08: Contable and Vendedor without recepcion_habilitada cannot create InventoryReceipt
    receipt_payload = {
        "box_code": f"MZ-RN08-{uuid.uuid4().hex[:6]}",
        "added_carats": "1.50",
        "added_stones": 2,
        "price_per_carat_cop": "100000.00",
    }
    assert (
        client.post("/inventory/receipts", headers=contable_h, json=receipt_payload).status_code
        == 403
    )
    assert (
        client.post("/inventory/receipts", headers=vend_std_h, json=receipt_payload).status_code
        == 403
    )

    # RN-08: Vendedor with recepcion_habilitada=True and Administrador CAN register InventoryReceipt
    res_vend_rec = client.post("/inventory/receipts", headers=vend_rec_h, json=receipt_payload)
    assert res_vend_rec.status_code == 201
    assert res_vend_rec.json()["box"]["siigo_product_id"] is not None

    admin_box_payload = {
        "box_code": f"MZ-ADM-{uuid.uuid4().hex[:6]}",
        "added_carats": "2.00",
        "added_stones": 1,
        "price_per_carat_cop": "200000.00",
    }
    assert (
        client.post("/inventory/receipts", headers=admin_h, json=admin_box_payload).status_code
        == 201
    )


# ---------------------------------------------------------------------------
# 3. Editable Fiscal Configuration
# ---------------------------------------------------------------------------


def test_editable_fiscal_and_company_config(
    env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify Administrador can update UVT, max_uvt, and MZ company info; Contable UVT only."""
    client, session_factory = env
    admin_secret = pyotp.random_base32()
    contable_secret = pyotp.random_base32()
    vendedor_secret = pyotp.random_base32()

    _seed_user(
        session_factory,
        username="admin_cfg",
        password="Password!123",
        role="Administrador",
        totp_secret=admin_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="contable_cfg",
        password="Password!123",
        role="Contable",
        totp_secret=contable_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_cfg",
        password="Password!123",
        role="Vendedor",
        totp_secret=vendedor_secret,
        totp_enabled=True,
    )

    admin_h = _login_headers(client, "admin_cfg", "Password!123", admin_secret)
    contable_h = _login_headers(client, "contable_cfg", "Password!123", contable_secret)
    vendedor_h = _login_headers(client, "vendedor_cfg", "Password!123", vendedor_secret)

    # Vendedor cannot edit config
    assert (
        client.patch(
            "/admin/config",
            headers=vendedor_h,
            json={"uvt_value_cop": "50000.00"},
        ).status_code
        == 403
    )

    # Contable can edit UVT fields, but not company NIT
    assert (
        client.patch(
            "/admin/config",
            headers=contable_h,
            json={"nit": "901999888-7"},
        ).status_code
        == 403
    )
    contable_ok = client.patch(
        "/admin/config",
        headers=contable_h,
        json={"uvt_value_cop": "52000.00", "max_uvt_consumidor_final": "6.00"},
    )
    assert contable_ok.status_code == 200
    assert Decimal(str(contable_ok.json()["uvt_value_cop"])) == Decimal("52000.00")

    # Administrador updates UVT, max_uvt_consumidor_final, nit, address, email
    admin_ok = client.put(
        "/admin/config",
        headers=admin_h,
        json={
            "uvt_value_cop": "51500.00",
            "max_uvt_consumidor_final": "5.00",
            "nit": "901234567-8",
            "address": "Carrera 7 # 12-34, Bogota",
            "email": "dian@empresamz.co",
        },
    )
    assert admin_ok.status_code == 200
    cfg = admin_ok.json()
    assert NEVER_EXPOSE_CONFIG_FIELDS.isdisjoint(cfg.keys())
    assert cfg["nit"] == "901234567-8"
    assert cfg["address"] == "Carrera 7 # 12-34, Bogota"
    assert cfg["email"] == "dian@empresamz.co"
    assert Decimal(str(cfg["uvt_value_cop"])) == Decimal("51500.00")
    assert Decimal(str(cfg["max_uvt_consumidor_final"])) == Decimal("5.00")


# ---------------------------------------------------------------------------
# 4. Sales Invariants (RN-02, RN-03, RN-04, RN-05, RN-07) & Siigo Integration
# ---------------------------------------------------------------------------


def test_sales_invariants_siigo_pdf_idempotency_and_ownership(
    env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify partial multi-stone sale, RN-03 mismatch, RN-04 IVA 19%, RN-05 UVT, PDF & RN-07."""
    client, session_factory = env
    admin_secret = pyotp.random_base32()
    vendedor1_secret = pyotp.random_base32()
    vendedor2_secret = pyotp.random_base32()

    _seed_user(
        session_factory,
        username="admin_sale",
        password="Password!123",
        role="Administrador",
        totp_secret=admin_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_1",
        password="Password!123",
        role="Vendedor",
        totp_secret=vendedor1_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_2",
        password="Password!123",
        role="Vendedor",
        totp_secret=vendedor2_secret,
        totp_enabled=True,
    )

    admin_h = _login_headers(client, "admin_sale", "Password!123", admin_secret)
    v1_h = _login_headers(client, "vendedor_1", "Password!123", vendedor1_secret)
    v2_h = _login_headers(client, "vendedor_2", "Password!123", vendedor2_secret)

    # Box with 3 stones, 2.35 ct, 100,000 COP/ct
    box_code = f"MZ-MULTI-{uuid.uuid4().hex[:6]}"
    _create_box_via_api(
        client,
        admin_h,
        box_code=box_code,
        carats="2.35",
        stones=3,
        price_per_carat_cop="100000.00",
    )

    # 4a. Partial sale: 1 stone, 0.80 ct to Consumidor Final (total = 95,200 < 248,995)
    inv_1 = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "customer_identification": "222222222222",
            "items": [{"box_code": box_code, "sold_carats": "0.80", "sold_stones": 1}],
        },
    )
    assert inv_1.status_code == 201, f"Partial sale failed: {inv_1.status_code} {inv_1.text}"
    inv_1_data = inv_1.json()
    assert Decimal(str(inv_1_data["subtotal_cop"])) == Decimal("80000.00")
    assert Decimal(str(inv_1_data["iva_cop"])) == Decimal("15200.00")
    assert Decimal(str(inv_1_data["total_cop"])) == Decimal("95200.00")
    assert inv_1_data["status"] == "EMITTED"
    assert inv_1_data["dian_cufe"]

    # Check remaining box stock: 2 stones, 1.55 ct
    box_after_1 = client.get(f"/inventory/boxes/{box_code}", headers=v1_h).json()
    assert box_after_1["stock_stones"] == 2
    assert Decimal(str(box_after_1["stock_carats"])) == Decimal("1.55")

    # 4b. RN-03: Sell 1 stone (0.70 ct) -> 1 stone (0.85 ct), then reject last stone with 0.80 ct
    inv_2 = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "customer_identification": "222222222222",
            "items": [{"box_code": box_code, "sold_carats": "0.70", "sold_stones": 1}],
        },
    )
    assert inv_2.status_code == 201

    bad_last_stone = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "customer_identification": "222222222222",
            "items": [{"box_code": box_code, "sold_carats": "0.80", "sold_stones": 1}],
        },
    )
    assert bad_last_stone.status_code == 400
    assert "RN-03" in bad_last_stone.json()["detail"]

    # 4c. RN-05: Reject Consumidor Final 222222222222 when total >= max_uvt * uvt (248,995 COP)
    high_box = f"MZ-HIGH-{uuid.uuid4().hex[:6]}"
    _create_box_via_api(
        client,
        admin_h,
        box_code=high_box,
        carats="2.00",
        stones=2,
        price_per_carat_cop="300000.00",
    )
    cf_blocked = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "customer_identification": "222222222222",
            "items": [{"box_code": high_box, "sold_carats": "1.00", "sold_stones": 1}],
        },
    )
    assert cf_blocked.status_code == 400
    assert "RN-05" in cf_blocked.json()["detail"]

    # 4d. Full identified customer + Siigo emission + PDF + Idempotency (RN-07) + Ownership
    cust_nit = f"900{uuid.uuid4().hex[:6]}"
    cust_resp = client.post(
        "/customers",
        headers=v1_h,
        json={
            "identification": cust_nit,
            "id_type": "31",
            "branch_office": 0,
            "name": "Joyeria Esmeralda Real SAS",
            "email": "compras@esmeraldareal.co",
        },
    )
    assert cust_resp.status_code == 201
    customer_id = cust_resp.json()["id"]

    idem_key = str(uuid.uuid4())
    sale_payload = {
        "customer_id": customer_id,
        "items": [{"box_code": high_box, "sold_carats": "1.00", "sold_stones": 1}],
    }
    inv_3 = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": idem_key},
        json=sale_payload,
    )
    assert inv_3.status_code == 201
    inv_3_data = inv_3.json()
    assert Decimal(str(inv_3_data["subtotal_cop"])) == Decimal("300000.00")
    assert Decimal(str(inv_3_data["iva_cop"])) == Decimal("57000.00")
    assert Decimal(str(inv_3_data["total_cop"])) == Decimal("357000.00")

    # Retry with same Idempotency-Key returns same invoice without double-deducting stock
    inv_3_retry = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": idem_key},
        json=sale_payload,
    )
    assert inv_3_retry.status_code == 201
    assert inv_3_retry.json()["id"] == inv_3_data["id"]
    assert inv_3_retry.json()["siigo_invoice_id"] == inv_3_data["siigo_invoice_id"]

    high_box_after = client.get(f"/inventory/boxes/{high_box}", headers=v1_h).json()
    assert high_box_after["stock_stones"] == 1
    assert Decimal(str(high_box_after["stock_carats"])) == Decimal("1.00")

    # Same Idempotency-Key with different payload -> 409 Conflict
    inv_3_conflict = client.post(
        "/invoices",
        headers={**v1_h, "Idempotency-Key": idem_key},
        json={
            "customer_id": customer_id,
            "items": [{"box_code": high_box, "sold_carats": "0.50", "sold_stones": 1}],
        },
    )
    assert inv_3_conflict.status_code == 409

    # Download PDF from Siigo mock
    pdf_resp = client.get(f"/invoices/{inv_3_data['id']}/pdf", headers=v1_h)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-1.4")

    # Ownership check: vendedor_2 cannot view or download vendedor_1's invoice
    assert client.get(f"/invoices/{inv_3_data['id']}", headers=v2_h).status_code == 403
    assert client.get(f"/invoices/{inv_3_data['id']}/pdf", headers=v2_h).status_code == 403


# ---------------------------------------------------------------------------
# 5. Credit Note Reversal & Invoice Immutability (RN-06)
# ---------------------------------------------------------------------------


def test_credit_note_reversal_restores_stock_and_blocks_delete_or_double_cn(
    env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify Credit Note re-enters GemBox stock, blocks DELETE /invoices/{id} and double CN."""
    client, session_factory = env
    admin_secret = pyotp.random_base32()
    contable_secret = pyotp.random_base32()
    vendedor_secret = pyotp.random_base32()

    _seed_user(
        session_factory,
        username="admin_cn",
        password="Password!123",
        role="Administrador",
        totp_secret=admin_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="contable_cn",
        password="Password!123",
        role="Contable",
        totp_secret=contable_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_cn",
        password="Password!123",
        role="Vendedor",
        totp_secret=vendedor_secret,
        totp_enabled=True,
    )

    admin_h = _login_headers(client, "admin_cn", "Password!123", admin_secret)
    contable_h = _login_headers(client, "contable_cn", "Password!123", contable_secret)
    vendedor_h = _login_headers(client, "vendedor_cn", "Password!123", vendedor_secret)

    box_code = f"MZ-CN-{uuid.uuid4().hex[:6]}"
    _create_box_via_api(
        client,
        admin_h,
        box_code=box_code,
        carats="2.00",
        stones=2,
        price_per_carat_cop="100000.00",
    )

    inv_resp = client.post(
        "/invoices",
        headers={**vendedor_h, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "customer_identification": "222222222222",
            "items": [{"box_code": box_code, "sold_carats": "0.90", "sold_stones": 1}],
        },
    )
    assert inv_resp.status_code == 201
    invoice_id = inv_resp.json()["id"]

    # DELETE /invoices/{id} is not allowed (RN-06)
    del_resp = client.delete(f"/invoices/{invoice_id}", headers=admin_h)
    assert del_resp.status_code == 405

    # Vendedor cannot issue Credit Note (403)
    cn_vend = client.post(
        "/credit-notes",
        headers={**vendedor_h, "Idempotency-Key": str(uuid.uuid4())},
        json={"invoice_id": invoice_id, "reason_code": "1"},
    )
    assert cn_vend.status_code == 403

    # Contable issues Credit Note -> restores GemBox stock & marks invoice REVERSED
    cn_resp = client.post(
        "/credit-notes",
        headers={**contable_h, "Idempotency-Key": str(uuid.uuid4())},
        json={"invoice_id": invoice_id, "reason_code": "1", "observations": "Devolucion cliente"},
    )
    assert cn_resp.status_code == 201, f"Credit note failed: {cn_resp.status_code} {cn_resp.text}"
    assert cn_resp.json()["invoice_id"] == invoice_id

    box_restored = client.get(f"/inventory/boxes/{box_code}", headers=admin_h).json()
    assert box_restored["stock_stones"] == 2
    assert Decimal(str(box_restored["stock_carats"])) == Decimal("2.00")
    assert box_restored["sold_stones"] == 0
    assert Decimal(str(box_restored["sold_carats"])) == Decimal("0.00")

    inv_after = client.get(f"/invoices/{invoice_id}", headers=admin_h).json()
    assert inv_after["status"] == "REVERSED"

    # Second Credit Note on same invoice with new Idempotency-Key is blocked (409)
    double_cn = client.post(
        "/credit-notes",
        headers={**admin_h, "Idempotency-Key": str(uuid.uuid4())},
        json={"invoice_id": invoice_id, "reason_code": "1"},
    )
    assert double_cn.status_code == 409


# ---------------------------------------------------------------------------
# 6. CSV Import (224_data.csv format)
# ---------------------------------------------------------------------------


def test_csv_import_normalizes_1_2_iva_and_reports_anomalies(
    env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify 224_data.csv import normalizes 1.2 -> 19% IVA and reports anomalies cleanly."""
    client, session_factory = env
    admin_secret = pyotp.random_base32()
    vendedor_secret = pyotp.random_base32()

    _seed_user(
        session_factory,
        username="admin_csv",
        password="Password!123",
        role="Administrador",
        totp_secret=admin_secret,
        totp_enabled=True,
    )
    _seed_user(
        session_factory,
        username="vendedor_csv",
        password="Password!123",
        role="Vendedor",
        recepcion_habilitada=False,
        totp_secret=vendedor_secret,
        totp_enabled=True,
    )

    admin_h = _login_headers(client, "admin_csv", "Password!123", admin_secret)
    vendedor_h = _login_headers(client, "vendedor_csv", "Password!123", vendedor_secret)

    valid_code = f"CSV-OK-{uuid.uuid4().hex[:6]}"
    bad_stock_code = f"CSV-BAD1-{uuid.uuid4().hex[:6]}"
    bad_rn03_code = f"CSV-BAD2-{uuid.uuid4().hex[:6]}"

    csv_content = (
        "box_code,initial_carats,initial_stones,sold_carats,sold_stones,"
        "price_per_carat_cop,iva_factor,shape,treatment,dimensions\n"
        f"{valid_code},5.00,4,1.00,1,150000.00,1.2,Esmeralda,Natural,7x5x3\n"
        f"{bad_stock_code},2.00,2,2.50,1,100000.00,1.2,Esmeralda,Natural,5x4x3\n"
        f"{bad_rn03_code},1.00,1,0.50,1,100000.00,0.19,Esmeralda,Natural,4x4x2\n"
    ).encode()

    # Vendedor without recepcion_habilitada cannot import CSV
    forbidden_csv = client.post(
        "/inventory/import-csv",
        headers=vendedor_h,
        files={"file": ("224_data.csv", csv_content, "text/csv")},
    )
    assert forbidden_csv.status_code == 403

    # Administrador imports CSV: 1 valid (1.2 corrected to 0.19), 2 anomalies reported
    resp = client.post(
        "/inventory/import-csv",
        headers=admin_h,
        files={"file": ("224_data.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 200, f"CSV import failed: {resp.status_code} {resp.text}"
    data = resp.json()
    assert data["imported_count"] == 1
    assert data["corrected_iva_count"] == 1
    assert data["effective_iva_rate"] == "0.19"
    assert len(data["anomalies"]) == 2
    anomaly_codes = {a["box_code"]: a["reason"] for a in data["anomalies"]}
    assert bad_stock_code in anomaly_codes
    assert bad_rn03_code in anomaly_codes

    # Verify valid box persisted and synced with Siigo
    imported_box = client.get(f"/inventory/boxes/{valid_code}", headers=admin_h).json()
    assert Decimal(str(imported_box["stock_carats"])) == Decimal("4.00")
    assert imported_box["stock_stones"] == 3
    assert imported_box["siigo_product_id"] is not None
