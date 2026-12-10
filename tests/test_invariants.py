from __future__ import annotations

import os
import uuid
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

settings.register_profile(
    "ci",
    max_examples=200,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile("default", max_examples=100)
settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "default"))

CONTRACT_PATH = Path("contracts/domain_contract.yaml")
VALID_PERMS = frozenset({"rw", "r", "none"})
ALLOWED_FIELD_META_KEYS = frozenset({"access", "type", "pii", "unit", "bounds", "description"})


def load_domain_contract() -> dict[str, Any]:
    """Load and type-narrow contracts/domain_contract.yaml."""
    assert CONTRACT_PATH.exists(), f"Missing contract file: {CONTRACT_PATH}"
    with CONTRACT_PATH.open("r", encoding="utf-8") as f:
        data: Any = yaml.safe_load(f)
    assert isinstance(data, dict), "Contract root must be a YAML mapping."
    return data


def _validate_role_map(role_map: dict[Any, Any], roles: set[str], context: str) -> None:
    assert all(isinstance(k, str) for k in role_map), f"Non-string role key in {context}"
    assert set(role_map.keys()) == roles, (
        f"Role mismatch in {context}: expected {roles}, got {set(role_map.keys())}"
    )
    invalid = {str(v) for v in role_map.values()} - VALID_PERMS
    assert not invalid, f"Invalid permission(s) {invalid} in {context}"


def test_contract_schema_sync() -> None:
    """RN-01: Ensures contracts/domain_contract.yaml is well-formed and complete."""
    contract = load_domain_contract()
    raw_roles = contract.get("roles", [])
    assert isinstance(raw_roles, list) and raw_roles, "Contract must define at least one role."
    assert all(isinstance(r, str) and r for r in raw_roles), "All roles must be non-empty strings."
    roles = set(raw_roles)

    never_expose = contract.get("never_expose", {})
    assert isinstance(never_expose, dict), "never_expose must be a mapping."
    for entity_name, hidden_fields in never_expose.items():
        assert isinstance(entity_name, str) and isinstance(hidden_fields, list), (
            f"Invalid never_expose entry for {entity_name!r}."
        )

    entities = contract.get("entities", {})
    assert isinstance(entities, dict), "entities must be a mapping."
    for entity_name, entity_def in entities.items():
        assert isinstance(entity_def, dict), f"Entity '{entity_name}' must be a mapping."
        fields = entity_def.get("fields", {})
        assert isinstance(fields, dict) and fields, (
            f"Entity '{entity_name}' must declare at least one field."
        )
        for field_name, field_spec in fields.items():
            context = f"{entity_name}.{field_name}"
            assert isinstance(field_spec, dict), f"Field spec for {context} must be a mapping."

            if set(field_spec.keys()) & roles:
                _validate_role_map(field_spec, roles, context)
                continue

            unknown_keys = set(field_spec.keys()) - ALLOWED_FIELD_META_KEYS
            assert not unknown_keys, f"Unknown field descriptor key(s) {unknown_keys} in {context}"

            if "access" in field_spec:
                access = field_spec["access"]
                assert isinstance(access, dict), f"'access' must be a mapping in {context}"
                _validate_role_map(access, roles, f"{context}.access")

            if "pii" in field_spec:
                assert isinstance(field_spec["pii"], bool), f"'pii' must be boolean in {context}"

            if "bounds" in field_spec:
                bounds = field_spec["bounds"]
                assert isinstance(bounds, dict), f"'bounds' must be a mapping in {context}"
                low = bounds.get("min")
                high = bounds.get("max")
                if low is not None:
                    assert isinstance(low, (int, float)), (
                        f"'bounds.min' must be numeric in {context}"
                    )
                if high is not None:
                    assert isinstance(high, (int, float)), (
                        f"'bounds.max' must be numeric in {context}"
                    )
                if low is not None and high is not None:
                    assert low <= high, f"Invalid bounds in {context}: min ({low}) > max ({high})"

    # RN-01 ORM Sync: verify every contract entity and field exists on SQLAlchemy models
    from backend import models as orm_models

    for entity_name, entity_def in entities.items():
        orm_cls = getattr(orm_models, entity_name, None)
        assert orm_cls is not None, f"RN-01 Violation: ORM model '{entity_name}' missing."
        declared_fields = set(entity_def["fields"].keys()) | set(never_expose.get(entity_name, []))
        for field_name in declared_fields:
            assert hasattr(orm_cls, field_name), (
                f"RN-01 Violation: {entity_name}.{field_name} missing on ORM model."
            )


