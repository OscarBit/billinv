# Quickstart Manual: Bootstrapping Any Project with Verispec-OS

## Step 1: Clone, Create `.venv` & Activate Git Security Hooks
```bash
git clone https://github.com/OscarBit/verispec-os.git <my-new-project>
cd <my-new-project>
rm -rf .git && git init && git branch -M main
git config core.hooksPath .agent/git-hooks
chmod +x .agent/git-hooks/pre-commit
uv sync --locked --group dev   # Creates .venv and installs pytest, hypothesis, ruff, mypy, pip-audit
```

## Step 2: Bootstrap with Any AI Tool (Antigravity, Claude Code, Codex CLI, Cursor)
Open your AI assistant in the project root and paste this exact prompt:

> "Read `AGENTS.md`, `docs/DEVELOPMENT_METHODOLOGY.md`, and list `.agent/skills/`.
> I just cloned `verispec-os` for a new project. Conduct a concise `/grill-me` bootstrap interview (6 questions max) to configure:
> 1. Which domain profile(s) apply (`profile-web-api`, `profile-data-eng`, `profile-data-science`, `profile-science-lab`, `profile-sec-audit`, `profile-business-research`)—delete the unused profile folders after confirming.
> 2. Core domain entities, deliverables, and critical invariants (`RN-01..RN-NN`).
> 3. Security/access boundaries or compliance constraints (`contracts/domain_contract.yaml`).
> 4. Exact local verification commands (tests, linters, data/math checks). Keep `uv` + `pytest` as the default governance sidecar for Python, Data, Science, Security, and Business Research projects; for pure Node/Go/Rust repos, swap `tests/test_invariants.py` and `.github/workflows/ci.yml` to native property-testing equivalents (`fast-check` / `proptest`) and optionally remove `tests/test_kernel_governance.py`.
> Once I answer, update `AGENTS.md`, `docs/BUSINESS_RULES.md`, `contracts/domain_contract.yaml`, and write `docs/adr/ADR-001-project-charter.md`."

## Step 3: Daily Execution Cheat Sheet
- **Ask questions / explore:** Just ask (`Track 0` — zero files created).
- **Small fix (<3 files):** Ask for a failing test first, then the fix (`Track 1`).
- **New feature / experiment / report:** AI creates `PLAN.md` -> runs clean-context Critic -> builds & verifies -> updates `CHANGELOG.md` (`Track 2`).
- **Breaking change / schema drop / safety or RBAC change:** AI stops for `/grill-me` and writes `ADR-NNN.md` first (`Track 3`).
- **Throwaway prototype:** Prefix prompt with *"Track 4 spike:"* (`spikes/`).
