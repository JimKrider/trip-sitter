<!-- TRIP-SITTER-SYNC
source_path: skills/trip-resolve/SKILL.md
source_sha256: f72066d65e626ba49d6ad9add1233997818357f90d72af027eb392fdfebfe7dc
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-resolve/SKILL.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-resolve/SKILL.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [skills/trip-resolve/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-resolve/SKILL.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-resolve/SKILL.md) | **Source SHA-256**: `f72066d65e626ba4` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

---
name: trip-resolve
description: Walk through BLOCKER and MAJOR findings from trip_check_report.md with the human, patch the target spec or doc cleanly, re-verify Key 1, and seal a SHA-256 hash-chained decision block into GROUNDING_LEDGER.md.
---

# Resolve Findings & Seal Grounding Block (`/trip-resolve`)

Run this skill after `/trip-check` to work through findings methodically, update the specification, and permanently record resolved hallucination patterns in the tamper-evident SHA-256 ledger (`GROUNDING_LEDGER.md`).

## Inputs

- **`ReportFile`** (default: `trip_check_report.md`): Output from `/trip-check`.
- **`TargetFile`**: The spec, financial model doc, or plan being remediated.
- **`LedgerFile`** (default: `GROUNDING_LEDGER.md`): Append-only hash-chained ledger conforming to [grounding-ledger.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/grounding-ledger.md).

## Execution Protocol

### Step 1: Triage Findings Without Rationalization
1. Read `ReportFile` and group open items strictly by severity: all `BLOCKER` items first, then `MAJOR`, then optional `NIT` items.
2. For each `BLOCKER` or `MAJOR` finding that requires a judgment call (e.g., architectural trade-off, scope cut, or model assumption), present the finding concisely with concrete resolution options and wait for human direction.
3. For purely factual/mechanical defects (broken file path, dual-packed numeric cell, missing acronym expansion), propose the exact correction directly.

### Step 2: Batch Patch Target & Upstream Code/Tests
1. Batch all agreed edits cleanly across `TargetFile`, sibling manifests/docs, and any upstream code/tests in one cohesive pass (never drip-feed one-by-one patches between Key 2 runs).
2. If a finding uncovered a bug in an upstream validator, schema, or script, patch the upstream code and add a regression test rather than papering over it in prose.

### Step 3: Local Key 1 + Test Gate & Seal SHA-256 Ledger Block
Resolve `<plugin-root>` (`../../` relative to this skill; `.` inside `trip-sitter`) and `<target-repo>` (`.` by default):
1. Re-run deterministic Key 1 verification **and** the local test suite (`pytest` or `python3 -m unittest discover -s tests -v`) to `0` errors **before** any Key 2 `--recheck` run:
   ```bash
   python3 <plugin-root>/scripts/grounding_check.py \
     --audit-doc <TargetFile> --repo-root <target-repo>
   ```
2. Seal the resolution into the hash-chained ledger:
   ```bash
   python3 <plugin-root>/scripts/grounding_check.py --seal-block \
     --repo-root <target-repo> \
     --ledger GROUNDING_LEDGER.md \
     --doc <TargetFile> \
     --summary "<concise summary of resolved blockers and permanent guard>"
   ```
3. Verify the entire chain remains untampered:
   ```bash
   python3 <plugin-root>/scripts/grounding_check.py \
     --verify-ledger GROUNDING_LEDGER.md --repo-root <target-repo>
   ```

### Step 4: Handoff
Report the sealed `block_hash`, summarize patched findings, and recommend re-running `/trip-check <TargetFile> --recheck` (skipping clean cached channels on Pass 2+, or proceeding to `/trip-build` once `GROUNDED -- TWO-KEY GO` is achieved).