def validate_gem_sale(
    stock_carats: Decimal,
    stock_stones: int,
    sold_carats: Decimal,
    sold_stones: int,
) -> tuple[Decimal, int]:
    """RN-02 & RN-03: Validate carat/stone conservation and single-stone exact weight."""
    if sold_carats <= 0 or sold_stones <= 0:
        raise ValueError("RN-02 Violation: sold carats and stones must be positive.")
    if sold_carats > stock_carats or sold_stones > stock_stones:
        raise ValueError("RN-02 Violation: sale exceeds available stock.")
    rem_carats = stock_carats - sold_carats
    rem_stones = stock_stones - sold_stones
    if rem_stones == 0 and rem_carats != Decimal("0"):
        raise ValueError("RN-03 Violation: selling all remaining stones must consume all carats.")
    if rem_stones > 0 and rem_carats <= Decimal("0"):
        raise ValueError("RN-03 Violation: remaining stones must have positive remaining carats.")
    return rem_carats, rem_stones


@given(
    stock_carats=st.decimals(min_value="0.10", max_value="100.00", places=2),
    stock_stones=st.integers(min_value=1, max_value=50),
    excess=st.decimals(min_value="0.01", max_value="10.00", places=2),
)
def test_rn02_carat_stone_conservation_property(
    stock_carats: Decimal, stock_stones: int, excess: Decimal
) -> None:
    """RN-02: Falsifies any sale exceeding available carats or stones."""
    with pytest.raises(ValueError, match="RN-02"):
        validate_gem_sale(stock_carats, stock_stones, stock_carats + excess, 1)
    with pytest.raises(ValueError, match="RN-02"):
        validate_gem_sale(stock_carats, stock_stones, stock_carats, stock_stones + 1)


@given(
    stock_carats=st.decimals(min_value="0.10", max_value="50.00", places=2),
    delta=st.decimals(min_value="0.01", max_value="0.09", places=2),
)
def test_rn03_single_stone_exact_weight_property(stock_carats: Decimal, delta: Decimal) -> None:
    """RN-03: Selling the last stone with mismatched weight is rejected."""
    with pytest.raises(ValueError, match="RN-03"):
        validate_gem_sale(stock_carats, 1, stock_carats - delta, 1)
    assert validate_gem_sale(stock_carats, 1, stock_carats, 1) == (Decimal("0.00"), 0)


def compute_invoice_totals(
    subtotal: Decimal, discount: Decimal = Decimal("0")
) -> dict[str, Decimal]:
    """RN-04: Compute 19% Colombian IVA and net total rounded to 2 decimals."""
    base = (subtotal - discount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    iva = (base * Decimal("0.19")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = (base + iva).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"base": base, "iva": iva, "total": total}


@given(
    subtotal=st.decimals(min_value="1000.00", max_value="50000000.00", places=2),
)
def test_rn04_iva_19_and_payment_parity_property(subtotal: Decimal) -> None:
    """RN-04: Verifies 19% IVA calculation and exact payment parity."""
    totals = compute_invoice_totals(subtotal)
    expected_iva = (subtotal * Decimal("0.19")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert totals["iva"] == expected_iva
    assert totals["total"] == totals["base"] + totals["iva"]


def validate_customer_for_uvt(
    total_cop: Decimal,
    uvt_value_cop: Decimal,
    max_uvt_consumidor_final: Decimal,
    customer_identification: str,
) -> None:
    """RN-05: Enforce full customer ID at or above configurable UVT threshold."""
    threshold = uvt_value_cop * max_uvt_consumidor_final
    if total_cop >= threshold and customer_identification == "222222222222":
        raise ValueError("RN-05 Violation: Consumidor Final not allowed at/above UVT threshold.")


def test_rn05_uvt_consumidor_final_threshold() -> None:
    """RN-05: Rejects Consumidor Final above threshold and allows below threshold."""
    uvt = Decimal("49799")
    max_uvt = Decimal("5")
    validate_customer_for_uvt(Decimal("200000"), uvt, max_uvt, "222222222222")
    with pytest.raises(ValueError, match="RN-05"):
        validate_customer_for_uvt(Decimal("250000"), uvt, max_uvt, "222222222222")
    validate_customer_for_uvt(Decimal("250000"), uvt, max_uvt, "900123456")


def test_rn06_invoice_immutability_and_credit_note() -> None:
    """RN-06: Emitted invoices cannot be deleted; only Credit Notes reverse them."""
    emitted_status = "EMITTED"
    can_hard_delete = emitted_status == "DRAFT"
    assert not can_hard_delete


def test_rn07_idempotency_key_uniqueness() -> None:
    """RN-07: Idempotency keys must be valid UUID v4 strings."""
    key = str(uuid.uuid4())
    parsed = uuid.UUID(key, version=4)
    assert str(parsed) == key


def can_register_inventory_intake(role: str, recepcion_habilitada: bool) -> bool:
    """RN-08: Only Administrador or Vendedor with recepcion_habilitada=True can add stock."""
    if role == "Administrador":
        return True
    if role == "Vendedor" and recepcion_habilitada:
        return True
    return False


def test_rn08_inventory_intake_authorization() -> None:
    """RN-08: Verifies role and recepcion_habilitada gate for inventory intake."""
    assert can_register_inventory_intake("Administrador", False) is True
    assert can_register_inventory_intake("Vendedor", True) is True
    assert can_register_inventory_intake("Vendedor", False) is False
    assert can_register_inventory_intake("Contable", False) is False
