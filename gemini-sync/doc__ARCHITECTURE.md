<!-- TRIP-SITTER-SYNC
source_path: docs/ARCHITECTURE.md
source_sha256: 8b987ac7b931704965859a05a7028fcc80284e2055f1e8f8c78f0bfe061649bb
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/docs/ARCHITECTURE.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/docs/ARCHITECTURE.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [docs/ARCHITECTURE.md](https://github.com/JimKrider/trip-sitter/blob/main/docs/ARCHITECTURE.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/docs/ARCHITECTURE.md) | **Source SHA-256**: `8b987ac7b9317049` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Trip Sitter Architecture

This document defines the Two-Key verification architecture, component contracts, context budgets, optional domain packs, and cryptographic ledger invariants of `trip-sitter`.

## 1. Core Architectural Principles

- **Deterministic First (Key 1)**: Mechanical invariants -- manifest schemas, skill byte ceilings, broken relative links, missing repository file paths, unresolved stubs, dual-packed numeric table cells, and ledger hash integrity -- execute in zero-dependency Python ([scripts/grounding_check.py](https://github.com/JimKrider/trip-sitter/blob/main/scripts/grounding_check.py)) with zero LLM tokens.
- **Zero-History Blind Review (Key 2)**: Context-full authors carry anchoring bias from earlier turns. Five orthogonal read-only agents (`trip-quant`, `trip-proof`, `trip-docs`, `trip-ops`, `trip-sync`) run in isolated contexts with zero conversation history so persuasive prose cannot mask missing evidence.
- **Universal Core + Extensible Domain Packs**: The five core channels cover universal engineering failure modes (metrics/units, codebase truth, spec contradictions, YAGNI/security/ops, and cross-surface drift), while specialized domain rules live cleanly in optional packs under `resources/standards/packs/` (such as `resources/standards/packs/finance-crypto.md`).
- **Multi-Surface Discovery & Zero-MCP Gemini Sync**: Root `plugin.json` supports local Antigravity CLI/App installation; `.agents/skills.json` and `.agents/agents.json` enable zero-duplication Antigravity Cloud Remote Project discovery; `gemini-extension.json`, `GEMINI.md`, and `commands/*.toml` power native Gemini CLI installation; and `scripts/sync_gemini_bundle.py` exports a flat, hash-verified `gemini-sync/` folder with GitHub backlinks for Gemini Web, Gems, NotebookLM, and Google Drive.

## 2. Lifecycle Flow

```mermaid
flowchart TD
    Human["Human Architect (Final Authority)"]
    Author["Context-Full Author"]
    Key1["Key 1: Deterministic Gate (scripts/grounding_check.py)"]
    Sitter["Key 2 Orchestrator (trip-sitter)"]
    Ledger["SHA-256 Ledger (GROUNDING_LEDGER.md)"]

    subgraph BlindPanel["Key 2: Five Blind Read-Only Grounding Agents"]
        Q["QUANT (trip-quant)"]
        P["PROOF (trip-proof)"]
        D["DOCS (trip-docs)"]
        O["OPS (trip-ops)"]
        S["SYNC (trip-sync)"]
    end

    subgraph BuildSwarm["Isolated Git Worktrees (0% File Overlap)"]
        B["Worktree Foreman (trip-builder)"]
        W1["Worktree Slice A"]
        W2["Worktree Slice B"]
    end

    Human --> Author
    Author --> Key1
    Key1 --> Sitter
    Sitter --> BlindPanel
    BlindPanel --> Sitter
    Sitter --> Human
    Human --> Ledger
    Human --> B
    B --> W1
    B --> W2
    W1 --> Key1
    W2 --> Key1
    Key1 --> Human
```

## 3. Component & Budget Contracts

| Component | Path | Enforcement Rule |
| :--- | :--- | :--- |
| Plugin Manifest | `plugin.json` | Antigravity `v1` schema, kebab-case `name`, valid `logo` path, max `3` starter prompts. |
| Cloud Discovery | `.agents/skills.json` | Points to `skills` for zero-duplication Remote Project discovery. |
| Agent Discovery | `.agents/agents.json` | Points to `agents` for zero-duplication Remote Project discovery. |
| Runtime Skills | `skills/trip-check/SKILL.md` | Every skill strictly `<= 8,192 B` (`<= 48,000 B` combined across all 7 skills). |
| Blind Subagents | `agents/trip-sitter.md` | Valid YAML frontmatter matching filename stem; explicit read-only vs. worktree scope. |
| Gemini CLI Extension | `gemini-extension.json` | Valid JSON manifest with `GEMINI.md` context file and `commands/*.toml` slash commands. |
| Gemini Sync Bundle | `gemini-sync/SYNC_MANIFEST.md` | Flat `.md` export with rewritten GitHub URLs and SHA-256 drift detection (`--verify` in CI). |

- **Context Discipline**: Every `SKILL.md` remains compact by offloading detailed standards into `resources/standards/architecture-spec.md`, `resources/standards/quantitative-spec.md`, `resources/standards/implementation-plan.md`, `resources/standards/grounding-ledger.md`, and optional packs under `resources/standards/packs/finance-crypto.md`.
- **Honest Failure Accounting**: If any blind agent fails or times out after one retry, `trip-sitter` marks that channel `NOT_RUN` and blocks `GROUNDED -- TWO-KEY GO`.

## 4. Two-Key Verdict Matrix

| Key 1 CLI Exit | Key 2 Required Channels | Blockers | Major Findings | Final Verdict |
| :-: | :-: | :-: | :-: | :--- |
| `0` (`GO`) | All Reported | `0` | `0` | `GROUNDED -- TWO-KEY GO` |
| `0` (`GO`) | All Reported | `0` | `>= 1` | `DRIFTING -- REVISE` |
| Non-`0` or Any | Any `NOT_RUN` or `>= 1` | `>= 1` | Any | `HALLUCINATING -- NO-GO` |

- **No Prose Override**: A passing blind review cannot override a failing Key 1 deterministic check.
- **Runtime-File Exclusions**: Untracked runtime cursor or state files can be excluded cleanly via repeatable `--ignore-glob` CLI flags or a repo-root `.tripsitterignore` file without disabling real `MISSING_PATH` checks.
- **Immutable Resolution Memory**: Running `/trip-resolve` appends a SHA-256 hash-chained block via `scripts/grounding_check.py --seal-block`, verified deterministically with `--verify-ledger`.

## 5. Verification Commands

```bash
python3 scripts/grounding_check.py --strict
python3 scripts/sync_gemini_bundle.py --verify
python3 scripts/grounding_check.py --audit-doc docs/ARCHITECTURE.md
python3 -m unittest discover -s tests -v
```
