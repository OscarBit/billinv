"""Framework-level meta-tests for Verispec-OS kernel governance and security gates.

Downstream projects cloned from Verispec-OS may remove this file during bootstrap
if they repurpose the repository for a domain application.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
PRE_COMMIT_HOOK = REPO_ROOT / ".agent" / "git-hooks" / "pre-commit"

FORBIDDEN_UNICODE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
RULE_HEADER_RE = re.compile(r"^### `(?P<rule_id>RN-\d+)`:", re.MULTILINE)
VERIFICATION_RE = re.compile(r"^\s*-\s+\*\*Verification:\*\*\s+`(?P<target>[^`]+)`")


def test_agents_md_line_budget() -> None:
    """Progressive Context Disclosure: AGENTS.md must stay under 120 lines."""
    agents_md = REPO_ROOT / "AGENTS.md"
    assert agents_md.exists(), "AGENTS.md is missing."
    line_count = len(agents_md.read_text(encoding="utf-8").splitlines())
    assert line_count < 120, f"AGENTS.md has {line_count} lines; must be < 120."


def test_skills_frontmatter_and_line_budget() -> None:
    """Every modular skill must have valid YAML frontmatter and stay under 100 lines."""
    skills_dir = REPO_ROOT / ".agent" / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md"))
    assert skill_files, "No skill files found under .agent/skills/."

    for skill_file in skill_files:
        text = skill_file.read_text(encoding="utf-8")
        lines = text.splitlines()
        assert len(lines) < 100, f"{skill_file} has {len(lines)} lines; must be < 100."
        assert lines and lines[0].strip() == "---", f"{skill_file} missing YAML frontmatter start."

        closing_idx = next(
            (i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---"),
            None,
        )
        assert closing_idx is not None, f"{skill_file} missing closing '---' frontmatter."

        frontmatter = yaml.safe_load("\n".join(lines[1:closing_idx]))
        assert isinstance(frontmatter, dict), f"{skill_file} frontmatter must be a YAML mapping."
        assert frontmatter.get("name") == skill_file.parent.name, (
            f"{skill_file} frontmatter name {frontmatter.get('name')!r} "
            f"must match directory {skill_file.parent.name!r}."
        )
        desc = frontmatter.get("description")
        assert isinstance(desc, str) and desc.strip(), f"{skill_file} missing description."


def test_business_rules_verification_traceability() -> None:
    """Every RN-XX rule in docs/BUSINESS_RULES.md must point to an existing test symbol."""
    rules_path = REPO_ROOT / "docs" / "BUSINESS_RULES.md"
    content = rules_path.read_text(encoding="utf-8")
    lines = content.splitlines()

    matches = list(RULE_HEADER_RE.finditer(content))
    assert matches, "No RN-XX rules found in docs/BUSINESS_RULES.md."

    for idx, match in enumerate(matches):
        rule_id = match.group("rule_id")
        start_line = content[: match.start()].count("\n")
        end_line = (
            content[: matches[idx + 1].start()].count("\n")
            if idx + 1 < len(matches)
            else len(lines)
        )
        block_lines = lines[start_line:end_line]

        verification_target: str | None = None
        for line in block_lines:
            ver_match = VERIFICATION_RE.match(line)
            if ver_match:
                verification_target = ver_match.group("target")
                break

        assert verification_target and "::" in verification_target, (
            f"{rule_id} in docs/BUSINESS_RULES.md must declare "
            "`- **Verification:** `<path>::<test_fn>``."
        )
        rel_path, test_fn = verification_target.split("::", maxsplit=1)
        target_file = REPO_ROOT / rel_path
        assert target_file.exists(), f"{rule_id} verification file missing: {rel_path}"
        target_src = target_file.read_text(encoding="utf-8")
        assert f"def {test_fn}(" in target_src, (
            f"{rule_id} verification function '{test_fn}' not found in {rel_path}."
        )


def test_no_unicode_trojan_or_bidi_controls() -> None:
    """Reject hidden zero-width or bidirectional Unicode controls in instruction files."""
    scan_paths: list[Path] = [REPO_ROOT / "AGENTS.md"]
    scan_paths.extend((REPO_ROOT / ".agent").rglob("*"))
    scan_paths.extend((REPO_ROOT / "docs").rglob("*"))

    for path in scan_paths:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        match = FORBIDDEN_UNICODE_RE.search(text)
        assert match is None, (
            f"Forbidden hidden/bidi Unicode character {match.group(0)!r} found in {path}."
        )


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )


def _run_pre_commit(bash_bin: str, repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [bash_bin, str(PRE_COMMIT_HOOK)],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.fixture()
def temp_git_repo(tmp_path: Path) -> Path:
    """Create an isolated git repository for deterministic pre-commit hook testing."""
    _run_git(tmp_path, "init", "-q")
    _run_git(tmp_path, "config", "user.email", "test@verispec.local")
    _run_git(tmp_path, "config", "user.name", "Verispec Test")
    (tmp_path / "README.md").write_text("init\n", encoding="utf-8")
    _run_git(tmp_path, "add", "README.md")
    _run_git(tmp_path, "commit", "-q", "-m", "chore: init")
    return tmp_path


def _find_bash() -> str | None:
    """Locate a working bash executable (preferring Git Bash over Windows WSL stub)."""
    candidates: list[str] = []
    if os.name == "nt":
        for candidate in (
            Path(r"C:\Program Files\Git\bin\bash.exe"),
            Path(r"C:\Program Files\Git\usr\bin\bash.exe"),
        ):
            if candidate.exists():
                candidates.append(str(candidate))
    which_bash = shutil.which("bash")
    if which_bash and not (os.name == "nt" and which_bash.lower().endswith(r"\system32\bash.exe")):
        candidates.append(which_bash)

    for bash_bin in candidates:
        probe = subprocess.run([bash_bin, "--version"], check=False, capture_output=True)
        if probe.returncode == 0:
            return bash_bin
    return None


def test_pre_commit_hook_enforces_security_and_governance(temp_git_repo: Path) -> None:
    """Verify .agent/git-hooks/pre-commit blocks SEC-01, SEC-02, and GOV-01 violations."""
    bash_bin = _find_bash()
    if bash_bin is None:
        pytest.skip("Working bash executable not available on PATH.")

    # 1. SEC-01: Block staged .env file
    (temp_git_repo / ".env").write_text("API_KEY=dummy\n", encoding="utf-8")
    _run_git(temp_git_repo, "add", "-f", ".env")
    res = _run_pre_commit(bash_bin, temp_git_repo)
    assert res.returncode != 0
    assert "SEC-01" in res.stdout
    _run_git(temp_git_repo, "reset", "-q", "HEAD", ".env")
    (temp_git_repo / ".env").unlink()

    # 2. SEC-02: Block staged secret token pattern
    secret_file = temp_git_repo / "app.py"
    synthetic_token = "sk-" + "a" * 24
    secret_file.write_text(f'TOKEN = "{synthetic_token}"\n', encoding="utf-8")
    _run_git(temp_git_repo, "add", "app.py")
    res = _run_pre_commit(bash_bin, temp_git_repo)
    assert res.returncode != 0
    assert "SEC-02" in res.stdout
    _run_git(temp_git_repo, "reset", "-q", "HEAD", "app.py")
    secret_file.unlink()

    # 3. GOV-01: Block protected contract & test edits without PLAN.md
    (temp_git_repo / "contracts").mkdir()
    contract_file = temp_git_repo / "contracts" / "domain_contract.yaml"
    contract_file.write_text('version: "2.0"\n', encoding="utf-8")
    _run_git(temp_git_repo, "add", "contracts/domain_contract.yaml")
    res = _run_pre_commit(bash_bin, temp_git_repo)
    assert res.returncode != 0
    assert "GOV-01" in res.stdout

    # 4. GOV-01: Allow protected edits once PLAN.md exists
    (temp_git_repo / "PLAN.md").write_text("# CR-2026-001\n", encoding="utf-8")
    res = _run_pre_commit(bash_bin, temp_git_repo)
    assert res.returncode == 0, (
        f"Expected exit 0 with PLAN.md present, got:\n{res.stdout}\n{res.stderr}"
    )
    _run_git(temp_git_repo, "reset", "-q", "HEAD", "contracts/domain_contract.yaml")
    (temp_git_repo / "PLAN.md").unlink()

    # 5. GOV-01: Block unprotected tampering of tests/test_invariants.py without PLAN.md
    (temp_git_repo / "tests").mkdir()
    inv_test = temp_git_repo / "tests" / "test_invariants.py"
    inv_test.write_text("def test_noop() -> None:\n    pass\n", encoding="utf-8")
    _run_git(temp_git_repo, "add", "tests/test_invariants.py")
    res = _run_pre_commit(bash_bin, temp_git_repo)
    assert res.returncode != 0
    assert "GOV-01" in res.stdout
