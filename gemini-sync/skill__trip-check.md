<!-- TRIP-SITTER-SYNC
source_path: skills/trip-check/SKILL.md
source_sha256: b990ad89f3641ce12d36d3ab79ecb6e0cc519425ce52e79e8b53b6c3bd716b91
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-check/SKILL.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [skills/trip-check/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-check/SKILL.md) | **Source SHA-256**: `b990ad89f3641ce1` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

---
name: trip-check
description: Run Trip Sitter's Two-Key hallucination and grounding audit on any spec, doc, or quantitative model (Key 1 deterministic grounding_check.py + Key 2 five blind zero-history checks: QUANT, PROOF, DOCS, OPS, SYNC).
---

# Two-Key Hallucination & Grounding Audit (`/trip-check`)

Run this skill whenever auditing a specification, codebase architecture, quantitative model, or operational doc for hallucinations, broken references, logic errors, or cross-surface drift.

## Inputs

- **`TargetFile`** (required): Path to the document or specification to audit. If omitted, ask the user in plain chat for the file path and stop.
- **`Preset`** (optional, default `full`):
  - `quick`: `trip-quant`, `trip-proof`, `trip-docs`
  - `full`: `trip-quant`, `trip-proof`, `trip-docs`, `trip-ops`, `trip-sync`
  - `quorum`: `full` with 2 independent blind passes on `trip-quant` and `trip-proof`
  - `--only <csv>`: explicit subset (e.g., `quant,proof`)
- **`Standard`** (optional): Universal standard under `../../resources/standards/` ([architecture-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/architecture-spec.md), [quantitative-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/quantitative-spec.md), [implementation-plan.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/implementation-plan.md)) and/or an optional domain pack such as [packs/finance-crypto.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/packs/finance-crypto.md).

## Execution Protocol

### Step 1: Key 1 — Deterministic Grounding Pre-Check
Run the zero-LLM deterministic gate against `TargetFile` before spawning any blind agents:

```bash
python3 scripts/grounding_check.py --audit-doc <TargetFile> --json
```

*(If Trip Sitter is mounted in a sibling folder inside a Cloud Remote Project, resolve `scripts/grounding_check.py` relative to this skill's plugin root `../../scripts/grounding_check.py`. Pass repeatable `--ignore-glob "<pattern>"` flags or commit a repo-root `.tripsitterignore` file to exclude untracked runtime cursor/state files from `MISSING_PATH` checks.)*

Capture the exact exit code (`0` = `KEY 1: GROUNDED / GO`, non-zero = `KEY 1: HALLUCINATION RISK / NO-GO`), the SHA-256 document digest, and every deterministic finding (broken links, missing file paths, unresolved stubs, dual-packed numeric table cells, prose walls).

### Step 2: Key 2 — Blind Grounding Panel via Trip Sitter
Delegate synthesis and parallel blind dispatch to [trip-sitter](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sitter.md) with `Mode: CHECK`, passing:
1. `TargetFile` path and any applicable `Standard` / optional pack path.
2. The exact Key 1 JSON telemetry output from Step 1.
3. The selected `Preset` or `--only` channel list.

If the current harness does not support nested subagent dispatch, spawn the requested blind agents (`trip-quant`, `trip-proof`, `trip-docs`, `trip-ops`, `trip-sync`) directly in parallel fresh contexts with **zero conversation history** and compile `trip_check_report.md` following the `trip-sitter` verdict contract. If the harness cannot spawn isolated subagents at all, stop and inform the user: a review in the same conversation context is not a blind grounding check.

### Step 3: Artifact-First Handoff
1. Ensure the full report is written to `trip_check_report.md` (or the requested output path) — never dump the entire multi-section report inline in chat.
2. Reply concisely in chat with:
   - The Two-Key Verdict (`GROUNDED -- TWO-KEY GO`, `DRIFTING -- REVISE`, or `HALLUCINATING -- NO-GO`)
   - Key 1 status, Key 2 channel coverage (explicitly calling out any `NOT_RUN` channels), and finding counts (`BLOCKER` / `MAJOR` / `NIT`)
   - Link to `trip_check_report.md` and prompt to run `/trip-resolve` to address blockers.
