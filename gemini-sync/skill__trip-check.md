<!-- TRIP-SITTER-SYNC
source_path: skills/trip-check/SKILL.md
source_sha256: 37302d9026c46b1fef2156ff4b0da3fce8d72cb1b66414516f2a8dcd27bc7128
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-check/SKILL.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [skills/trip-check/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-check/SKILL.md) | **Source SHA-256**: `37302d9026c46b1f` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

---
name: trip-check
description: "Run Trip Sitter's Two-Key hallucination and grounding audit on any spec, doc, or quantitative model (Key 1 deterministic fail-fast + channel router + section slicer + Key 2 blind tiered channels: QUANT, PROOF, DOCS, OPS, SYNC)."
---

# Two-Key Hallucination & Grounding Audit (`/trip-check`)

Run this skill whenever auditing a specification, codebase architecture, quantitative model, or operational doc for hallucinations, broken references, logic errors, or cross-surface drift.

## Inputs

- **`TargetFile`** (required): Path to the document or specification to audit. If omitted, ask the user in plain chat for the file path and stop.
- **`Preset` / Mode** (optional, default `auto` via `--plan-channels`):
  - `auto` (default): Deterministic Python router triggers only required channels (`SKIPPED_ROUTER` for untouched lenses)
  - `--recheck` / `--failed-only`: Pass 2+ incremental mode — re-runs only `NOT_RUN`/failed/dirty channels while skipping unchanged `GO` lenses (`SKIPPED_CLEAN_CACHE`) via `--ledger-jsonl` / `TRIP_SITTER_RUNS_JSONL` (default `.tripsitter/runs.jsonl`)
  - `quick`: `trip-quant`, `trip-proof`, `trip-docs` | `full`: all 5 channels | `quorum`: `full` with 2 blind passes on `trip-quant` + `trip-proof` | `--only <csv>`: explicit subset
  - `--diff-base <ref>` (optional): Scope routing and slices to sections changed against `<ref>` (e.g., `HEAD` or `origin/main`)
  - `--check-glossary` / `--glossary-heading-regex <re>` / `--max-sentence-words <N>` (optional, `0`=disabled): Bidirectional 2-col/4-col glossary coverage, first-use acronym ordering, and sentence-word caps (backtick spans = 1 word)
  - `--sibling-manifest <path>` (optional): Auto-discovers `.tripsitter_siblings.yml`/`.json` at `--repo-root` to detect `STALE_SIBLING_CLAIM` and trigger `SYNC`
- **`--standard <path>`** (optional): Universal standard under `../../resources/standards/` ([architecture-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/architecture-spec.md), [quantitative-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/quantitative-spec.md), [implementation-plan.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/implementation-plan.md)) and/or an optional domain pack such as [packs/finance-crypto.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/packs/finance-crypto.md).

## Execution Protocol

### Step 1: Key 1 — Fail-Fast Gate, AST Categorizer & Section Slicer (`0` LLM Tokens)
Run the zero-LLM deterministic gate, Python `ast` symbol/flag verifier, `tree-sitter`-style claim categorizer, and section slicer against `TargetFile` before spawning any blind agents (append `--recheck` on Pass 2+, `--diff-base <ref>` for diff-scoped audits, `--standard <path>` for domain packs, or `--extract-nodes` for full JSON node inventories):

```bash
python3 <plugin-root>/scripts/grounding_check.py \
  --audit-doc <TargetFile> --repo-root <target-repo> \
  --abort-on-key1-fail --plan-channels \
  --emit-slices .tripsitter/slices --log-run --json
```

*(Inside `trip-sitter` itself, `<plugin-root>` is `.` and `--repo-root` defaults to cwd. Pass repeatable `--ignore-glob "<pattern>"` flags or commit a repo-root `.tripsitterignore` file to exclude untracked runtime state files.)*

