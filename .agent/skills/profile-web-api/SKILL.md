---
name: profile-web-api
description: Enforces field-level RBAC, OWASP API security, ACID transactions, and contract drift checks for FastAPI/React applications.
---
# Web & API Application Profile

## Mandatory Invariants (`RN-WEB`)
1. **Server-Side Field RBAC (`RN-WEB-01`):** Every ORM model column and Pydantic `*Response` field MUST be declared in `contracts/domain_contract.yaml` (`rw`, `r`, or `none`) or `never_expose`. Frontend hiding is never a security boundary.
2. **OWASP API1/API3 Enforcement (`RN-WEB-02`):** Every resource lookup by ID must verify object-level ownership/role authorization before returning data or mutating state.
3. **ACID & Concurrency Safety (`RN-WEB-03`):** Financial, inventory, and status-transition endpoints must execute inside atomic transactions with row-level locking (`with_for_update()`) to prevent race conditions.
4. **Hardened Containers (`RN-WEB-04`):** Docker images must run as non-root users, drop Linux capabilities (`--cap-drop=ALL`), and never embed secrets in `VITE_*` build arguments.
