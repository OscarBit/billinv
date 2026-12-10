# Verispec-OS: Engineering Governance & Multi-Domain Playbook

> **Version:** 2.0.0 | **Paradigm:** Spec-Driven Development (SDD) + Design by Contract (DbC) + Falsifiable Verification

---

## 1. Core Architectural Philosophy

**Verispec-OS** replaces ad-hoc prompting ("vibe coding") with a deterministic engineering harness. Its core thesis is simple: **LLMs are probabilistic generators; production systems require deterministic verification.**

1. **Progressive Context Disclosure:** `AGENTS.md` stays under 120 lines as a routing map. Domain rules, stack patterns, and review protocols live in modular `.agent/skills/*/SKILL.md` files loaded only when needed, preventing context rot.
2. **Blast-Radius Routing (5-Track Pipeline):** Tasks are classified by risk and state mutation before execution—eliminating bureaucracy on read-only queries while enforcing strict architectural interviews on breaking changes.
3. **Adversarial Clean-Context Review:** Plans and code diffs are audited by an isolated `sr-critic-reviewer` subagent that never shared the generator's reasoning trace, eliminating confirmation bias.
4. **Executable Contracts & Drift Checks:** Domain invariants (`RN-XX`) and field/schema access matrices (`contracts/domain_contract.yaml`) are enforced by automated tests (`tests/test_invariants.py`) and OS-level Git hooks (`.agent/git-hooks/pre-commit`).

---

## 2. The 5-Track Execution Pipeline

| Track | Trigger Condition | Governance & Verification Flow |
| :--- | :--- | :--- |
| **Track 0: Read-Only** | Questions, code explanations, data/literature audits. | Direct response using read-only tools. Zero `PLAN.md` or changelog overhead. |
| **Track 1: Surgical Fix** | Bugfix or chore touching `<3` files with zero schema, RBAC, or `RN-XX` impact. | Write failing regression test (`Red`) -> patch (`Green`) -> run checks -> conventional commit. |
| **Track 2: Standard Deliverable** | Additive feature, pipeline, model experiment, or report compatible with existing `RN-XX`. | `spec-translator` (`PLAN.md`) -> `sr-critic-reviewer` -> TDD/Validation -> `close-and-verify`. |
| **Track 3: Structural / High-Risk** | Drops/renames columns or routes, alters `RN-XX`, weakens RBAC/IAM, or changes baselines. | **HARD STOP:** Mandatory `/grill-me` interview -> `docs/adr/ADR-NNN.md` -> `sr-critic-reviewer` -> TDD -> `close-and-verify`. |
| **Track 4: R&D Spike** | Exploratory prototype, algorithm benchmark, or UI sandbox. | Isolated inside `spikes/` or a separate `git worktree`. Must be rewritten via Track 2/3 to merge into `main`. |

---

## 3. Domain Invariants (`RN-XX`) & Contracts

Every non-negotiable domain rule is assigned an immutable identifier (`RN-01`, `RN-02`, ...) in `docs/BUSINESS_RULES.md` and backed by:
1. **Declarative Contract (`contracts/domain_contract.yaml`):** Defines roles, field-level permissions (`rw`, `r`, `none`), `never_expose` secrets, dataset schemas, or numerical bounds.
2. **Automated Drift & Property Tests (`tests/test_invariants.py`):** Verifies 100% alignment between code/schemas and `domain_contract.yaml`, and uses `Hypothesis` property-based testing to falsify invariants across thousands of randomized edge cases.

---

## 4. Language-Agnostic Verification Matrix

The Verispec-OS governance kernel (`AGENTS.md`, 5-Track Router, `sr-critic-reviewer`, `domain_contract.yaml`, `pre-commit`) is **language-agnostic**. Teams adopting Verispec-OS for non-Python repositories can either:
1. **Keep the Python Governance Sidecar:** Retain `uv` + `pytest` solely to validate `contracts/domain_contract.yaml` and `RN-XX` rules alongside native app CI commands.
2. **Swap to Native Tooling at Bootstrap:** Replace `tests/test_invariants.py` and `.github/workflows/ci.yml` with your stack's native equivalents:

| Ecosystem | Property-Based Tests | Lint & Format | Static Types | Dependency Audit |
| :--- | :--- | :--- | :--- | :--- |
| **Python *(Default)*** | `pytest` + `Hypothesis` | `ruff check` + `ruff format --check` | `mypy --strict` | `pip-audit` |
| **TypeScript / JS** | `vitest` + `fast-check` | `eslint` + `prettier` / `biome` | `tsc --noEmit` (`strict: true`) | `npm audit` / `pnpm audit` |
| **Go** | `go test` + `rapid` / `testing/quick` | `golangci-lint` + `gofmt` | `go vet` / `staticcheck` | `govulncheck ./...` |
| **Rust** | `cargo test` + `proptest` | `cargo clippy -- -D warnings` + `cargo fmt --check` | `rustc` | `cargo audit` |
| **Java / Kotlin** | `JUnit 5` + `jqwik` | `Spotless` / `ktlint` | `javac` / `kotlinc` + `ErrorProne` | `OWASP Dependency-Check` |
| **C# / .NET** | `xUnit` + `FsCheck` | `dotnet format --verify-no-changes` | `dotnet build /warnaserror` | `dotnet list package --vulnerable` |

---

## 5. Continuous Evolution (`methodology-researcher`)

Verispec-OS is designed to evolve alongside frontier AI research. Invoke the `methodology-researcher` skill periodically to audit the framework against new empirical benchmarks in agent orchestration, formal verification, and security, logging adopted improvements in `CHANGELOG.md` and `docs/adr/`.
