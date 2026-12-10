---
name: spec-translator
description: Translates user requests into Track 2/3 specs (PLAN.md / CR) and enforces /grill-me on structural changes.
---
# Spec Translator & /grill-me Protocol

## Step 1: Blast-Radius Audit
Inspect `docs/BUSINESS_RULES.md` and `contracts/domain_contract.yaml` before drafting.
Determine if the request:
1. Deletes or renames an existing DB column, dataset field, model schema, or API route.
2. Modifies or removes an existing `RN-XX` invariant.
3. Alters authentication, authorization, IAM, or financial/scientific baselines.

## Step 2: Enforce `/grill-me` (Track 3 Only)
If ANY condition in Step 1 is true, **DO NOT write code or `PLAN.md` yet**.
Conduct a focused `/grill-me` architectural interview with the user covering:
- **Data Migration:** What happens to existing production rows or historical artifacts?
- **Backward Compatibility:** Will active clients, downstream pipelines, or reports break?
- **Audit & Legal Trail:** Does this require append-only logging instead of mutation/deletion?
- **Failure Modes:** What is the rollback plan?
Wait for explicit user answers, then generate `docs/adr/ADR-NNN-<slug>.md`.

## Step 3: Write `PLAN.md`
Populate `PLAN.md` using `docs/CHANGE_REQUEST_TEMPLATE.md`. Hand off immediately to `sr-critic-reviewer`.
