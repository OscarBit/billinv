# ADR-NNN: <Short Title of Architectural or Structural Decision>

- **Date:** YYYY-MM-DD
- **Status:** `Proposed` | `Accepted` | `Superseded by ADR-XXX`
- **Track:** `Track 3`
- **Related CR:** `CR-YYYY-NNN`

## 1. Context & Problem Statement
<Describe the technical, domain, security, or data-integrity forces requiring a structural decision.>

## 2. `/grill-me` Findings & Constraints
- **Data Migration Impact:** <How existing records/datasets are migrated safely>
- **Backward Compatibility:** <Impact on downstream consumers, APIs, or reports>
- **Security & Audit Trail:** <RBAC, PII, or append-only requirements>

## 3. Decision Outcome
Chosen option: **"<Option Name>"**, because <justification anchored in DbC, security, and simplicity>.

## 4. Consequences
- **Positive:** <Benefits and invariants strengthened>
- **Negative / Trade-offs:** <Complexity or migration costs accepted>
- **Verification:** <Tests added to `tests/test_invariants.py`>
