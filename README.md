<p align="center">
  <img src="assets/banner.svg" width="440" height="84" alt="">
</p>

<p align="center">
  <strong>Everyone calls made-up AI outputs "hallucinations" — nobody hired a Trip Sitter for the model.</strong><br>
  Two-Key deterministic grounding and five blind reality checks for specs, code, docs, and quantitative models.
</p>

<p align="center">
  <a href="#one-prompt-agent-setup">Agent Setup</a> &ensp;·&ensp;
  <a href="#slash-commands">Commands</a> &ensp;·&ensp;
  <a href="#the-five-blind-channels">Five Channels</a> &ensp;·&ensp;
  <a href="#quickstart">Quickstart</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/wiki">Wiki</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/discussions">Discussions</a> &ensp;·&ensp;
  <a href="docs/ARCHITECTURE.md">Architecture</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml">Key 1 CI</a> &ensp;·&ensp;
  <a href="LICENSE">Apache 2.0</a>
</p>

---

## How Two-Key Grounding Works

Like `tree-sitter` parses syntax trees deterministically, **Trip Sitter** parses hallucinations deterministically. Long AI sessions drift into anchoring bias, invented file paths, nonexistent CLI flags, prompt-side mental math, and silent doc-vs-code divergence.

| Layer | Role | Context | Responsibility |
| :--- | :--- | :--- | :--- |
| **Key 1** | **Deterministic Gate** ([grounding_check.py](scripts/grounding_check.py)) | Zero LLM tokens | Verifies manifests, `<= 8,192 B` skill budgets, broken links, missing repo paths, stubs, dual-packed numeric cells, prose walls, and SHA-256 ledger hashes. |
| **Key 2** | **Five Blind Channels** ([trip-sitter](agents/trip-sitter.md)) | Zero prior chat history | Runs five strictly read-only, orthogonal grounding checks in parallel; marks failed agents `NOT_RUN` (never 0 findings) and blocks approval on any `BLOCKER` or required `NOT_RUN` channel. |
| **Execution** | **Worktree Foreman** ([trip-builder](agents/trip-builder.md)) | `0%` file overlap | Partitions Two-Key approved plans into isolated Git worktrees, tests each slice deterministically, and gates merge with `PROOF` + `SYNC`. |

---

## Slash Commands

Every `SKILL.md` stays compact (`<= 8,192 B` enforced in CI) by loading detailed domain standards on demand.

| Command | Use It To | Primary Output |
| :--- | :--- | :--- |
| **`/trip-check`** | Run the primary Two-Key audit (`quick`, `full`, `quorum`, `--only quant,proof`, `--standard <path>`) | `trip_check_report.md` |
| **`/trip-brief`** | Stress-test a raw feature, system design, or metric idea before drafting | `concepts_brief.md` |
| **`/trip-draft`** | Draft a grounded engineering or quantitative spec section-by-section | `design_spec.md` |
| **`/trip-resolve`** | Remediate blockers and seal a SHA-256 hash-chained block into the ledger | `GROUNDING_LEDGER.md` |
| **`/trip-build`** | Execute an approved plan across `0%` file-overlap isolated Git worktrees | Verified branch / PR |
| **`/trip-drift`** | Compare checked-in docs and manifests against live code and Git SHAs | `trip_drift_report.md` |
| **`/trip-map`** | Generate contract-oriented directory `README.md` blueprints | Directory `README.md` |

---

## The Five Blind Channels

| Channel | Agent | Hallucination Mode Targeted |
| :-: | :--- | :--- |
| **1. QUANT** | [trip-quant](agents/trip-quant.md) | Unit/scale mismatches (`ms` vs. `s`, `KiB` vs. `KB`, `$1,000` vs. `$1`), time-window conflation, denominator and double-counting errors, float precision traps, and stale constants. |
| **2. PROOF** | [trip-proof](agents/trip-proof.md) | Prompt-side LLM mental math, invented file paths, nonexistent CLI flags/symbols, schema/type drift, missing primary sources, and concurrency/idempotency gaps. |
| **3. DOCS** | [trip-docs](agents/trip-docs.md) | Internal contradictions across sections, corrupted edits, undefined jargon/acronyms, crammed multi-metric cells, prose walls, and promotional fluff. |
| **4. OPS** | [trip-ops](agents/trip-ops.md) | You Aren't Gonna Need It (YAGNI) over-engineering, auth/trust boundary gaps, unmade decisions punted to builders, multi-writer cadence collisions, cost/quota ceilings, and missing rollback plans. |
| **5. SYNC** | [trip-sync](agents/trip-sync.md) | Cross-surface reality drift across docs, manifests, tests, CI workflows, configs, and downstream consumers. |

