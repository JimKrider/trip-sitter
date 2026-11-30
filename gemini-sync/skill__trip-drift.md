<!-- TRIP-SITTER-SYNC
source_path: skills/trip-drift/SKILL.md
source_sha256: d8c993f98283b017e38172d8622ca2140e8e5b44a78915402dd5186ff5a2cf98
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-drift/SKILL.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [skills/trip-drift/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-drift/SKILL.md) | **Source SHA-256**: `d8c993f98283b017` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

---
name: trip-drift
description: Compare checked-in documentation, financial model specs, and manifests against live repository files and Git commit state using blind PROOF and SYNC agents, producing trip_drift_report.md.
---

# Cross-Surface Drift Audit (`/trip-drift`)

Run this skill periodically or after multi-file engineering waves to detect silent drift between checked-in documentation, financial-model specifications, manifests, and live source code.

## Inputs

- **`Scope`** (optional, default entire repository): Specific directory, documentation set, or manifest list to audit.

## Execution Protocol

### Step 1: Key 1 — Deterministic Repository & Manifest Check
Run strict deterministic validation across manifests, skill byte budgets, relative Markdown links, and hygiene rules:

```bash
python3 scripts/grounding_check.py --strict
# If gemini-sync/ exists in this repository, also verify zero sync drift:
python3 scripts/sync_gemini_bundle.py --verify
```

Record the current Git `HEAD` commit SHA (`git rev-parse --short HEAD`) and any deterministic failures.

### Step 2: Blind `PROOF` + `SYNC` Dispatch
Delegate to [trip-sitter](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sitter.md) with `Mode: DRIFT` (or invoke [trip-proof](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-proof.md) and [trip-sync](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sync.md) directly in parallel fresh contexts):
- **PROOF**: Verify every file path, script name, CLI flag, schema column, and deterministic formula cited across `README.md`, `AGENTS.md`, `GEMINI.md`, `docs/`, and specs against live disk files.
- **SYNC**: Verify parity across `plugin.json`, `gemini-extension.json`, `commands/*.toml`, `gemini-sync/`, `.agents/skills.json`, `.agents/agents.json`, CI workflows (`.github/workflows/`), unit tests, and registry counts.

### Step 3: Write `trip_drift_report.md` & Handoff
Write all findings into `trip_drift_report.md` grouped by `BLOCKER` (broken contract or missing file), `MAJOR` (stale count, outdated CLI flag, or missing CI hook), and `NIT` (minor doc polish). Include the Git `HEAD` SHA and exact remediation commands.
