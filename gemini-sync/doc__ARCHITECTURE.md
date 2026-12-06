<!-- TRIP-SITTER-SYNC
source_path: docs/ARCHITECTURE.md
source_sha256: e8d8830f9d107031ca0d619a41905c3677cde0d9570a3d66a23d24b32559e089
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/docs/ARCHITECTURE.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/docs/ARCHITECTURE.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [docs/ARCHITECTURE.md](https://github.com/JimKrider/trip-sitter/blob/main/docs/ARCHITECTURE.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/docs/ARCHITECTURE.md) | **Source SHA-256**: `e8d8830f9d107031` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Trip Sitter Architecture

This document defines the Two-Key verification architecture, component contracts, context budgets, optional domain packs, multi-transport telemetry/eval streaming, and cryptographic ledger invariants of `trip-sitter`.

## 1. Core Architectural Principles

- **Deterministic First, AST Grounding & Typed Claim Categorization (Key 1)**: Mechanical invariants — manifest schemas, skill byte ceilings, broken relative links, missing repository file paths, Python `ast` CLI flags (`UNKNOWN_CLI_FLAG`), `file.py::Symbol` definitions (`MISSING_SYMBOL`), lexical scope checks (`UNBOUND_PYTHON_NAME`), external CLI checks (`DUPLICATE_GCLOUD_ARGS_FLAG`), bidirectional 2-col/4-col glossary & sentence-length checks (`--check-glossary`, `--max-sentence-words`), sibling stale-claim manifests (`--sibling-manifest` -> `STALE_SIBLING_CLAIM`), YAML 1.2 colon hazards, unresolved stubs, dual-packed numeric table cells, and ledger hash integrity — execute in zero-dependency `Python 3.9+` ([scripts/grounding_check.py](https://github.com/JimKrider/trip-sitter/blob/main/scripts/grounding_check.py)) with zero LLM tokens. Key 1 short-circuits failing drafts immediately (`--abort-on-key1-fail` -> `SKIPPED_KEY1_FAIL`), parses `tree-sitter`-style line-anchored claim inventories across all five categories (`--extract-nodes`), computes deterministic channel routing (`--plan-channels` -> `SKIPPED_ROUTER`), prepends pre-parsed category node queues onto section slices (`--emit-slices`), and skips clean unchanged Pass 2+ `GO` channels (`--recheck` / `--failed-only` via `--ledger-jsonl` / `TRIP_SITTER_RUNS_JSONL` -> `SKIPPED_CLEAN_CACHE`).
- **Zero-History Tiered Blind Review + Negative-Space Boundary (Key 2)**: Context-full authors carry anchoring bias from earlier turns. Only the required read-only channels (`trip-docs` & `trip-sync` on fast `flash`/`haiku`; `trip-quant`, `trip-proof`, & `trip-ops` on reasoning `pro`/`sonnet`) run in isolated contexts against their pre-categorized section slices — verifying both Key 1's extracted node queue and negative-space architectural omissions (missing locks, unstated auth checks, or absent rollbacks) that no static parser can tokenize.
- **Universal Core + Extensible Domain Packs**: The five core channels cover universal engineering failure modes (metrics/units, codebase truth, spec contradictions, You Aren't Gonna Need It (YAGNI)/security/ops, and cross-surface drift), while specialized domain rules and token patterns live cleanly in optional packs under `resources/standards/packs/` (such as `resources/standards/packs/finance-crypto.md` passed via `--standard`).
- **Multi-Surface Discovery & Zero-MCP Gemini Sync**: Root `plugin.json` supports local Antigravity CLI/App installation; `.agents/skills.json`, `.agents/agents.json`, and the auto-synced `.agents/skills/*/SKILL.md` mirror enable Antigravity Cloud Remote Project discovery; `gemini-extension.json`, `GEMINI.md`, and `commands/*.toml` power native Gemini CLI installation; and `scripts/sync_gemini_bundle.py` exports a flat, hash-verified `gemini-sync/` folder with GitHub backlinks (requiring no Model Context Protocol (MCP) server) for Gemini Web, Gems, NotebookLM, and Google Drive.
- **Multi-Transport Telemetry & Eval Streaming**: [scripts/telemetry_ledger.py](https://github.com/JimKrider/trip-sitter/blob/main/scripts/telemetry_ledger.py) records `/trip-check` verdicts, per-section `SHA-256` hashes (`section_hashes`), and `evals/planted_hallucinations.json` benchmark scores locally under advisory file locking (`.tripsitter/{runs,evals}.jsonl`) and optionally syncs to a user-linked 4-tab Google Sheet via Apps Script Webhook ([scripts/trip_sitter_sheet_webhook.gs](https://github.com/JimKrider/trip-sitter/blob/main/scripts/trip_sitter_sheet_webhook.gs)), Google Sheets REST API v4 (`TRIP_SITTER_GOOGLE_TOKEN` or Google Cloud `gcloud` Application Default Credentials (`ADC`)), or Antigravity's `gsheets` CLI. All transports enforce zero hardcoded Sheet IDs, formula-injection escaping, symlink/repo-config trust gating, `Run_ID`/`Eval_ID` deduplication, and `--sync-pending` offline replay.

## 2. Lifecycle Flow

```mermaid
flowchart TD
    Human["Human Architect (Final Authority)"]
    Author["Context-Full Author"]
    Key1["Key 1: Fail-Fast Gate, AST Categorizer & Slicer (scripts/grounding_check.py)"]
    Sitter["Key 2 Orchestrator (trip-sitter)"]
    Resolve["Remediation Loop (/trip-resolve + --recheck)"]
    Ledger["SHA-256 Ledger (GROUNDING_LEDGER.md)"]
    Telemetry["Telemetry & Section-Hash Cache (scripts/telemetry_ledger.py)"]

    subgraph BlindPanel["Key 2: Tiered Read-Only Grounding Agents"]
        Q["QUANT (pro / sonnet)"]
        P["PROOF (pro / sonnet)"]
        D["DOCS (flash / haiku)"]
        O["OPS (pro / sonnet)"]
        S["SYNC (flash / haiku)"]
    end

    subgraph BuildSwarm["Isolated Git Worktrees (0% File Overlap)"]
        B["Worktree Foreman (trip-builder)"]
        W1["Worktree Slice A"]
        W2["Worktree Slice B"]
        Gate["Final Merge Gate (PROOF + SYNC)"]
    end

    Human --> Author
    Author --> Key1
    Key1 --> Sitter
    Sitter --> BlindPanel
    BlindPanel --> Sitter
    Sitter --> Telemetry
    Sitter --> Human
    Human --> Resolve
    Resolve --> Key1
    Resolve --> Ledger
    Human --> B
    B --> W1
    B --> W2
    W1 --> Key1
    W2 --> Key1
    W1 --> Gate
    W2 --> Gate
    Gate --> Human
```

## 3. Component & Budget Contracts

| Component | Path | Enforcement Rule |
| :--- | :--- | :--- |
| Plugin Manifest | `plugin.json` | Antigravity `v1` schema, kebab-case `name`, string `logo` path, max `3` starter prompts. |
| Cloud Discovery | `.agents/skills.json` | Declares `skills` alongside auto-synced `.agents/skills/*/SKILL.md` (`<= 8,192 B` each) for Remote Projects. |
| Agent Discovery | `.agents/agents.json` | Points to `agents` plus `modelTiers` (`fast` `flash`/`haiku` for `DOCS`+`SYNC`; `reasoning` `pro`/`sonnet` for `QUANT`+`PROOF`+`OPS`). |
| Runtime Skills | `skills/*/SKILL.md` | Each skill `<= 8,192 B` (`8 KiB`), with a stricter combined envelope `<= 48,000 B` across all 7 skills (`~6,857 B` cap mean). |
| Agent Definitions | `agents/*.md` | Valid YAML frontmatter (`name`, `description`, `model`, `model_tier` matching `.agents/agents.json`); explicit read-only, orchestrator, or worktree scope. |
| Gemini CLI Extension | `gemini-extension.json` | Valid JSON manifest matching `plugin.json` version, `GEMINI.md` context file, and 1:1 `commands/*.toml` parity with `skills/*`. |
| Gemini Sync Bundle | `gemini-sync/SYNC_MANIFEST.md` | Flat `.md` export (`22` canonical sources + `3` generated manifest/Gem files) verified byte-for-byte via `--verify` in CI. |
| Telemetry & Evals | `scripts/telemetry_ledger.py` | Zero hardcoded Sheet/Webhook IDs; 4-tab Sheet schema (`00_Summary_Dashboard`, `Trip_Sitter_Runs`, `Channel_Breakdown`, `Eval_Calibration`); caches `section_hashes` for `--recheck`. |

- **Context & Token Discipline**: Every `SKILL.md` offloads detailed standards into `resources/standards/*.md` and `resources/standards/packs/*.md`, while `grounding_check.py --plan-channels --emit-slices` prepends a compact `Key 1 Pre-Parsed <CHANNEL> Node Queue` (including a global equation/bound index for `QUANT` and Python `ast`-resolved symbol/flag summaries for `PROOF`) above each channel's scoped Markdown sections.
- **Honest Failure vs. Deterministic Skip Accounting**: *Required channels* are every channel marked `required: true` by `--plan-channels`, `--recheck` / `--failed-only`, `Preset`, or `--only`. Untouched or cached channels record `SKIPPED_ROUTER` or `SKIPPED_CLEAN_CACHE` (valid for `GROUNDED -- TWO-KEY GO`), whereas Key 1 short-circuits record `SKIPPED_KEY1_FAIL` (`HALLUCINATING -- NO-GO`) and failed/timed-out required channels record `NOT_RUN`.

## 4. Two-Key Verdict Matrix

| Key 1 Status | Key 2 Required Channels | Blockers | Major Findings | Final Verdict |
| :-: | :-: | :-: | :-: | :--- |
| `0` (`GO`) | All Required `GO` (Non-Required `SKIPPED_ROUTER` / `SKIPPED_CLEAN_CACHE`) | `0` | `0` | `GROUNDED -- TWO-KEY GO` |
| `0` (`GO`) | All Required Reported | `0` | `>= 1` | `DRIFTING -- REVISE` |
| `0` (`GO`) | All Required Reported + `>= 1` Optional `NOT_RUN` | `0` | Any | `DRIFTING -- REVISE` |
| `NOT_RUN` | Browser Single-Context `5/5` Advisory | `0` | Any | `DRIFTING -- REVISE` |
| Non-`0` (`NO-GO`) | `SKIPPED_KEY1_FAIL` (or Any) | Any | Any | `HALLUCINATING -- NO-GO` |
| `0` (`GO`) | `>= 1` Required `NOT_RUN` | Any | Any | `HALLUCINATING -- NO-GO` |
| Any | Any | `>= 1` | Any | `HALLUCINATING -- NO-GO` |

- **No Prose Override**: A passing blind review cannot override a failing Key 1 deterministic check, and browser-only advisory sessions (`Key 1 = NOT_RUN`) are capped at `DRIFTING -- REVISE` until verified locally or in CI.
- **Finding Accounting**: `Trip_Sitter_Runs.Blockers` records deduplicated Key 2 `BLOCKER` findings (`Key1_Status` records Key 1 separately); `Channel_Breakdown` logs per-channel counts (`KEY 1`, `QUANT`, `PROOF`, `DOCS`, `OPS`, `SYNC`).
- **Runtime-File Exclusions**: Untracked runtime cursor or state files can be excluded cleanly via repeatable `--ignore-glob` CLI flags or a repo-root `.tripsitterignore` file without disabling real `MISSING_PATH` checks.
- **Immutable Resolution Memory**: Running `/trip-resolve` appends a SHA-256 hash-chained block via `scripts/grounding_check.py --seal-block --repo-root . --ledger GROUNDING_LEDGER.md --doc <target> --summary "<note>"`, verified deterministically with `--verify-ledger`.

## 5. Verification Commands

```bash
python3 scripts/grounding_check.py --strict
python3 scripts/sync_gemini_bundle.py --verify
python3 scripts/grounding_check.py --audit-doc docs/ARCHITECTURE.md --extract-nodes --plan-channels
python3 scripts/grounding_check.py --audit-doc README.md
python3 scripts/grounding_check.py --audit-doc GEMINI.md
python3 scripts/grounding_check.py --audit-doc CONTRIBUTING.md
python3 scripts/grounding_check.py --audit-doc evals/README.md
python3 scripts/telemetry_ledger.py --score-eval \
  --report-file examples/sample_trip_check_report.md --json
python3 -m unittest discover -s tests -v
```
