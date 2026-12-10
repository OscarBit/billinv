---
name: profile-co-tax-dian
description: Enforces Colombian DIAN electronic invoicing, 19% IVA, UVT Consumidor Final thresholds, Siigo API v1 rules, and accounting source-of-truth invariants.
---
# Colombian Tax, Accounting & DIAN Profile (`billinv` / MZ)

## Mandatory Invariants (`RN-CO`)
1. **Siigo Accounting Source of Truth (`RN-CO-01`):** Siigo Nube is the canonical accounting ledger. `billinv` never alters stock arbitrarily; sales deduct stock via `POST /v1/invoices` (`stock_control: true`), and returns/cancellations use `POST /v1/credit-notes` (never `DELETE`).
2. **Colombian IVA 19% (`RN-CO-02`):** All MZ gemstone sales are taxed at 19% IVA unless explicitly overridden by a future legal rule. Legacy spreadsheet `1.2` factors must be corrected to `1.19` on ingestion/calculation.
3. **UVT Threshold for Consumidor Final (`RN-CO-03`):** Below the configurable DIAN threshold (`max_uvt_consumidor_final * uvt_value_cop`), invoices may use Consumidor Final (`222222222222`); at or above that threshold, full customer identification (NIT/CC, name, email) is mandatory. Both `uvt_value_cop` and `max_uvt_consumidor_final` must be editable via Admin UI.
4. **Invoice Payment Parity (`RN-CO-04`):** `sum(payments[].value)` must equal exact invoice net total (`subtotal - discount + iva_19%`, rounded to 2 decimals); `price` supports up to 6 decimals.
5. **Idempotency & DIAN Timeouts (`RN-CO-05`):** Every `POST /v1/invoices` and `POST /v1/credit-notes` call must send a unique `Idempotency-Key` (UUID v4) and support `>= 120s` timeouts for synchronous DIAN stamping.
