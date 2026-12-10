"""Inventory, Micro QR box lookup, RN-08 intake receipts, and CSV importer."""

from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import GemBox, InventoryReceipt, User
from backend.security import (
    get_current_user,
    require_inventory_intake,
    require_roles,
    serialize_entity,
)
from backend.siigo_client import SiigoClient, get_siigo_client

router = APIRouter(prefix="/inventory", tags=["inventory"])


class BoxUpdateRequest(BaseModel):
    """Update GemBox attributes (Contable: price_per_carat_cop only; Admin: rw fields)."""

    price_per_carat_cop: Decimal | None = Field(default=None, ge=Decimal("0"))
    shape: str | None = Field(default=None, min_length=1, max_length=80)
    treatment: str | None = Field(default=None, min_length=1, max_length=80)
    dimensions: str | None = Field(default=None, max_length=80)


class InventoryReceiptCreateRequest(BaseModel):
    """Payload for POST /inventory/receipts (gated by RN-08)."""

    box_code: str = Field(min_length=1, max_length=64)
    added_carats: Decimal = Field(gt=Decimal("0"))
    added_stones: int = Field(ge=1)
    price_per_carat_cop: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    shape: str = Field(default="Esmeralda", min_length=1, max_length=80)
    treatment: str = Field(default="Natural", min_length=1, max_length=80)
    dimensions: str = Field(default="", max_length=80)


@router.get("/boxes")
def list_boxes(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    box_code: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    """List GemBox items or filter by exact box_code (returns qr_payload)."""
    stmt = select(GemBox).order_by(GemBox.box_code)
    if box_code is not None:
        stmt = stmt.where(GemBox.box_code == box_code)
    boxes = db.scalars(stmt).all()
    return [serialize_entity("GemBox", b, current_user.role) for b in boxes]


@router.get("/boxes/{box_code}")
def get_box(
    box_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Fetch a single GemBox by box_code."""
    box = db.scalar(select(GemBox).where(GemBox.box_code == box_code))
    if box is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"GemBox '{box_code}' not found",
        )
    return serialize_entity("GemBox", box, current_user.role)


@router.patch("/boxes/{box_code}")
def update_box(
    box_code: str,
    payload: BoxUpdateRequest,
    current_user: Annotated[User, Depends(require_roles("Administrador", "Contable"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Update GemBox pricing/metadata (Contable may only edit price_per_carat_cop)."""
    updates = payload.model_dump(exclude_unset=True)
    if current_user.role == "Contable":
        forbidden = set(updates.keys()) - {"price_per_carat_cop"}
        if forbidden:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Contable cannot modify GemBox fields: {sorted(forbidden)}",
            )

    box = db.scalar(select(GemBox).where(GemBox.box_code == box_code))
    if box is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"GemBox '{box_code}' not found",
        )
    for field, value in updates.items():
        setattr(box, field, value)
    db.commit()
    db.refresh(box)
    return serialize_entity("GemBox", box, current_user.role)


@router.post("/receipts", status_code=status.HTTP_201_CREATED)
async def create_receipt(
    payload: InventoryReceiptCreateRequest,
    current_user: Annotated[User, Depends(require_inventory_intake)],
    db: Annotated[Session, Depends(get_db)],
    siigo_client: Annotated[SiigoClient, Depends(get_siigo_client)],
) -> dict[str, Any]:
    """RN-08: Register new inventory existence (Admin or Vendedor with recepcion_habilitada)."""
    box = db.scalar(select(GemBox).where(GemBox.box_code == payload.box_code).with_for_update())
    if box is None:
        box = GemBox(
            box_code=payload.box_code,
            initial_carats=payload.added_carats,
            initial_stones=payload.added_stones,
            sold_carats=Decimal("0.00"),
            sold_stones=0,
            stock_carats=payload.added_carats,
            stock_stones=payload.added_stones,
            shape=payload.shape,
            treatment=payload.treatment,
            dimensions=payload.dimensions,
            price_per_carat_cop=payload.price_per_carat_cop,
            status="AVAILABLE",
            qr_payload=f"MZ:{payload.box_code}",
        )
        db.add(box)
        db.flush()
    else:
        box.initial_carats = Decimal(box.initial_carats) + payload.added_carats
        box.initial_stones = int(box.initial_stones) + payload.added_stones
        box.stock_carats = Decimal(box.stock_carats) + payload.added_carats
        box.stock_stones = int(box.stock_stones) + payload.added_stones
        if payload.price_per_carat_cop > Decimal("0"):
            box.price_per_carat_cop = payload.price_per_carat_cop
        box.status = "AVAILABLE"

    if box.siigo_product_id is None:
        siigo_product = await siigo_client.ensure_product(
            code=box.box_code,
            name=f"{box.shape} {box.box_code}",
            price_per_carat=Decimal(box.price_per_carat_cop),
            available_quantity=Decimal(box.stock_carats),
        )
        box.siigo_product_id = str(siigo_product["id"])

    receipt = InventoryReceipt(
        box_code=box.box_code,
        added_carats=payload.added_carats,
        added_stones=payload.added_stones,
        created_by=current_user.id,
    )
    db.add(receipt)
    db.commit()
    db.refresh(receipt)
    db.refresh(box)

    return {
        "receipt": serialize_entity("InventoryReceipt", receipt, current_user.role),
        "box": serialize_entity("GemBox", box, current_user.role),
    }


