# ADR-001: Project Charter & Architecture for `billinv` (Empresa MZ)

- **Date:** 2026-12-09
- **Status:** `Accepted`
- **Track:** `Track 3`
- **Related CR:** `CR-2026-001` (Bootstrap)

## 1. Context & Problem Statement
Empresa **MZ** operates in the Colombian precious stones (emerald) sector with high counter turnover and two inventory dynamics: high-volume boxes and high-value multi-stone or single-stone boxes tracked by carats (`ct`), stone count (`# Piedras`), shape, treatment, dimensions, and price per carat. MZ requires an internal, fast, dockerizable web application (`billinv`) to:
1. Scan **Micro QR** labels via live camera stream and immediately display box details and a reproducible QR.
2. Emit **DIAN electronic invoices** via **Siigo API v1** (`POST /v1/invoices`), deducting stock atomically without exposing salespeople to Siigo Nube.
3. Support a separate **Inventory Intake** ("Nueva Existencia") screen, **Admin** management (users, Google Authenticator 2FA, `recepcion_habilitada` permission, company fiscal/NIT/UVT parameters), and explicit confirmation modals on all critical actions.
4. Provide a local **`siigo-mock`** Docker container replicating Siigo API v1 so end-to-end development and non-trivial functional tests run safely without emitting real DIAN documents.

## 2. `/grill-me` Findings & Constraints
- **Data Migration & Legacy Fixes:** Initial inventory (`224_data.csv`) uses a `1.2` multiplier for IVA; `billinv` enforces Colombian **19% IVA** (`RN-04`) and validates/flags legacy anomalies (e.g., boxes where historical sold carats exceed initial carats).
- **Multi-Stone Box Selling Rule:** Boxes are not pre-weighed per stone; salespeople specify both `sold_stones` and the weighed `sold_carats` at the counter, subject to strict conservation (`RN-02`) and single-stone/last-stone weight consistency (`RN-03`).
- **DIAN Consumidor Final & UVT:** Below `max_uvt_consumidor_final * uvt_value_cop`, invoices may use Consumidor Final (`222222222222`); at or above, full customer identification is mandatory (`RN-05`). Both values and MZ fiscal data are editable by Admin.
- **Security & Audit Trail:** Internal-only access, mandatory TOTP 2FA (Google Authenticator), server-side field RBAC (`Administrador`, `Contable`, `Vendedor` + `recepcion_habilitada`), `Idempotency-Key` on Siigo writes (`RN-07`), and append-only emitted invoices reversed only via Credit Notes (`RN-06`).

## 3. Decision Outcome
Chosen option: **Decoupled Python/FastAPI Backend + React/Vite/Tailwind Frontend + Dockerized `siigo-mock`**, because:
- **FastAPI + Python** natively shares the Verispec-OS verification kernel (`uv`, `pytest`, `Hypothesis`, `ruff`, `mypy --strict`) and excels at synchronous/async Siigo API orchestration (`>= 120s` DIAN timeouts, `Decimal` precision, PostgreSQL row-level locking).
- **React + Vite + Tailwind** delivers a sober, emerald-inspired, responsive SPA with first-class live camera Micro QR scanning (`getUserMedia` + ZXing/html5-qrcode) and snappy POS confirmation modals, while keeping backend API contracts strictly decoupled.
- **`siigo-mock` Container** enables deterministic, non-trivial functional testing of all Siigo endpoints (`/auth`, `/v1/products`, `/v1/customers`, `/v1/invoices`, `/v1/credit-notes`, catalogs) and error/rejection paths.

## 4. Consequences
- **Positive:** Zero risk of accidental DIAN emissions during development; 100% contract-checked RBAC and financial/carat invariants; clean separation of UI and accounting API.
- **Negative / Trade-offs:** Maintaining two build toolchains (Python `uv` + Node `vite`) and keeping `siigo-mock` aligned with Siigo API v1 schemas.
- **Verification:** `tests/test_invariants.py` (`RN-01`..`RN-08` + Hypothesis property tests) and `tests/test_kernel_governance.py`.
