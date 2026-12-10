---
name: profile-business-research
description: Enforces primary-source citation traceability, accounting/math identities, and assumption sensitivity for business reports.
---
# Business Research & Executive Reporting Profile

## Mandatory Invariants (`RN-BIZ`)
1. **Zero Uncited Claims (`RN-BIZ-01`):** Every market statistic, competitor figure, or regulatory claim must link to a primary source URL/document and publication date; unverified estimates must be explicitly tagged `[ASSUMPTION]`.
2. **Accounting & Formula Integrity (`RN-BIZ-02`):** Financial models must pass automated balance checks (e.g., `Assets == Liabilities + Equity`, cash-flow reconciliation, margin bounds) in `tests/test_invariants.py`.
3. **Sensitivity & Downside Stress-Test (`RN-BIZ-03`):** Strategic recommendations require Base, Bull, and Bear scenarios quantifying downside risk and break-even thresholds.
