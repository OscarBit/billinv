---
name: profile-sec-audit
description: Enforces STRIDE threat modeling, least-privilege IAM, CIS hardening, and verifiable evidence for security engagements.
---
# Security Analysis & Protection Profile

## Mandatory Invariants (`RN-SEC`)
1. **Default-Deny & Least Privilege (`RN-SEC-01`):** Every IAM policy, firewall rule, RBAC matrix, and container spec must default to `deny` and drop all capabilities (`--cap-drop=ALL`, non-root user).
2. **Reproducible Proof-of-Concept (`RN-SEC-02`):** Every reported vulnerability must include severity (CVSS), affected asset, reproduction steps in an isolated sandbox, and a regression test verifying remediation.
3. **Zero Cleartext Secrets (`RN-SEC-03`):** Secrets must inject at runtime via vault/KMS/OIDC—never baked into Docker layers, `VITE_*` bundles, or Git history.
4. **Evidence Chain-of-Custody (`RN-SEC-04`):** Scan outputs (`Trivy`, `Checkov`, `Semgrep`, `nmap`) are stored with timestamps and SHA-256 checksums.
