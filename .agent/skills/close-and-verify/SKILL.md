---
name: close-and-verify
description: Enforces Definition of Done, runs all verification suites, synchronizes docs, and prepares conventional commits.
---
# Close & Verify Protocol (Definition of Done)

Before concluding any Track 2 or Track 3 task, verify every gate in sequence:

1. **Full Test & Invariant Suite:** Execute `uv run pytest tests/ -v` (including `tests/test_invariants.py`) and any domain/frontend test suites. Zero failures allowed.
2. **Static Analysis & Security Scan:** Run linters (`ruff`, `mypy`, `eslint`), dependency audits (`pip-audit`, `npm audit`), and `bash .agent/git-hooks/pre-commit`.
3. **Documentation Sync:**
   - Update `docs/BUSINESS_RULES.md` if any `RN-XX` invariant was added or modified.
   - Update `CHANGELOG.md` under `[Unreleased]` following Keep a Changelog format.
4. **Conventional Commit & Ephemeral Cleanup:**
   - Stage changes and commit following `COMMIT_CONVENTION.md` referencing `CR-YYYY-NNN` and/or `ADR-NNN` (keep `PLAN.md` present during commit so `[GOV-01]` passes).
   - Remove or archive ephemeral `PLAN.md` immediately after `git commit` succeeds.