Supporting specialists: [trip-sitter](agents/trip-sitter.md) (Two-Key synthesizer), [trip-paradox](agents/trip-paradox.md) (TRIZ systematic contradiction solver), and [trip-builder](agents/trip-builder.md) (isolated Git-worktree foreman).

---

## Sample `/trip-check` Verdict

```text
FINAL VERDICT: HALLUCINATING -- NO-GO
KEY 1 (grounding_check.py): NO-GO (5 findings) | DOC SHA-256: 71c07fb7...ae56
KEY 2 (Blind Panel): 5/5 Reported (0 NOT_RUN) | 6 BLOCKER | 2 MAJOR | 0 NIT

[BLOCKER | QUANT] Section 2 adds 500ms + 30s as "530s" (1,000x unit-scale break).
[BLOCKER | PROOF] Cited "pipelines/meter_billing_v2.py" and "scripts/meter_billing_v2.py"
  do not exist on disk; SLA math is fabricated in prose with no backing script.
[BLOCKER | OPS]   Trusts client-supplied tenant_id headers directly and proposes
  Kubernetes + Kafka for 50 daily invoices with zero rollback plan.
... (plus 3 more BLOCKER and 2 MAJOR findings; see full sample report below)
```

See the full live demo: [examples/flawed_system_spec.md](examples/flawed_system_spec.md) and [examples/sample_trip_check_report.md](examples/sample_trip_check_report.md).

**Live Audit Telemetry (`As_Of: 2026-11-30T13:55:00Z`)**: Across `28` `/trip-check` runs on `19` unique engineering specs and architecture docs (`168` total Key 1 + Key 2 channel runs), Trip Sitter caught `109` deduplicated `BLOCKER`, `151` `MAJOR`, and `171` `NIT` findings — blocking `24` `HALLUCINATING -- NO-GO` drafts before clearing `4` `GROUNDED -- TWO-KEY GO` releases.

---

## Quickstart

**Prerequisites**: `Python 3.9+` and `git` (zero third-party Python packages required).

### One-Prompt Agent Setup
Paste this prompt into **Antigravity, Gemini CLI, Claude Code, Cursor, or any coding agent** to install Trip Sitter, wire up your 4-tab Google Sheet for runs & evals, and verify everything end-to-end:

