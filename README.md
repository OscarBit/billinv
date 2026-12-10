# `billinv` — Empresa MZ

> **Sistema POS Micro QR, control de inventario por quilates/piedras y facturación electrónica DIAN vía Siigo API v1 para Empresa MZ.**

---

## 1. Arquitectura y Stack

- **Backend (`billinv` — Hito 2):** Python 3.11+ / FastAPI, PostgreSQL, autenticación interna con **2FA Google Authenticator (TOTP)**, RBAC por campo y sincronización transaccional con Siigo API v1.
- **Frontend (`billinv` — Hito 3):** React + Vite + Tailwind CSS, estética esmeralda sobria, lectura **Micro QR en vivo** por cámara y modales de confirmación explícitos.
- **Simulador Local (`siigo_mock` — Hito 1):** Clon dockerizable de **Siigo API v1** en FastAPI (`http://127.0.0.1:8001`) para pruebas locales sin emitir documentos reales ante la DIAN.

---

## 2. Levantar `siigo-mock` con Docker Compose

```bash
docker compose up --build -d siigo-mock
```

- Healthcheck: `http://127.0.0.1:8001/health`
- Variables de entorno opcionales: `SIIGO_MOCK_USER`, `SIIGO_MOCK_ACCESS_KEY`, `SIIGO_MOCK_JWT_SECRET`.

---

## 3. Verificación Local (Calidad, Contratos e Invariantes)

```bash
# Instalar/sincronizar dependencias
uv sync

# Suite de invariantes, gobernanza y pruebas funcionales de siigo-mock
HYPOTHESIS_PROFILE=ci uv run pytest tests/ -v

# Linter, formato y tipado estricto
uv run ruff check . && uv run ruff format --check . && uv run mypy . --strict
```

---

## 4. Gobernanza y Documentación (`Verispec-OS`)

- Constitución de ingeniería y perfiles activos: [`AGENTS.md`](./AGENTS.md)
- Reglas de negocio e invariantes (`RN-01`..`RN-08`): [`docs/BUSINESS_RULES.md`](./docs/BUSINESS_RULES.md)
- Contrato RBAC y esquema de entidades: [`contracts/domain_contract.yaml`](./contracts/domain_contract.yaml)
- Acta fundacional de arquitectura: [`docs/adr/ADR-001-project-charter.md`](./docs/adr/ADR-001-project-charter.md)
- Convención de commits: [`COMMIT_CONVENTION.md`](./COMMIT_CONVENTION.md)