1. **Hard Fail-Fast (`aborted_on_key1_fail: true`)**: If Key 1 exits non-zero (`KEY 1: HALLUCINATION RISK / NO-GO` — including missing paths, broken links, stubs, YAML 1.2 colon hazards, dual-packed cells, glossary/sentence checks, `UNBOUND_PYTHON_NAME`, `DUPLICATE_GCLOUD_ARGS_FLAG`, `STALE_SIBLING_CLAIM`, or Python `ast` `UNKNOWN_CLI_FLAG` / `MISSING_SYMBOL` errors), **stop immediately (`0` Key 2 subagents spawned, `0` LLM tokens)** unless `--no-abort-on-key1-fail` was explicitly requested. `--log-run` automatically logs the `SKIPPED_KEY1_FAIL` run to `.tripsitter/runs.jsonl` (and linked Sheet when enabled); write `trip_check_report.md` and report `HALLUCINATING -- NO-GO`.
2. **Pre-Categorized Queues & Slices**: Otherwise (`deferred_to_key2: true`), capture `doc_sha256`, `routing_plan.required_channels`, `routing_plan.node_counts`, and the scoped `.tripsitter/slices/slice__<channel>.md` files (each prepended with its `Key 1 Pre-Parsed <CHANNEL> Node Queue`).

### Step 2: Key 2 — Tiered Blind Grounding Panel on Pre-Categorized Slices
Delegate synthesis and parallel blind dispatch to [trip-sitter](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sitter.md) with `Mode: CHECK`, passing:
1. `TargetFile`, any `Standard` / optional pack path, and the Step 1 JSON `routing_plan`.
2. Each required channel's scoped slice file (`.tripsitter/slices/slice__<channel>.md`), instructing each channel to verify every pre-parsed node in its queue **plus** audit the scoped sections for negative-space omissions.
3. **Tiered Model Routing** (per `.agents/agents.json` and `agents/*.md` frontmatter):
   - **Fast Tier (`flash` / `haiku`)**: `trip-docs` and `trip-sync`
   - **Reasoning Tier (`pro` / `sonnet`)**: `trip-quant`, `trip-proof`, and `trip-ops`

If the current harness does not support nested subagent dispatch, spawn only the required blind agents directly in parallel fresh contexts with **zero conversation history** and compile `trip_check_report.md` following the `trip-sitter` verdict contract (recording `SKIPPED_ROUTER` / `SKIPPED_CLEAN_CACHE` in the Channel Coverage Table). In CLI/IDE harnesses that cannot spawn isolated subagents, stop and inform the user rather than simulating a blind check; in browser-only surfaces (`gemini-sync/` in Gemini Web, Gems, or NotebookLM), execute the **single-context 5-lens advisory contract** (`Key 1 = NOT_RUN`, isolated `Key 2 = NOT_RUN`, capped at `DRIFTING -- REVISE`).

### Step 3: Artifact-First Handoff
1. Write the full report to `trip_check_report.md` — never dump the entire multi-section report inline in chat.
2. Reply concisely in chat with:
   - The Two-Key Verdict (`GROUNDED -- TWO-KEY GO`, `DRIFTING -- REVISE`, or `HALLUCINATING -- NO-GO`)
   - Key 1 status, Key 2 channel coverage (calling out any `NOT_RUN` or `SKIPPED_*` channels), and finding counts (`BLOCKER` / `MAJOR` / `NIT`)
   - Link to `trip_check_report.md` and prompt to run `/trip-resolve` (followed by `/trip-check --recheck`) to address blockers.

### Step 4: Log Every Completed Run (Local JSONL + Linked Sheet)
Always log completed Key 1 + Key 2 runs via `<plugin-root>/scripts/telemetry_ledger.py` (`--show-config` checks whether remote Google Sheet sync is linked; when unlinked, it still logs locally to `.tripsitter/runs.jsonl` to power `--recheck` section-hash caching):

```bash
python3 <plugin-root>/scripts/telemetry_ledger.py --append-run \
  --target <TargetFile> \
  --verdict "<GROUNDED -- TWO-KEY GO|DRIFTING -- REVISE|HALLUCINATING -- NO-GO>" \
  --key1-status "<GO|NO-GO|NOT_RUN>" \
  --channels-reported "<N/5 Required (0 NOT_RUN)>" \
  --blockers <N> --majors <N> --nits <N> \
  --environment "<antigravity|gemini-cli|gemini-web|local|cloud|ci>" \
  --report-file trip_check_report.md
```

For benchmark runs against `evals/planted_hallucinations.json`, stream calibrated Recall and False Discovery Rate (`FDR`) via `python3 <plugin-root>/scripts/telemetry_ledger.py --append-eval --model-id <model> --environment <env> --report-file trip_check_report.md`.