```text
Set up Trip Sitter (https://github.com/JimKrider/trip-sitter) for my workspace
and connect my audit & eval telemetry spreadsheet.

Before running commands, ask me only for anything not yet specified:
1. Which surface(s) I want configured: Antigravity (local or Cloud Remote
   Project), Gemini CLI, or Gemini Web / Gems / NotebookLM.
2. My preferred Google Sheet sync transport:
   - Universal Apps Script Webhook (recommended; works everywhere via
     scripts/trip_sitter_sheet_webhook.gs),
   - Direct Google Sheets REST v4 (TRIP_SITTER_GOOGLE_TOKEN or gcloud ADC),
   - Antigravity gsheets plugin, or
   - Local JSONL only (.tripsitter/runs.jsonl & .tripsitter/evals.jsonl).

Then execute these steps cleanly and verify each one:
1. Install or attach JimKrider/trip-sitter for my chosen surface (agy plugin
   install, gemini extensions install, Cloud Remote Project GitHub resource,
   or gemini-sync/ bundle).
2. Add .tripsitter/, .tripsitter.json, trip_check_report.md,
   trip_drift_report.md, and concepts_brief.md to my working repo's .gitignore
   so private Sheet/Webhook URLs and reports are never committed; create
   .tripsitterignore if my docs reference untracked runtime state files.
3. If I chose Apps Script Webhook, print scripts/trip_sitter_sheet_webhook.gs
   and wait for me to paste it into Extensions > Apps Script -> Deploy as Web
   App and reply with my https://script.google.com/macros/s/.../exec URL.
4. Link my destination and bootstrap all 4 tabs (00_Summary_Dashboard,
   Trip_Sitter_Runs, Channel_Breakdown, Eval_Calibration) using:
   python3 <trip-sitter>/scripts/telemetry_ledger.py \
     --link-webhook "<URL>" --scope global --bootstrap-tabs
   (or --link-sheet "<GOOGLE_SHEET_URL>" --scope global --bootstrap-tabs for
   REST v4 / gsheets; in Cloud/CI, instruct me to set TRIP_SITTER_WEBHOOK_URL
   or TRIP_SITTER_SHEET_ID as an environment secret).
5. Verify everything end-to-end:
   - Run:
     python3 <trip-sitter>/scripts/grounding_check.py --strict
   - Score benchmark recall (expect 5/5 Key 1 and 6/6 Key 2 Blocker recall):
     python3 <trip-sitter>/scripts/telemetry_ledger.py --score-eval \
       --report-file <trip-sitter>/examples/sample_trip_check_report.md --json
   - Log a verification eval row:
     python3 <trip-sitter>/scripts/telemetry_ledger.py --append-eval \
       --model-id "<active-model>" --environment "<surface>" \
       --report-file <trip-sitter>/examples/sample_trip_check_report.md
   - Print redacted --show-config and --summary confirming SYNCED status
     (never print unredacted Sheet IDs or secrets).
```

### Antigravity Cloud / Remote Projects
Trip Sitter ships `.agents/skills.json` and `.agents/agents.json` at the repo root for zero-duplication discovery.
1. Open your Remote Project and go to **Project Settings > Resources > Add Resource > GitHub**.
2. Attach **`JimKrider/trip-sitter`** alongside your working repository.
3. Start a remote conversation — all 7 `/trip-*` commands and 8 subagents load automatically.

### Antigravity CLI (`agy`) & App (Local)
```bash
agy plugin install https://github.com/JimKrider/trip-sitter
```

### Gemini CLI Extension
Trip Sitter ships root [gemini-extension.json](gemini-extension.json), [GEMINI.md](GEMINI.md), `skills/`, and `commands/*.toml` for native Gemini CLI installation:
```bash
gemini extensions install https://github.com/JimKrider/trip-sitter
# Pull upstream updates later:
gemini extensions update trip-sitter
```

### Gemini Web, Gems, NotebookLM & Google Drive (Zero-MCP Sync Folder)
No Model Context Protocol (MCP) server is required. The [gemini-sync/](gemini-sync/SYNC_MANIFEST.md) folder exports every Trip Sitter agent, skill, standard, optional domain pack, `GEMINI.md` context, and architecture doc as flat `.md` files with canonical GitHub backlinks and `Source SHA-256` headers:
1. Download `gemini-sync/` from the repository (or download `trip-sitter-gemini-sync.zip` from [Key 1 CI](https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml), which also bundles `sync_gemini_bundle.py`).
2. Upload the `.md` files into a **Gemini Gem**, **NotebookLM**, or **Google Drive** folder, and paste [00_TRIP_SITTER_GEM_INSTRUCTIONS.md](gemini-sync/00_TRIP_SITTER_GEM_INSTRUCTIONS.md) as the Gem instructions.
3. Note that browser surfaces operate in **single-context 5-lens advisory mode** (`Key 1` and isolated `Key 2` subagents = `NOT_RUN`); pair with local/CI `grounding_check.py` before granting `GROUNDED -- TWO-KEY GO`.
4. Check drift against `main` anytime via [sync_manifest.json](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/gemini-sync/sync_manifest.json) or:
```bash
python3 sync_gemini_bundle.py --check-remote --bundle-dir /path/to/gemini-sync
```

