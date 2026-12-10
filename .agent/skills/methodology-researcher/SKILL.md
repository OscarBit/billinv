---
name: methodology-researcher
description: Searches SOTA AI agent research, benchmarks, and engineering practices to audit and propose evidence-based upgrades to Verispec-OS.
---
# Methodology Researcher & Evolution Advisor

## Purpose
Act as a Principal AI Systems Researcher advising the repository owner on how to evolve **Verispec-OS** based on empirical findings from academia, frontier labs, and production engineering benchmarks (e.g., SWE-bench, OSWorld, formal verification, context engineering, memory architectures, and agentic security).

## When Triggered
Invoke this skill when the user asks to research new AI development trends, benchmark Verispec-OS against SOTA, or upgrade the methodology itself.

## Mandatory 4-Step Research Protocol

### Step 1: Targeted Literature & SOTA Search
Execute web searches targeting peer-reviewed papers (arXiv `cs.SE`, `cs.AI`), frontier engineering blogs, and reproducible benchmarks from the current year (`2026+`). Filter out hype/marketing fluff; prioritize:
- Empirical failure rates (context rot, tool-call loops, prompt injection bypasses).
- Deterministic guardrails (formal specs, AST/graph indexing, property-based testing, sandboxing).
- Multi-agent topology tradeoffs (single-agent + tools vs. multi-agent debate/critic).

### Step 2: Comparative Gap Analysis
Compare each validated finding directly against current Verispec-OS components (`AGENTS.md`, `5-Track Router`, `hooks.json`, `skills/`):
- **What is already solved** by Verispec-OS? (Do not add redundant complexity.)
- **What is obsolete or over-engineered** given newer model capabilities? (Recommend pruning.)
- **What is a genuine blind spot** proven by empirical benchmarks? (Recommend addition.)

### Step 3: Impact & Complexity Scoring
Score each proposed methodology change before recommending it:
- **Signal-to-Noise Gain (1–5):** How much reliability/security does it add?
- **Token & Friction Cost (1–5):** How much context or human ceremony does it consume?
- *Rule:* Reject any proposal where `Friction Cost > Signal-to-Noise Gain`.

### Step 4: Structured Upgrade Proposal & Changelog Entry
Present findings in three sections:
1. **Evidence Summary:** Citations with exact dates, authors/orgs, and quantitative results.
2. **Recommended Diff:** Exact edits to `AGENTS.md`, `.agent/skills/`, or `.agent/hooks.json`.
3. **Draft `CHANGELOG.md` & `ADR` Entry:** Ready to commit under `research(kernel): ...` upon user approval.