def _pick(row: dict[str, str], *keys: str, default: str = "") -> str:
    lowered = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
    for key in keys:
        if key in lowered and lowered[key] != "":
            return lowered[key]
    return default


def _parse_decimal(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


@router.post("/import-csv")
async def import_csv(
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(require_inventory_intake)],
    db: Annotated[Session, Depends(get_db)],
    siigo_client: Annotated[SiigoClient, Depends(get_siigo_client)],
) -> dict[str, Any]:
    """Import 224_data.csv format, normalize legacy 1.2 IVA factor to 19%, and report anomalies."""
    raw_bytes = await file.read()
    text = raw_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))

    imported_boxes: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    corrected_iva_count = 0

    for row_num, row in enumerate(reader, start=2):
        box_code = _pick(row, "box_code", "codigo", "code", "lote")
        if not box_code:
            anomalies.append({"row": row_num, "box_code": "", "reason": "Missing box_code"})
            continue

        init_carats = _parse_decimal(_pick(row, "initial_carats", "quilates_iniciales", "carats"))
        sold_carats = _parse_decimal(_pick(row, "sold_carats", "quilates_vendidos", default="0"))
        init_stones_raw = _pick(row, "initial_stones", "piedras_iniciales", "stones", default="1")
        sold_stones_raw = _pick(row, "sold_stones", "piedras_vendidas", default="0")
        price_raw = _parse_decimal(
            _pick(row, "price_per_carat_cop", "precio_quilate", "price", default="0")
        )

        if init_carats is None or sold_carats is None or price_raw is None:
            anomalies.append(
                {"row": row_num, "box_code": box_code, "reason": "Invalid decimal value"}
            )
            continue

        try:
            init_stones = int(init_stones_raw)
            sold_stones = int(sold_stones_raw)
        except ValueError:
            anomalies.append(
                {"row": row_num, "box_code": box_code, "reason": "Invalid integer stone count"}
            )
            continue

        if init_carats <= Decimal("0") or init_stones < 1 or price_raw < Decimal("0"):
            anomalies.append(
                {
                    "row": row_num,
                    "box_code": box_code,
                    "reason": "Non-positive initial stock or negative price",
                }
            )
            continue

        if sold_carats < Decimal("0") or sold_stones < 0:
            anomalies.append(
                {"row": row_num, "box_code": box_code, "reason": "Negative sold quantity"}
            )
            continue

        if sold_carats > init_carats or sold_stones > init_stones:
            anomalies.append(
                {
                    "row": row_num,
                    "box_code": box_code,
                    "reason": "sold_carats or sold_stones exceeds initial stock",
                }
            )
            continue

        stock_carats = init_carats - sold_carats
        stock_stones = init_stones - sold_stones
        if (stock_stones == 0 and stock_carats != Decimal("0")) or (
            stock_stones > 0 and stock_carats <= Decimal("0")
        ):
            anomalies.append(
                {
                    "row": row_num,
                    "box_code": box_code,
                    "reason": "RN-03 inconsistency between remaining stones and remaining carats",
                }
            )
            continue

        raw_iva = _pick(row, "iva_factor", "iva", "tax_factor", default="0.19")
        iva_val = _parse_decimal(raw_iva.replace("%", ""))
        if iva_val is not None and iva_val in (Decimal("1.2"), Decimal("1.20"), Decimal("20")):
            corrected_iva_count += 1

        shape = _pick(row, "shape", "forma", default="Esmeralda")
        treatment = _pick(row, "treatment", "tratamiento", default="Natural")
        dimensions = _pick(row, "dimensions", "dimensiones", default="")

        box = db.scalar(select(GemBox).where(GemBox.box_code == box_code))
        if box is None:
            box = GemBox(
                box_code=box_code,
                initial_carats=init_carats,
                initial_stones=init_stones,
                sold_carats=sold_carats,
                sold_stones=sold_stones,
                stock_carats=stock_carats,
                stock_stones=stock_stones,
                shape=shape,
                treatment=treatment,
                dimensions=dimensions,
                price_per_carat_cop=price_raw,
                status="SOLD_OUT" if stock_stones == 0 else "AVAILABLE",
                qr_payload=f"MZ:{box_code}",
            )
            db.add(box)
            db.flush()
        else:
            box.initial_carats = init_carats
            box.initial_stones = init_stones
            box.sold_carats = sold_carats
            box.sold_stones = sold_stones
            box.stock_carats = stock_carats
            box.stock_stones = stock_stones
            box.price_per_carat_cop = price_raw
            box.status = "SOLD_OUT" if stock_stones == 0 else "AVAILABLE"

        if box.siigo_product_id is None and stock_carats > Decimal("0"):
            siigo_product = await siigo_client.ensure_product(
                code=box.box_code,
                name=f"{box.shape} {box.box_code}",
                price_per_carat=price_raw,
                available_quantity=stock_carats,
            )
            box.siigo_product_id = str(siigo_product["id"])

        imported_boxes.append(serialize_entity("GemBox", box, current_user.role))

    db.commit()
    return {
        "imported_count": len(imported_boxes),
        "corrected_iva_count": corrected_iva_count,
        "effective_iva_rate": "0.19",
        "anomalies": anomalies,
        "boxes": imported_boxes,
    }