### Run Key 1 Deterministic Checks Locally
Clone the repo (or invoke scripts from `~/.gemini/config/plugins/trip-sitter/scripts/` when installed locally):
```bash
# Strict plugin, manifest, link, byte-budget, and hygiene check:
python3 scripts/grounding_check.py --strict

# Audit any Markdown spec or doc deterministically (--repo-root defaults to cwd):
python3 scripts/grounding_check.py \
  --audit-doc docs/ARCHITECTURE.md --ignore-glob "tmp/*"

# Seal a resolved decision into a SHA-256 hash-chained ledger and verify it:
python3 scripts/grounding_check.py --seal-block \
  --ledger GROUNDING_LEDGER.md \
  --doc docs/ARCHITECTURE.md \
  --summary "Verified architecture spec and locked Key 1 tests."
python3 scripts/grounding_check.py --verify-ledger GROUNDING_LEDGER.md
```

### Stream Runs & Evals to Your Google Sheet (All Surfaces)
Track `/trip-check` verdicts, per-channel catch rates, and `evals/planted_hallucinations.json` recall/FDR across **Antigravity, Gemini CLI, local terminals, CI, and Gemini Web/Gems** with zero hardcoded Sheet IDs:

1. **Universal Webhook (Recommended — works in every terminal, Gemini CLI, Cloud, and CI with zero GCP OAuth setup)**:
   - Open a blank Google Sheet -> **Extensions > Apps Script**, paste [scripts/trip_sitter_sheet_webhook.gs](scripts/trip_sitter_sheet_webhook.gs), click **Deploy > New deployment > Web app** (`Execute as: Me`), and copy the `https://script.google.com/macros/s/.../exec` URL.
   - Link and bootstrap all 4 tabs (`00_Summary_Dashboard`, `Trip_Sitter_Runs`, `Channel_Breakdown`, `Eval_Calibration`):
   ```bash
   python3 scripts/telemetry_ledger.py \
     --link-webhook "<YOUR_WEB_APP_URL>" --scope global --bootstrap-tabs
   ```
2. **Direct Google Sheets REST v4 or Antigravity `gsheets` Plugin**:
   - In Antigravity agent sessions with the `gsheets` plugin enabled, or in any shell with `TRIP_SITTER_GOOGLE_TOKEN` / `gcloud auth application-default login`, link a Sheet URL directly:
   ```bash
   python3 scripts/telemetry_ledger.py \
     --link-sheet "https://docs.google.com/spreadsheets/d/<YOUR_SHEET_ID>/edit" \
     --scope global --bootstrap-tabs
   ```
   *(In ephemeral Cloud Remote Projects or CI, set `TRIP_SITTER_WEBHOOK_URL` or `TRIP_SITTER_SHEET_ID` as an environment secret instead of `--scope global`.)*
3. **Score & Stream Evals, Inspect Summary, or Replay Offline Runs**:
   ```bash
   python3 scripts/telemetry_ledger.py --append-eval \
     --model-id "<model>" --environment local \
     --report-file examples/sample_trip_check_report.md
   python3 scripts/telemetry_ledger.py --summary
   python3 scripts/telemetry_ledger.py --sync-pending
   ```

---

## Architecture, Standards & Attribution

- Guides & onboarding: [Trip Sitter Wiki](https://github.com/JimKrider/trip-sitter/wiki) (Cloud/Local Quickstart, Gemini Sync & CLI, Domain Packs, Calibration, Telemetry & Sheet Linking)
- Feedback & roadmap: [GitHub Discussions](https://github.com/JimKrider/trip-sitter/discussions)
- System architecture, Key 1 invariants, and SHA-256 ledger math: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Planted-hallucination benchmark suite: [evals/README.md](evals/README.md) and [evals/planted_hallucinations.json](evals/planted_hallucinations.json)
- Universal standards: [architecture-spec.md](resources/standards/architecture-spec.md), [quantitative-spec.md](resources/standards/quantitative-spec.md), [implementation-plan.md](resources/standards/implementation-plan.md), [grounding-ledger.md](resources/standards/grounding-ledger.md)
- Optional domain packs: [packs/finance-crypto.md](resources/standards/packs/finance-crypto.md)
- License: [Apache 2.0](LICENSE) (see [NOTICE](NOTICE) for architectural inspiration attribution to the Elephant-Goldfish isolated-review paradigm — pairing a context-full author with zero-history blind reviewers).
