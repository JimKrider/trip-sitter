<!-- TRIP-SITTER-SYNC
source_path: skills/trip-drift/SKILL.md
source_sha256: 679591e8c2085dd7a06689ed01e50c416e6a47ebe5b92c925a5e48a6bfd5b01d
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-drift/SKILL.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [skills/trip-drift/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-drift/SKILL.md) | **Source SHA-256**: `679591e8c2085dd7` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

---
name: trip-drift
description: Compare checked-in documentation, financial model specs, and manifests against live repository files and Git SHAs, or audit local chat and worktree handoffs for backup gaps via BACKUP_GAP_README.md using blind PROOF and SYNC agents.
---

# Cross-Surface Drift & Handoff Backup-Gap Audit (`/trip-drift`)

Run this skill periodically, after multi-file engineering waves, or before decommissioning a local workstation/session to detect silent drift between checked-in docs and live code or unbacked local session/worktree files.

## Inputs

- **`Scope`** (optional, default entire repository): Specific directory, documentation set, or manifest list to audit.
- **`Handoff_Dir`** (optional): Local conversation artifact/scratch directory (`<appDataDir>/brain/<conversation-id>/`) or detached worktree to audit for backup gaps in read-only mode.
- **`Backup_Manifest`** (optional, repeatable): `.json`, `.jsonl`, `.csv`, or line-delimited remote backup index (e.g., Google Drive / cloud bucket object list) to reconcile against `Handoff_Dir`.

## Non-Negotiable Zero-Wipe & Secret-Quarantine Rules (Handoff Mode)

1. **Zero Deletions / Zero Overwrites**: Never run `rm`, `git clean`, `git reset --hard`, or overwrite existing local files or remote backups during an audit.
2. **Secret Quarantine (`DO_NOT_UPLOAD_SECRET`)**: Never upload `.env*`, credential/token/key files, or secret configs; leave them redacted (`REDACTED_SECRET`) in reports and excluded from remote transfers.

## Execution Protocol

### Step 1: Key 1 — Deterministic Repository, Manifest & Handoff Check
Resolve `<plugin-root>` (`../../` relative to this skill) and validate `<target-repo>` (defaulting to `.`) and any optional `Handoff_Dir`:

```bash
# Audit key repository documentation deterministically:
python3 <plugin-root>/scripts/grounding_check.py \
  --audit-doc README.md --repo-root <target-repo>
# If <target-repo>/plugin.json exists, also run strict plugin/manifest validation:
python3 <plugin-root>/scripts/grounding_check.py --strict --repo-root <target-repo>
# If <target-repo>/gemini-sync/ exists, verify zero sync bundle drift:
python3 <plugin-root>/scripts/sync_gemini_bundle.py --verify --repo-root <target-repo>
# If Handoff_Dir is provided, run strictly read-only backup-gap inventory (exit 1 when unbacked gaps exist):
python3 <plugin-root>/scripts/grounding_check.py \
  --audit-handoff <handoff-dir> --repo-root <target-repo> \
  --backup-manifest <manifest-path> \
  --emit-gap-readme BACKUP_GAP_README.md --json
```

Record the target repository's Git `HEAD` commit SHA (`git -C <target-repo> rev-parse --short HEAD`) and any deterministic findings.

### Step 2: Tiered Blind `PROOF` + `SYNC` Dispatch
Delegate to [trip-sitter](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sitter.md) with `Mode: DRIFT` (or invoke [trip-proof](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-proof.md) on `pro`/`sonnet` and [trip-sync](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sync.md) on `flash`/`haiku` directly in parallel fresh contexts):
- **PROOF (`reasoning`: `pro` / `sonnet`)**:
  - In repo drift mode, verify every file path, script name, CLI flag, schema column, and deterministic formula cited across docs against live disk files.
  - In handoff mode (`Handoff_Dir` / `BACKUP_GAP_README.md`), verify `SHA-256` and `Size_Bytes` parity against `Backup_Manifest`, confirm `0` local deletions and `DO_NOT_UPLOAD_SECRET` redaction, and check whether `RAW_INTERMEDIATE_CANDIDATE` files are already consolidated into backed-up datasets.
- **SYNC (`fast`: `flash` / `haiku`)**:
  - In repo drift mode, verify parity across `plugin.json`, `gemini-extension.json`, `commands/*.toml`, `gemini-sync/`, `.agents/skills.json`, `.agents/agents.json`, `.agents/skills/*`, CI workflows (`.github/workflows/`), unit tests, and registry counts.
  - In handoff mode, review every `NEEDS_AGENT_TRIAGE` entry in `BACKUP_GAP_README.md` and classify whether a follow-up agent should archive it to remote storage or mark it safe to skip.

### Step 3: Write `trip_drift_report.md` (and `BACKUP_GAP_README.md`) & Handoff
Write findings into `trip_drift_report.md` (and keep per-session `BACKUP_GAP_README.md` in place for unbacked files) grouped by `BLOCKER` (broken contract, missing file, or unbacked primary script/dataset with zero triage plan), `MAJOR` (stale count, outdated CLI flag, missing CI hook, or unreviewed raw intermediate file), and `NIT` (minor doc polish). Include the Git `HEAD` SHA and exact non-destructive remediation commands.

### Step 4: Log Drift Audit Run
Record every `/trip-drift` audit in `.tripsitter/runs.jsonl` (and automatically stream to your linked Google Sheet when enabled in `--show-config`):

```bash
python3 <plugin-root>/scripts/telemetry_ledger.py --append-run \
  --repo-root <target-repo> --target README.md \
  --verdict "<GROUNDED -- TWO-KEY GO|DRIFTING -- REVISE|HALLUCINATING -- NO-GO>" \
  --key1-status "<GO|NO-GO>" --channels-reported "2/2 Drift Panel (PROOF,SYNC)" \
  --blockers <N> --majors <N> --nits <N> \
  --environment "<antigravity|gemini-cli|local|cloud|ci>" \
  --report-file trip_drift_report.md
```
