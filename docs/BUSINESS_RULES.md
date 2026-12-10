# Canonical Business Rules & Domain Invariants (`RN-XX`) — `billinv` (MZ)

> **Source of Truth:** Every rule listed here MUST have a corresponding automated test or property check in `tests/test_invariants.py`.

---

## 1. Domain Overview & Entity Relationships

**MZ** operates an internal emerald POS and inventory system (`billinv`) integrated with **Siigo API v1** (and a local `siigo-mock` Docker container during development).

```text
[ CompanyConfig (1) ]       [ User (recepcion_habilitada, 2FA) ]
                                 │                  │
                                 │ 1..*             │ 1..*
                                 ▼                  ▼
[ Customer ] 1 ────< * [ Invoice ] 1 ────< * [ InvoiceItem ] * >──── 1 [ GemBox ]
                             │                                              ▲
                             │ 0..*                                         │
                             ▼                                              │
                      [ CreditNote ]                        [ InventoryReceipt ]
```

---

## 2. Invariant Catalog (`RN-01` .. `RN-08`)

### `RN-01`: Contract Coverage & Zero Undeclared Exposure
- **Rule:** Every persisted model field, API response attribute, or tax/config parameter must be explicitly declared in `contracts/domain_contract.yaml` (`fields` or `never_expose`).
- **Verification:** `tests/test_invariants.py::test_contract_schema_sync`

### `RN-02`: Carat & Stone Stock Conservation
- **Rule:** On any sale from a `GemBox`, `0 < sold_carats <= stock_carats` and `1 <= sold_stones <= stock_stones`. Neither `stock_carats` nor `stock_stones` may ever become negative.
- **Verification:** `tests/test_invariants.py::test_rn02_carat_stone_conservation_property`

### `RN-03`: Single-Stone Exact Weight & Remainder Consistency
- **Rule:** Stones in a multi-stone box are not weighed individually until sold, but any sale leaving `remaining_stones == 0` MUST consume `100%` of `stock_carats` (`remaining_carats == 0`), and any sale leaving `remaining_stones > 0` MUST leave `remaining_carats > 0` (cannot invoice `0.4 ct` for a `0.3 ct` single stone).
- **Verification:** `tests/test_invariants.py::test_rn03_single_stone_exact_weight_property`

### `RN-04`: Colombian IVA 19% & Siigo Payment Parity
- **Rule:** All national MZ gemstone sales apply `19%` IVA (`iva = round((subtotal - discount) * 0.19, 2)`), overriding legacy `1.2` spreadsheet factors. For Siigo `POST /v1/invoices`, `sum(payments[].value)` must equal `round(subtotal - discount + iva, 2)` to 2 decimal places.
- **Verification:** `tests/test_invariants.py::test_rn04_iva_19_and_payment_parity_property`

### `RN-05`: UVT Threshold for Consumidor Final (`222222222222`)
- **Rule:** Invoices with `total_cop < max_uvt_consumidor_final * uvt_value_cop` may use Consumidor Final (`222222222222`); invoices at or above that configurable threshold MUST specify a full identified `Customer` (NIT/CC, name, email).
- **Verification:** `tests/test_invariants.py::test_rn05_uvt_consumidor_final_threshold`

### `RN-06`: Immutable Emitted Invoices & Credit Note Reversal
- **Rule:** Once an `Invoice` is stamped/emitted (`EMITTED`), it cannot be edited or hard-deleted (`DELETE`). Reversals or stock returns MUST be executed via `CreditNote` (`POST /v1/credit-notes`).
- **Verification:** `tests/test_invariants.py::test_rn06_invoice_immutability_and_credit_note`

### `RN-07`: Idempotent Siigo Dispatch (`Idempotency-Key`)
- **Rule:** Every `POST /v1/invoices` and `POST /v1/credit-notes` request must attach a unique UUID v4 `Idempotency-Key`; duplicate submissions with the same key must return the original result without creating a second fiscal document or double-deducting stock.
- **Verification:** `tests/test_invariants.py::test_rn07_idempotency_key_uniqueness`

### `RN-08`: Role & `recepcion_habilitada` Gate for Inventory Intake
- **Rule:** Only an `Administrador` or a `Vendedor` with `recepcion_habilitada == True` may register new inventory existence (`InventoryReceipt`). A standard `Vendedor` without that flag or a `Contable` cannot bypass this gate.
- **Verification:** `tests/test_invariants.py::test_rn08_inventory_intake_authorization`

---

## 3. Evolution & Deprecation Policy
- Existing `RN-XX` identifiers are **never** renumbered.
- Modifying or retiring an `RN-XX` rule requires **Track 3** (`/grill-me` + formal `ADR-NNN`).
