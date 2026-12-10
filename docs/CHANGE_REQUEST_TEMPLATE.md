# CR-YYYY-NNN: <Short Imperative Title>

- **Track:** `Track 2 (Additive)` | `Track 3 (Structural - Requires /grill-me + ADR-NNN)`
- **Status:** `Draft` | `Critic-Approved` | `Verified`
- **Related ADR:** `None` | `docs/adr/ADR-NNN-<slug>.md`

## 1. Objective & Scope
- **Problem / Need:** <1-2 sentences describing the business, data, or technical requirement>
- **In Scope:** <Exact endpoints, pipelines, models, UI views, or documents touched>
- **Out of Scope:** <Explicit boundaries to prevent scope creep>

## 2. Contract & Domain Impact
- **Business Rules (`RN-XX`):** <List affected `RN-XX` or new `RN-NN` invariant>
- **Contract (`contracts/domain_contract.yaml`):** <New fields, schemas, permissions (`rw`/`r`/`none`), or bounds>
- **Data Migration / Backward Compatibility:** <None | Idempotent migration strategy>

## 3. Verifiable Acceptance Criteria (TDD / Validation)
- [ ] **Red Test 1 (Happy Path):** `<test_file>::<test_name>` asserts expected contract.
- [ ] **Red Test 2 (Invariant / Security):** `<test_file>::<test_name>` asserts rejection (`403`/`422`/`ValueError`) on violation.
- [ ] **Property / Edge Case:** Handles `0`, `null`, negative values, empty inputs, and concurrent state transitions.
