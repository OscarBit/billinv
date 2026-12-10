---
name: sr-critic-reviewer
description: Adversarial Principal Engineer audit executed in a clean context window before implementation and before merge.
---
# Senior Critic Reviewer (Clean-Context Gate)

## Execution Rule
Run this audit in a **fresh subagent/context window** receiving ONLY:
1. `PLAN.md` (and `ADR-NNN.md` if Track 3)
2. `docs/BUSINESS_RULES.md`
3. `contracts/domain_contract.yaml`
4. Active `.agent/skills/profile-*/SKILL.md` (if a domain profile applies)
5. `git diff` (during post-implementation review)

## 6-Point Adversarial Audit Checklist
Reject the plan/diff (`STATUS: REJECTED`) if ANY check fails:
1. **Contract & Exposure Boundaries:** Are new fields, schemas, or permissions explicitly declared in `contracts/domain_contract.yaml`? For `profile-web-api`, verify OWASP API1/API3 (ownership checks + server-side `403`).
2. **Domain & Profile Invariants (`RN-XX`):** Does the plan/diff uphold all `RN-XX` rules and active profile invariants (e.g., `RN-DS-01` anti-leakage, `RN-SCI-02` SI units, `RN-DE-02` PII masking, `RN-SEC-01` least privilege)?
3. **Hidden Destructive Changes:** Does the diff drop/rename fields, weaken tests/hooks, or alter types without an approved Track 3 ADR?
4. **Concurrency, Idempotency & ACID Integrity:** For stateful mutations (`profile-web-api` / `profile-data-eng`), are multi-step writes atomic (`with_for_update()` / `MERGE`) and race-free?
5. **DRY & Architectural Fit:** Does this duplicate existing services/helpers or introduce unnecessary abstractions?
6. **Falsifiable TDD Criteria:** Are the proposed tests concrete enough to fail before implementation?

## Output Format
Return **ONLY**:
- **Verdict:** `APPROVED` or `REJECTED`
- **Findings (if any):** Numbered list citing `[Severity: Critical/High/Medium]`, exact file/rule violated, and required fix.
