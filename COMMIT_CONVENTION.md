# Conventional Commits & Traceability Standard

All commits in **Verispec-OS** and any derived project MUST follow the [Conventional Commits 1.0.0](https://www.conventionalcommits.org/) specification so `CHANGELOG.md`, release notes, and audit trails remain machine-parseable.

---

## 1. Commit Message Structure

```text
<type>(<scope>): <imperative subject in lowercase, max 72 chars>

[optional body: explain WHY the change was made, not just WHAT changed]

[optional footer(s): Refs: CR-YYYY-NNN | ADR-NNN | RN-XX | BREAKING CHANGE: <migration notes>]
```

---

## 2. Allowed Types

| Type | When to Use | Track | Changelog Section |
| :--- | :--- | :--- | :--- |
| **`feat`** | New capability, domain rule (`RN-XX`), skill, or endpoint. | Track 2 / 3 | Features |
| **`fix`** | Bug fix, invariant leak patch, or security vulnerability remediation. | Track 1 / 2 | Bug Fixes |
| **`refactor`** | Code or prompt restructuring with zero external contract change. | Track 1 / 2 | Code Refactoring |
| **`test`** | Adding or hardening `pytest`, `Hypothesis`, or invariant drift tests. | Track 1 / 2 | Verification & Tests |
| **`sec`** | Hardening IAM, RBAC YAML, `.gitignore`, pre-commit hooks, or Docker configs. | Track 2 / 3 | Security Hardening |
| **`docs`** | Updates to `README.md`, `DEVELOPMENT_METHODOLOGY.md`, `ADR-NNN`, or `QUICKSTART.md`. | Track 0–3 | Documentation |
| **`research`** | Literature synthesis, benchmark evaluation, or methodology R&D updates. | Track 2 / 4 | Methodology Research |
| **`chore`** | Dependency bumps (`uv.lock`), CI pipeline tweaks, or repo maintenance. | Track 1 | Maintenance |

---

## 3. Standard Scopes

- **Verispec-OS Framework Scopes:** `kernel`, `skills`, `hooks`, `profiles`, `templates`, `ci`, `security`
- **Downstream Project Scopes:** `api`, `rbac`, `db`, `pipeline`, `ml`, `ui`, `infra`, `contracts`

---

## 4. Examples

### Feature with CR & Business Rule Reference
```text
feat(pipeline): add sample-based bulk lot estimation validator

Implements floor(total_ct / sample_ct) calculation with strict upper-bound
conservation check against initial intake weight.

Refs: CR-2026-008, ADR-008, RN-13
```

### Breaking Structural Change (`!` + `BREAKING CHANGE` footer)
```text
feat(contracts)!: enforce field-level RBAC declaration on all response schemas

BREAKING CHANGE: Unlisted fields in Pydantic *Response models now fail CI
drift checks. Declare all new fields in contracts/domain_contract.yaml.
Refs: ADR-002
```

### Methodology Evolution Commit (From `methodology-researcher` Skill)
```text
research(skills): add clean-context adversarial critic subagent protocol

Synthesizes 2026 multi-agent verification benchmarks showing reduced self-bias
when review agents operate without generator chain-of-thought history.

Refs: ADR-004
```
